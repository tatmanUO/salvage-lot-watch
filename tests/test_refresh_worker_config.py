import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from refresh_worker import feed_url, original_url


class RefreshWorkerConfigTests(unittest.TestCase):
    def test_standard_feed_needs_no_exporter(self):
        with patch.dict(os.environ, {"COPART_EXPORTER_PATH": ""}), patch(
            "refresh_worker.original_url"
        ) as legacy:
            self.assertEqual(
                feed_url(), "https://inventory.copart.io/FTPLSTDM/salesdata.cgi"
            )
            legacy.assert_not_called()

    def test_explicit_legacy_exporter_still_works(self):
        with tempfile.TemporaryDirectory() as directory:
            exporter = Path(directory) / "copart.py"
            url = "https://inventory.copart.io/legacy-feed"
            exporter.write_text(
                f"SALES_DATA_URL = {url!r}\nraise RuntimeError('do not execute')\n"
            )
            self.assertEqual(original_url(exporter), url)
            with patch.dict(os.environ, {"COPART_EXPORTER_PATH": str(exporter)}):
                self.assertEqual(feed_url(), url)
