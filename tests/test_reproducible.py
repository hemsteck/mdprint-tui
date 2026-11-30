"""Byte-reproducible output: fixed dates and a content-derived trailer /ID.

Two identical builds differ only in the PDF timestamps and the trailer ``/ID`` (measured:
118 bytes, all inside the two ``/ID`` entries).  With ``MDPRINT_REPRODUCIBLE=1`` (or
``SOURCE_DATE_EPOCH``) both are made deterministic, which is what makes output hashable
in CI or diffable between runs.
"""
from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as fitz

from mdprint import pdfops
from mdprint.paper import PT_PER_MM

_ID_RE = re.compile(rb"/ID\s*\[\s*<([0-9A-Fa-f]*)>\s*<([0-9A-Fa-f]*)>\s*\]")


def _small_pdf(path: Path, label: str = "x") -> Path:
    doc = fitz.open()
    page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
    page.insert_text((60, 80), label)
    doc.save(path)
    doc.close()
    return path


class EnvSwitchTest(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        self.addCleanup(self._env.stop)
        for key in ("MDPRINT_REPRODUCIBLE", "SOURCE_DATE_EPOCH"):
            os.environ.pop(key, None)

    def test_off_by_default(self):
        self.assertFalse(pdfops.reproducible())
        self.assertEqual(pdfops.fixed_dates(), {})

    def test_flag_on(self):
        os.environ["MDPRINT_REPRODUCIBLE"] = "1"
        self.assertTrue(pdfops.reproducible())
        self.assertEqual(pdfops.fixed_dates()["creationDate"], pdfops.REPRO_DATE)

    def test_source_date_epoch(self):
        os.environ["SOURCE_DATE_EPOCH"] = "1700000000"
        self.assertTrue(pdfops.reproducible())
        self.assertEqual(pdfops.fixed_dates()["modDate"], "D:20231114221320Z")

    def test_garbage_epoch_does_not_switch_it_on(self):
        os.environ["SOURCE_DATE_EPOCH"] = "yesterday"
        self.assertFalse(pdfops.reproducible())


class NormaliseIdsTest(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"MDPRINT_REPRODUCIBLE": "1"})
        self._env.start()
        self.addCleanup(self._env.stop)
        os.environ.pop("SOURCE_DATE_EPOCH", None)

    def test_two_runs_of_the_same_document_become_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = _small_pdf(Path(tmp) / "a.pdf")
            b = _small_pdf(Path(tmp) / "b.pdf")
            self.assertNotEqual(a.read_bytes(), b.read_bytes(), "MuPDF must randomise /ID")
            pdfops.normalise_ids(a)
            pdfops.normalise_ids(b)
            self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_rewrite_keeps_the_file_size_and_validity(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = _small_pdf(Path(tmp) / "c.pdf")
            self.assertRegex(pdf.read_bytes(), rb"/ID\s*\[",
                             "MuPDF wrote no /ID for this file to normalise")
            before_ids = _ID_RE.findall(pdf.read_bytes())
            before_len = len(pdf.read_bytes())
            pdfops.normalise_ids(pdf)
            self.assertNotEqual(before_ids, _ID_RE.findall(pdf.read_bytes()),
                                "the trailer /ID was not rewritten")
            self.assertEqual(len(pdf.read_bytes()), before_len,
                             "the /ID rewrite must not shift any xref offset")
            doc = fitz.open(pdf)
            try:
                self.assertEqual(doc.page_count, 1)
                self.assertEqual(doc[0].get_text().strip(), "x")
            finally:
                doc.close()

    def test_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = _small_pdf(Path(tmp) / "d.pdf")
            self.assertTrue(pdfops.normalise_ids(pdf))
            self.assertFalse(pdfops.normalise_ids(pdf), "a second pass has nothing to do")

    def test_off_leaves_the_file_alone(self):
        with mock.patch.dict(os.environ, {"MDPRINT_REPRODUCIBLE": "0"}):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = _small_pdf(Path(tmp) / "e.pdf")
                before = pdf.read_bytes()
                self.assertFalse(pdfops.normalise_ids(pdf))
                self.assertEqual(pdf.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
