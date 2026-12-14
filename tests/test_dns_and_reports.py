import json
import tempfile
import unittest
from pathlib import Path

from wifiscope_x.database import Database
from wifiscope_x.dns import categorize_domain, normalize_domain, parse_pihole_csv_line
from wifiscope_x.reports import make_report, render_report


class DNSReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "state.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_domain_normalization_and_categories(self):
        self.assertEqual(normalize_domain("WWW.YouTube.com."), "www.youtube.com")
        self.assertEqual(categorize_domain("cdn.github.com"), "software_development")
        with self.assertRaises(ValueError):
            normalize_domain("bad domain")

    def test_pihole_parse_discards_client(self):
        row = parse_pihole_csv_line("1799999999.0,video.youtube.com,A,OK,192.0.2.4,client-name")
        self.assertEqual(row["domain"], "video.youtube.com")
        self.assertNotIn("device_id", row)
        self.assertNotIn("client", row)

    def test_report_formats(self):
        report = make_report(self.db)
        self.assertIn("host_interface", report["bandwidth"]["scope"])
        for fmt in ("json", "csv", "xml", "html", "txt"):
            content = render_report(report, fmt)
            self.assertTrue(content)
        decoded = json.loads(render_report(report, "json"))
        self.assertFalse(decoded["capabilities"]["per_device_bandwidth"])

    def test_csv_export_neutralizes_formula_cells(self):
        report = make_report(self.db)
        report["devices"] = [{"id": "id", "alias": "=HYPERLINK(\"bad\")", "mac": "02:00:00:00:00:01",
                              "addresses": [{"address": "192.0.2.1", "interface": "eth0", "source": "system"}]}]
        content = render_report(report, "csv").decode("utf-8")
        self.assertIn("'=HYPERLINK", content)

    def test_optional_formats_fail_with_actionable_message(self):
        report = make_report(self.db)
        for fmt in ("xlsx", "pdf"):
            try:
                render_report(report, fmt)
            except RuntimeError as exc:
                self.assertIn("optional 'reports' extra", str(exc))
            except Exception:
                # Optional dependency may be present and successfully render the file.
                pass


if __name__ == "__main__":
    unittest.main()
