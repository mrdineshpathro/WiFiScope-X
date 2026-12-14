from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from wifiscope_x.models import DeviceObservation
from wifiscope_x.v2.app import create_app
from wifiscope_x.v2.auth import _hash_password, _verify_password
from wifiscope_x.v2.config import Settings
from wifiscope_x.v2.database import Database
from wifiscope_x.v2.models import DomainAggregate, NetworkAlert, User
from wifiscope_x.v2.services import create_alert_rule, sample_host_counters, upsert_observations


class V2ApplicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "wifiscope-v2.sqlite3"
        self.settings = Settings(_env_file=None, database_url=f"sqlite:///{path}",
                                  sample_interval_seconds=60, inventory_interval_seconds=3600)
        self.app = create_app(self.settings)
        self.client = TestClient(self.app, client=("127.0.0.1", 43210))
        self.client.__enter__()
        self.admin = None

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.temp.cleanup()

    def setup_admin(self) -> dict:
        response = self.client.post("/api/auth/setup", json={
            "username": "admin", "display_name": "Local Administrator",
            "password": "correct-horse-battery-staple-2026",
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.admin = response.json()["user"]
        return self.admin

    def test_first_run_auth_and_browser_shell(self) -> None:
        root = self.client.get("/")
        self.assertEqual(root.status_code, 200)
        self.assertIn(b"WiFiScope X", root.content)
        self.assertEqual(self.client.get("/api/health").json()["version"], "3.0.0")
        self.assertEqual(self.client.get("/api/v3/health").json()["version"], "3.0.0")
        self.assertTrue(self.client.get("/api/auth/status").json()["setup_required"])
        self.assertTrue(self.client.get("/api/v3/auth/status").json()["setup_required"])
        self.assertEqual(self.client.get("/api/overview").status_code, 401)
        self.assertEqual(self.client.get("/api/openapi.json").status_code, 401)
        setup = self.client.post("/api/auth/setup", json={
            "username": "admin", "display_name": "Local Administrator",
            "password": "correct-horse-battery-staple-2026",
        })
        self.assertEqual(setup.status_code, 201, setup.text)
        cookie = self.client.cookies.get("wifiscope_session")
        self.assertTrue(cookie)
        self.assertIn("HttpOnly", setup.headers["set-cookie"])
        self.assertIn("SameSite=strict", setup.headers["set-cookie"])
        self.assertEqual(self.client.get("/api/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/routers/capabilities").json()["available"], False)
        second = self.client.post("/api/auth/setup", json={
            "username": "second", "display_name": "Second", "password": "another-long-passphrase-2026",
        })
        self.assertEqual(second.status_code, 409)

    def test_display_timezone_configuration_requires_an_iana_name(self) -> None:
        self.assertEqual(Settings(_env_file=None, timezone="UTC").timezone, "UTC")
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, timezone="Invalid/Timezone")

    def test_v3_routes_persist_dashboard_layout_and_timezone(self) -> None:
        self.setup_admin()
        self.assertEqual(self.client.get("/api/v3/overview").json()["display_timezone"], "Asia/Kolkata")
        initial = self.client.get("/api/v3/dashboard/preferences")
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertEqual(initial.json()["widgets"], ["interfaces", "neighbors", "gateway", "alerts"])

        saved = self.client.put("/api/v3/dashboard/preferences", json={
            "widgets": ["alerts", "interfaces"],
        })
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["widgets"], ["alerts", "interfaces"])
        self.assertEqual(self.client.get("/api/dashboard/preferences").json()["widgets"], ["alerts", "interfaces"])
        self.assertEqual(self.client.put("/api/v3/dashboard/preferences", json={
            "widgets": ["alerts", "alerts"],
        }).status_code, 422)

        admin_token = self.client.cookies.get("wifiscope_session")
        self.assertTrue(admin_token)
        created = self.client.post("/api/auth/users", json={
            "username": "reader", "display_name": "Read Only", "role": "viewer",
            "password": "viewer-long-passphrase-2026",
        })
        self.assertEqual(created.status_code, 201, created.text)
        self.client.cookies.clear()
        self.assertEqual(self.client.post("/api/v3/auth/login", json={
            "username": "reader", "password": "viewer-long-passphrase-2026",
        }).status_code, 200)
        self.assertEqual(self.client.get("/api/v3/dashboard/preferences").json()["widgets"],
                         ["interfaces", "neighbors", "gateway", "alerts"])
        self.assertEqual(self.client.patch("/api/v3/settings/timezone", json={"timezone": "UTC"}).status_code, 403)
        admin_preferences = self.client.get("/api/v3/dashboard/preferences", headers={
            "Authorization": f"Bearer {admin_token}",
        })
        self.assertEqual(admin_preferences.json()["widgets"], ["alerts", "interfaces"])

        timezone_update = self.client.patch("/api/v3/settings/timezone", json={"timezone": "UTC"},
                                            headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(timezone_update.status_code, 200, timezone_update.text)
        self.assertEqual(timezone_update.json()["timezone"], "UTC")
        self.assertEqual(self.client.get("/api/v3/settings").json()["timezone"], "UTC")
        self.assertEqual(self.client.get("/api/overview").json()["display_timezone"], "UTC")
        self.assertEqual(self.client.patch("/api/v3/settings/timezone", json={
            "timezone": "Invalid/Timezone",
        }, headers={"Authorization": f"Bearer {admin_token}"}).status_code, 422)

    def test_pwa_shell_assets_are_served_without_caching_api_data(self) -> None:
        manifest = self.client.get("/manifest.webmanifest")
        self.assertEqual(manifest.status_code, 200, manifest.text)
        self.assertEqual(manifest.json()["short_name"], "WiFiScope X")
        icon = self.client.get("/wifiscope-icon.svg")
        self.assertEqual(icon.status_code, 200)
        worker = self.client.get("/sw.js")
        self.assertEqual(worker.status_code, 200)
        self.assertIn("url.pathname.startsWith(API_PREFIX)", worker.text)
        self.assertIn("request.mode === 'navigate'", worker.text)

    def test_setup_is_loopback_only_and_mutations_check_origin(self) -> None:
        remote = TestClient(self.app, client=("192.0.2.45", 40222))
        try:
            blocked = remote.post("/api/auth/setup", json={
                "username": "admin", "display_name": "Admin",
                "password": "correct-horse-battery-staple-2026",
            })
            self.assertEqual(blocked.status_code, 403)
        finally:
            remote.close()
        blocked_origin = self.client.post("/api/auth/setup", headers={"Origin": "https://attacker.example"}, json={
            "username": "admin", "display_name": "Admin",
            "password": "correct-horse-battery-staple-2026",
        })
        self.assertEqual(blocked_origin.status_code, 403)

    def test_viewer_role_is_read_only_and_admin_can_manage_accounts(self) -> None:
        self.setup_admin()
        created = self.client.post("/api/auth/users", json={
            "username": "reader", "display_name": "Read Only", "role": "viewer",
            "password": "viewer-long-passphrase-2026",
        })
        self.assertEqual(created.status_code, 201, created.text)
        viewer_id = created.json()["user"]["id"]
        self.assertEqual(self.client.get("/api/auth/users").status_code, 200)
        admin_cookie = self.client.cookies.get("wifiscope_session")
        self.client.cookies.clear()
        login = self.client.post("/api/auth/login", json={
            "username": "reader", "password": "viewer-long-passphrase-2026",
        })
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(self.client.get("/api/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/auth/users").status_code, 403)
        self.assertEqual(self.client.patch("/api/settings/monitoring", json={"sample_interval_seconds": 4}).status_code, 403)
        viewer_cookie = self.client.cookies.get("wifiscope_session")
        self.assertNotEqual(viewer_cookie, admin_cookie)
        update = self.client.patch(f"/api/auth/users/{viewer_id}", json={"active": False},
                                   headers={"Authorization": f"Bearer {admin_cookie}"})
        self.assertEqual(update.status_code, 200, update.text)
        self.assertFalse(update.json()["user"]["active"])

    def test_alias_new_device_rule_and_synthetic_isolation(self) -> None:
        self.setup_admin()
        created_rule = self.client.post("/api/alerts/rules", json={"name": "New neighbors", "kind": "new_device"})
        self.assertEqual(created_rule.status_code, 201, created_rule.text)
        device_id = "mac:02:aa:bb:cc:dd:ee"
        observed_at = datetime.now(timezone.utc).isoformat()
        observation = DeviceObservation(
            device_id=device_id, mac="02:aa:bb:cc:dd:ee", hostname="lab-host",
            ipv4=["192.0.2.44"], interface="eth0", connection_type="ethernet",
            neighbor_state="REACHABLE", online=True, source="test_fixture",
            first_seen=observed_at, last_seen=observed_at,
        )
        db = self.app.state.database.session()
        try:
            counts = upsert_observations(db, [observation])
            self.assertEqual(counts["inserted"], 1)
            synthetic = DeviceObservation(device_id="synthetic:one", source="simulated")
            with self.assertRaises(ValueError):
                upsert_observations(db, [synthetic])
        finally:
            db.close()
        alerts = self.client.get("/api/alerts").json()
        self.assertEqual(len(alerts["items"]), 1)
        self.assertEqual(alerts["items"][0]["kind"], "new_device")
        alias = self.client.patch(f"/api/devices/{quote(device_id, safe='')}", json={"alias": "Workstation"})
        self.assertEqual(alias.status_code, 200, alias.text)
        self.assertEqual(alias.json()["device"]["alias"], "Workstation")
        detail = self.client.get(f"/api/devices/{quote(device_id, safe='')}")
        self.assertEqual(detail.status_code, 200)
        self.assertFalse(detail.json()["topology"]["available"])

    def test_pihole_import_discards_client_columns(self) -> None:
        self.setup_admin()
        timestamp = datetime.now(timezone.utc).timestamp()
        csv_data = f"timestamp,query,type,status,client\n{timestamp},example.org,A,OK,192.0.2.99\n"
        response = self.client.post("/api/dns/import-pihole", files={
            "file": ("queries.csv", csv_data.encode(), "text/csv"),
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["imported_rows"], 1)
        result = self.client.get("/api/dns").json()
        self.assertEqual(result["scope"], "aggregate-only")
        self.assertEqual(result["items"][0]["domain"], "example.org")
        self.assertNotIn("192.0.2.99", json.dumps(result))
        db = self.app.state.database.session()
        try:
            row = db.scalar(select(DomainAggregate))
            self.assertEqual(row.request_count, 1)
            self.assertNotIn("client", row.record_types_json.lower())
        finally:
            db.close()

    def test_rate_alerts_are_based_on_real_sample_function(self) -> None:
        self.setup_admin()
        db = self.app.state.database.session()
        try:
            rule = create_alert_rule(db, actor_id=self.admin["id"], name="RX high", kind="rx_rate_bps",
                                     threshold_bps=100, interface_filter="test0")
            base = time.time()
            baseline = sample_host_counters(db, counters={"test0": {"rx_bytes": 1000, "tx_bytes": 2000}}, captured_at=base)
            self.assertEqual(baseline[0]["rx_bytes_per_second"], 0)
            current = sample_host_counters(db, counters={"test0": {"rx_bytes": 2500, "tx_bytes": 2600}}, captured_at=base + 10)
            self.assertEqual(current[0]["rx_bytes_per_second"], 150)
            alert = db.scalar(select(NetworkAlert).where(NetworkAlert.rule_id == rule.id))
            self.assertIsNotNone(alert)
            self.assertEqual(alert.resource_id, "test0")
            self.assertEqual(alert.metric_value, 150)
        finally:
            db.close()

    def test_report_export_and_authenticated_api_docs(self) -> None:
        self.setup_admin()
        report = self.client.post("/api/reports", json={"format": "json"})
        self.assertEqual(report.status_code, 201)
        body = report.json()
        self.assertEqual(body["version"], "3.0.0")
        self.assertIn("limitations", body)
        self.assertIn("Content-Disposition", report.headers)
        self.assertEqual(self.client.get("/api/openapi.json").status_code, 200)
        self.assertEqual(self.client.get("/api/v3/openapi.json").status_code, 200)
        self.assertEqual(self.client.get("/api/reports/history").status_code, 200)
        csv_report = self.client.post("/api/reports", json={"format": "csv"})
        self.assertEqual(csv_report.status_code, 201)
        self.assertTrue(csv_report.text.startswith("section,record_json"))

    def test_sqlite_backup_restore_and_password_hashing(self) -> None:
        self.setup_admin()
        database: Database = self.app.state.database
        backup = Path(self.temp.name) / "backup.sqlite3"
        database.backup(backup)
        self.assertEqual(database.integrity_check(), "ok")
        db = database.session()
        try:
            db.query(User).filter(User.username == "admin").delete()
            db.commit()
        finally:
            db.close()
        restored, pre_restore = database.restore(backup)
        database.upgrade()
        self.assertEqual(restored, database._sqlite_path())
        self.assertTrue(pre_restore.is_file())
        db = database.session()
        try:
            self.assertEqual(db.scalar(select(User.username)), "admin")
        finally:
            db.close()
        encoded = _hash_password("a-long-passphrase-for-password-tests")
        self.assertTrue(_verify_password("a-long-passphrase-for-password-tests", encoded))
        self.assertFalse(_verify_password("wrong-password", encoded))

    def test_local_assistant_rejects_non_loopback_endpoint(self) -> None:
        with self.assertRaises(ValueError):
            Settings(_env_file=None, ollama_base_url="http://example.com:11434")


if __name__ == "__main__":
    unittest.main()
