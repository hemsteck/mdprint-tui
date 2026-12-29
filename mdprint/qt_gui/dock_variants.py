"""Selectable dock layout variants (Variant 1 Total Cockpit 4K, ...)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction


class DockVariantsMixin:
    """Apply the fully packed grid variants as real Qt dock layouts."""

    def _init_dock_variants(self):
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        self.variant_menu = (
            view_menu.addMenu("Workspace variants") if view_menu is not None else None
        )
        self.variant1_action = QAction("Variant 1 · Total Cockpit 4K", self)
        self.variant1_action.setToolTip(
            "All side rails full-height with helper panels stacked in columns, proof central, CSS Workspace dedicated"
        )
        self.variant1_action.triggered.connect(lambda: self.apply_variant_layout("v1"))
        self.variant2_action = QAction("Variant 2 · Command Center Matrix", self)
        self.variant2_action.setToolTip(
            "Command deck top; proof center block; CSS Workspace, Layout, Blocks, Style, Gallery and Inspect around the matrix"
        )
        self.variant2_action.triggered.connect(lambda: self.apply_variant_layout("v2"))
        self.variant5_action = QAction("Variant 5 · Dense Asset Atlas", self)
        self.variant5_action.setToolTip(
            "12-column-style named tile atlas: proof anchor, dedicated CSS Workspace, style/gallery, blocks/inspect, modules/history and helper tiles"
        )
        self.variant5_action.triggered.connect(lambda: self.apply_variant_layout("v5"))
        if self.variant_menu is not None:
            self.variant_menu.addAction(self.variant1_action)
            self.variant_menu.addAction(self.variant2_action)
            self.variant_menu.addAction(self.variant5_action)
        self.active_variant = None

    def _variant_dock(self, key):
        return getattr(self, "extra_docks", {}).get(key) or getattr(self, key, None)

    def _tab_into(self, anchor, dock, raise_anchor=True):
        if anchor is None or dock is None or anchor is dock:
            return
        if anchor.isHidden():
            anchor.show()
        self.tabifyDockWidget(anchor, dock)
        dock.show()
        if raise_anchor:
            anchor.raise_()

    def apply_variant_layout(self, name: str):
        key = str(name).lower()
        if key in ("v1", "1", "variant 1", "total cockpit"):
            return self.apply_variant1_layout()
        if key in ("v2", "2", "variant 2", "command center"):
            return self.apply_variant2_layout()
        if key in ("v5", "5", "variant 5", "dense asset atlas", "atlas"):
            return self.apply_variant5_layout()
        raise ValueError(f"Unknown layout variant: {name!r}")

    def apply_variant1_layout(self):
        """Variant 1 · Total Cockpit 4K.

        Left: Documents/Outline, Imposition/Preflight & Findings.
        Centre: Proof with bottom Workbench strip.
        Right: CSS Workspace dedicated column, Layout/History, Blocks/Swatches,
        Style full-height, Inspect/Notes; remaining helpers tab into their rail.
        """
        if hasattr(self, "_show_all_panels"):
            self._show_all_panels()
        from PySide6.QtWidgets import QSizePolicy

        for dock in list(getattr(self, "workspace_docks", {}).values()) + list(
            getattr(self, "extra_docks", {}).values()
        ):
            dock.setMinimumWidth(0)
            widget = dock.widget()
            if widget is not None:
                widget.setMinimumWidth(0)
                widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        right = Qt.DockWidgetArea.RightDockWidgetArea
        left = Qt.DockWidgetArea.LeftDockWidgetArea
        vertical = Qt.Orientation.Vertical
        horizontal = Qt.Orientation.Horizontal
        ex = self._variant_dock
        documents, imposition = self.documents_dock, self.imposition_dock
        outline, findings = ex("outline"), ex("findings")
        calculator = ex("calculator")
        settings, document = self.settings_dock, self.document_dock
        css_workspace, history = ex("css_workspace"), ex("history")
        blocks, swatches = self.blocks_dock, ex("swatches")
        style, inspect, notes = self.style_settings_dock, self.inspect_dock, ex("notes")
        more = getattr(self, "more_dock", None)
        vivliostyle = getattr(self, "vivliostyle_dock", None)
        left_docks = [documents, imposition, outline, findings, calculator]
        right_docks = [
            settings,
            document,
            more,
            vivliostyle,
            history,
            ex("presets"),
            blocks,
            swatches,
            ex("patterns"),
            ex("fonts"),
            style,
            inspect,
            notes,
            ex("ai_prompts"),
            ex("diagnostics"),
            ex("print_queue"),
            css_workspace,
        ]
        for dock in left_docks + right_docks:
            if dock is not None:
                self.removeDockWidget(dock)
        # Left rails: build full-height columns first, then stack helpers inside.
        self.addDockWidget(left, documents)
        documents.show()
        self.splitDockWidget(documents, imposition, horizontal)
        imposition.show()
        self.addDockWidget(left, outline)
        self.splitDockWidget(documents, outline, vertical)
        outline.show()
        self.addDockWidget(left, findings)
        self.splitDockWidget(imposition, findings, vertical)
        findings.show()
        self.addDockWidget(left, calculator)
        self.tabifyDockWidget(findings, calculator)
        calculator.show()
        findings.raise_()
        # Right zone: five full-height columns rebuilt around a dedicated CSS Workspace.
        more_visible = bool(more is not None and not more.isHidden())
        viv_visible = bool(vivliostyle is not None and not vivliostyle.isHidden())
        self.addDockWidget(right, css_workspace)
        css_workspace.show()
        self.addDockWidget(right, settings)
        settings.show()
        self.splitDockWidget(css_workspace, settings, horizontal)
        self.addDockWidget(right, blocks)
        blocks.show()
        self.splitDockWidget(settings, blocks, horizontal)
        self.addDockWidget(right, style)
        style.show()
        self.splitDockWidget(blocks, style, horizontal)
        self.addDockWidget(right, inspect)
        inspect.show()
        self.splitDockWidget(style, inspect, horizontal)
        self.addDockWidget(right, history)
        self.splitDockWidget(settings, history, vertical)
        history.show()
        self.addDockWidget(right, swatches)
        self.splitDockWidget(blocks, swatches, vertical)
        swatches.show()
        self.addDockWidget(right, notes)
        self.splitDockWidget(inspect, notes, vertical)
        notes.show()
        for anchor, key in (
            (settings, "presets"),
            (history, "print_queue"),
            (blocks, "patterns"),
            (swatches, "fonts"),
            (inspect, "ai_prompts"),
            (notes, "diagnostics"),
        ):
            dock = ex(key)
            if dock is not None:
                self.addDockWidget(right, dock)
                self._tab_into(anchor, dock)
        for dock in (document, more, vivliostyle):
            if dock is not None:
                self._tab_into(settings, dock)
        if more is not None and not more_visible:
            more.hide()
        if vivliostyle is not None and not viv_visible:
            vivliostyle.hide()
        for key in ("presets", "print_queue", "patterns", "fonts", "ai_prompts", "diagnostics"):
            dock = ex(key)
            if dock is not None:
                dock.show()
        settings.raise_()
        self.proof_dock.raise_()
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        self.resizeDocks([documents, imposition], [180, 200], horizontal)
        self.resizeDocks(
            [css_workspace, settings, blocks, style, inspect], [200, 190, 170, 180, 170], horizontal
        )
        for top, bottom, top_h, bottom_h in (
            (documents, outline, 430, 390),
            (imposition, findings, 500, 320),
            (settings, history, 460, 360),
            (blocks, swatches, 460, 360),
            (inspect, notes, 420, 400),
        ):
            if top is not None and bottom is not None:
                self.resizeDocks([top, bottom], [top_h, bottom_h], vertical)
        QApplication.processEvents()
        self.active_variant = "v1"
        if hasattr(self, "_report"):
            self._report("Workspace variant: Variant 1 · Total Cockpit 4K.")
        if hasattr(self, "_sync_workspace_combo"):
            self._sync_workspace_combo("Variant 1 · Total Cockpit 4K")
        if hasattr(self, "_autosave_workspace"):
            self._autosave_workspace()
        return "v1"

    def _relax_variant_widths(self):
        from PySide6.QtWidgets import QSizePolicy

        for dock in list(getattr(self, "workspace_docks", {}).values()) + list(
            getattr(self, "extra_docks", {}).values()
        ):
            if dock is None:
                continue
            dock.setMinimumWidth(0)
            widget = dock.widget()
            if widget is not None:
                widget.setMinimumWidth(0)
                widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def apply_variant2_layout(self):
        """Variant 2 · Command Center Matrix.

        Command deck top, proof centre block. Left: Documents/Outline and
        Imposition/Findings. Right matrix columns:
        CSS Workspace/History, Layout/Swatches, Blocks/Gallery,
        Style (Typography + Style), Inspect/Notes. Helper tabs stay in rails.
        """
        if hasattr(self, "_show_all_panels"):
            self._show_all_panels()
        self._relax_variant_widths()
        right = Qt.DockWidgetArea.RightDockWidgetArea
        left = Qt.DockWidgetArea.LeftDockWidgetArea
        vertical = Qt.Orientation.Vertical
        horizontal = Qt.Orientation.Horizontal
        ex = self._variant_dock
        docks = self.workspace_docks
        documents, imposition = self.documents_dock, self.imposition_dock
        outline, findings = ex("outline"), ex("findings")
        calculator = ex("calculator")
        settings, document = self.settings_dock, self.document_dock
        css_workspace, history = ex("css_workspace"), ex("history")
        blocks, swatches = self.blocks_dock, ex("swatches")
        gallery = docks.get("gallery")
        style, inspect, notes = self.style_settings_dock, self.inspect_dock, ex("notes")
        more = getattr(self, "more_dock", None)
        vivliostyle = getattr(self, "vivliostyle_dock", None)
        all_docks = [
            documents,
            imposition,
            outline,
            findings,
            calculator,
            css_workspace,
            settings,
            document,
            more,
            vivliostyle,
            history,
            ex("presets"),
            swatches,
            ex("fonts"),
            blocks,
            ex("patterns"),
            gallery,
            style,
            inspect,
            notes,
            ex("ai_prompts"),
            ex("print_queue"),
            ex("diagnostics"),
        ]
        for dock in all_docks:
            if dock is not None:
                self.removeDockWidget(dock)
        more_visible = bool(more is not None and not more.isHidden())
        viv_visible = bool(vivliostyle is not None and not vivliostyle.isHidden())
        # Left rails.
        self.addDockWidget(left, documents)
        documents.show()
        self.splitDockWidget(documents, imposition, horizontal)
        imposition.show()
        self.addDockWidget(left, outline)
        self.splitDockWidget(documents, outline, vertical)
        outline.show()
        self.addDockWidget(left, findings)
        self.splitDockWidget(imposition, findings, vertical)
        findings.show()
        self.addDockWidget(left, calculator)
        self.tabifyDockWidget(findings, calculator)
        calculator.show()
        findings.raise_()
        # Matrix columns: horizontal anchors first, then vertical pairs.
        for dock in (css_workspace, settings, blocks, style, inspect):
            self.addDockWidget(right, dock)
            dock.show()
        self.splitDockWidget(css_workspace, settings, horizontal)
        self.splitDockWidget(settings, blocks, horizontal)
        self.splitDockWidget(blocks, style, horizontal)
        self.splitDockWidget(style, inspect, horizontal)
        for top, bottom in (
            (css_workspace, history),
            (settings, swatches),
            (blocks, gallery),
            (inspect, notes),
        ):
            if top is not None and bottom is not None:
                self.addDockWidget(right, bottom)
                self.splitDockWidget(top, bottom, vertical)
                bottom.show()
        for anchor, key in (
            (settings, "presets"),
            (history, "print_queue"),
            (blocks, "patterns"),
            (swatches, "fonts"),
            (inspect, "ai_prompts"),
            (notes, "diagnostics"),
        ):
            dock = ex(key)
            if dock is not None:
                self.addDockWidget(right, dock)
                self._tab_into(anchor, dock)
        for dock in (document, more, vivliostyle):
            if dock is not None:
                self._tab_into(settings, dock)
        if more is not None and not more_visible:
            more.hide()
        if vivliostyle is not None and not viv_visible:
            vivliostyle.hide()
        for key in ("presets", "print_queue", "patterns", "fonts", "ai_prompts", "diagnostics"):
            dock = ex(key)
            if dock is not None:
                dock.show()
        settings.raise_()
        self.proof_dock.raise_()
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        self.resizeDocks([documents, imposition], [170, 190], horizontal)
        self.resizeDocks(
            [css_workspace, settings, blocks, style, inspect],
            [190, 170, 170, 170, 160],
            horizontal,
        )
        for top, bottom, top_h, bottom_h in (
            (documents, outline, 430, 390),
            (imposition, findings, 500, 320),
            (css_workspace, history, 500, 320),
            (settings, swatches, 430, 390),
            (blocks, gallery, 430, 390),
            (inspect, notes, 420, 400),
        ):
            if top is not None and bottom is not None:
                self.resizeDocks([top, bottom], [top_h, bottom_h], vertical)
        QApplication.processEvents()
        self.active_variant = "v2"
        if hasattr(self, "_report"):
            self._report("Workspace variant: Variant 2 · Command Center Matrix.")
        if hasattr(self, "_sync_workspace_combo"):
            self._sync_workspace_combo("Variant 2 · Command Center Matrix")
        if hasattr(self, "_autosave_workspace"):
            self._autosave_workspace()
        return "v2"

    def apply_variant5_layout(self):
        """Variant 5 · Dense Asset Atlas.

        Proof anchor centre; 12-column-style named tile atlas around it.
        Left: Documents/Outline and Imposition/Preflight & Findings.
        Right: CSS Workspace full-height dedicated tile, Layout/Swatches,
        Style/Gallery, Blocks/Inspect, Modules/History + Notes; all helpers
        reachable as named tabs/tiles.
        """
        if hasattr(self, "_show_all_panels"):
            self._show_all_panels()
        self._relax_variant_widths()
        right = Qt.DockWidgetArea.RightDockWidgetArea
        left = Qt.DockWidgetArea.LeftDockWidgetArea
        vertical = Qt.Orientation.Vertical
        horizontal = Qt.Orientation.Horizontal
        ex = self._variant_dock
        docks = self.workspace_docks
        documents, imposition = self.documents_dock, self.imposition_dock
        outline, findings = ex("outline"), ex("findings")
        calculator = ex("calculator")
        settings, document = self.settings_dock, self.document_dock
        css_workspace = ex("css_workspace")
        blocks, swatches = self.blocks_dock, ex("swatches")
        gallery, modules = docks.get("gallery"), docks.get("modules")
        style, inspect, notes = self.style_settings_dock, self.inspect_dock, ex("notes")
        history = ex("history")
        more = getattr(self, "more_dock", None)
        vivliostyle = getattr(self, "vivliostyle_dock", None)
        all_docks = [
            documents,
            imposition,
            outline,
            findings,
            calculator,
            css_workspace,
            settings,
            document,
            more,
            vivliostyle,
            history,
            ex("presets"),
            swatches,
            ex("fonts"),
            style,
            gallery,
            blocks,
            ex("patterns"),
            inspect,
            ex("ai_prompts"),
            modules,
            ex("print_queue"),
            notes,
            ex("diagnostics"),
        ]
        for dock in all_docks:
            if dock is not None:
                self.removeDockWidget(dock)
        more_visible = bool(more is not None and not more.isHidden())
        viv_visible = bool(vivliostyle is not None and not vivliostyle.isHidden())
        # Left rails.
        self.addDockWidget(left, documents)
        documents.show()
        self.splitDockWidget(documents, imposition, horizontal)
        imposition.show()
        self.addDockWidget(left, outline)
        self.splitDockWidget(documents, outline, vertical)
        outline.show()
        self.addDockWidget(left, findings)
        self.splitDockWidget(imposition, findings, vertical)
        findings.show()
        self.addDockWidget(left, calculator)
        self.tabifyDockWidget(findings, calculator)
        calculator.show()
        findings.raise_()
        # Atlas columns, built horizontally first.
        for dock in (css_workspace, settings, style, blocks, modules):
            if dock is not None:
                self.addDockWidget(right, dock)
                dock.show()
        self.splitDockWidget(css_workspace, settings, horizontal)
        self.splitDockWidget(settings, style, horizontal)
        self.splitDockWidget(style, blocks, horizontal)
        if modules is not None:
            self.splitDockWidget(blocks, modules, horizontal)
        # Named tile pairs below the column anchors.
        for top, bottom in (
            (settings, swatches),
            (style, gallery),
            (blocks, inspect),
            (modules, notes),
        ):
            if top is not None and bottom is not None:
                self.addDockWidget(right, bottom)
                self.splitDockWidget(top, bottom, vertical)
                bottom.show()
        for anchor, key in (
            (settings, "presets"),
            (swatches, "fonts"),
            (blocks, "patterns"),
            (inspect, "ai_prompts"),
            (modules, "history"),
            (history, "print_queue"),
            (notes, "diagnostics"),
        ):
            dock = ex(key)
            if dock is not None:
                self.addDockWidget(right, dock)
                self._tab_into(anchor, dock)
        for dock in (document, more, vivliostyle):
            if dock is not None:
                self._tab_into(settings, dock)
        if more is not None and not more_visible:
            more.hide()
        if vivliostyle is not None and not viv_visible:
            vivliostyle.hide()
        for key in (
            "presets",
            "fonts",
            "patterns",
            "ai_prompts",
            "history",
            "print_queue",
            "diagnostics",
        ):
            dock = ex(key)
            if dock is not None:
                dock.show()
        settings.raise_()
        self.proof_dock.raise_()
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        self.resizeDocks([documents, imposition], [160, 180], horizontal)
        self.resizeDocks(
            [css_workspace, settings, style, blocks, modules],
            [180, 165, 165, 160, 160],
            horizontal,
        )
        for top, bottom, top_h, bottom_h in (
            (documents, outline, 430, 390),
            (imposition, findings, 500, 320),
            (settings, swatches, 430, 390),
            (style, gallery, 460, 360),
            (blocks, inspect, 430, 390),
            (modules, notes, 430, 390),
        ):
            if top is not None and bottom is not None:
                self.resizeDocks([top, bottom], [top_h, bottom_h], vertical)
        QApplication.processEvents()
        self.active_variant = "v5"
        if hasattr(self, "_report"):
            self._report("Workspace variant: Variant 5 · Dense Asset Atlas.")
        if hasattr(self, "_sync_workspace_combo"):
            self._sync_workspace_combo("Variant 5 · Dense Asset Atlas")
        if hasattr(self, "_autosave_workspace"):
            self._autosave_workspace()
        return "v5"


__all__ = ["DockVariantsMixin"]
