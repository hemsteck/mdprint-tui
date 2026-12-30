"""GitHub topic-search UI mixin: collections, topic chips, filters and preview."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import github_import as gh


class GitHubSearchMixin:
    """Saved GitHub searches, topic chip removal and result preview metadata."""

    def _collection_row(self):
        row = QHBoxLayout()
        row.setSpacing(3)
        row.addWidget(self.collection_combo, 1)
        row.addWidget(self.save_collection_button)
        row.addWidget(self.delete_collection_button)
        return row

    def current_search_filters(self):
        archived_value = self.archived_combo.currentData()
        license_text = self.license_combo.currentText().strip()
        if license_text.lower() == "any":
            license_text = ""
        return {
            "query": self.input.text().strip(),
            "topic": self.topic.text().strip(),
            "min_stars": int(self.min_stars.value()),
            "updated": str(self.updated_combo.currentData() or ""),
            "archived": archived_value,
            "license": license_text,
            "language": self.language_edit.text().strip(),
        }

    def _load_collections(self):
        self._collections = {}
        raw = (
            self.preferences.value("github/search_collections", "")
            if self.preferences is not None
            else ""
        )
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    self._collections = {
                        str(name): dict(value)
                        for name, value in parsed.items()
                        if isinstance(value, dict)
                    }
            except (ValueError, TypeError):
                self._collections = {}
        self._refresh_collection_combo()

    def _refresh_collection_combo(self, select=""):
        current = select or self.collection_combo.currentText()
        self.collection_combo.blockSignals(True)
        self.collection_combo.clear()
        self.collection_combo.addItem("Saved searches…", "")
        for name in sorted(self._collections):
            self.collection_combo.addItem(name, name)
        index = self.collection_combo.findText(current)
        self.collection_combo.setCurrentIndex(index if index >= 0 else 0)
        self.collection_combo.blockSignals(False)
        self.delete_collection_button.setEnabled(
            self.collection_combo.currentData() not in ("", None)
        )

    def _save_collections(self):
        if self.preferences is not None:
            self.preferences.setValue(
                "github/search_collections", json.dumps(self._collections, ensure_ascii=False)
            )
            self.preferences.sync()

    def save_collection(self, name):
        label = str(name or "").strip()
        if not label:
            return False
        self._collections[label] = self.current_search_filters()
        self._save_collections()
        self._refresh_collection_combo(select=label)
        self.status.setText(f"Saved search collection '{label}'.")
        return True

    def _save_collection_dialog(self):
        name, ok = QInputDialog.getText(
            self,
            "Save search collection",
            "Name this search (keywords, topic and filters):",
            text="",
        )
        if ok and str(name).strip():
            self.save_collection(str(name).strip())

    def apply_collection(self, name):
        data = self._collections.get(str(name))
        if not data:
            return False
        self.input.setText(str(data.get("query", "")))
        self.topic.setText(str(data.get("topic", "")))
        self.min_stars.setValue(int(data.get("min_stars", 0) or 0))
        index = self.updated_combo.findData(data.get("updated", ""))
        self.updated_combo.setCurrentIndex(index if index >= 0 else 0)
        archived = data.get("archived")
        index = self.archived_combo.findData(archived)
        self.archived_combo.setCurrentIndex(index if index >= 0 else 0)
        license_text = str(data.get("license", "") or "Any") or "Any"
        index = self.license_combo.findText(license_text)
        if index >= 0:
            self.license_combo.setCurrentIndex(index)
        else:
            self.license_combo.setEditText(license_text)
        self.language_edit.setText(str(data.get("language", "")))
        self.refresh_topic_chips()
        combo_index = self.collection_combo.findText(str(name))
        if combo_index >= 0:
            self.collection_combo.blockSignals(True)
            self.collection_combo.setCurrentIndex(combo_index)
            self.collection_combo.blockSignals(False)
        self.delete_collection_button.setEnabled(True)
        self.status.setText(f"Applied search collection '{name}'.")
        return True

    def delete_collection(self, name):
        label = str(name or "").strip()
        if label not in self._collections:
            return False
        self._collections.pop(label, None)
        self._save_collections()
        self._refresh_collection_combo()
        self.status.setText(f"Deleted search collection '{label}'.")
        return True

    def _collection_selected(self, _index):
        name = self.collection_combo.currentData()
        self.delete_collection_button.setEnabled(bool(name))
        if name:
            self.apply_collection(name)

    def _delete_collection(self):
        name = self.collection_combo.currentData()
        if name:
            self.delete_collection(name)

    def refresh_topic_chips(self, *_args):
        while self.topic_chips_layout.count():
            item = self.topic_chips_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.topic_chip_buttons = {}
        parsed = gh.parse_search_query(self.input.text().strip(), self.topic.text().strip())
        topics = parsed["topics"]
        if not topics:
            self.topic_chips_host.setVisible(False)
            return
        self.topic_chips_host.setVisible(True)
        label = QLabel("Topics:")
        label.setObjectName("githubTopicChipsLabel")
        self.topic_chips_layout.addWidget(label)
        for topic in topics:
            chip = QPushButton(f"#{topic} ✕")
            chip.setObjectName("githubTopicChip")
            chip.setAccessibleName(f"Remove topic {topic}")
            chip.setToolTip(f"Remove topic filter #{topic}")
            chip.clicked.connect(lambda _checked=False, value=topic: self.remove_topic_chip(value))
            self.topic_chips_layout.addWidget(chip)
            self.topic_chip_buttons[topic] = chip
        self.topic_chips_layout.addStretch(1)

    def remove_topic_chip(self, topic):
        topic = gh.normalise_topic(topic)
        tokens = [part for part in self.topic.text().split() if gh.normalise_topic(part) != topic]
        self.topic.setText(" ".join(tokens))
        words = [
            part
            for part in self.input.text().split()
            if gh.normalise_topic(part) != topic
            or not (part.lower().startswith(("topic:", "topic=", "#")))
        ]
        self.input.setText(" ".join(words))
        self.refresh_topic_chips()
        return True

    def _init_update_controls(self):
        self.incremental = QCheckBox("Update existing import (fetch only changed/new files)")
        self.incremental.setChecked(True)
        self.incremental.setAccessibleName("Update existing GitHub import incrementally")
        self.incremental.setToolTip("When a matching fetched import exists, compare with GitHub and download only changed/new files; manual exclusions are kept")
        self.preview_updates_button = QPushButton("Preview updates")
        self.preview_updates_button.setAccessibleName("Preview GitHub import updates")
        self.preview_updates_button.clicked.connect(self.preview_updates)
        self.update_preview_label = QLabel("Update check: select a repository and choose Preview updates.")
        self.update_preview_label.setObjectName("githubUpdatePreview")
        self.update_preview_label.setWordWrap(True)
        self.update_preview_label.setAccessibleName("GitHub import update preview")
        self.update_preview_data = {"existing": False}
        self.update_controls = QWidget()
        self.update_controls.setObjectName("githubUpdateControls")
        layout = QVBoxLayout(self.update_controls)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        row = QHBoxLayout()
        row.addWidget(self.incremental, 1)
        row.addWidget(self.preview_updates_button)
        layout.addLayout(row)
        layout.addWidget(self.update_preview_label)

    def _selected_repo_data(self):
        items = list(self.results.selectedItems())
        if not items and self.results.currentItem() is not None:
            items = [self.results.currentItem()]
        for item in items:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and data.get("full_name"):
                return data
        text = self.input.text().strip()
        if text and gh.looks_like_repo_reference(text):
            try:
                return self._repo_data(text)
            except ValueError:
                return None
        return None

    def _detect_existing_import(self, data=None):
        data = data or self._selected_repo_data()
        if not data:
            return None
        try:
            options = self.filter_options()
            existing = gh.find_existing_import(data["full_name"], mode=self.mode.currentData() or "readme", branch=self.branch.text().strip() or data.get("branch", "") or "", subdir=self.subdir.text().strip(), **options)
        except (gh.GitHubError, ValueError) as error:
            self.update_preview_label.setText(f"Existing import check failed: {error}")
            return None
        if existing is not None:
            self.update_preview_data = {"existing": True, "root": existing.get("root", ""), "cached": existing}
            self.update_preview_label.setText(f"Existing fetched import found at {existing.get('root', '')} — press Preview updates to compare with GitHub (only changed/new files will download).")
        else:
            self.update_preview_data = {"existing": False}
            self.update_preview_label.setText("No existing fetched import for this repository/filter; fetching will download all selected files.")
        return existing

    def preview_updates(self):
        data = self._selected_repo_data()
        if not data:
            self.status.setText("Select one repository to check for updates.")
            return None
        try:
            options = self.filter_options()
            preview = gh.preview_repository_update(data["full_name"], mode=self.mode.currentData() or "readme", branch=self.branch.text().strip() or data.get("branch", "") or "", subdir=self.subdir.text().strip(), **options)
        except (gh.GitHubError, ValueError, OSError) as error:
            self.update_preview_label.setText(f"Update preview failed: {error}")
            self.status.setText(str(error))
            return None
        self.update_preview_data = preview
        if not preview.get("existing"):
            self.update_preview_label.setText("No existing fetched import for this repository/filter.")
            self.status.setText("No existing import to update.")
            return preview
        changes = preview.get("changes") or {}
        added, changed, removed = changes.get("added", []), changes.get("changed", []), changes.get("removed", [])
        fetch_paths = preview.get("files_to_fetch") or []
        if not added and not changed and not removed:
            self.update_preview_label.setText(f"Existing import is up to date at {preview.get('branch', '')}@{str(preview.get('commit', ''))[:8]}.")
        else:
            names = ", ".join(fetch_paths[:5]) + (" …" if len(fetch_paths) > 5 else "")
            self.update_preview_label.setText(f"Changed tree preview · added {len(added)} · changed {len(changed)} · removed {len(removed)} · download {len(fetch_paths)} file(s)" + (f": {names}" if names else "") + (f" · manual exclusions kept: {len(preview.get('manual_excluded') or [])}" if preview.get("manual_excluded") else ""))
        self.status.setText(self.update_preview_label.text())
        return preview

    def _update_job_inputs(self, result):
        job = getattr(self, "base_job", None)
        if job is None:
            return []
        new_files = list(result.get("files") or [])
        root_text = str(result.get("root") or "")
        kept = []
        if root_text:
            root = Path(root_text).resolve()
            for path in list(job.inputs or []):
                try:
                    candidate = Path(path).resolve()
                except OSError:
                    kept.append(path)
                    continue
                if candidate == root or root in candidate.parents:
                    continue
                kept.append(path)
        else:
            kept = list(job.inputs or [])
        job.inputs = kept + new_files
        if new_files:
            job.combine = True
        parent = self.parent()
        settings = getattr(parent, "settings", None)
        if settings is not None and hasattr(settings, "job_changed"):
            settings.job_changed.emit()
        return new_files

    def preview_data(self, data, prefix=""):
        details = [str(data.get("full_name") or "")]
        if data.get("description"):
            details.append(str(data["description"]))
        if data.get("topics"):
            details.append("Topics: " + ", ".join("#" + str(t) for t in data["topics"]))
        if data.get("language"):
            details.append("Language: " + str(data["language"]))
        if data.get("license"):
            details.append("License: " + str(data["license"]))
        if data.get("updated_at"):
            details.append("Updated: " + str(data["updated_at"])[:10])
        if data.get("archived"):
            details.append("Archived")
        base = f"{prefix}  ·  " if prefix else ""
        self.search_preview.setText(base + "Selected · " + " · ".join(details))
        if hasattr(self, "_detect_existing_import"):
            self._detect_existing_import(data)

    def _preview_selected(self):
        items = list(self.results.selectedItems())
        if not items and self.results.currentItem() is not None:
            items = [self.results.currentItem()]
        if not items:
            return
        self.preview_data(items[-1].data(Qt.ItemDataRole.UserRole) or {})


__all__ = ["GitHubSearchMixin"]
