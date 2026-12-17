"""Entry point for the Qt desktop."""
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from .. import presets, render
from ..spec import Job
from .window import MainWindow


def apply_theme(app, theme):
    app.setStyle("Fusion")
    dark = theme == "dark"
    bg, surface, ink, line = (("#18212a", "#222e3a", "#edf3f7", "#3e4c59") if dark else
                              ("#edf2f5", "#ffffff", "#192b38", "#c5d2dc"))
    accent = "#176354"
    warning = "#ffb5a7" if dark else "#a3302e"
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in ((roles.Window, bg), (roles.Base, surface), (roles.AlternateBase, bg),
                        (roles.Text, ink), (roles.WindowText, ink), (roles.Button, surface),
                        (roles.ButtonText, ink), (roles.Highlight, accent),
                        (roles.HighlightedText, "#ffffff"), (roles.Dark, "#293844")):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QLabel#heading {{ font-size: 23px; font-weight: 700; padding-right: 10px; }}
        QLabel#document {{ font-weight: 600; padding: 2px 0; }}
        QLabel#status {{ border-top: 1px solid {line}; padding: 7px 0 0; }}
        QLabel#fieldError {{ color: {warning}; }}
        QPushButton, QToolButton {{ padding: 4px 8px; }}
        QPushButton#primary {{ background-color: {accent}; color: white; font-weight: 600;
                               padding: 7px 13px; border-radius: 4px; }}
        QPushButton#primary:hover {{ background-color: #207b69; }}
        QPushButton#primary:disabled {{ background-color: {line}; color: {ink}; }}
        QLineEdit[invalid="true"] {{ border: 1px solid {warning}; }}
        QTabBar::tab {{ padding: 6px 12px; }}
    """)


def run(inputs=None, job_path=None, style_dir=None, theme_name=None):
    """Launch a Qt window from the local CLI with optional inputs or a saved job."""
    job = Job.load(job_path) if job_path else presets.default_job()
    if not job_path:
        job.renderer = "dense"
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
    apply_theme(app, theme_name or preferences.value("theme", "light"))
    window = MainWindow(job)
    window.show()
    try:
        return app.exec()
    finally:
        window.worker.shutdown()
        render.stop_warm()
