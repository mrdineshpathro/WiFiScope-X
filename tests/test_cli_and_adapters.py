import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from wifiscope_x.cli import main
from wifiscope_x.routers import SimulatedRouterAdapter


class CliAdapterTests(unittest.TestCase):
    def test_status_json_command(self):
        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--database", str(Path(directory) / "test.db"), "status", "--json"])
        self.assertEqual(code, 0)
        self.assertIn('"network"', output.getvalue())
        self.assertIn('"data_scope"', output.getvalue())

    def test_pihole_import_discards_client_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queries.csv"
            path.write_text("1799999999.0,video.youtube.com,A,OK,192.0.2.44,private-client\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--database", str(Path(directory) / "test.db"), "domains", "--aggregate",
                             "--import-pihole-csv", str(path), "--json"])
        self.assertEqual(code, 0)
        self.assertIn("video.youtube.com", output.getvalue())
        self.assertNotIn("private-client", output.getvalue())
        self.assertNotIn("192.0.2.44", output.getvalue())

    def test_db_backup_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            backup_path = Path(directory) / "backup.db"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--database", str(db_path), "db", "init"]), 0)
                self.assertEqual(main(["--database", str(db_path), "db", "backup", str(backup_path), "--json"]), 0)
            self.assertTrue(backup_path.exists())

    def test_simulator_labels_every_record_synthetic(self):
        adapter = SimulatedRouterAdapter()
        self.assertTrue(adapter.capabilities().per_device_counters)
        self.assertTrue(all(item.source == "simulated" for item in adapter.fetch_counters()))

    def test_remote_dashboard_needs_token(self):
        from wifiscope_x.web.server import create_server
        with self.assertRaises(ValueError):
            create_server("0.0.0.0", 0, token=None)


if __name__ == "__main__":
    unittest.main()
