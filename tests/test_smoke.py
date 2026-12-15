"""Starter smoke tests."""

from __future__ import annotations

import unittest

from package_name import hello


class SmokeTests(unittest.TestCase):
    def test_hello(self) -> None:
        self.assertEqual(hello("Brian"), "Hello, Brian!")


if __name__ == "__main__":
    unittest.main()
