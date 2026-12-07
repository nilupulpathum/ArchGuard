"""Server entry-point tests that do not start the transport loop."""

import contextlib
import importlib.util
import io
import sys
import unittest
from unittest.mock import patch

from archguard_mcp.server import INSTALL_HINT, main


class ServerEntryTests(unittest.TestCase):
    def test_help_works_without_starting_the_server(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            main(["--help"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("archguard-mcp", out.getvalue())

    def test_missing_sdk_prints_hint_and_exits_2(self):
        err = io.StringIO()
        with patch.dict(sys.modules, {"mcp": None}), contextlib.redirect_stderr(err):
            code = main([])
        self.assertEqual(code, 2)
        self.assertIn(INSTALL_HINT, err.getvalue())

    @unittest.skipIf(
        importlib.util.find_spec("mcp") is None, "optional MCP SDK is not installed"
    )
    def test_invalid_allow_root_exits_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = main(["--allow-root", "definitely-not-a-directory"])
        self.assertEqual(code, 2)
        self.assertIn("invalid --allow-root", err.getvalue())


if __name__ == "__main__":
    unittest.main()
