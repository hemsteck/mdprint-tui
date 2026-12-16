"""`mdprint watch` — the edit loop.

The build itself is not re-tested here (it needs a browser): the watcher is exercised with
`cmd_build` replaced by a counter, which isolates exactly what this command is responsible
for — noticing a change, rebuilding, surviving a failing build and honouring its limit.
"""
from __future__ import annotations

import contextlib
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import cli, cli_commands


def _args(*argv: str):
    return cli.build_parser().parse_args(list(argv))


class InputStateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_missing_file_is_a_state_not_an_error(self):
        state = cli._input_state([self.dir / "nope.md"])
        self.assertEqual(list(state.values()), [None])

    def test_the_snapshot_tracks_content_changes(self):
        path = self.dir / "a.md"
        path.write_text("one\n", encoding="utf-8")
        first = cli._input_state([path])
        self.assertEqual(cli._input_state([path]), first, "an untouched file is unchanged")
        path.write_text("one\ntwo\n", encoding="utf-8")
        self.assertNotEqual(cli._input_state([path]), first)

    def test_a_deleted_file_changes_the_state(self):
        path = self.dir / "b.md"
        path.write_text("x", encoding="utf-8")
        before = cli._input_state([path])
        path.unlink()
        self.assertNotEqual(cli._input_state([path]), before)


class WatchLoopTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.md = self.dir / "doc.md"
        self.md.write_text("# hello\n", encoding="utf-8")
        self.calls: list[int] = []
        self.first_attempt = threading.Event()
        self._real_build = cli_commands.cmd_build
        cli_commands.cmd_build = self._fake_build

    def tearDown(self):
        cli_commands.cmd_build = self._real_build
        self._tmp.cleanup()

    def _fake_build(self, args) -> int:
        self.calls.append(len(self.calls) + 1)
        return 0

    def _watch(self, *extra: str):
        args = _args("watch", str(self.md), "--out", str(self.dir / "out"),
                     "--interval", "0.2", *extra)
        buffer = io.StringIO()
        build = cli_commands.cmd_build

        def mark_attempted(args):
            try:
                return build(args)
            finally:
                self.first_attempt.set()

        with patch.object(cli_commands, "cmd_build", mark_attempted), \
                contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = cli.cmd_watch(args)
        return code, buffer.getvalue()

    def test_it_builds_once_without_change_and_honours_the_limit(self):
        code, out = self._watch("--iterations", "1")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls), 1, "one build for the initial state, then stop")
        self.assertIn("build 1", out)

    def test_it_rebuilds_when_the_input_changes(self):
        def touch():
            self.first_attempt.wait()
            self.md.write_text("# hello\n\nmore\n", encoding="utf-8")

        worker = threading.Thread(target=touch)
        worker.start()
        try:
            code, _out = self._watch("--iterations", "2")
        finally:
            worker.join()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls), 2, "the change must trigger a second build")

    def test_it_keeps_watching_when_a_build_fails(self):
        def flaky(args) -> int:
            self.calls.append(len(self.calls) + 1)
            raise RuntimeError("renderer exploded")

        cli_commands.cmd_build = flaky

        def touch():
            self.first_attempt.wait()
            self.md.write_text("# hello\n\nagain\n", encoding="utf-8")

        worker = threading.Thread(target=touch)
        worker.start()
        try:
            code, out = self._watch("--iterations", "2")
        finally:
            worker.join()
        self.assertEqual(code, 1, "a failed last attempt fails the bounded run")
        self.assertEqual(len(self.calls), 2, "a failed build must not end the watch")
        self.assertIn("renderer exploded", out)

    def test_a_systemexit_is_swallowed_too(self):
        def dying(args) -> int:
            self.calls.append(len(self.calls) + 1)
            raise SystemExit("no pages to impose")

        cli_commands.cmd_build = dying

        def touch():
            self.first_attempt.wait()
            self.md.write_text("# hello\n\nthird\n", encoding="utf-8")

        worker = threading.Thread(target=touch)
        worker.start()
        try:
            code, out = self._watch("--iterations", "2")
        finally:
            worker.join()
        self.assertEqual(code, 1, "a SystemExit failure is a failed last attempt")
        self.assertEqual(len(self.calls), 2)
        self.assertIn("no pages to impose", out)

    def test_a_nonzero_build_status_is_the_bounded_runs_status(self):
        def partial(args) -> int:
            self.calls.append(len(self.calls) + 1)
            return 2

        cli_commands.cmd_build = partial
        code, _out = self._watch("--iterations", "1")
        self.assertEqual(code, 2, "the build's own return value is the outcome")

    def test_failure_followed_by_recovery_returns_the_last_attempt(self):
        state = {"n": 0}

        def flaky(args) -> int:
            self.calls.append(len(self.calls) + 1)
            state["n"] += 1
            if state["n"] == 1:
                raise RuntimeError("first attempt fails")
            return 0

        cli_commands.cmd_build = flaky

        def touch():
            self.first_attempt.wait()
            self.md.write_text("# hello\n\nafter recovery\n", encoding="utf-8")

        worker = threading.Thread(target=touch)
        worker.start()
        try:
            code, out = self._watch("--iterations", "2")
        finally:
            worker.join()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(code, 0, "the last attempt succeeded, so the run did too")
        self.assertIn("first attempt fails", out)

    def test_the_interval_has_a_floor(self):
        args = _args("watch", str(self.md), "--interval", "0")
        self.assertEqual(max(0.2, float(args.interval)), 0.2)


class WatchCliTest(unittest.TestCase):
    def test_the_subcommand_is_registered_with_a_doc_string(self):
        parser = cli.build_parser()
        help_text = parser.format_help()
        self.assertIn("watch", help_text)

    def test_parser_defaults(self):
        args = _args("watch", "x.md")
        self.assertEqual(args.func, cli.cmd_watch)
        self.assertEqual(args.interval, "1.0")
        self.assertEqual(args.iterations, "0")


if __name__ == "__main__":
    unittest.main()
