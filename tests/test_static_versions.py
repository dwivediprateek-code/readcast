"""Pages name their scripts and styles with a version, so a cache that holds files for hours (Cloudflare does)
can never pair a new page with an old script."""

import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from pdf_podcast import media
from tests.auth_helpers import ServerCase

ASSET = re.compile(r'(?:src|href)="(/static/[^"]+\.(?:js|css))([^"]*)"')


class StaticVersionTests(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def versions(self, page):
        found = ASSET.findall(page)
        self.assertGreaterEqual(len(found), 3, page[:300])
        return found

    def test_every_script_and_style_in_both_pages_carries_a_version(self):
        for name, page in (("sign-in", self.client.get("/").text()), ("app", (self.client.sign_in(), self.client.get("/").text())[1])):
            for path, query in self.versions(page):
                self.assertRegex(query, r"^\?v=[0-9a-f]{8,}$", f"{name}: {path}")
            self.assertNotIn("{{", page)

    def test_the_version_changes_when_a_file_changes_and_the_file_still_loads(self):
        before = self.versions(self.client.get("/").text())
        asset = media.STATIC / "tokens.css"
        stat = asset.stat()
        try:
            os.utime(asset, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
            after = self.versions(self.client.get("/").text())
        finally:
            os.utime(asset, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.assertNotEqual(before, after)
        path, query = before[0]
        self.assertEqual(self.client.get(path + query).status, 200)


if __name__ == "__main__":
    unittest.main()
