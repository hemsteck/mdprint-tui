"""Style-system Idea 1: semantic role layer, grouped :root emission and Qt views."""
from __future__ import annotations

import unittest
from unittest import mock

from mdprint import cssbuild, geometry, presets, settings_schema, tokens
from mdprint import fields as F
from mdprint.cssbuild.overrides import _vars_block
from mdprint.style_registry import (
    CUSTOM_GROUP,
    GROUP_ORDER,
    GROUPS,
    TOKEN_ROLES,
    RoleMeta,
    group_for_variable,
    group_label,
    group_rank,
    role_for_key,
)
from mdprint.styles import get_style


class RoleRegistryTest(unittest.TestCase):
    def test_every_variable_owning_token_has_group_and_role(self):
        owners = [token for token in tokens.REGISTRY.all() if token.variables]
        self.assertEqual(len(owners), 138)
        self.assertEqual(sum(len(token.variables) for token in owners), 148)
        self.assertEqual(len({name for token in owners for name in token.variables}), 147)
        for token in owners:
            with self.subTest(key=token.key):
                self.assertIn(token.style_group, GROUP_ORDER)
                self.assertTrue(token.style_group_label)
                self.assertTrue(token.style_role)
                self.assertEqual(token.role_aliases, token.variables)
                self.assertIs(group_for_variable(token.variables[0]), token.style_group)
        for token in tokens.REGISTRY.all():
            if not token.variables:
                with self.subTest(non_variable=token.key):
                    self.assertEqual(token.style_group, "")
                    self.assertEqual(token.style_role, "")
                    self.assertEqual(token.role_aliases, ())

    def test_every_semantic_group_is_used_and_roles_are_unique_per_token(self):
        self.assertEqual(len(GROUPS), 8)
        groups = tokens.REGISTRY.style_groups()
        self.assertEqual(list(groups), [key for key in GROUP_ORDER if key in groups])
        self.assertEqual(sum(len(items) for items in groups.values()), 138)
        for key, items in groups.items():
            with self.subTest(group=key):
                self.assertTrue(items)
                self.assertTrue(group_label(key))
                self.assertTrue(all(token.style_group == key for token in items))
        rows = tokens.REGISTRY.role_rows()
        self.assertEqual(len(rows), 138)
        ranks = [group_rank(token.style_group) for token in rows]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual([token.key for token in rows], [token.key for token in rows])
        self.assertEqual(len({token.key for token in rows}), 138)

    def test_registry_metadata_surfaces_roles_in_docs_schema_and_hash(self):
        columns = F.FIELDS_BY_KEY["content.columns"]
        self.assertEqual(columns.style_group, "page")
        self.assertEqual(columns.style_group_label, "Page & columns")
        self.assertEqual(columns.style_role, "page text columns")
        row = next(item for item in tokens.REGISTRY.docs_rows() if item["key"] == "content.columns")
        self.assertEqual(row["group"], "page")
        self.assertEqual(row["group_label"], "Page & columns")
        self.assertEqual(row["role"], "page text columns")
        flat = settings_schema.settings_schema()
        self.assertEqual(flat["content.columns"]["x-mdprint-style-group"], "page")
        self.assertEqual(flat["content.columns"]["x-mdprint-role"], "page text columns")
        self.assertNotIn("x-mdprint-style-group", flat["sheet.paper"])
        before = settings_schema.registry_hash()
        changed = RoleMeta("content.columns", "page", "renamed role", ("--mdp-columns",))
        with mock.patch.dict(TOKEN_ROLES, {"content.columns": changed}):
            self.assertNotEqual(settings_schema.registry_hash(), before)

    def test_unknown_custom_variables_have_no_registry_group(self):
        self.assertEqual(group_for_variable("--mdp-not-a-real-token"), "")
        self.assertEqual(role_for_key("not.a.token"), "")


class GroupedRootEmissionTest(unittest.TestCase):
    def test_vars_block_emits_group_comments_in_semantic_order(self):
        variables = {
            "--mdp-accent": "#112233",          # ink
            "--mdp-columns": "4",               # page
            "--mdp-body-size": "10pt",          # type
            "--mdp-para-gap": "1.2mm",          # rhythm
            "--mdp-code-bg": "#f5f5f5",         # code
            "--user-custom": "1",               # custom bucket
        }
        block = _vars_block(variables)
        self.assertTrue(block.startswith(":root {\n"))
        comments = [line.strip() for line in block.splitlines() if "/*" in line]
        labels = [comment.strip("/* ").strip() for comment in comments]
        positions = [GROUP_ORDER.index(group_for_variable(name)) for name in
                     ("--mdp-columns", "--mdp-accent", "--mdp-body-size", "--mdp-para-gap", "--mdp-code-bg")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(labels[-1], CUSTOM_GROUP.label)
        self.assertEqual(block.count("/*"), 6)
        for name, value in variables.items():
            self.assertIn(f"  {name}: {value};", block)
        self.assertIn("/* Ink & paper */", block)
        self.assertIn("/* Code */", block)

    def test_built_css_keeps_every_declaration_and_parses_grouped_block(self):
        job = presets.default_job()
        job.css.variables["--my-custom"] = "#abcdef"
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        computed = cssbuild.override_vars(job, style, geom)
        css = cssbuild.build_css(job, style, geom)
        self.assertIn("/* --- job overrides (spec) --- */", css)
        for name, value in computed.items():
            self.assertIn(f"{name}: {value};", css)
        self.assertIn("/* Custom overrides */", css)
        # The grouped block is still a single valid :root rule with the same winners.
        from mdprint.cssbuild.assembly import stylesheet_parts
        from mdprint.qt_gui.css_inspection import root_values

        foundation, engine = stylesheet_parts(job, style, geom)
        winners = root_values(foundation + engine, job)
        for name, value in computed.items():
            self.assertEqual(winners[name][0], value)
        self.assertEqual(winners["--my-custom"][0], "#abcdef")

    def test_settings_docs_include_group_column(self):
        from pathlib import Path

        import mdprint
        from mdprint import cli_support

        path = cli_support._write_settings_docs()
        text = Path(path).read_text(encoding="utf-8")
        self.assertIn("| Key | Label | Group | Kind | Default | Help |", text)
        self.assertIn("| `content.columns` | Text columns | Page & columns |", text)
        self.assertIn("| `content.code_bg` | Code background | Code |", text)
        self.assertTrue(Path(mdprint.__file__).is_file())


class RoleViewQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _infos(self):
        from mdprint.qt_gui.css_inspection import VariableInfo

        return [
            VariableInfo("--mdp-accent", "#1f3a5f", "Job settings", False, "Accent",
                         "content.accent_color", "colour", "ink", "primary accent colour",
                         ("--mdp-accent",)),
            VariableInfo("--mdp-margin-t", "12mm", "Job settings", False, "Margin (mm)",
                         "content.margin_mm", "mm", "page", "page margins",
                         ("--mdp-margin-t", "--mdp-margin-r", "--mdp-margin-b", "--mdp-margin-l")),
            VariableInfo("--mdp-para-gap", "1.25mm", "Style", False, "Paragraph spacing (mm)",
                         "content.para_gap_mm", "mm", "rhythm", "paragraph spacing",
                         ("--mdp-para-gap",)),
            VariableInfo("--mdp-heading-transform", "none", "Style", False, "Heading case",
                         "content.heading_transform", "enum", "headings", "heading case",
                         ("--mdp-heading-transform",)),
        ]

    def test_group_by_switches_source_group_and_role_views(self):
        from mdprint.qt_gui.css_components import EffectiveVariablesView

        view = EffectiveVariablesView()
        view.populate(self._infos())
        self.assertEqual(view.effective.rowCount(), 4)
        labels = [view.group_by.itemText(index) for index in range(view.group_by.count())]
        self.assertEqual(labels, ["Source", "Group", "Role"])
        self.assertIs(view.stack.currentWidget(), view.effective)

        view.group_by.setCurrentIndex(view.group_by.findData("group"))
        self.assertIs(view.stack.currentWidget(), view.tree)
        top = [view.tree.topLevelItem(index).text(0) for index in range(view.tree.topLevelItemCount())]
        self.assertEqual(top, ["Page & columns (1)", "Ink & paper (1)", "Rhythm (1)", "Headings (1)"])
        self.assertTrue(view.tree.topLevelItem(0).isExpanded())
        page_child = view.tree.topLevelItem(0).child(0)
        self.assertEqual(page_child.text(0), "--mdp-margin-t")
        self.assertEqual(page_child.text(3), "Job settings")

        view.group_by.setCurrentIndex(view.group_by.findData("role"))
        self.assertIs(view.stack.currentWidget(), view.role_table)
        self.assertEqual(view.role_table.rowCount(), len(tokens.REGISTRY.role_rows()))
        self.assertEqual(view.role_table.rowCount(), 138)
        labels = [view.role_table.item(row, 0).text() for row in range(view.role_table.rowCount())]
        self.assertIn("page margins", labels)
        self.assertIn("primary accent colour", labels)

        # Search works in every view without dropping settings permanently.
        view.search.setText("accent")
        view.filter_rows()
        accent_row = labels.index("primary accent colour")
        margin_row = labels.index("page margins")
        self.assertFalse(view.role_table.isRowHidden(accent_row))
        self.assertTrue(view.role_table.isRowHidden(margin_row))
        view.group_by.setCurrentIndex(view.group_by.findData("group"))
        self.assertFalse(view.tree.topLevelItem(1).isHidden())
        self.assertTrue(view.tree.topLevelItem(0).isHidden())
        view.search.clear()
        view.filter_rows()
        self.assertFalse(view.tree.topLevelItem(0).isHidden())
        self.assertFalse(view.role_table.isRowHidden(margin_row))

    def test_role_rows_show_typed_controls_and_also_sets_chips(self):
        from PySide6.QtWidgets import QLabel

        from mdprint.qt_gui.css_components import EffectiveVariablesView

        view = EffectiveVariablesView()
        view.populate(self._infos())
        view.group_by.setCurrentIndex(view.group_by.findData("role"))
        role_labels = [view.role_table.item(row, 0).text()
                       for row in range(view.role_table.rowCount())]

        accent = view.role_controls["content.accent_color"]
        self.assertIsNotNone(accent.line_edit)
        self.assertIsNotNone(accent.swatch)
        self.assertEqual(accent.line_edit.text(), "#1f3a5f")
        self.assertEqual(accent.swatch.accessibleName(), "primary accent colour colour swatch")

        margin_row = role_labels.index("page margins")
        chips = view.role_table.cellWidget(margin_row, 3)
        chip_texts = [label.text() for label in chips.findChildren(QLabel)]
        self.assertEqual(chip_texts, ["--mdp-margin-t", "--mdp-margin-r",
                                      "--mdp-margin-b", "--mdp-margin-l"])
        self.assertEqual(view.role_controls["content.margin_mm"].line_edit.text(), "12mm")

        transform = view.role_controls["content.heading_transform"]
        self.assertIsNotNone(transform.combo)
        self.assertEqual(transform.combo.currentText(), "none")

    def test_role_controls_validate_emit_and_skip_unchanged_values(self):
        from mdprint.qt_gui.css_components import EffectiveVariablesView

        view = EffectiveVariablesView()
        view.populate(self._infos())
        view.group_by.setCurrentIndex(view.group_by.findData("role"))
        seen = []
        view.override_requested.connect(lambda name, value: seen.append((name, value)))

        accent = view.role_controls["content.accent_color"]
        accent.line_edit.setText("teal")
        accent._commit()
        self.assertEqual(seen, [("--mdp-accent", "#008080")])
        accent.line_edit.setText("#008080")
        accent._commit()
        self.assertEqual(seen, [("--mdp-accent", "#008080")])

        accent.line_edit.setText("not-a-colour")
        accent._commit()
        self.assertTrue(accent.error)
        self.assertEqual(seen, [("--mdp-accent", "#008080")])

        margin = view.role_controls["content.margin_mm"]
        margin.line_edit.setText("3mm")
        margin._commit()
        self.assertEqual(seen[-1], ("--mdp-margin-t", "3mm"))
        margin.line_edit.setText("three mm")
        margin._commit()
        self.assertTrue(margin.error)

        transform = view.role_controls["content.heading_transform"]
        transform.combo.setCurrentIndex(transform.combo.findText("uppercase"))
        transform._commit()
        self.assertEqual(seen[-1], ("--mdp-heading-transform", "uppercase"))

    def test_variable_grid_groups_collapse_and_preserve_values(self):
        from mdprint.qt_gui.css_components import VariableGrid

        grid = VariableGrid({"ink": "#111111", "--mdp-accent": "#222222", "custom-property": "1"})
        self.assertEqual(grid.values(), {"ink": "#111111", "--mdp-accent": "#222222",
                                         "custom-property": "1"})
        grid.group_by.setCurrentIndex(grid.group_by.findData("group"))
        headers = [grid.table.item(row, 0).text() for row in range(grid.table.rowCount())
                   if grid.table.item(row, 0).data(256) and grid.table.item(row, 0).data(256)[0] == "header"]
        self.assertEqual(headers, ["▾ Ink & paper (2)", "▾ Custom overrides (1)"])
        grid._header_clicked(0, 0)
        self.assertTrue(grid.table.isRowHidden(1))
        self.assertTrue(grid.table.isRowHidden(2))
        self.assertEqual(grid.values(), {"ink": "#111111", "--mdp-accent": "#222222",
                                         "custom-property": "1"})
        grid.add("--mdp-code-bg", "#eeeeee")
        self.assertIn("--mdp-code-bg", grid.values())
        grid.group_by.setCurrentIndex(grid.group_by.findData("role"))
        role_headers = [grid.table.item(row, 0).text() for row in range(grid.table.rowCount())
                        if grid.table.item(row, 0).data(256) and grid.table.item(row, 0).data(256)[0] == "header"]
        self.assertTrue(any("primary accent colour" in header for header in role_headers))
        self.assertEqual(grid.values()["--mdp-code-bg"], "#eeeeee")


if __name__ == "__main__":
    unittest.main()
