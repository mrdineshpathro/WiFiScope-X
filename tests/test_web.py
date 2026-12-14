import http.client
import tempfile
import threading
import unittest
from pathlib import Path

from wifiscope_x.database import Database
from wifiscope_x.web.server import create_server


class WebTests(unittest.TestCase):
    def _serve(self, database, remote=False):
        token = "t" * 32 if remote else None
        server, sampler = create_server("127.0.0.1", 0, database=database, token=token)
        server.context.auth_required = remote
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, sampler, thread

    def test_local_snapshot_static_dashboard_and_chart_library(self):
        with tempfile.TemporaryDirectory() as directory:
            server, _sampler, thread = self._serve(Database(Path(directory) / "db.sqlite3"))
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                connection.request("GET", "/")
                response = connection.getresponse()
                body = response.read()
                self.assertEqual(response.status, 200)
                self.assertIn(b"WiFiScope X", body)
                connection.request("GET", "/vendor/chart.umd.min.js")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn(b"Chart.js v4.5.1", response.read()[:300])
                connection.request("GET", "/api/snapshot")
                response = connection.getresponse()
                payload = response.read()
                self.assertEqual(response.status, 200)
                self.assertIn(b'"capabilities"', payload)
                self.assertIn(b"host_interface", payload)
                connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_remote_api_requires_bearer_token_but_static_shell_is_public(self):
        with tempfile.TemporaryDirectory() as directory:
            server, _sampler, thread = self._serve(Database(Path(directory) / "db.sqlite3"), remote=True)
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                connection.request("GET", "/api/snapshot")
                response = connection.getresponse()
                self.assertEqual(response.status, 401)
                response.read()
                connection.request("GET", "/api/snapshot", headers={"Authorization": "Bearer " + "t" * 32})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
