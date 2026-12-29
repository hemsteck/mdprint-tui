"""GitHubDialog filter/preferences mixin extracted from qt_gui/github_import.py."""
from __future__ import annotations

import json

from .. import github_import as gh


class GitHubFilterMixin:
        def current_filter(self) -> gh.GitHubFilter:
            return gh.GitHubFilter.from_dict({
                "include": self.include_edit.text(),
                "subdir": self.subdir.text().strip(),
                "recursive": self.recursive.isChecked(),
                "markdown_only": self.markdown_only.isChecked(),
                "exclude": self.exclude_edit.text(),
                "max_size_kb": self._number(self.max_size.text()),
                "min_size_kb": self._number(self.min_size.text()),
                "sort": self.sort_combo.currentData() or "path",
            })

        def filter_options(self) -> dict:
            options = self.current_filter().to_dict()
            options.pop("subdir", None)
            return options

        def set_filter(self, data=None) -> None:
            spec = gh.GitHubFilter.from_dict(data or {})
            self._loading_filter = True
            try:
                self.include_edit.setText(spec.include)
                self.subdir.setText(spec.subdir)
                self.exclude_edit.setText(", ".join(spec.exclude))
                self.recursive.setChecked(spec.recursive)
                self.markdown_only.setChecked(spec.markdown_only)
                self.max_size.setText("" if spec.max_size_kb is None else f"{spec.max_size_kb:g}")
                self.min_size.setText("" if spec.min_size_kb is None else f"{spec.min_size_kb:g}")
                index = self.sort_combo.findData(spec.sort)
                if index >= 0:
                    self.sort_combo.setCurrentIndex(index)
            finally:
                self._loading_filter = False

        def _load_preferences(self) -> None:
            try:
                raw = self.preferences.value("github/filter_last", "")
                if raw:
                    data = json.loads(raw) if isinstance(raw, str) else raw
                    if isinstance(data, dict):
                        self.set_filter(data)
                presets_raw = self.preferences.value("github/filter_presets", "")
                presets = (json.loads(presets_raw) if isinstance(presets_raw, str) and presets_raw
                           else presets_raw)
            except (ValueError, TypeError, OSError):
                presets = None
            self._presets = dict(presets) if isinstance(presets, dict) else {}
            self._refresh_presets()
            # Recent filters: an ordered list of previously used filter JSON strings.
            recent_raw = self.preferences.value("github/filter_recent", [])
            self._recent = []
            for entry in (recent_raw if isinstance(recent_raw, list) else []):
                if isinstance(entry, str):
                    self._recent.append(entry)
                elif isinstance(entry, dict):
                    try:
                        self._recent.append(json.dumps(entry))
                    except (TypeError, ValueError):
                        pass
            self._refresh_recent()

        def _refresh_recent(self, selected: str = "") -> None:
            self.recent_combo.blockSignals(True)
            self.recent_combo.clear()
            self.recent_combo.addItem("Recent filters…", "")
            seen: set[str] = set()
            for stored in self._recent:
                try:
                    digest = gh.GitHubFilter.from_dict(json.loads(stored)).digest
                except (TypeError, ValueError):
                    continue
                if digest in seen:
                    continue
                seen.add(digest)
                try:
                    spec = gh.GitHubFilter.from_dict(json.loads(stored))
                except (TypeError, ValueError):
                    continue
                label = spec.include or "(no path filter)"
                self.recent_combo.addItem(label, stored)
            if selected:
                index = self.recent_combo.findData(selected)
                if index >= 0:
                    self.recent_combo.setCurrentIndex(index)
            self.recent_combo.blockSignals(False)

        def _refresh_presets(self, selected: str = "") -> None:
            self.preset_combo.blockSignals(True)
            self.preset_combo.clear()
            self.preset_combo.addItem("Saved filter presets…", "")
            for name in sorted(self._presets):
                self.preset_combo.addItem(name, name)
            index = self.preset_combo.findData(selected)
            if index >= 0:
                self.preset_combo.setCurrentIndex(index)
            self.preset_combo.blockSignals(False)

        def _save_preferences(self) -> None:
            try:
                self.preferences.setValue("github/filter_last",
                                          json.dumps(self.current_filter().to_dict()))
                self.preferences.setValue("github/filter_presets",
                                          json.dumps(self._presets, ensure_ascii=False))
                recent_json = []
                for stored in self._recent[:8]:
                    try:
                        recent_json.append(json.loads(stored))
                    except (TypeError, ValueError):
                        continue
                self.preferences.setValue("github/filter_recent", recent_json)
                self.preferences.sync()
            except (OSError, TypeError):
                pass

        def _recent_selected(self, index: int) -> None:
            if self._loading_filter:
                return
            stored = self.recent_combo.itemData(index) or ""
            if not stored:
                return
            try:
                data = json.loads(stored)
            except (TypeError, ValueError):
                return
            self.set_filter(data)
            self.status.setText("Loaded recent filter.")

        def _remember_current_filter(self) -> None:
            try:
                stored = json.dumps(self.current_filter().to_dict())
            except ValueError:
                return
            self._recent.insert(0, stored)
            seen: set[str] = set()
            deduped = []
            for item in self._recent:
                try:
                    digest = gh.GitHubFilter.from_dict(json.loads(item)).digest
                except (TypeError, ValueError):
                    continue
                if digest not in seen:
                    seen.add(digest)
                    deduped.append(item)
            self._recent = deduped[:8]
            self._refresh_recent(selected=stored)

        def _preset_selected(self, index: int) -> None:
            if self._loading_filter:
                return
            name = self.preset_combo.itemData(index) or ""
            if name and name in self._presets:
                self.set_filter(self._presets[name])
                self.status.setText(f"Loaded filter preset: {name}")
