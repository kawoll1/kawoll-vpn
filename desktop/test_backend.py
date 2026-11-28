import os
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from desktop.kawollvpn import backend


class LinuxDnsTests(unittest.TestCase):
    def test_generated_config_restores_dns_and_passes_helper_validation(self):
        helper = runpy.run_path(str(Path(__file__).with_name("linux") / "kawoll-tunnel"))
        profile = backend.Profile.generate()
        profile.address = "10.77.0.9/32"
        profile.server_key = profile.public_key()
        with TemporaryDirectory() as directory:
            vpn = backend.VpnBackend(directory)
            vpn.set_settings({"rules": ""})
            with (
                patch.object(backend, "sys", SimpleNamespace(platform="linux")),
                patch.object(backend, "relay_endpoint_routes", return_value=[]),
            ):
                vpn.write_config(profile)
            text = vpn.config_path.read_text(encoding="utf-8")

        revert = "PreDown = resolvectl revert %i || true"
        restart = "PostDown = /usr/bin/systemctl try-restart systemd-resolved.service || true"
        self.assertTrue(revert in text.splitlines(), "Missing pre-down DNS revert")
        self.assertTrue(restart in text.splitlines(), "Missing post-down DNS refresh")
        self.assertIsNone(helper["validate"](text))
        for other in (restart.replace("PostDown", "PostUp"),
                      restart.replace("systemd-resolved.service", "ssh.service"),
                      restart + "; id"):
            with self.subTest(hook=other):
                self.assertIsNotNone(helper["validate"](text.replace(restart, other)))


class ConnectStartupTests(unittest.TestCase):
    def test_connect_reaches_transport_lookup_on_both_platforms(self):
        for platform in ("linux", "win32"):
            for kind in ("quic", "tls"):
                with self.subTest(platform=platform, kind=kind):
                    vpn = backend.VpnBackend(Path("unused"))
                    with (
                        patch.object(backend, "sys", SimpleNamespace(platform=platform)),
                        patch.object(backend.subprocess, "Popen") as launch,
                        patch.object(backend.os, "kill") as kill,
                        patch.object(backend, "bundled_binary", side_effect=RuntimeError("missing relay")) as lookup,
                    ):
                        with self.assertRaisesRegex(RuntimeError, "missing relay"):
                            vpn.connect(None, kind)
                    lookup.assert_called_once_with(f"{kind}-relay-client")
                    launch.assert_not_called()
                    kill.assert_not_called()


class AutoTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            from PySide6.QtWidgets import QApplication
            from desktop.kawollvpn import ui

            cls.app = QApplication.instance() or QApplication([])
        cls.ui = ui

    def test_auto_transport_reports_success_or_both_errors(self):
        for exit_codes, expected, connected in (
            ([None], "Подключено через QUIC", True),
            ([1, None], "Подключено через TLS", True),
            ([1, 1], "QUIC-транспорт не запустился.", False),
        ):
            with self.subTest(exit_codes=exit_codes), TemporaryDirectory() as directory:
                profile = backend.Profile.generate()
                profile.server_host = "vpn.example.invalid"
                profile.address = "10.77.0.9/32"
                profile.server_key = profile.header_key = profile.public_key()
                profile.transport_path = "/test"
                store = Mock(directory=Path(directory))
                store.load.return_value = profile
                store.load_settings.return_value = {"transport": "auto", "rules": ""}

                def fake_relay(argv, *, stderr, **kwargs):
                    kind = Path(argv[0]).name.split("-", 1)[0]
                    code = exit_codes[len(launch.call_args_list) - 1]
                    if code is not None:
                        stderr.write(f"{kind} test failure\n")
                    return Mock(poll=Mock(return_value=code))

                with (
                    patch.object(self.ui, "ProfileStore", return_value=store),
                    patch.object(self.ui, "threading", SimpleNamespace(
                        Thread=lambda *, target, daemon: SimpleNamespace(start=target))),
                    patch.object(backend, "bundled_binary", side_effect=Path),
                    patch.object(backend.subprocess, "Popen", side_effect=fake_relay) as launch,
                    patch.object(backend.time, "sleep"),
                    patch.object(backend.VpnBackend, "watch_relay"),
                    patch.object(backend.VpnBackend, "start_tunnel") as start_tunnel,
                ):
                    window = self.ui.MainWindow()
                    try:
                        window.connect()
                        self.assertEqual(window.connected, connected)
                        status = window.status.text()
                        self.assertIn(expected, status)
                        for invocation in launch.call_args_list:
                            expected_flags = 0x08000000 if backend.sys.platform == "win32" else 0
                            self.assertEqual(invocation.kwargs.get("creationflags"), expected_flags)
                        self.assertEqual(window.connect_button.isEnabled(), not connected)
                        if connected:
                            start_tunnel.assert_called_once()
                        else:
                            start_tunnel.assert_not_called()
                            self.assertIn("quic test failure", status)
                            self.assertIn("TLS-транспорт не запустился. tls test failure", status)
                        self.assertEqual(
                            [call.args[0][0] for call in launch.call_args_list],
                            ["quic-relay-client", "tls-relay-client"][:len(exit_codes)],
                        )
                    finally:
                        window.backend.stop_relay()
                        window.connected = False
                        window.close()
                        from shiboken6 import delete
                        delete(window)


if __name__ == "__main__":
    unittest.main()
