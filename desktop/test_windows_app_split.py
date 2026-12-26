import unittest
import struct
import ipaddress
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from desktop.kawollvpn import backend


class AppSplitBackendTests(unittest.TestCase):
    def test_amnezia_installed_after_setup_blocks_before_opening_shared_device(self):
        services = r"SYSTEM\CurrentControlSet\Services"
        for name in ("AmneziaVPN-service", "AmneziaVPNSplitTunnel", "MullvadVPN",
                     "mullvad-split-tunnel", "mullvadsplittunnel"):
            with self.subTest(name=name), TemporaryDirectory() as directory:
                vpn = backend.VpnBackend(directory)
                vpn.set_settings({"split_mode": "all", "excluded_apps": [r"C:\Tools\test.exe"]})
                registry = Mock()

                def open_key(root, path):
                    if path in (f"{services}\\{name}", f"{services}\\KawollVPNSplitTunnel"):
                        return Mock(__enter__=Mock(), __exit__=Mock(return_value=False))
                    raise FileNotFoundError(path)

                registry.OpenKey.side_effect = open_key
                with (
                    patch.dict("sys.modules", {"winreg": registry}),
                    patch.dict("os.environ", {"SystemRoot": r"C:\Windows"}),
                    patch.object(backend.windows_apps, "lab_enabled", return_value=True),
                    patch.object(backend.windows_apps, "Driver") as driver,
                    patch.object(backend, "bundled_binary") as relay,
                    patch.object(vpn, "install_tunnel") as install,
                ):
                    with self.assertRaisesRegex(RuntimeError, name):
                        vpn.connect(None, "quic")
                registry.QueryValueEx.assert_not_called()
                driver.assert_not_called()
                relay.assert_not_called()
                install.assert_not_called()

    def test_failed_driver_activation_removes_tunnel_and_relay(self):
        with TemporaryDirectory() as directory:
            vpn = backend.VpnBackend(directory)
            vpn.set_settings({"split_mode": "all", "excluded_apps": [r"C:\Tools\test.exe"]})
            profile = SimpleNamespace(quic_port="443", server_host="vpn.example", address="10.77.0.11/32",
                                      private_key="test", server_key="test", header_key="test", transport_path="/test")
            driver = Mock()
            driver.configure.side_effect = RuntimeError("WFP test failure")
            relay = Mock(poll=Mock(return_value=None))
            with (
                patch.object(backend, "sys", SimpleNamespace(platform="win32")),
                patch.object(backend.windows_apps, "lab_enabled", return_value=True),
                patch.object(backend.windows_apps, "verify_service"),
                patch.object(backend.windows_apps, "uplink_address", side_effect=["192.0.2.5", None]),
                patch.object(backend.windows_apps, "Driver", return_value=driver),
                patch.object(backend.windows_apps, "wait_for_adapter"),
                patch.object(backend, "resolve_relay_ip", return_value=ipaddress.ip_address("203.0.113.3")),
                patch.object(backend, "bundled_binary", return_value=Path("relay.exe")),
                patch.object(backend, "windows_amneziawg", return_value=Path("amneziawg.exe")),
                patch.object(backend, "no_console_flags", return_value=0),
                patch.object(backend, "run", return_value=SimpleNamespace(returncode=0)) as run,
                patch.object(backend.subprocess, "Popen", return_value=relay),
                patch.object(backend.time, "sleep"),
            ):
                with self.assertRaisesRegex(RuntimeError, "WFP test failure"):
                    vpn.connect(profile, "quic")
            self.assertEqual([c.args[0][1] for c in run.call_args_list],
                             ["/installtunnelservice", "/uninstalltunnelservice"])
            driver.close.assert_called_once()
            relay.terminate.assert_called_once()
            self.assertFalse(vpn.active)
            config = vpn.config_path.read_text(encoding="utf-8")
            routes = [ipaddress.ip_network(route.strip()) for route in
                      next(line.partition("=")[2] for line in config.splitlines()
                           if line.startswith("AllowedIPs")).split(",")]
            self.assertTrue(all(route.prefixlen != 0 for route in routes))
            self.assertFalse(any(ipaddress.ip_address("203.0.113.3") in route for route in routes))

    def test_driver_protocol_configures_and_resets_exclusions(self):
        from desktop.kawollvpn import windows_apps as w
        calls = []
        states = iter((1, 2, 3, 4, 1))

        def ioctl(function, payload=b"", size=0):
            calls.append((function, payload))
            return struct.pack("<Q", next(states)) if size else b""

        path = r"\Device\HarddiskVolume5\browser.exe"
        addresses = w.address_blob("10.77.0.11", "192.0.2.5", "fd00:77::11", None)
        w.activate(ioctl, [path], lambda: [(42, 2, path)], addresses)
        w.reset(ioctl)
        self.assertEqual([n for n, _ in calls], [9, 1, 9, 3, 9, 4, 6, 9, 11, 9])
        config = next(payload for n, payload in calls if n == 6)
        self.assertEqual(struct.unpack_from("<QQQH", config), (1, len(config), 0, len(path.encode("utf-16-le"))))
        self.assertEqual(config[32:].decode("utf-16-le"), path)
        self.assertEqual(addresses[:8], ipaddress.ip_address("10.77.0.11").packed + ipaddress.ip_address("192.0.2.5").packed)
        self.assertEqual(addresses[-16:], bytes(16))

    def test_unverified_exclusions_refuse_before_relay_or_tunnel(self):
        with TemporaryDirectory() as directory:
            vpn = backend.VpnBackend(directory)
            vpn.set_settings({"split_mode": "all", "excluded_apps": [r"C:\Tools\test.exe"]})
            with (
                patch.object(backend, "sys", SimpleNamespace(platform="win32")),
                patch.object(backend, "bundled_binary") as relay,
                patch.object(vpn, "install_tunnel") as install,
            ):
                for kind in ("quic", "tls"):
                    with self.assertRaisesRegex(RuntimeError, "WFP"):
                        vpn.connect(None, kind)
                relay.assert_not_called()
                install.assert_not_called()
            self.assertFalse(vpn.active)
            self.assertFalse(Path(directory, "kawoll.conf").exists())
