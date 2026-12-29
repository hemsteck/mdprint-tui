"""Shared helpers for the consolidated behaviour suites."""
from __future__ import annotations

import unittest


def expose(namespace: dict, classes) -> None:
    """Expose loader-defined TestCase classes at module level with stable test IDs."""
    for cls in classes:
        cls.__module__ = namespace["__name__"]
        cls.__qualname__ = cls.__name__
        namespace[cls.__name__] = cls


def walk_tests(suite):
    """Yield individual test cases from a nested unittest suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from walk_tests(item)
        else:
            yield item
