"""File, job, preset and export actions for the Qt workbench.

Kept out of window.py so the main window stays under the audit line budget.
"""
from __future__ import annotations

from pathlib import Path
from threading import Event

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from .. import bundle, pipeline, presets, svgexport, swatch
from ..cache import cache_dir
from ..spec import Job
from . import calibration, preset_import, recipes, span_editor, style_modules, style_tools
from .work import canonical


class FileActionsMixin:
    def _recent_jobs(self) -> list[str]:
        value = self.preferences.value("recent_jobs", [])
        if isinstance(value, str):
            value = [value]
        return [str(item) for item in (value or []) if item and Path(str(item)).is_file()]

    def _remember_job(self, path) -> None:
        path = canonical(path)
        recent = [path, *(item for item in self._recent_jobs() if item != path)]
        self.preferences.setValue("recent_jobs", recent[:8])

    def load_job_path(self, path) -> bool:
        try:
            job = Job.load(path)
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "Could not open job", str(error))
            return False
        job.inputs = [canonical(item) for item in job.inputs]
        self.settings.applied.clear()
        self.settings.bind_job(job)
        self._sync_inputs()
        self._remember_job(path)
        self.refresh()
        return True

    def open_job(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open job", filter="mdprint job (*.json)")
        if path:
            self.load_job_path(path)

    def open_recent_job(self):
        recent = self._recent_jobs()
        if not recent:
            self._report("No saved jobs yet. Save job… remembers the last eight.")
            return
        labels = [Path(item).name + " — " + item for item in recent]
        choice, accepted = QInputDialog.getItem(self, "Recent jobs", "Open a saved job", labels, 0, False)
        if accepted and choice in labels:
            self.load_job_path(recent[labels.index(choice)])

    def open_current_pdf(self):
        item = self._current()
        if item is None or not Path(item.result.print_pdf).is_file():
            self._report("Build & preview first; there is no current proof PDF to open.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(item.result.print_pdf).resolve())))

    def export_map_svg(self):
        plan = self.map.plan or self.map.diagram_plan
        if plan is None:
            self._report("Choose Markdown files before exporting the sheet map.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export sheet map SVG", "mdprint-sheet-map.svg",
                                              "SVG (*.svg)")
        if not path:
            return
        try:
            text = svgexport.plan_svg(plan, self.job,
                                      show_type_area=self.map.type_guides.isChecked())
            Path(path).write_text(text, encoding="utf-8")
        except (OSError, ValueError, TypeError) as error:
            self._report(f"Could not export sheet map · {error}")
        else:
            self._report(f"Saved sheet map · {Path(path).name}")

    def _pick_preset(self, title, prompt):
        names = sorted(presets.all_presets())
        if not names:
            self._report("No presets are available.")
            return ""
        choice, accepted = QInputDialog.getItem(self, title, prompt, names, 0, False)
        return choice if accepted else ""

    def style_history(self):
        import json
        from difflib import unified_diff

        try:
            custom = presets.user_presets()
            names = sorted(name for name, job in custom.items() if presets.kind_of(job=job) == "format")
            if not names:
                self._report("Save a style or module to start its history.")
                return
            name, ok = QInputDialog.getItem(self, "Style history", "Style or module", names, 0, False)
            if not ok:
                return
            records = presets.revisions(name)
            if not records:
                self._report(f"No previous revisions for {name}.")
                return
            offset, ok = QInputDialog.getInt(self, "Style history", "Revisions back", 1, 1, len(records))
            if not ok:
                return
            expected = presets.as_blob(custom[name])
            selected = records[offset - 1]
            def lines(blob):
                return json.dumps(blob, sort_keys=True, indent=2, ensure_ascii=False).splitlines(True)
            review = QMessageBox(self)
            review.setWindowTitle("Restore style revision")
            review.setText(f"Restore {name} from {offset} revisions ago?")
            review.setInformativeText("Show details to review removed (−) and added (+) settings.")
            review.setDetailedText("".join(unified_diff(lines(expected), lines(selected), "Current", "Restored")))
            review.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
            review.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if review.exec() == QMessageBox.StandardButton.Yes:
                presets.restore_revision(name, selected, expected)
                self.settings.refresh_catalog()
                self._report(f"Restored {name}")
        except (KeyError, ValueError, OSError) as error:
            self._report(str(error))

    def rename_preset(self):
        old = self._pick_preset("Rename preset", "Preset to rename")
        if not old:
            return
        new, accepted = QInputDialog.getText(self, "Rename preset", f"New name for {old}", text=old)
        new = new.strip()
        if not accepted or not new or new == old:
            return
        try:
            presets.rename_preset(old, new)
        except (OSError, ValueError, KeyError) as error:
            self._report(f"Could not rename preset · {error}")
        else:
            self.settings.refresh_catalog()
            self._report(f"Renamed preset {old} → {new}")

    def delete_preset(self):
        name = self._pick_preset("Delete preset", "Preset to delete")
        if not name:
            return
        answer = QMessageBox.question(self, "Delete preset", f"Delete the preset {name}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = presets.delete_preset(name)
        except (OSError, ValueError, KeyError) as error:
            self._report(f"Could not delete preset · {error}")
        else:
            self.settings.refresh_catalog()
            self._report(f"Deleted preset {name}" if removed
                         else f"{name} is built in and cannot be deleted")

    def import_presets(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import presets", filter="Preset JSON (*.json)")
        if not path:
            return
        try:
            review = presets.review_import(path)
            dialog = preset_import.PresetImportDialog(self, review)
            try:
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    return
                names = presets.apply_import(review, dialog.destinations)
            finally:
                dialog.deleteLater()
        except (OSError, ValueError, TypeError) as error:
            self._report(f"Could not import presets · {error}")
        else:
            self.settings.refresh_catalog()
            self._report(f"Imported {len(names)} preset(s)" if names else "No presets were imported")

    def export_presets(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export presets", "mdprint-presets.json",
                                              "Preset JSON (*.json)")
        if not path:
            return
        try:
            presets.export_presets(path)
        except (OSError, ValueError) as error:
            self._report(f"Could not export presets · {error}")
        else:
            self._report(f"Saved presets · {Path(path).name}")

    def export_bundle(self):
        item = self._current()
        if item is None:
            self._report("Build & preview first; a rebuild bundle packages the current proof.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export rebuild bundle", "mdprint-bundle.zip",
                                              "ZIP (*.zip)")
        if not path:
            return
        try:
            bundle.build_bundle(path, self.job, [item.result])
        except (OSError, ValueError, TypeError) as error:
            self._report(f"Could not export rebuild bundle · {error}")
        else:
            self._report(f"Saved rebuild bundle · {Path(path).name}")

    def show_history(self):
        from .history import HistoryDialog

        dialog = HistoryDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def show_markdown_report(self):
        source = self.source()
        if not source or not Path(source).is_file():
            self._report("Choose a Markdown file first to run the feature report.")
            return
        from .md_report import MarkdownReportDialog

        dialog = MarkdownReportDialog(self, source, self.job)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def create_ai_style(self):
        from .ai_styles import AIStyleDialog

        dialog = AIStyleDialog(self, self.job)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            name = dialog.saved_name
        finally:
            dialog.deleteLater()
        if not name:
            return
        self.settings.refresh_catalog()
        self.settings.apply_preset("format", name)
        self._report(f"Saved AI style preset · {name}")

    def import_github(self):
        from .github_import import GitHubDialog

        dialog = GitHubDialog(self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            files = list(dialog.selected_files)
            info = dict(dialog.result_info or {})
        finally:
            dialog.deleteLater()
        if not files:
            return
        existing = [canonical(path) for path in (self.job.inputs or [])]
        seen = {path.lower() for path in existing}
        added = []
        for path in files:
            fixed = canonical(path)
            if fixed.lower() not in seen:
                existing.append(fixed)
                seen.add(fixed.lower())
                added.append(fixed)
        if not added:
            self._report("Those GitHub files are already in this job.")
            return
        self.job.inputs = existing
        self.job.combine = True
        self.settings.bind_job(self.job)
        self._sync_inputs()
        self.refresh()
        repositories = info.get("repositories") or []
        if len(repositories) > 1:
            repo = f"{len(repositories)} repositories"
        else:
            repo = f"{info.get('owner', '')}/{info.get('repo', '')}".strip("/")
        self._report(f"Imported {len(added)} GitHub Markdown file"
                     f"{'' if len(added) == 1 else 's'} · {repo}")

    def open_bundle(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open rebuild bundle", "",
                                              "mdprint bundle (*.zip)")
        if not path:
            return
        try:
            info = bundle.inspect_bundle(path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self._report(f"Could not open rebuild bundle · {error}")
            QMessageBox.warning(self, "Could not open rebuild bundle", str(error))
            return
        inputs = info.get("inputs", [])
        assets = info.get("assets", [])
        version = f"{info.get('version')} ({'legacy' if info.get('legacy') else 'manifest'})"
        summary = (f"Bundle version: {version}\n"
                   f"Chapters: {len(inputs)}   Assets: {len(assets)}\n"
                   f"Renderer: {info.get('renderer') or 'unspecified'}\n"
                   f"Style: {info.get('style') or 'unspecified'}\n"
                   f"Members: {len(info.get('members', []))}")
        yes = QMessageBox.StandardButton.Yes
        if QMessageBox.question(self, "Open rebuild bundle",
                                summary + "\n\nExtract this bundle to a folder?") != yes:
            self._report(f"Reviewed rebuild bundle · {Path(path).name}")
            return
        folder = QFileDialog.getExistingDirectory(self, "Extract rebuild bundle")
        if not folder:
            return
        try:
            written = bundle.extract_bundle(path, folder)
        except (OSError, ValueError, KeyError) as error:
            self._report(f"Could not extract rebuild bundle · {error}")
            QMessageBox.warning(self, "Could not extract rebuild bundle", str(error))
            return
        self._report(f"Extracted {len(written)} files · {Path(folder).name}")

    def save_job(self):
        if self.settings.errors:
            self._report("Correct highlighted settings before saving.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save job", "mdprint.job.json", "mdprint job (*.json)")
        if path:
            try:
                self.job.save(path)
            except OSError as error:
                self._report(str(error))
            else:
                self._remember_job(path)
                self._report(f"Saved {Path(path).name}")

    def open_output(self):
        folder = Path(self.job.output_dir or (Path(self.source()).parent if self.source() else "."))
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))
        else:
            self._report("The output folder will be created during the build.")

    def _report(self, text):
        self.status.setText(text)
        self.log.appendPlainText(text)

    def edit_block_layout(self, checked=False, *, element=None):
        from ..desktop_state import revision, stamps_current
        from ..geometry import resolve
        from ..typesetting import Document
        from .block_editor import BlockEditor
        from .css_inspection import proof_selector
        from .work import style_for

        if not self.block_layout.isEnabled():
            return False
        source = self.source()
        state = revision(self.job, source=source)
        try:
            style = style_for(self.job)
            geom = resolve(self.job, style)
            document = Document(self.job, Path(source), style, geom, track_table_sources=True)
            blocks = document.blocks()
            if not blocks:
                raise ValueError("No supported blocks in the current document.")
            key = ""
            if element:
                html, _ = document.typeset()
                key = proof_selector(document, html, element, block_only=True)
                if not key:
                    raise ValueError("Selection is ambiguous. Choose the block from Style → Block layout.")
            dialog = BlockEditor(self, self.job, geom, blocks, key=key,
                                 measured=element.details() if element else "")
        except (ValueError, KeyError, OSError) as error:
            self._report(str(error))
            return False

        def current():
            return (source == self.source() and revision(self.job, source=source) == state
                    and stamps_current(document.block_stamps))

        def compare():
            if not current():
                dialog.status.setText("The source changed. Reopen block layout.")
                return
            self._compare_proofs(dialog, dialog.updated_job, "Proposed block layout", "Compare block layout")

        dialog.selection_changed.connect(self._cancel_proof_review)
        dialog.compare.clicked.connect(compare)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.updated_job is None:
                return False
            if not current():
                self._report("The source changed. Reopen block layout.")
                return False
            self.job.block_layouts = dialog.updated_job.block_layouts
            self.refresh()
            self._report("Applied block layout. Save the job to keep these choices.")
            return True
        finally:
            self._cancel_proof_review()
            dialog.deleteLater()

    def edit_markdown_span(self):
        item = self.items.currentItem()
        if item and span_editor.edit(self, item.toolTip()):
            self._report("Saved span in Markdown")
            self.refresh()

    def export_style(self):
        if self.settings.errors:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export portable style", "mdprint-style.zip", "ZIP (*.zip)")
        if path:
            try:
                output = presets.export_style_archive(self.job, path)
            except (OSError, ValueError, KeyError) as error:
                QMessageBox.warning(self, "Could not export style", str(error))
                return
            self._report(f"Exported style · {output.name}")

    def choose_style(self):
        try:
            dialog = style_tools.StyleGallery(self, self.job)
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, "Style catalogue unavailable", str(error))
            return
        dialog.preview_requested.connect(lambda style: self._render_style_sample(dialog, style))
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected():
                self.settings.rows["css.style_id"].control.setText(dialog.selected().id)
        finally:
            self.style_sample_cancel.set()
            self.style_sample_request = None
            dialog.proof.open(None)
            dialog.deleteLater()

    def _render_style_sample(self, dialog, style):
        self.style_sample_cancel.set()
        cancel = self.style_sample_cancel = Event()
        request = object()
        self.style_sample_request = request, dialog, style.id
        job = Job.from_dict(self.job.to_dict())
        job.css.style_id = style.id
        source = self.source()
        directory = cache_dir() / "style-gallery"

        def render_sample(_):
            path = Path(source) if source else swatch.sample_path(directory)
            return pipeline.render_first_page(job, path, style=style, char_limit=9000,
                                              cache_dir=directory, cancelled=cancel.is_set)

        self.worker.start("style-sample", request, render_sample)

    def choose_font(self):
        dialog = style_tools.FontBrowser(self, self.job)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected():
            self.settings.rows[dialog.role.currentData()].control.setText(dialog.selected().stack)

    def configure_calibration(self):
        dialog = calibration.CalibrationDialog(self, self.job, self.preferences)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                job = dialog.updated_job()
            except ValueError as error:
                QMessageBox.warning(self, "Printer calibration", str(error))
                return
            self.settings.bind_job(job)
            self.refresh()

    def choose_style_module(self):
        if self.settings.errors:
            self._report("Correct highlighted settings before applying a style module.")
            return
        dialog = style_modules.StyleModules(self, self.job, self.settings.locks, can_compare=bool(self.source()))
        dialog.compare_requested.connect(lambda: self._compare_proofs(
            dialog, dialog.updated_job, dialog.preset.currentText(), "Compare style module proofs"))
        dialog.selection_changed.connect(self._cancel_proof_review)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.updated_job is not None:
                changes = []
                presets.compose_module(self.job, dialog.preset.currentData(), self.settings.locks, trace=changes)
                self.settings.bind_job(dialog.updated_job)
                self.settings.record_sources((dialog.preset.currentText(), item) for item in changes)
                self._report(f"Applied style module · {dialog.preset.currentText()}")
                self.refresh()
        finally:
            self._cancel_proof_review()
            dialog.deleteLater()

    def choose_recipe(self):
        if self.settings.errors:
            self._report("Correct highlighted settings before applying a print recipe.")
            return
        try:
            dialog = recipes.RecipeDialog(self, self.job, self.preferences, self.settings.locks,
                                          self.settings.applied, can_compare=bool(self.source()))
        except (OSError, ValueError, KeyError, TypeError) as error:
            QMessageBox.warning(self, "Could not open print recipes", str(error))
            return
        dialog.compare_requested.connect(lambda: self._compare_proofs(
            dialog, dialog.proposed_job, dialog.name.text().strip() or "Proposed recipe", "Compare print recipes"))
        dialog.selection_changed.connect(self._cancel_proof_review)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                recipe = dialog.applied_recipe
                self.settings.applied.update(format=recipe.style.name, output=recipe.imposition.name)
                self.settings.bind_job(dialog.updated_job)
                self.settings.record_sources(dialog.setting_sources)
                for group, name in self.settings.applied.items():
                    self.settings.pickers[group].setCurrentText(name)
                self.refresh()
                self._report(f"Applied {recipe.style.name} · {recipe.imposition.name} · "
                             f"{recipe.printer or 'System default printer'}")
        finally:
            self._cancel_proof_review()
            dialog.deleteLater()
