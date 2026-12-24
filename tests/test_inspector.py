"""Style-system Idea 2: data-mdp-role, role-preferring proof_selector and Inspector dock."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from mdprint import geometry, presets, proof_inspection
from mdprint.block_layout import Blocks
from mdprint.measure import Element
from mdprint.proof_inspection import (
    ROLE_BY_TAG,
    annotate_roles,
    element_details,
    element_payload,
    element_role,
    role_for_node,
    role_for_tag,
)
from mdprint.styles import get_style


class RoleAnnotationTest(unittest.TestCase):
    def test_tags_map_to_stable_roles(self):
        self.assertEqual(ROLE_BY_TAG["h1"], "heading")
        self.assertEqual(ROLE_BY_TAG["p"], "paragraph")
        self.assertEqual(ROLE_BY_TAG["ul"], "list")
        self.assertEqual(ROLE_BY_TAG["blockquote"], "quote")
        self.assertEqual(ROLE_BY_TAG["aside"], "callout")
        self.assertEqual(ROLE_BY_TAG["pre"], "code")
        self.assertEqual(ROLE_BY_TAG["table"], "table")
        self.assertEqual(ROLE_BY_TAG["figure"], "figure")
        self.assertEqual(ROLE_BY_TAG["td"], "table-cell")
        self.assertEqual(ROLE_BY_TAG["img"], "image")
        self.assertEqual(role_for_tag("h3"), "heading")
        self.assertEqual(role_for_tag("span"), "")

    def test_annotate_roles_adds_attrs_once_and_preserves_existing(self):
        markup = (
            '<main><h1>Title</h1><p class="lede">Text</p>'
            '<ul><li>one</li></ul><blockquote><p>Q</p></blockquote>'
            '<pre><code>x</code></pre><table><tr><td>A</td></tr></table>'
            '<figure><img src="a.png"></figure>'
            '<p data-mdp-role="custom">kept</p></main>'
        )
        result = annotate_roles(markup)
        self.assertIn('<h1 data-mdp-role="heading">Title</h1>', result)
        self.assertIn('<p data-mdp-role="paragraph" class="lede">Text</p>', result)
        self.assertIn('<ul data-mdp-role="list">', result)
        self.assertIn('<blockquote data-mdp-role="quote">', result)
        self.assertIn('<pre data-mdp-role="code">', result)
        self.assertIn('<table data-mdp-role="table">', result)
        self.assertIn('<td data-mdp-role="table-cell">A</td>', result)
        self.assertIn('<figure data-mdp-role="figure">', result)
        self.assertIn('<img data-mdp-role="image" src="a.png">', result)
        self.assertEqual(result.count('data-mdp-role="custom"'), 1)
        self.assertNotIn('data-mdp-role="paragraph" data-mdp-role', result)
        self.assertEqual(annotate_roles(result), result)

    def test_block_layout_sets_role_beside_block_key(self):
        heading = Element("h2", {}, ["Heading"])
        para = Element("p", {}, ["Body"])
        table = Element("table", {}, [Element("tr", {}, [Element("td", {}, ["x"])])])
        figure = Element("figure", {}, [Element("img", {"src": "a.png"})])
        blocks = Blocks()
        items = list(blocks.collect([heading, para, table, figure]))
        by_tag = {node.tag: (block, node) for node, block in items}
        for tag, role in (("h2", "heading"), ("p", "paragraph"), ("table", "table"),
                          ("figure", "figure")):
            block, node = by_tag[tag]
            with self.subTest(tag=tag):
                self.assertEqual(block.role, role)
                self.assertEqual(node.attrs["data-mdp-role"], role)
                self.assertIn("data-mdp-block", node.attrs)
        self.assertEqual(role_for_node(Element("blockquote", {})), "quote")
        self.assertEqual(role_for_node(Element("aside", {})), "callout")

    def test_mdrender_marks_every_block_family_and_pdf_has_no_attrs(self):
        from mdprint import mdrender, presets
        from mdprint.block_layout import system_font  # noqa: F401

        job = presets.default_job()
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        source = (
            "# Title\n\nPara\n\n- item\n\n> quote\n\n```text\ncode\n```\n\n"
            "| A | B |\n|---|---|\n| 1 | 2 |\n\n![Cap](img.png)\n"
        )
        markup, _body, _stats = mdrender.build_html(source, geom, style, job, 9.0)
        for fragment in ('<h1 data-mdp-role="heading"', '<p data-mdp-role="paragraph"',
                         '<ul data-mdp-role="list"', '<blockquote data-mdp-role="quote"',
                         '<pre data-mdp-role="code"', '<table data-mdp-role="table"'):
            self.assertIn(fragment, markup)
        html = mdrender.html_document(markup, "body{}")
        # Renderer-only attributes never become visible document text.
        text_only = __import__("re").sub(r"<[^>]+>", "", html)
        self.assertNotIn("data-mdp-role", text_only)
        self.assertNotIn("data-mdp-block", text_only)

    def test_element_role_for_pdf_and_table_cells(self):
        text = SimpleNamespace(table_cell=None, description="PDF text · Serif · 10 pt\nHello")
        image = SimpleNamespace(table_cell=None, description="PDF image · 10 × 20 px")
        cell = SimpleNamespace(table_cell=object(), description="")
        self.assertEqual(element_role(text), "text")
        self.assertEqual(element_role(image), "image")
        self.assertEqual(element_role(cell), "table-cell")
        details = element_details(text)
        self.assertEqual(details["role"], "text")


class RoleProofSelectorTest(unittest.TestCase):
    @unittest.skipUnless(__import__("importlib").util.find_spec("cssselect2"), "requires CSS deps")
    def test_proof_selector_prefers_role_and_block_key(self):
        from mdprint.qt_gui.css_inspection import proof_selector

        document = SimpleNamespace(table_cells=[])
        html = ('<main><p data-mdp-role="paragraph" data-mdp-block="para-abc-1">'
                'Unique proof text</p></main>')
        element = SimpleNamespace(table_cell=None, description="PDF text\nUnique proof text")
        selector = proof_selector(document, html, element)
        self.assertEqual(selector, 'p[data-mdp-role="paragraph"][data-mdp-block="para-abc-1"]')
        # Block key only (no role) still works.
        html2 = '<main><p data-mdp-block="para-abc-1">Unique proof text</p></main>'
        self.assertEqual(proof_selector(document, html2, element),
                         'p[data-mdp-block="para-abc-1"]')
        # Today's fallback still applies when no block attribution exists.
        self.assertEqual(proof_selector(document, "<main><p>Unique proof text</p></main>", element),
                         "main > p:nth-of-type(1)")


class InspectorDockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _payload(self):
        job = presets.default_job()
        style = get_style(job.css.style_id or None)
        geom = geometry.resolve(job, style)
        element = SimpleNamespace(
            table_cell=None, description="PDF text · Serif · 10.5 pt · #111111\nBody text",
            box=SimpleNamespace(x0=10, y0=20, width=100, height=12))
        return element_payload(job, element, style=style, geom=geom,
                               selector='p[data-mdp-role="paragraph"][data-mdp-block="para-1"]',
                               block_key="para-1",
                               rules=["line 4 · p → color: #111; font-size: 10pt"])

    def test_dock_renders_element_tokens_rules_and_copies_selector(self):
        from mdprint.qt_gui.inspector_dock import InspectorDock

        dock = InspectorDock()
        payload = self._payload()
        dock.show_element(payload)
        text = dock.element_text.toPlainText()
        self.assertIn("text", text)
        self.assertIn("Block key · para-1", text)
        self.assertIn('Selector · p[data-mdp-role="paragraph"][data-mdp-block="para-1"]', text)
        self.assertIn("Box · x 10.0 pt", text)
        self.assertEqual(dock.tokens.rowCount(), len(payload["tokens"]))
        self.assertGreater(dock.tokens.rowCount(), 100)
        self.assertEqual(dock.rules.count(), 1)
        self.assertIn("color: #111", dock.rules.item(0).text())
        dock.copy_selector()
        from PySide6.QtWidgets import QApplication
        self.assertEqual(QApplication.clipboard().text(),
                         'p[data-mdp-role="paragraph"][data-mdp-block="para-1"]')
        self.assertIn("Copied selector", dock.message.text())
        self.assertEqual(dock.copy_selector_button.accessibleName(), "Copy role selector")
        self.assertEqual(dock.element_text.accessibleName(), "Inspected element details")
        self.assertEqual(dock.tokens.accessibleName(), "Tokens in effect")
        self.assertEqual(dock.rules.accessibleName(), "Matched CSS rules")

    def test_dock_override_validates_emits_and_active_buttons(self):
        from mdprint.qt_gui.inspector_dock import InspectorDock

        dock = InspectorDock()
        dock.show_element(self._payload())
        self.assertIn("--mdp-accent", dock.override_edits)
        seen = []
        dock.override_requested.connect(lambda name, value: seen.append((name, value)))
        accent = dock.override_edits["--mdp-accent"]
        accent.setText("teal")
        dock._commit("--mdp-accent", accent)
        self.assertEqual(seen, [("--mdp-accent", "#008080")])
        self.assertEqual(accent.text(), "#008080")
        accent.setText("not-a-colour")
        dock._commit("--mdp-accent", accent)
        self.assertEqual(len(seen), 1)
        self.assertTrue(dock.message.text())
        self.assertTrue(accent.styleSheet())
        explanations, sizings = [], []
        dock.explain_requested.connect(lambda: explanations.append(True))
        dock.sizing_requested.connect(lambda: sizings.append(True))
        dock.explain_button.click()
        dock.sizing_button.click()
        self.assertEqual((explanations, sizings), ([True], [True]))
        dock.clear()
        self.assertEqual(dock.tokens.rowCount(), 0)
        self.assertEqual(dock.rules.count(), 0)
        self.assertEqual(dock.selector, "")
        self.assertEqual(role_for_node(Element("p", {"data-mdp-role": "custom"}), "paragraph"),
                         "custom")


if __name__ == "__main__":
    unittest.main()
