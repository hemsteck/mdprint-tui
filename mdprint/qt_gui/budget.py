"""Build reviewable PDF layout trials against a physical sheet budget."""
from concurrent.futures import CancelledError
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QSpinBox,
)

from .. import pipeline
from ..geometry import resolve
from .work import Finished, proof_signatures, style_for

#: Ranking profiles: weights for sheet density, readability (larger type/gap) and
#: fragmentation (warnings + content findings).
RANKING_PRESETS = {
    "Balanced": {"density": 3.0, "readability": 1.0, "fragmentation": 0.5},
    "Density first": {"density": 6.0, "readability": 0.3, "fragmentation": 0.2},
    "Readability first": {"density": 0.4, "readability": 12.0, "fragmentation": 0.5},
    "Fragmentation first": {"density": 1.0, "readability": 0.5, "fragmentation": 10.0},
}


@dataclass(frozen=True)
class Budget:
    sheets: int
    type_min: float
    type_max: float
    gap_min: float
    gap_max: float
    ranking: str = "Balanced"


def trial_score(trial, budget, ranking: str | None = None) -> float:
    """Lower is better; weights trade physical sheets, generous type/gaps and findings."""
    weights = RANKING_PRESETS.get(ranking or getattr(budget, "ranking", "Balanced"),
                                  RANKING_PRESETS["Balanced"])
    density = trial.sheets / max(1, budget.sheets)
    body = 8.0 if trial.body is None else float(trial.body)
    gap = 0.8 if trial.gap is None else float(trial.gap)
    readability = max(0.0, 12.0 - body) / 12.0 + max(0.0, 5.0 - gap) / 50.0
    warnings = len(trial.proof.result.stats.get("markdown_warnings", ()) or ())
    findings = len(getattr(trial.proof.result, "content_findings", ()) or ())
    fragmentation = warnings + 0.5 * findings
    return (weights["density"] * density + weights["readability"] * readability
            + weights["fragmentation"] * fragmentation + effort_penalty(trial, budget))


def effort_penalty(trial, budget) -> float:
    """Keep candidates inside the requested type/gap bounds strongly preferred."""
    penalty = 0.0
    if trial.body is not None and not budget.type_min <= trial.body <= budget.type_max:
        penalty += 0.25
    if trial.gap is not None and not budget.gap_min <= trial.gap <= budget.gap_max:
        penalty += 0.25
    if getattr(trial, "tighter", False):
        penalty += 0.1
    return penalty


def rank_trials(trials, budget) -> list:
    return sorted(trials, key=lambda trial: (
        trial_score(trial, budget), trial.sheets, trial.columns, trial.body if trial.body is not None else 99))


class BudgetDialog(QDialog):
    def __init__(self, parent, job):
        super().__init__(parent)
        self.setWindowTitle("Compare layouts against a sheet budget")
        form = QFormLayout(self)
        self.sheets = QSpinBox(minimum=1, maximum=100000, value=8)
        body = job.content.body_size_pt or 7.5
        gap = job.content.para_gap_mm if job.content.para_gap_mm is not None else 0.8
        self.type_min = QDoubleSpinBox(minimum=2, maximum=24, value=body, suffix=" pt")
        self.type_max = QDoubleSpinBox(minimum=2, maximum=24, value=body, suffix=" pt")
        self.gap_min = QDoubleSpinBox(minimum=0, maximum=5, value=gap, suffix=" mm")
        self.gap_max = QDoubleSpinBox(minimum=0, maximum=5, value=gap, suffix=" mm")
        self.ranking = QComboBox()
        self.ranking.addItems(list(RANKING_PRESETS))
        self.ranking.setAccessibleName("Candidate ranking")
        self.type_min.valueChanged.connect(self.type_max.setMinimum)
        self.gap_min.valueChanged.connect(self.gap_max.setMinimum)
        self.type_max.setMinimum(body)
        self.gap_max.setMinimum(gap)
        for label, control in (
                ("Physical sheets", self.sheets), ("Smallest body type", self.type_min),
                ("Largest body type", self.type_max), ("Smallest paragraph gap", self.gap_min),
                ("Largest paragraph gap", self.gap_max), ("Ranking", self.ranking)):
            form.addRow(label, control)
        hint = QLabel("If every layout misses the target, review one option up to 0.5 pt "
                      "smaller and 0.1 mm tighter. Applying it requires confirmation.", wordWrap=True)
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def limits(self):
        return Budget(*(control.value() for control in
                        (self.sheets, self.type_min, self.type_max, self.gap_min, self.gap_max)),
                      self.ranking.currentText())


@dataclass(frozen=True)
class Trial:
    columns: int
    body: float | None
    gap: float | None
    proof: Finished
    reader_pages: tuple
    sheet_faces: tuple
    current: bool = False
    tighter: bool = False

    @property
    def sheets(self):
        return self.proof.result.sheets

    def label(self, target):
        result = self.proof.result
        status = f"{self.sheets - target} over target" if self.sheets > target else "Within target"
        body = "style type" if self.body is None else f"{self.body:g} pt"
        gap = "style gap" if self.gap is None else f"{self.gap:g} mm gap"
        prefix = "Current · " if self.current else "Tighter · " if self.tighter else ""
        return (f"{prefix}{self.columns} cols · {body} · {gap} · "
                f"{result.logical_pages} pp · {self.sheets} sheets · {status}")


@dataclass
class Trials:
    target: int
    options: list[Trial]
    failures: list[str]
    scratch: TemporaryDirectory

    def close(self):
        self.scratch.cleanup()


def compare(request, budget, workspace, *, cancelled, progress=None):
    """Keep candidate outputs in temporary storage until the user finishes reviewing."""
    scratch = TemporaryDirectory(dir=workspace, ignore_cleanup_errors=True)
    trials = Trials(budget.sheets, [], [], scratch)
    try:
        job = request.job
        style = style_for(job)
        current = resolve(job, style).content_columns
        base = current, job.content.body_size_pt, job.content.para_gap_mm
        sizes = tuple(dict.fromkeys(((budget.type_min, budget.gap_min), (budget.type_max, budget.gap_max))))
        candidates = [base, *((columns, body, gap) for columns in sorted({3, 4, 5, current})
                               for body, gap in sizes if (columns, body, gap) != base)]

        def render(candidate, number, *, current_layout=False, tighter=False):
            if cancelled():
                raise CancelledError()
            columns, body, gap = candidate
            content = replace(job.content, columns=job.content.columns if current_layout else columns,
                              body_size_pt=body, para_gap_mm=gap)
            trial_job = replace(job, content=content, sheet=replace(job.sheet, reader_pdf=True), open_after=False)
            try:
                if resolve(trial_job, style).content_columns != columns:
                    return
                if progress:
                    progress("Layout proof", f"Tighter option · {columns} columns" if tighter
                             else f"{number} of {len(candidates)} · {columns} columns")
                result = pipeline.build_file(trial_job, request.source, style=style,
                                             outdir=Path(scratch.name) / str(number),
                                             emit_extras=False, log_build=False, cancelled=cancelled)
                reading, sheet = proof_signatures(result, cancelled)
                trials.options.append(Trial(columns, body, gap, Finished.capture(result), reading, sheet,
                                            current_layout, tighter))
            except (OSError, ValueError, RuntimeError) as error:
                message = f"{columns} columns, {body or 'style'} pt, {gap if gap is not None else 'style'} mm · {error}"
                trials.failures.append(message)

        for index, candidate in enumerate(candidates, 1):
            render(candidate, index, current_layout=index == 1)
        ranked = rank_trials(trials.options, budget)
        trials.options[:] = ranked
        eligible = [trial for trial in trials.options if
                    trial.body is not None and budget.type_min <= trial.body <= budget.type_max
                    and trial.gap is not None and budget.gap_min <= trial.gap <= budget.gap_max]
        if trials.options and not any(trial.sheets <= budget.sheets for trial in eligible):
            best = min(eligible or trials.options, key=lambda t: (t.sheets, len(t.reader_pages)))
            body, gap = max(2, round(budget.type_min - 0.5, 2)), max(0, round(budget.gap_min - 0.1, 2))
            proposal = best.columns, body, gap
            if proposal not in candidates:
                render(proposal, len(candidates) + 1, tighter=True)
        return trials
    except BaseException:
        trials.close()
        raise
