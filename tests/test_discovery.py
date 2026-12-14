import unittest
from unittest.mock import patch
from pathlib import Path

from wifiscope_x.discovery import collect_devices, parse_dnsmasq_leases


class DiscoveryTests(unittest.TestCase):
    def test_ipv4_ipv6_neighbor_merge_and_lease(self):
        neighbors = [
            {"dst": "192.0.2.10", "lladdr": "02:AA:BB:CC:DD:EE", "dev": "eth0", "state": ["REACHABLE"]},
            {"dst": "2001:db8::10", "lladdr": "02:aa:bb:cc:dd:ee", "dev": "eth0", "state": ["STALE"]},
        ]
        leases = [{"mac": "02:aa:bb:cc:dd:ee", "ip": "192.0.2.10", "hostname": "lab-device", "source": "dhcp_lease"}]
        with patch("wifiscope_x.discovery._neighbor_rows", return_value=neighbors), patch("wifiscope_x.discovery._lease_rows", return_value=leases):
            result = collect_devices()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].ipv4, ["192.0.2.10"])
        self.assertEqual(result[0].ipv6, ["2001:db8::10"])
        self.assertEqual(result[0].hostname, "lab-device")
        self.assertTrue(result[0].online)
        self.assertEqual(result[0].source, "system_neighbor_table")

    def test_dnsmasq_parser_rejects_invalid_values(self):
        parsed = parse_dnsmasq_leases([
            "1799999999 02:aa:bb:cc:dd:ee 192.0.2.9 test-host *",
            "forever invalid not-an-ip bad *",
        ])
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["hostname"], "test-host")


if __name__ == "__main__":
    unittest.main()
