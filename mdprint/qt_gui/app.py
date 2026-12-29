"""Entry point for the Qt desktop."""
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .. import presets, render
from ..spec import Job
from .density import DEFAULT_DENSITY
from .theme import apply_theme
from .window import MainWindow


def run(inputs=None, job_path=None, style_dir=None, theme_name=None):
    """Launch a Qt window from the local CLI with optional inputs or a saved job."""
    job = Job.load(job_path) if job_path else presets.default_job()
    if not job_path:
        job.combine = True
        job.sheet.reader_pdf = False
    job.inputs = list(dict.fromkeys(str(Path(path).expanduser().resolve())
                                   for path in [*job.inputs, *(inputs or [])]))
    if style_dir:
        job.css.style_dir = style_dir
    app = QApplication(["mdprint"])
    app.setApplicationName("mdprint")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon-256.png"))))
    preferences = QSettings("mdprint", "Qt desktop")
    if theme_name:
        preferences.setValue("theme", theme_name)
    density = preferences.value("ui_density", DEFAULT_DENSITY)
    apply_theme(app, theme_name or preferences.value("theme", "light"), density)
    window = MainWindow(job)
    window.show()
    try:
        return app.exec()
    finally:
        window.worker.shutdown()
        render.stop_warm()
