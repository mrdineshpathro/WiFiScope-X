import sqlite3
import tempfile
import unittest
from pathlib import Path

from wifiscope_x.database import Database, utc_now
from wifiscope_x.models import DeviceObservation


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "test.sqlite3")
        self.db.initialize()

    def tearDown(self):
        self.temp.cleanup()

    def test_migrations_and_private_permissions(self):
        with self.db.connect() as conn:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("devices", tables)
        self.assertIn("bandwidth_samples", tables)
        self.assertIn("domain_aggregate_statistics", tables)
        self.assertEqual(self.db.path.stat().st_mode & 0o777, 0o600)

    def test_custom_database_does_not_change_parent_directory_permissions(self):
        parent = Path(self.temp.name) / "shared"
        parent.mkdir(mode=0o755)
        parent.chmod(0o755)
        custom = Database(parent / "custom.sqlite3")
        custom.initialize()
        self.assertEqual(parent.stat().st_mode & 0o777, 0o755)

    def test_device_upsert_and_alias(self):
        now = utc_now()
        device = DeviceObservation(device_id="mac:aa:bb:cc:dd:ee:ff", mac="aa:bb:cc:dd:ee:ff",
                                   hostname="test-host", ipv4=["192.0.2.4"], interface="eth0",
                                   neighbor_state="REACHABLE", online=True, first_seen=now, last_seen=now)
        self.db.upsert_devices([device])
        self.db.set_alias(device.device_id, "Lab laptop")
        rows = self.db.list_devices()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["alias"], "Lab laptop")
        self.assertEqual(rows[0]["addresses"][0]["address"], "192.0.2.4")
        self.assertTrue(rows[0]["online"])
        self.assertTrue(rows[0]["flagged_unknown"])

    def test_counter_baseline_delta_and_reset(self):
        baseline = self.db.record_interface_sample("eth0", 1000, 500, 100.0)
        self.assertEqual(baseline["rx_delta_bytes"], 0)
        first = self.db.record_interface_sample("eth0", 1600, 900, 102.0)
        self.assertEqual(first["rx_delta_bytes"], 600)
        self.assertEqual(first["tx_delta_bytes"], 400)
        self.assertEqual(first["rx_bytes_per_second"], 300)
        reset = self.db.record_interface_sample("eth0", 50, 10, 104.0)
        self.assertEqual(reset["rx_delta_bytes"], 50)
        self.assertEqual(reset["tx_delta_bytes"], 10)
        self.assertEqual(reset["source"], "local_host_interface")
        self.assertEqual(len(self.db.latest_bandwidth()), 3)
        summary = self.db.usage_summary(100.0)
        self.assertEqual(summary["rx"], 650)
        self.assertEqual(summary["total"], 1_060)

    def test_backup_and_retention_purge(self):
        self.db.record_interface_sample("eth0", 10, 20, 100.0)
        backup_path = Path(self.temp.name) / "backup.sqlite3"
        self.assertEqual(self.db.backup(backup_path), backup_path)
        self.assertEqual(backup_path.stat().st_mode & 0o777, 0o600)
        with sqlite3.connect(backup_path) as backup:
            self.assertEqual(backup.execute("SELECT COUNT(*) FROM bandwidth_samples").fetchone()[0], 1)
        deleted = self.db.purge_before(101.0)
        self.assertEqual(deleted["bandwidth_samples"], 1)
        self.assertEqual(self.db.latest_bandwidth(), [])

    def test_aggregate_dns_has_no_device_identity(self):
        self.db.record_domain_aggregate(domain="www.youtube.com", occurred_at="2026-12-14T12:14:00+00:00",
                                        record_type="A", status="success", blocked=False, source="pihole_csv")
        rows = self.db.list_domains()
        self.assertEqual(rows[0]["category"], "video_streaming")
        self.assertEqual(rows[0]["request_count"], 1)
        self.assertEqual(rows[0]["record_types"], {"A": 1})
        with self.db.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM dns_events").fetchone()[0]
        self.assertEqual(count, 0)

    def test_simulated_device_observation_is_rejected_from_live_database(self):
        device = DeviceObservation(device_id="simulated:one", mac="02:00:00:00:00:01", source="simulated")
        with self.assertRaisesRegex(ValueError, "synthetic"):
            self.db.upsert_devices([device])
        self.assertEqual(self.db.list_devices(), [])

    def test_sql_parameters_and_simulated_source_are_distinct(self):
        self.db.record_interface_sample("eth0", 1, 1, 1.0)
        with self.db.connect() as conn:
            sources = {row[0] for row in conn.execute("SELECT DISTINCT source FROM bandwidth_samples")}
        self.assertEqual(sources, {"local_host_interface"})


if __name__ == "__main__":
    unittest.main()
