"""UI v7 Slice 4: reference image palette & typography extractor with preview and token apply."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


def rgb_to_hex(rgb):
    r, g, b = (max(0, min(255, int(value))) for value in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def hex_to_rgb(value):
    text = str(value).lstrip("#")
    if len(text) != 6:
        return (0, 0, 0)
    try:
        return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))
    except ValueError:
        return (0, 0, 0)


def relative_luminance(colour):
    rgb = hex_to_rgb(colour) if isinstance(colour, str) else tuple(colour)
    channels = []
    for value in rgb:
        channel = value / 255.0
        channels.append(
            channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg, bg):
    first = relative_luminance(fg)
    second = relative_luminance(bg)
    high, low = max(first, second), min(first, second)
    return round((high + 0.05) / (low + 0.05), 2)


def _mix(first, second, amount):
    a = hex_to_rgb(first) if isinstance(first, str) else first
    b = hex_to_rgb(second) if isinstance(second, str) else second
    return rgb_to_hex(tuple(round(a[i] * (1 - amount) + b[i] * amount) for i in range(3)))


def extract_dominant_colors(image, limit=8):
    """Quantise sampled pixels into dominant colour clusters."""
    if image is None or image.isNull():
        return []
    scaled = image.convertToFormat(QImage.Format.Format_RGB32)
    if scaled.width() > 120 or scaled.height() > 120:
        scaled = scaled.scaled(
            120, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
        )
    buckets = {}
    total = 0
    step = max(1, min(scaled.width(), scaled.height()) // 70)
    for y in range(0, scaled.height(), step):
        for x in range(0, scaled.width(), step):
            colour = scaled.pixelColor(x, y)
            if colour.alpha() < 32:
                continue
            key = (
                colour.red() // 24 * 24 + 12,
                colour.green() // 24 * 24 + 12,
                colour.blue() // 24 * 24 + 12,
            )
            buckets[key] = buckets.get(key, 0) + 1
            total += 1
    if not total:
        return []
    merged = []
    for rgb, count in sorted(buckets.items(), key=lambda item: -item[1]):
        if any(
            sum((rgb[i] - existing["rgb"][i]) ** 2 for i in range(3)) ** 0.5 < 42
            for existing in merged
        ):
            continue
        merged.append({"rgb": rgb, "hex": rgb_to_hex(rgb), "count": count})
        if len(merged) >= limit:
            break
    return [
        {
            "hex": item["hex"],
            "rgb": item["rgb"],
            "share": round(item["count"] / total, 3),
        }
        for item in merged
    ]


def _build_tokens(dominants):
    colours = [item["hex"] for item in dominants] or ["#ffffff", "#111111"]
    lightest = max(colours, key=relative_luminance)
    darkest = min(colours, key=relative_luminance)
    chroma_sorted = sorted(
        colours, key=lambda value: max(hex_to_rgb(value)) - min(hex_to_rgb(value)), reverse=True
    )
    accent = chroma_sorted[0] if chroma_sorted else "#176354"
    if contrast_ratio(accent, lightest) < 2.0 and contrast_ratio(accent, darkest) < 2.0:
        accent = "#176354"
    bg = lightest
    ink = (
        darkest
        if contrast_ratio(darkest, bg) >= 4.5
        else ("#111111" if relative_luminance(bg) > 0.45 else "#ffffff")
    )
    if contrast_ratio(accent, ink) < 3.0:
        accent = darkest if contrast_ratio(darkest, bg) >= 3.0 else "#0072B2"
    surface = _mix(bg, "#ffffff" if relative_luminance(bg) > 0.4 else "#000000", 0.55)
    line = _mix(ink, bg, 0.55)
    warning = next(
        (
            hex_value
            for hex_value in colours
            if hex_to_rgb(hex_value)[0] > hex_to_rgb(hex_value)[1] + 30
        ),
        "#c0392b",
    )
    tokens = {
        "bg": bg,
        "surface": surface,
        "ink": ink,
        "line": line,
        "accent": accent,
        "warning": warning,
        "dark": darkest,
    }
    return {key: rgb_to_hex(hex_to_rgb(value)) for key, value in tokens.items()}


def _build_pairings(dominants, tokens):
    backgrounds = list(
        dict.fromkeys([tokens["bg"], tokens["surface"], tokens["dark"], tokens["accent"]])
    )
    foregrounds = list(dict.fromkeys([tokens["ink"], "#111111", "#ffffff", tokens["accent"]]))
    pairings = []
    for bg in backgrounds:
        for fg in foregrounds:
            if fg == bg:
                continue
            ratio = contrast_ratio(fg, bg)
            level = "AAA" if ratio >= 7 else "AA" if ratio >= 4.5 else "Low"
            pairings.append(
                {"fg": fg, "bg": bg, "ratio": ratio, "level": level, "safe": ratio >= 4.5}
            )
    pairings.sort(key=lambda item: (-item["safe"], -item["ratio"]))
    unique = []
    seen = set()
    for pairing in pairings:
        key = (pairing["fg"], pairing["bg"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(pairing)
        if len(unique) >= 6:
            break
    return unique


def _build_typography(dominants, tokens):
    light = relative_luminance(tokens["bg"])
    dark = relative_luminance(tokens["dark"])
    avg = (light + dark) / 2.0
    body = round((10.2 - avg * 1.4) * 2) / 2
    body = max(8.0, min(11.5, body))
    span = contrast_ratio(tokens["ink"], tokens["bg"])
    ratio = 1.25 if span >= 9.0 else 1.2 if span >= 6.0 else 1.15
    heading = round(body * (ratio**3) * 2) / 2
    h2 = round(body * (ratio**2) * 2) / 2
    h3 = round(body * ratio * 2) / 2
    small = round(body * 0.82 * 2) / 2
    style_hint = "Editorial serif" if span >= 8.0 and light > 0.45 else "Modern sans"
    return {
        "body_pt": body,
        "small_pt": small,
        "h3_pt": h3,
        "h2_pt": h2,
        "h1_pt": heading,
        "ratio": ratio,
        "headings_scale": round(heading / body, 2),
        "heading_color": tokens["ink"],
        "style_hint": style_hint,
        "contrast_span": span,
    }


def analyse_reference_image(image):
    """Return palette tokens, contrast-safe pairings and a suggested type scale."""
    dominants = extract_dominant_colors(image)
    if not dominants:
        return None
    tokens = _build_tokens(dominants)
    pairings = _build_pairings(dominants, tokens)
    typography = _build_typography(dominants, tokens)
    return {
        "dominants": dominants,
        "tokens": tokens,
        "pairings": pairings,
        "typography": typography,
    }


def render_reference_preview(extracted, size=(330, 190)):
    """Render a sample card using the extracted palette and type scale."""
    width, height = size
    pix = QPixmap(width, height)
    if not extracted:
        pix.fill(QColor("#1d3340"))
        painter = QPainter(pix)
        try:
            painter.setPen(QColor("#cfe4de"))
            painter.drawText(
                pix.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Drop a reference image to preview palette + type",
            )
        finally:
            painter.end()
        return pix
    tokens = extracted["tokens"]
    typo = extracted["typography"]
    pix.fill(QColor(tokens["bg"]))
    painter = QPainter(pix)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(0, 0, 8, height, QColor(tokens["accent"]))
        painter.fillRect(18, 14, width - 34, height - 28, QColor(tokens["surface"]))
        painter.setPen(QColor(tokens["line"]))
        painter.drawRect(18, 14, width - 34, height - 28)
        painter.setPen(QColor(tokens["ink"]))
        heading_font = painter.font()
        heading_font.setPixelSize(max(14, min(30, int(typo["h1_pt"] * 1.8))))
        heading_font.setBold(True)
        painter.setFont(heading_font)
        painter.drawText(32, 44, "Reference specimen")
        body_font = painter.font()
        body_font.setPixelSize(max(9, min(16, int(typo["body_pt"] * 1.25))))
        body_font.setBold(False)
        painter.setFont(body_font)
        painter.setPen(QColor(tokens["ink"]))
        y = 64
        for row in range(4):
            line = f"{typo['style_hint']} · body {typo['body_pt']:g} pt · ratio {typo['ratio']:g}"
            if row < 3:
                line = "Sample text with extracted ink and accent hierarchy " * (1 if row else 1)
            painter.drawText(32, y, line[:62])
            y += 22
        painter.fillRect(32, height - 42, 132, 8, QColor(tokens["accent"]))
        for index, colour in enumerate(
            (tokens["accent"], tokens["ink"], tokens["line"], tokens["bg"], tokens["surface"])
        ):
            painter.setBrush(QColor(colour))
            painter.setPen(QPen(QColor(tokens["line"]), 1))
            painter.drawEllipse(width - 132 + index * 22, height - 46, 16, 16)
        painter.setPen(QColor(tokens["ink"]))
        painter.drawText(
            32,
            height - 16,
            f"Pairing {extracted['pairings'][0]['fg']} on {extracted['pairings'][0]['bg']} · {extracted['pairings'][0]['ratio']:g}:1",
        )
    finally:
        painter.end()
    return pix


class ReferenceDropArea(QLabel):
    """Drop target for cover images and screenshots."""

    image_dropped = Signal(str)

    def __init__(self):
        super().__init__("Drop cover image or screenshot here\nPNG · JPG · WEBP · clicks choose")
        self.setObjectName("referenceDropArea")
        self.setAccessibleName("Reference image drop area")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(96)
        self.setWordWrap(True)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            "QLabel#referenceDropArea { border: 2px dashed #5fe0bd; border-radius: 6px; "
            "background-color: rgba(29, 51, 64, 140); color: #d8e8e4; padding: 8px; }"
        )
        self.setToolTip("Drop a cover image or screenshot to extract its palette and type scale")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasImage():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                local = url.toLocalFile()
                if local:
                    self.image_dropped.emit(local)
                    event.acceptProposedAction()
                    return
        if event.mimeData().hasImage():
            image = event.mimeData().imageData()
            if isinstance(image, QImage) and not image.isNull():
                target = Path.cwd() / "reference-drop.png"
                if image.save(str(target)):
                    self.image_dropped.emit(str(target))
                    event.acceptProposedAction()
                    return
        event.ignore()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.image_dropped.emit("")
        super().mouseReleaseEvent(event)


class ReferenceStudioPanel(QWidget):
    """Reference image palette + typography extractor panel."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.image_path = ""
        self.image = None
        self.extracted = None
        self.swatches = {}
        self.setObjectName("referenceStudioPanel")
        self.setAccessibleName("Reference palette and typography studio")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        self.title = QLabel("Reference palette & typography")
        self.title.setObjectName("referenceStudioTitle")
        root.addWidget(self.title)
        self.drop_area = ReferenceDropArea()
        self.drop_area.image_dropped.connect(self._dropped)
        root.addWidget(self.drop_area)
        self.choose_button = QPushButton("Choose image…")
        self.choose_button.setAccessibleName("Choose reference image file")
        self.choose_button.clicked.connect(self._choose_image)
        root.addWidget(self.choose_button)
        self.source_label = QLabel("No reference image loaded")
        self.source_label.setObjectName("referenceSourceLabel")
        self.source_label.setWordWrap(True)
        root.addWidget(self.source_label)
        self.preview_label = QLabel()
        self.preview_label.setObjectName("referencePreview")
        self.preview_label.setAccessibleName("Reference palette typography preview")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setPixmap(render_reference_preview(None))
        root.addWidget(self.preview_label)
        self.swatch_row = QHBoxLayout()
        self.swatch_row.setSpacing(3)
        self.swatch_host = QWidget()
        self.swatch_layout = QHBoxLayout(self.swatch_host)
        self.swatch_layout.setContentsMargins(0, 0, 0, 0)
        self.swatch_layout.setSpacing(3)
        self.swatch_host.setLayout(self.swatch_layout)
        root.addWidget(self.swatch_host)
        self.tokens_label = QLabel("Theme tokens: —")
        self.tokens_label.setObjectName("referenceTokensLabel")
        self.tokens_label.setWordWrap(True)
        root.addWidget(self.tokens_label)
        self.typography_label = QLabel("Suggested type scale: —")
        self.typography_label.setObjectName("referenceTypographyLabel")
        self.typography_label.setWordWrap(True)
        root.addWidget(self.typography_label)
        self.pairings_label = QLabel("Contrast-safe pairings: —")
        self.pairings_label.setObjectName("referencePairingsLabel")
        self.pairings_label.setWordWrap(True)
        root.addWidget(self.pairings_label)
        apply_row = QHBoxLayout()
        apply_row.setSpacing(3)
        self.apply_theme_button = QPushButton("Apply theme tokens")
        self.apply_theme_button.setAccessibleName("Apply extracted palette as UI theme tokens")
        self.apply_theme_button.clicked.connect(self.apply_theme_tokens)
        self.apply_style_button = QPushButton("Apply style tokens")
        self.apply_style_button.setAccessibleName(
            "Apply extracted typography and colours to job style"
        )
        self.apply_style_button.clicked.connect(self.apply_style_tokens)
        apply_row.addWidget(self.apply_theme_button)
        apply_row.addWidget(self.apply_style_button)
        root.addLayout(apply_row)
        self.status = QLabel(
            "Drop an image or choose a file to extract palette, pairings and type scale."
        )
        self.status.setObjectName("referenceStudioStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch(1)

    def _choose_image(self):
        path, _selected = QFileDialog.getOpenFileName(
            self, "Choose reference image", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            self.load_image(path)

    def _dropped(self, path):
        if path:
            self.load_image(path)
        else:
            self._choose_image()

    def load_image(self, path):
        image = QImage(str(path))
        if image.isNull():
            self.status.setText(f"Could not load image: {path}")
            return None
        self.image_path = str(path)
        self.image = image
        self.extracted = analyse_reference_image(image)
        self._update_ui()
        return self.extracted

    def _update_ui(self):
        extracted = self.extracted
        if not extracted:
            return
        tokens = extracted["tokens"]
        typo = extracted["typography"]
        self.source_label.setText(
            f"Reference: {Path(self.image_path).name} · {self.image.width()}×{self.image.height()} px"
        )
        self.preview_label.setPixmap(render_reference_preview(extracted))
        while self.swatch_layout.count():
            item = self.swatch_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.swatches = {}
        for name in ("bg", "surface", "ink", "line", "accent", "warning", "dark"):
            colour = tokens[name]
            swatch = QLabel()
            swatch.setFixedSize(28, 24)
            swatch.setToolTip(f"{name} · {colour}")
            swatch.setAccessibleName(f"Extracted {name} swatch {colour}")
            swatch.setStyleSheet(
                f"background-color: {colour}; border: 1px solid #3e5563; border-radius: 3px;"
            )
            self.swatch_layout.addWidget(swatch)
            self.swatches[name] = swatch
        self.tokens_label.setText(
            "Theme tokens: "
            + " · ".join(
                f"{name} {tokens[name]}"
                for name in ("bg", "surface", "ink", "line", "accent", "dark")
            )
        )
        self.typography_label.setText(
            f"Suggested type scale: {typo['style_hint']} · body {typo['body_pt']:g} pt · "
            f"small {typo['small_pt']:g} · H3 {typo['h3_pt']:g} · H2 {typo['h2_pt']:g} · H1 {typo['h1_pt']:g} · "
            f"ratio {typo['ratio']:g} · headings scale {typo['headings_scale']:g}"
        )
        safe = [pairing for pairing in extracted["pairings"] if pairing["safe"]]
        self.pairings_label.setText(
            "Contrast-safe pairings: "
            + " · ".join(
                f"{pairing['fg']} on {pairing['bg']} ({pairing['ratio']:g}:1 {pairing['level']})"
                for pairing in (safe or extracted["pairings"])[:4]
            )
        )
        self.status.setText(
            f"Extracted {len(extracted['dominants'])} dominant colour(s) from {Path(self.image_path).name}."
        )

    def apply_theme_tokens(self):
        if not self.extracted:
            self.status.setText("Load a reference image before applying theme tokens.")
            return False
        tokens = self.extracted["tokens"]
        theme_tokens = {
            key: tokens[key]
            for key in ("bg", "surface", "ink", "line", "accent", "dark", "warning")
        }
        if hasattr(self.host, "apply_theme_studio"):
            self.host.apply_theme_studio(accent=tokens["accent"], tokens=theme_tokens)
            self.status.setText(
                f"Applied extracted palette to UI theme tokens · accent {tokens['accent']} · bg {tokens['bg']}"
            )
            return True
        self.status.setText("Theme studio is unavailable.")
        return False

    def apply_style_tokens(self):
        if not self.extracted:
            self.status.setText("Load a reference image before applying style tokens.")
            return False
        tokens = self.extracted["tokens"]
        typo = self.extracted["typography"]
        settings = getattr(self.host, "settings", None)
        if settings is None:
            return False
        settings._edit("content.body_size_pt", str(typo["body_pt"]))
        settings._edit("content.headings_scale", str(typo["headings_scale"]))
        settings._edit("content.heading_color", tokens["ink"])
        before = settings._capture_state()
        variables = self.host.job.css.variables
        variables["--mdp-accent"] = tokens["accent"]
        variables["--mdp-ink"] = tokens["ink"]
        settings._push_history(before)
        settings.job_changed.emit()
        if hasattr(self.host, "record_activity"):
            self.host.record_activity(
                "reference",
                "Applied reference style tokens",
                f"body {typo['body_pt']:g} pt · accent {tokens['accent']} · ink {tokens['ink']}",
            )
        self.status.setText(
            f"Applied style tokens · body {typo['body_pt']:g} pt · headings ×{typo['headings_scale']:g} · ink {tokens['ink']}"
        )
        return True


from .v10_panels import WorkbenchV10Mixin


class ReferenceStudioMixin(WorkbenchV10Mixin):
    """Adds the reference palette & typography studio dock."""

    def _init_reference_studio(self):
        self._init_workbench_v10()
        self.reference_studio_panel = ReferenceStudioPanel(self)
        self.reference_studio = self.reference_studio_panel
        box = QDockWidget("Reference studio", self)
        box.setObjectName("reference_studio_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.reference_studio_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.reference_studio_dock = box
        self.reference_studio_action = box.toggleViewAction()
        self.reference_studio_action.setText("Reference palette studio")
        self.reference_studio_action.setToolTip(
            "Extract palette, contrast-safe pairings and type scale from a reference image"
        )
        self.reference_studio_action.setObjectName("referenceStudioAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.reference_studio_action)


__all__ = [
    "ReferenceDropArea",
    "ReferenceStudioMixin",
    "ReferenceStudioPanel",
    "analyse_reference_image",
    "contrast_ratio",
    "extract_dominant_colors",
    "relative_luminance",
    "render_reference_preview",
]
