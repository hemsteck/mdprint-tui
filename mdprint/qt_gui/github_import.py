"""Qt dialog for importing Markdown documentation from GitHub."""
from __future__ import annotations

import json

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import github_import as gh
from ..styles import load_styles
from .github_filter_mixin import GitHubFilterMixin
from .github_search_mixin import GitHubSearchMixin


class GitHubDialog(GitHubSearchMixin, GitHubFilterMixin, QDialog):
    """Search or paste a repository, then fetch its README or all Markdown files."""

    def __init__(self, parent=None, preferences=None):
        super().__init__(parent)
        self.setWindowTitle('Import from GitHub')
        self.resize(780, 680)
        self.result_info = None
        self.selected_files: list[str] = []
        self.build_results: list = []
        self.output_dir = getattr(parent, 'output_dir', '') if parent else ''
        self.base_job = getattr(parent, 'job', None)
        self.preferences = preferences if preferences is not None else getattr(parent, 'preferences', None)
        if self.preferences is None:
            self.preferences = QSettings('mdprint', 'Qt desktop')
        self.preview_paths: list[str] = []
        self.preview_counts: dict = {}
        self._preview_source = None
        self._preview_context = None
        self._snippet_cache: dict = {}
        self._loading_filter = False
        self._presets: dict = {}
        self._recent: list[str] = []
        self.input = QLineEdit(placeholderText='https://github.com/owner/repo, owner/repo, or search words')
        self.input.setClearButtonEnabled(True)
        self.input.returnPressed.connect(self.search)
        self.topic = QLineEdit(placeholderText='Optional topic, e.g. markdown or #docs')
        self.topic.setAccessibleName('GitHub topic filter')
        self.topic.setClearButtonEnabled(True)
        self.topic.setToolTip('Restrict repository search to a GitHub topic (also supports topic:foo and #foo in the search box)')
        self.topic.returnPressed.connect(self.search)
        self.topic.textChanged.connect(self.refresh_topic_chips)
        self.min_stars = QSpinBox()
        self.min_stars.setRange(0, 100000)
        self.min_stars.setAccessibleName('Minimum GitHub stars filter')
        self.min_stars.setToolTip('Only repositories with at least this many stars (0 = any)')
        self.updated_combo = QComboBox()
        self.updated_combo.setAccessibleName('Updated date filter')
        for label, value in (('Any time', ''), ('Last week', 'week'), ('Last month', 'month'), ('Last year', 'year')):
            self.updated_combo.addItem(label, value)
        self.archived_combo = QComboBox()
        self.archived_combo.setAccessibleName('Archived repository filter')
        for label, value in (('Include archived', None), ('Exclude archived', False), ('Only archived', True)):
            self.archived_combo.addItem(label, value)
        self.license_combo = QComboBox()
        self.license_combo.setEditable(True)
        self.license_combo.setAccessibleName('License filter')
        self.license_combo.addItem('Any')
        for key in ('mit', 'apache-2.0', 'gpl-3.0', 'bsd-3-clause', 'mpl-2.0', 'cc-by-4.0'):
            self.license_combo.addItem(key)
        self.language_edit = QLineEdit(placeholderText='Language, e.g. Python')
        self.language_edit.setAccessibleName('Programming language filter')
        self.collection_combo = QComboBox()
        self.collection_combo.setAccessibleName('Saved GitHub search collections')
        self.collection_combo.addItem('Saved searches…', '')
        self.collection_combo.currentIndexChanged.connect(self._collection_selected)
        self.save_collection_button = QPushButton('Save search…')
        self.save_collection_button.setAccessibleName('Save GitHub search collection')
        self.save_collection_button.clicked.connect(self._save_collection_dialog)
        self.delete_collection_button = QPushButton('Delete')
        self.delete_collection_button.setAccessibleName('Delete saved GitHub search collection')
        self.delete_collection_button.clicked.connect(self._delete_collection)
        self.topic_chips_host = QWidget()
        self.topic_chips_layout = QHBoxLayout(self.topic_chips_host)
        self.topic_chips_layout.setContentsMargins(0, 0, 0, 0)
        self.topic_chips_layout.setSpacing(3)
        self.topic_chip_buttons = {}
        self.search_preview = QLabel('Search preview: set words and topics, then press Search.')
        self.search_preview.setObjectName('githubSearchPreview')
        self.search_preview.setWordWrap(True)
        self.search_preview.setAccessibleName('GitHub search preview summary')
        self.search_button = QPushButton('Search')
        self.search_button.clicked.connect(self.search)
        entry = QHBoxLayout()
        entry.addWidget(self.input, 1)
        entry.addWidget(self.topic, 1)
        entry.addWidget(self.search_button)
        self.results = QListWidget()
        self.results.setAccessibleName('GitHub repositories')
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.results.setToolTip('Select one repository, or several to combine their documents')
        self.results.itemDoubleClicked.connect(lambda _item: self.run_fetch())
        self.mode = QComboBox()
        self.mode.addItem('README.md only', 'readme')
        self.mode.addItem('All Markdown files', 'all')
        self.mode.setAccessibleName('Markdown files to fetch')
        self.branch = QLineEdit(placeholderText='Empty = repository default branch')
        self.branch_button = QPushButton('Choose…')
        self.branch_button.setToolTip("Load the repository's branches and pick one")
        self.branch_button.clicked.connect(self.choose_branch)
        self.branch_menu = QMenu(self)
        branch_row = QHBoxLayout()
        branch_row.addWidget(self.branch, 1)
        branch_row.addWidget(self.branch_button)
        self.subdir = QLineEdit(placeholderText='Optional folder, e.g. docs')
        self.include_edit = QLineEdit(placeholderText='Filter paths/filenames, e.g. *.md docs/ README')
        self.include_edit.setAccessibleName('Path or filename filter')
        self.include_edit.setClearButtonEnabled(True)
        self.exclude_edit = QLineEdit()
        self.exclude_edit.setAccessibleName('Exclude patterns')
        self.exclude_edit.setPlaceholderText('Comma-separated exclude patterns (empty = none)')
        self.exclude_edit.setText(', '.join(gh.DEFAULT_EXCLUDES))
        self.recursive = QCheckBox('Include subfolders inside the subdirectory', checked=True)
        self.markdown_only = QCheckBox('Markdown files only', checked=True)
        self.max_size = QLineEdit(placeholderText='Max KB (optional)')
        self.max_size.setAccessibleName('Maximum file size in KB')
        self.min_size = QLineEdit(placeholderText='Min KB (optional)')
        self.min_size.setAccessibleName('Minimum file size in KB')
        self.sort_combo = QComboBox()
        for label, key in (('Path', 'path'), ('Filename', 'name'), ('Size (small first)', 'size'), ('Size (large first)', 'size_desc')):
            self.sort_combo.addItem(label, key)
        self.sort_combo.setAccessibleName('File sort order')
        self.preset_combo = QComboBox()
        self.preset_combo.setAccessibleName('Saved filter presets')
        self.preset_combo.addItem('Saved filter presets…', '')
        self.preset_combo.currentIndexChanged.connect(self._preset_selected)
        self.save_preset_button = QPushButton('Save preset…')
        self.save_preset_button.clicked.connect(self.save_preset)
        self.recent_combo = QComboBox()
        self.recent_combo.setAccessibleName('Recent filters')
        self.recent_combo.addItem('Recent filters…', '')
        self.recent_combo.currentIndexChanged.connect(self._recent_selected)
        self.style_combo = QComboBox()
        self.style_combo.setAccessibleName('Style for fetch-and-build')
        self.style_combo.addItem('Use current job style', '')
        try:
            for item in load_styles():
                self.style_combo.addItem(f'{item.name} ({item.id})', item.id)
        except (OSError, ValueError):
            pass
        current_style = getattr(getattr(parent, 'job', None), 'style_id', '') or ''
        if current_style:
            index = self.style_combo.findData(current_style)
            if index >= 0:
                self.style_combo.setCurrentIndex(index)
        self.preview_button = QPushButton('Preview files')
        self.preview_button.clicked.connect(self.preview_files)
        self.select_all_button = QPushButton('Select all filtered')
        self.select_all_button.clicked.connect(self.select_all_filtered)
        self.file_list = QListWidget()
        self.file_list.setAccessibleName('Filtered repository files')
        self.file_list.setMaximumHeight(110)
        self.snippet_view = QPlainTextEdit()
        self.snippet_view.setReadOnly(True)
        self.snippet_view.setAccessibleName('Selected file preview')
        self.snippet_view.setPlaceholderText('Select a filtered file to preview its snippet and word count before downloading.')
        self.snippet_view.setMaximumHeight(96)
        self.preset_row = QHBoxLayout()
        self.preset_row.addWidget(self.preset_combo, 1)
        self.preset_row.addWidget(self.save_preset_button)
        self.recent_row = QHBoxLayout()
        self.recent_row.addWidget(self.recent_combo, 1)
        preview_row = QHBoxLayout()
        preview_row.addWidget(self.preview_button)
        preview_row.addWidget(self.select_all_button)
        preview_row.addStretch(1)
        self.assets = QCheckBox('Download referenced local images')
        self.assets.setChecked(True)
        self.refresh = QCheckBox('Refresh cached download (fetch from GitHub again)')
        self.refresh.setChecked(False)
        self._init_update_controls()
        auth = gh.auth_source()
        self.auth_note = QLabel(f'Using GitHub token from {auth} (private repositories / higher rate limit).' if auth else 'No GitHub token set — public repositories only. Set GITHUB_TOKEN for private repos.')
        self.auth_note.setWordWrap(True)
        self.status = QLabel('Paste a repository link or enter search words.')
        self.status.setWordWrap(True)
        form = QFormLayout()
        form.addRow('Collection', self._collection_row())
        form.addRow('Min stars', self.min_stars)
        form.addRow('Updated', self.updated_combo)
        form.addRow('Archived', self.archived_combo)
        form.addRow('License', self.license_combo)
        form.addRow('Language', self.language_edit)
        form.addRow('Files', self.mode)
        form.addRow('Branch', branch_row)
        form.addRow('Subfolder', self.subdir)
        form.addRow('Filter', self.include_edit)
        form.addRow('Exclude', self.exclude_edit)
        form.addRow('Size KB', self._size_row())
        form.addRow('Sort', self.sort_combo)
        form.addRow('Build style', self.style_combo)
        form.addRow('Presets', self.preset_row)
        form.addRow('Recent', self.recent_row)
        form.addRow('', self.recursive)
        form.addRow('', self.markdown_only)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.fetch_button = QPushButton('Fetch')
        self.fetch_button.setDefault(True)
        self.fetch_button.clicked.connect(self.run_fetch)
        buttons.addButton(self.fetch_button, QDialogButtonBox.ButtonRole.AcceptRole)
        self.build_button = QPushButton('Fetch and build…')
        self.build_button.setToolTip('Fetch the selected repositories, then build all their Markdown as ONE combined document to a PDF in one step.')
        self.build_button.clicked.connect(lambda: self.run_fetch(build_after=True))
        buttons.addButton(self.build_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(entry)
        layout.addWidget(self.topic_chips_host)
        layout.addWidget(self.search_preview)
        layout.addWidget(self.results, 1)
        layout.addLayout(form)
        layout.addLayout(preview_row)
        layout.addWidget(self.file_list)
        layout.addWidget(self.snippet_view)
        layout.addWidget(self.assets)
        layout.addWidget(self.refresh)
        layout.addWidget(self.update_controls)
        layout.addWidget(self.auth_note)
        layout.addWidget(self.status)
        layout.addWidget(buttons)
        self.results.itemSelectionChanged.connect(self._preview_selected)
        self._load_collections()
        self.refresh_topic_chips()
        self._load_preferences()
        for widget in (self.include_edit, self.exclude_edit, self.subdir, self.max_size, self.min_size):
            widget.textChanged.connect(self._filter_changed)
        self.recursive.toggled.connect(self._filter_changed)
        self.markdown_only.toggled.connect(self._filter_changed)
        self.sort_combo.currentIndexChanged.connect(self._filter_changed)
        self.file_list.itemChanged.connect(self._selection_changed)
        self.file_list.currentItemChanged.connect(self._show_preview_snippet)

    def _size_row(self):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel('Min'))
        row.addWidget(self.min_size)
        row.addWidget(QLabel('Max'))
        row.addWidget(self.max_size)
        return row

    @staticmethod
    def _number(text):
        raw = str(text or '').strip().replace(',', '.')
        if not raw:
            return None
        try:
            value = float(raw)
        except ValueError:
            raise ValueError('Size limits must be numbers in KB.') from None
        if value < 0:
            raise ValueError('Size limits cannot be negative.')
        return value

    def save_preset(self) -> str:
        name, ok = QInputDialog.getText(self, 'Save filter preset', 'Preset name:', text=self.preset_combo.currentData() or '')
        name = str(name or '').strip()
        if not ok or not name:
            return ''
        try:
            filter_dict = self.current_filter().to_dict()
        except ValueError as error:
            self.status.setText(str(error))
            return ''
        self._presets[name] = filter_dict
        try:
            self.preferences.setValue('github/filter_presets', json.dumps(self._presets, ensure_ascii=False))
            self.preferences.sync()
        except (OSError, TypeError):
            pass
        self._refresh_presets(name)
        self.status.setText(f'Saved filter preset: {name}')
        return name

    def _fill_file_list(self, paths) -> None:
        self.file_list.blockSignals(True)
        self.file_list.clear()
        for path in paths:
            item = QListWidgetItem(path)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.file_list.addItem(item)
        self.file_list.blockSignals(False)

    def _selected_count(self) -> int:
        return sum((1 for index in range(self.file_list.count()) if self.file_list.item(index).checkState() == Qt.CheckState.Checked))

    def _selection_changed(self, *_args) -> None:
        if self.preview_counts:
            self.status.setText(f"Filter matched {len(self.preview_paths)} of {self.preview_counts.get('total', 0)} paths · {self._selected_count()} selected")

    def preview_files(self, paths=None, sizes=None):
        """Load a repository tree, apply the live filter and show filtered file rows."""
        if paths is None:
            repo = self._current_repo()
            if repo is None:
                self.status.setText('Search for a repository or paste its link first.')
                return []
            branch = self.branch.text().strip() or repo.get('branch') or repo.get('default_branch') or 'main'
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                _sha, paths, sizes = gh.list_tree_details(repo['owner'], repo['repo'], branch)
            except (gh.GitHubError, OSError, ValueError) as error:
                self.status.setText(str(error))
                return []
            finally:
                QApplication.restoreOverrideCursor()
            self._preview_source = (paths, sizes)
            self._preview_context = (repo['owner'], repo['repo'], branch)
        try:
            spec = self.current_filter()
        except ValueError as error:
            self.status.setText(str(error))
            return []
        outcome = gh.filter_paths(paths, include=spec.include, subdir=spec.subdir, recursive=spec.recursive, markdown_only=spec.markdown_only, exclude=spec.exclude, max_size_kb=spec.max_size_kb, min_size_kb=spec.min_size_kb, sort=spec.sort, sizes=sizes)
        self.preview_paths = list(outcome.paths)
        self.preview_counts = {key: value for key, value in outcome.to_dict().items() if key != 'paths'}
        self._fill_file_list(self.preview_paths)
        self.status.setText(f'Filter matched {outcome.matched} of {outcome.total} paths · {outcome.markdown} Markdown · {outcome.excluded} skipped')
        if self.preview_paths and self.file_list.count():
            self.file_list.setCurrentRow(0)
            self._show_preview_snippet(self.file_list.currentItem(), None)
        else:
            self.snippet_view.clear()
        return list(self.preview_paths)

    def _show_preview_snippet(self, current, _previous=None) -> str:
        """Fetch and show a selected file's snippet/word count before downloading."""
        self.snippet_view.clear()
        if current is None or self._preview_context is None:
            return ''
        path = str(current.data(Qt.ItemDataRole.UserRole) or '')
        if not path:
            return ''
        owner, repo_name, branch = self._preview_context
        key = (owner, repo_name, branch, path)
        summary = self._snippet_cache.get(key)
        if summary is None:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                summary = gh.preview_blob(owner, repo_name, branch, path)
            except (gh.GitHubError, OSError, ValueError) as error:
                summary = {'path': path, 'error': str(error), 'bytes': 0, 'words': 0, 'snippet': ''}
            finally:
                QApplication.restoreOverrideCursor()
            self._snippet_cache[key] = summary
        if summary.get('error'):
            text = f"{path} — preview unavailable: {summary['error']}"
        else:
            size_kb = max(0, int(summary.get('bytes', 0) or 0) // 1024)
            text = f"{path} — {summary.get('words', 0)} words · {size_kb} KB\n\n{summary.get('snippet', '')}"
        self.snippet_view.setPlainText(text)
        return text

    def select_all_filtered(self) -> list[str]:
        self.file_list.blockSignals(True)
        for index in range(self.file_list.count()):
            self.file_list.item(index).setCheckState(Qt.CheckState.Checked)
        self.file_list.blockSignals(False)
        self._selection_changed()
        return self.selected_preview_paths()

    def selected_preview_paths(self) -> list[str]:
        selected = []
        for index in range(self.file_list.count()):
            item = self.file_list.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(item.data(Qt.ItemDataRole.UserRole))
        return selected

    def _filter_changed(self, *_args) -> None:
        if self._loading_filter:
            return
        if self._preview_source is not None:
            paths, sizes = self._preview_source
            self.preview_files(paths=paths, sizes=sizes)

    def _repo_data(self, text: str) -> dict:
        parsed = gh.parse_repo_reference(text)
        return {**parsed, 'description': '', 'stars': 0, 'html_url': f"https://github.com/{parsed['owner']}/{parsed['repo']}"}

    def search(self):
        text = self.input.text().strip()
        if not text:
            self.status.setText('Paste a repository link or enter search words.')
            return
        self.results.clear()
        if gh.looks_like_repo_reference(text):
            try:
                data = self._repo_data(text)
            except ValueError as error:
                self.status.setText(str(error))
                return
            self.branch.setText(data.get('branch', ''))
            self.subdir.setText(data.get('subdir', ''))
            self._add_result(data, data['full_name'])
            self.status.setText(f"Repository link recognised: {data['full_name']}")
            return
        filters = self.current_search_filters()
        self.refresh_topic_chips()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = gh.search_repositories(text, topic=filters['topic'], min_stars=filters['min_stars'], updated_since=filters['updated'], archived=filters['archived'], license_key=filters['license'], language=filters['language'])
        except gh.GitHubError as error:
            self.search_preview.setText(f'Search preview unavailable: {error}')
            self.status.setText(str(error))
        else:
            for data in found:
                label = f"{data['full_name']}  ★ {data['stars']}"
                if data.get('description'):
                    label += f" — {data['description'][:90]}"
                topics = data.get('topics') or []
                if topics:
                    label += '  ' + ' '.join('#' + str(t) for t in topics[:4])
                meta = [str(data.get(key)) for key in ('language', 'license') if data.get(key)]
                if data.get('updated_at'):
                    meta.append('updated ' + str(data['updated_at'])[:10])
                if data.get('archived'):
                    meta.append('archived')
                if meta:
                    label += '  · ' + ' · '.join(meta)
                self._add_result(data, label)
                item = self.results.item(self.results.count() - 1)
                item.setToolTip(' · '.join(part for part in (
                    data.get('description') or '',
                    ('Topics: ' + ', '.join(topics)) if topics else '',
                    ('Language: ' + str(data['language'])) if data.get('language') else '',
                    ('License: ' + str(data['license'])) if data.get('license') else '',
                    ('Updated: ' + str(data['updated_at'])[:10]) if data.get('updated_at') else '',
                    'Archived' if data.get('archived') else '',
                ) if part))
            query_text = gh.build_search_query(text, topic=filters['topic'], min_stars=filters['min_stars'], updated_since=filters['updated'], archived=filters['archived'], license_key=filters['license'], language=filters['language'])
            self.search_preview.setText(f"Preview: {len(found)} result(s) · query {query_text or '(empty)'}")
            self.status.setText(f'{len(found)} repositories found; select one.' if found else 'No repositories matched that search.')
            if found:
                self.preview_data(found[0], prefix=f'Preview: {len(found)} result(s)')
                if not self.results.selectedItems():
                    self.results.setCurrentRow(0)
                    self.results.item(0).setSelected(True)
        finally:
            QApplication.restoreOverrideCursor()

    def _add_result(self, data: dict, label: str):
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, data)
        self.results.addItem(item)
        if self.results.count() == 1:
            self.results.setCurrentItem(item)

    def _current_repo(self) -> dict | None:
        item = self.results.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                return data
        text = self.input.text().strip()
        if gh.looks_like_repo_reference(text):
            try:
                return self._repo_data(text)
            except ValueError:
                return None
        return None
    def load_branches(self) -> list[str]:
        """Fetch branch names for the selected repository into the branch menu."""
        repo = self._current_repo()
        if repo is None:
            self.status.setText('Search for a repository or paste its link first.')
            return []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            branches = gh.list_branches(repo['owner'], repo['repo'])
        except (gh.GitHubError, OSError, ValueError) as error:
            self.status.setText(str(error))
            return []
        finally:
            QApplication.restoreOverrideCursor()
        self.branch_menu.clear()
        for name in branches:
            action = self.branch_menu.addAction(name)
            action.triggered.connect(lambda _checked=False, branch=name: self.branch.setText(branch))
        self.status.setText(f"{len(branches)} branch(es) loaded for {repo.get('full_name', '')}; choose one." if branches else 'No branches returned for this repository.')
        return branches
    def choose_branch(self):
        branches = self.load_branches()
        if branches:
            self.branch_menu.exec(self.branch_button.mapToGlobal(self.branch_button.rect().bottomLeft()))
    def run_fetch(self, build_after: bool=False):
        selected = [item for item in self.results.selectedItems() if isinstance(item.data(Qt.ItemDataRole.UserRole), dict)]
        if not selected and self.results.currentItem() is not None:
            selected = [self.results.currentItem()]
        if not selected:
            text = self.input.text().strip()
            if gh.looks_like_repo_reference(text):
                try:
                    data = self._repo_data(text)
                except ValueError as error:
                    self.status.setText(str(error))
                    return
                item = QListWidgetItem(data['full_name'])
                item.setData(Qt.ItemDataRole.UserRole, data)
                selected = [item]
            else:
                self.search()
                selected = [self.results.currentItem()] if self.results.currentItem() else []
                if not selected:
                    return
        repos = [item.data(Qt.ItemDataRole.UserRole) for item in selected]
        data = repos[0]
        branch = self.branch.text().strip() or (data.get('branch') if len(repos) == 1 else '') or ''
        subdir = self.subdir.text().strip()
        mode = self.mode.currentData() or 'readme'
        try:
            filter_options = self.filter_options()
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.fetch_button.setEnabled(False)
        label = '/'.join((f"{item.get('owner', '')}/{item.get('repo', '')}" for item in repos)) if len(repos) > 1 else data.get('full_name', '')
        self.status.setText(f'Fetching {label}…')
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            refresh = self.refresh.isChecked()
            selected_paths = self.selected_preview_paths()
            only = selected_paths or None
            if len(repos) == 1:
                incremental = getattr(self, 'incremental', None) is not None and self.incremental.isChecked() and not refresh
                if incremental:
                    preview = gh.preview_repository_update(data['full_name'], mode=mode, branch=branch, subdir=subdir, **filter_options)
                    self.update_preview_data = preview
                    if preview.get('existing'):
                        result = gh.update_repository(data['full_name'], mode=mode, branch=branch, subdir=subdir, include_assets=self.assets.isChecked(), only=only, **filter_options)
                        self._update_job_inputs(result)
                        changes = result.get('changes') or {}
                        self.update_preview_label.setText(f"Updated existing import · added {len(changes.get('added', []))} · changed {len(changes.get('changed', []))} · removed {len(changes.get('removed', []))} · job inputs refreshed")
                    else:
                        result = gh.fetch_repository(data['full_name'], mode=mode, branch=branch, subdir=subdir, include_assets=self.assets.isChecked(), refresh=False, only=only, **filter_options)
                else:
                    result = gh.fetch_repository(data['full_name'], mode=mode, branch=branch, subdir=subdir, include_assets=self.assets.isChecked(), refresh=refresh, only=only, **filter_options)
            else:
                result = gh.fetch_repositories([item['full_name'] for item in repos], mode=mode, branch=branch, subdir=subdir, include_assets=self.assets.isChecked(), refresh=refresh, only=only, **filter_options)
        except (gh.GitHubError, ValueError, OSError) as error:
            self.status.setText(str(error))
        else:
            self.result_info = result
            self.selected_files = list(result.get('files', []))
            self._remember_current_filter()
            self._save_preferences()
            noun = 'file' if len(self.selected_files) == 1 else 'files'
            cached = ' (from cache)' if result.get('cached') else (' (updated)' if result.get('updated') else '')
            if len(repos) > 1:
                self.status.setText(f'Fetched {len(self.selected_files)} Markdown {noun} from {len(repos)} repositories{cached}; files will be combined in order.')
            else:
                counts = result.get('counts') or {}
                filter_note = f" Filter matched {counts.get('matched', 0)} of {counts.get('total', 0)} paths." if counts else ''
                self.status.setText(f"Fetched {len(self.selected_files)} Markdown {noun} from {data['full_name']}@{result['branch']}{cached}.{filter_note}")
            if build_after:
                style = self.style_combo.currentData() or ''
                output_dir = getattr(self, 'output_dir', '') or ''
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                QApplication.processEvents()
                try:
                    _job, results = gh.build_fetched_job(result, output_dir=output_dir, style=style, base=getattr(self, 'base_job', None))
                    self.build_results = results
                    ok = sum((1 for r in results if getattr(r, 'print_pdf', None)))
                    self.status.setText(f"Built {ok} PDF from {len(repos)} repositories (combined, style={style or 'current'}).")
                except Exception as error:
                    self.build_results = []
                    self.status.setText(f'Fetched files, but build failed: {error}')
                finally:
                    QApplication.restoreOverrideCursor()
            self.accept()
        finally:
            QApplication.restoreOverrideCursor()
            self.fetch_button.setEnabled(True)
