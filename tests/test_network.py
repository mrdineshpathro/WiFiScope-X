import unittest
from unittest.mock import patch

from wifiscope_x.network import collect_interfaces, default_routes, dhcp_configuration


class NetworkTests(unittest.TestCase):
    def test_dual_stack_default_routes(self):
        def fake(args, timeout=2.0):
            if args[:4] == ["ip", "-j", "-4", "route"]:
                return [{"dst": "default", "gateway": "192.0.2.1", "dev": "eth0"}]
            if args[:4] == ["ip", "-j", "-6", "route"]:
                return [{"dst": "default", "gateway": "2001:db8::1", "dev": "eth0"}]
            return None
        with patch("wifiscope_x.network._json_command", side_effect=fake):
            routes = default_routes()
        self.assertEqual([r["family"] for r in routes], [4, 6])

    def test_ipv4_subnet_mask_is_reported(self):
        def fake(args):
            if args == ["ip", "-j", "link", "show"]:
                return [{"ifname": "eth0", "flags": ["BROADCAST", "UP"], "operstate": "UP", "address": "02:00:00:00:00:01", "mtu": 1500}]
            if args == ["ip", "-j", "-4", "addr", "show"]:
                return [{"ifname": "eth0", "addr_info": [{"local": "192.0.2.4", "prefixlen": 24, "scope": "global"}]}]
            if args == ["ip", "-j", "-6", "addr", "show"]:
                return [{"ifname": "eth0", "addr_info": []}]
            return None
        with patch("wifiscope_x.network._json_command", side_effect=fake):
            interfaces = collect_interfaces()
        self.assertEqual(interfaces[0].ipv4[0]["subnet_mask"], "255.255.255.0")

    def test_dhcp_details_include_option_names_only(self):
        def fake(args, timeout=2.0):
            if args[:4] == ["nmcli", "-t", "-f", "DEVICE,STATE,TYPE"]:
                return "wlan0:connected:wifi\n"
            if "IP4.DHCP4.OPTION" in args:
                return "dhcp_lease_time = 3600\ndomain_name = example.test\n"
            return ""
        with patch("wifiscope_x.network.shutil.which", return_value="/usr/bin/nmcli"), patch("wifiscope_x.network._run", side_effect=fake):
            data = dhcp_configuration()
        self.assertTrue(data["available"])
        self.assertEqual(data["interfaces"][0]["dhcp_v4_option_names"], ["dhcp_lease_time", "domain_name"])
        self.assertNotIn("3600", str(data))


if __name__ == "__main__":
    unittest.main()
