"""Qt dialog for importing Markdown documentation from GitHub."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
)

from .. import github_import as gh


class GitHubDialog(QDialog):
    """Search or paste a repository, then fetch its README or all Markdown files."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import from GitHub")
        self.resize(620, 460)
        self.result_info = None
        self.selected_files: list[str] = []
        self.input = QLineEdit(placeholderText=(
            "https://github.com/owner/repo, owner/repo, or search words"))
        self.input.setClearButtonEnabled(True)
        self.input.returnPressed.connect(self.search)
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.search)
        entry = QHBoxLayout()
        entry.addWidget(self.input, 1)
        entry.addWidget(self.search_button)
        self.results = QListWidget()
        self.results.setAccessibleName("GitHub repositories")
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.results.setToolTip("Select one repository, or several to combine their documents")
        self.results.itemDoubleClicked.connect(lambda _item: self.run_fetch())
        self.mode = QComboBox()
        self.mode.addItem("README.md only", "readme")
        self.mode.addItem("All Markdown files", "all")
        self.mode.setAccessibleName("Markdown files to fetch")
        self.branch = QLineEdit(placeholderText="Empty = repository default branch")
        self.branch_button = QPushButton("Choose…")
        self.branch_button.setToolTip("Load the repository's branches and pick one")
        self.branch_button.clicked.connect(self.choose_branch)
        self.branch_menu = QMenu(self)
        branch_row = QHBoxLayout()
        branch_row.addWidget(self.branch, 1)
        branch_row.addWidget(self.branch_button)
        self.subdir = QLineEdit(placeholderText="Optional folder, e.g. docs")
        self.assets = QCheckBox("Download referenced local images")
        self.assets.setChecked(True)
        self.refresh = QCheckBox("Refresh cached download (fetch from GitHub again)")
        self.refresh.setChecked(False)
        auth = gh.auth_source()
        self.auth_note = QLabel(
            f"Using GitHub token from {auth} (private repositories / higher rate limit)."
            if auth else
            "No GitHub token set — public repositories only. Set GITHUB_TOKEN for private repos.")
        self.auth_note.setWordWrap(True)
        self.status = QLabel("Paste a repository link or enter search words.")
        self.status.setWordWrap(True)
        form = QFormLayout()
        form.addRow("Files", self.mode)
        form.addRow("Branch", branch_row)
        form.addRow("Subfolder", self.subdir)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.fetch_button = QPushButton("Fetch")
        self.fetch_button.setDefault(True)
        self.fetch_button.clicked.connect(self.run_fetch)
        buttons.addButton(self.fetch_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(entry)
        layout.addWidget(self.results, 1)
        layout.addLayout(form)
        layout.addWidget(self.assets)
        layout.addWidget(self.refresh)
        layout.addWidget(self.auth_note)
        layout.addWidget(self.status)
        layout.addWidget(buttons)

    def _repo_data(self, text: str) -> dict:
        parsed = gh.parse_repo_reference(text)
        return {**parsed, "description": "", "stars": 0,
                "html_url": f"https://github.com/{parsed['owner']}/{parsed['repo']}"}

    def search(self):
        text = self.input.text().strip()
        if not text:
            self.status.setText("Paste a repository link or enter search words.")
            return
        self.results.clear()
        if gh.looks_like_repo_reference(text):
            try:
                data = self._repo_data(text)
            except ValueError as error:
                self.status.setText(str(error))
                return
            self.branch.setText(data.get("branch", ""))
            self.subdir.setText(data.get("subdir", ""))
            self._add_result(data, data["full_name"])
            self.status.setText(f"Repository link recognised: {data['full_name']}")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = gh.search_repositories(text)
        except gh.GitHubError as error:
            self.status.setText(str(error))
        else:
            for data in found:
                label = f"{data['full_name']}  ★ {data['stars']}"
                if data.get("description"):
                    label += f" — {data['description'][:90]}"
                self._add_result(data, label)
            self.status.setText(f"{len(found)} repositories found; select one."
                                if found else "No repositories matched that search.")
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
            self.status.setText("Search for a repository or paste its link first.")
            return []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            branches = gh.list_branches(repo["owner"], repo["repo"])
        except (gh.GitHubError, OSError, ValueError) as error:
            self.status.setText(str(error))
            return []
        finally:
            QApplication.restoreOverrideCursor()
        self.branch_menu.clear()
        for name in branches:
            action = self.branch_menu.addAction(name)
            action.triggered.connect(lambda _checked=False, branch=name: self.branch.setText(branch))
        self.status.setText(f"{len(branches)} branch(es) loaded for "
                            f"{repo.get('full_name', '')}; choose one."
                            if branches else "No branches returned for this repository.")
        return branches

    def choose_branch(self):
        branches = self.load_branches()
        if branches:
            self.branch_menu.exec(self.branch_button.mapToGlobal(
                self.branch_button.rect().bottomLeft()))

    def run_fetch(self):
        selected = [item for item in self.results.selectedItems()
                    if isinstance(item.data(Qt.ItemDataRole.UserRole), dict)]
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
                item = QListWidgetItem(data["full_name"])
                item.setData(Qt.ItemDataRole.UserRole, data)
                selected = [item]
            else:
                self.search()
                selected = [self.results.currentItem()] if self.results.currentItem() else []
                if not selected:
                    return
        repos = [item.data(Qt.ItemDataRole.UserRole) for item in selected]
        data = repos[0]
        branch = self.branch.text().strip() or (data.get("branch") if len(repos) == 1 else "") or ""
        subdir = self.subdir.text().strip()
        mode = self.mode.currentData() or "readme"
        self.fetch_button.setEnabled(False)
        label = ("/".join(f"{item.get('owner', '')}/{item.get('repo', '')}" for item in repos)
                 if len(repos) > 1 else data.get("full_name", ""))
        self.status.setText(f"Fetching {label}…")
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            refresh = self.refresh.isChecked()
            if len(repos) == 1:
                result = gh.fetch_repository(
                    data["full_name"], mode=mode, branch=branch, subdir=subdir,
                    include_assets=self.assets.isChecked(), refresh=refresh)
            else:
                result = gh.fetch_repositories(
                    [item["full_name"] for item in repos], mode=mode, branch=branch,
                    subdir=subdir, include_assets=self.assets.isChecked(), refresh=refresh)
        except (gh.GitHubError, ValueError, OSError) as error:
            self.status.setText(str(error))
        else:
            self.result_info = result
            self.selected_files = list(result.get("files", []))
            noun = "file" if len(self.selected_files) == 1 else "files"
            cached = " (from cache)" if result.get("cached") else ""
            if len(repos) > 1:
                self.status.setText(
                    f"Fetched {len(self.selected_files)} Markdown {noun} from "
                    f"{len(repos)} repositories{cached}; files will be combined in order.")
            else:
                self.status.setText(f"Fetched {len(self.selected_files)} Markdown {noun} from "
                                    f"{data['full_name']}@{result['branch']}{cached}.")
            self.accept()
        finally:
            QApplication.restoreOverrideCursor()
            self.fetch_button.setEnabled(True)
