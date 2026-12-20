"""The password limits are written in auth.py, in the Change password dialog's check and in its hint. They must not drift apart (AC-004.4)."""

import re
import unittest
from pathlib import Path

from pdf_podcast import auth

STATIC = Path(__file__).resolve().parent.parent / "src" / "pdf_podcast" / "static"


def function_body(source, name):
    start = source.index(f"function {name}(")
    open_at = source.index("{", source.index(")", start))
    depth = 0
    for at in range(open_at, len(source)):
        depth += {"{": 1, "}": -1}.get(source[at], 0)
        if depth == 0:
            return source[open_at + 1 : at]
    raise AssertionError(f"{name} never closes")


class PasswordLimitsMatchTheServer(unittest.TestCase):
    def setUp(self):
        self.js = (STATIC / "password.js").read_text()
        self.html = (STATIC / "index.html").read_text()

    def test_the_dialogs_check_uses_the_servers_minimum_and_maximum(self):
        found = re.search(r"const\s+PASSWORD_MIN\s*=\s*(\d+)\s*,\s*PASSWORD_MAX\s*=\s*(\d+)\s*;", self.js)
        self.assertIsNotNone(found, "password.js must declare PASSWORD_MIN and PASSWORD_MAX")
        self.assertEqual((int(found[1]), int(found[2])), (auth.MIN_LENGTH, auth.MAX_LENGTH))

    def test_the_hint_says_the_servers_minimum_and_maximum(self):
        hint = re.search(r'id="password-hint"[^>]*>\s*([\d,]+) to ([\d,]+) characters\.', self.html)
        self.assertIsNotNone(hint, "the Change password hint must read 'N to M characters.'")
        self.assertEqual((int(hint[1].replace(",", "")), int(hint[2].replace(",", ""))), (auth.MIN_LENGTH, auth.MAX_LENGTH))

    def test_the_check_and_its_message_use_only_the_constants(self):
        body = function_body(self.js, "passwordProblem")
        self.assertIn("PASSWORD_MIN", body)
        self.assertIn("PASSWORD_MAX", body)
        # array positions such as passwordFields[1] are fine; any other number would be a hand-written limit
        self.assertEqual(re.findall(r"(?<![\w\[])\d+", body), [], "passwordProblem() must not contain a number")

    def test_a_hand_written_limit_would_be_caught(self):
        body = function_body("function f(a) { if (a.length < 12) return [`must be 12 to 1,024`, fields[1]]; }", "f")
        self.assertEqual(re.findall(r"(?<![\w\[])\d+", body), ["12", "12", "1", "024"])

    def test_the_helper_finds_what_it_should(self):
        self.assertEqual(function_body("function f(a) { if (a) { return 1; } return 2; } x", "f").strip(), "if (a) { return 1; } return 2;")


if __name__ == "__main__":
    unittest.main()
