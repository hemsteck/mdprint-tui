"""Physical proof calibration kit and runtime-dependent renderer checks (roadmap v11)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


def calibration_markdown(title='Print proof calibration kit'):
    """Printable calibration sheets: registration, duplex alignment, scale, thin rules, gray ramp, folds."""
    lines = [f'# {title}', '', 'Print at 100% (actual size, no fit-to-page). Write the printer/stock profile on the run sheet.', '']
    lines += ['## 1 · Duplex registration', '', '```', '+--------------------------------+    +--------------------------------+', '| FRONT  ·  cross at 20% / 80%   |    | BACK  ·  should align exactly  |', '|             +                  |    |             +                  |', '|   top-left mark should mate     |    |   with the front cross         |', '|             +                  |    |             +                  |', '+--------------------------------+    +--------------------------------+', '```', '']
    lines += ['## 2 · 100% scale ruler', '', 'A 100 mm ruler must measure exactly 100 mm with a physical ruler:', '', '|----|----|----|----|----|----|----|----|----|----|', '0    10   20   30   40   50   60   70   80   90  100 mm', '']
    lines += ['## 3 · Thin-rule visibility', '', '| 0.15 pt | 0.25 pt | 0.35 pt | 0.5 pt | 0.75 pt | 1.0 pt |', '| --- | --- | --- | --- | --- | --- |', '| hairline | hairline | fine | fine | body | bold |', '', 'Hairlines below the printer minimum may disappear; note the first visible column.', '']
    lines += ['## 4 · Gray and ink ramp', '', '| 5% | 10% | 20% | 30% | 40% | 50% | 60% | 70% | 80% | 90% | 100% |', '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |', '| ░ | ░ | ▒ | ▒ | ▓ | ▓ | █ | █ | █ | █ | █ |', '', '## 5 · Fold and trim registration', '', 'Cut along dashed borders; fold on solid center lines. For booklets check creep and face jumps at each fold.', '', '```', '  cut  - - - - - - - - - - - - - - - - -', '  fold |                               |', '  fold |      FOLD / TRIM CALIBRATION   |', '  fold |                               |', '  cut  - - - - - - - - - - - - - - - - -', '```', '', '## 6 · Stock and fold checklist', '', '- [ ] Duplex front/back registration within tolerance', '- [ ] 100 mm ruler measures 100 mm (no scaling)', '- [ ] Hairline visibility recorded', '- [ ] Gray ramp separation acceptable', '- [ ] Fold/trim registration acceptable', '- [ ] Stock name, weight, grain direction and fold type noted', '']
    return '\n'.join(lines) + '\n'


def proof_profile_template():
    return {
        'printer': '', 'model': '', 'driver': '', 'paper': '', 'weight_gsm': 0, 'grain': '',
        'scale_percent': 100, 'duplex': True, 'duplex_tolerance_mm': 1.0, 'hairline_min_pt': 0.25,
        'fold_type': '', 'notes': '', 'tested_at': '', 'calibration_pdf': '', 'result': 'pending',
    }


def proof_checklist():
    return [
        'Print calibration PDF at 100% actual size (no fit-to-page)', 'Measure 100 mm ruler and record deviation',
        'Check duplex front/back cross registration', 'Find thinnest visible rule', 'Inspect gray ramp step separation',
        'Check fold/trim marks and stock grain direction', 'Record printer/paper profile and sign off',
    ]


def write_proof_kit(directory, *, title='Print proof calibration kit'):
    """Write calibration Markdown, checklist and JSON profile template into *directory*."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    files = {
        'calibration.md': calibration_markdown(title),
        'checklist.md': '# Physical proof run sheet\n\n' + '\n'.join(f'- [ ] {item}' for item in proof_checklist()) + '\n',
        'printer-profile.json': json.dumps(proof_profile_template(), indent=2) + '\n',
    }
    for name, text in files.items():
        (directory / name).write_text(text, encoding='utf-8')
    return {'directory': str(directory), 'files': [str(directory / name) for name in files]}


def _version(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ''
    output = (result.stdout or result.stderr or '').strip().splitlines()
    return output[0][:80] if output else ''


def check_runtimes():
    """Report availability of optional renderers honestly (never guesses)."""
    checks = []
    for name, binaries, modules in (
        ('chromium', ('chromium', 'chromium-browser', 'chrome', 'google-chrome', 'msedge'), ('playwright', 'chromium')),
        ('vivliostyle', ('vivliostyle',), ('vivliostyle',)),
        ('weasyprint', ('weasyprint',), ('weasyprint',)),
    ):
        found = ''
        for binary in binaries:
            path = shutil.which(binary)
            if path:
                found = path
                break
        module_ok = False
        for module in modules:
            try:
                __import__(module)
                module_ok = True
                break
            except ImportError:
                continue
        if name == 'chromium' and not found:
            try:
                from .render import _find_browser_uncached
                browser = _find_browser_uncached()
                if browser is not None:
                    found = str(browser)
            except (ImportError, OSError, RuntimeError):
                found = found
        available = bool(found or module_ok)
        detail = found or ('python module available' if module_ok else 'not found in PATH or Python modules')
        version = _version([found, '--version']) if found and name != 'chromium' else ''
        checks.append({'name': name, 'available': available, 'executable': found, 'module': module_ok, 'version': version, 'detail': detail})
    return checks


def runtime_report():
    checks = check_runtimes()
    return {'renderers': checks, 'available': [item['name'] for item in checks if item['available']], 'missing': [item['name'] for item in checks if not item['available']], 'summary': ', '.join(f"{item['name']}: {'yes' if item['available'] else 'missing'}" for item in checks)}


__all__ = ['calibration_markdown', 'check_runtimes', 'proof_checklist', 'proof_profile_template', 'runtime_report', 'write_proof_kit']
