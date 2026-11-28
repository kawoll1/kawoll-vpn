import ipaddress
import runpy
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from desktop.kawollvpn import backend


def dns_answer(*addresses):
    return [((socket.AF_INET6 if ':' in address else socket.AF_INET),
             socket.SOCK_STREAM, 0, '', (address, 0)) for address in addresses]


class SplitConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.vpn = backend.VpnBackend(temporary.name)
        self.profile = backend.Profile.generate()
        self.profile.address = '10.77.0.9/32'
        self.profile.server_key = self.profile.header_key = self.profile.public_key()
        self.profile.server_host = 'relay.example.invalid'
        self.profile.transport_path = '/test'

    def config(self, platform, mode, rules, relay='198.51.100.5'):
        self.vpn.set_settings({'split_mode': mode, 'rules': rules})
        with patch.object(backend, 'sys', SimpleNamespace(platform=platform)):
            if mode == 'all':
                with patch.object(backend, 'relay_endpoint_routes', return_value=[]):
                    self.vpn.write_config(self.profile)
            else:
                self.vpn.write_config(self.profile, relay_ip=ipaddress.ip_address(relay))
        return self.vpn.config_path.read_text(encoding='utf-8')

    def routes(self, text):
        allowed, = (line for line in text.splitlines() if line.startswith('AllowedIPs = '))
        return [ipaddress.ip_network(item.strip()) for item in allowed.partition('=')[2].split(',')]

    def assert_route(self, networks, address, tunneled):
        ip = ipaddress.ip_address(address)
        self.assertEqual(any(ip in network for network in networks), tunneled, address)

    def test_bypass_ipv4_does_not_leave_ipv6_default_or_capture_relay(self):
        for platform in ('linux', 'win32'):
            with self.subTest(platform=platform):
                text = self.config(platform, 'bypass', '203.0.113.0/24, 1.0.0.0/8')
                routes = self.routes(text)
                self.assertTrue(all(network.prefixlen > 0 for network in routes))
                for address, tunneled in (
                    ('203.0.113.0', False), ('203.0.113.255', False), ('203.0.114.0', True),
                    ('198.51.100.5', False), ('198.51.100.6', True), ('1.1.1.1', True),
                    ('1.0.0.1', True), ('1.1.1.2', False), ('2001:db8::123', True),
                    ('2606:4700:4700::1111', True), ('2606:4700:4700::1001', True),
                ):
                    self.assert_route(routes, address, tunneled)
                self.assertIn('Endpoint = 127.0.0.1:51820', text)
                self.assertNotIn('ip route replace', text)
                if platform == 'linux':
                    helper = runpy.run_path(str(Path(__file__).with_name('linux') / 'kawoll-tunnel'))
                    self.assertIsNone(helper['validate'](text))
                    self.assertIn('PostUp = resolvectl dns %i 1.1.1.1 1.0.0.1 2606:4700:4700::1111 2606:4700:4700::1001', text)
                else:
                    self.assertIn('DNS = 1.1.1.1, 1.0.0.1, 2606:4700:4700::1111, 2606:4700:4700::1001', text)

    def test_only_listed_resolves_both_families_and_skips_ipv6_relay(self):
        with patch.object(backend.socket, 'getaddrinfo', return_value=dns_answer('203.0.113.5', '2001:db8::5')) as resolve:
            text = self.config('win32', 'include', 'site.example, 2001:db8::/32\n192.0.2.0/24', '2001:db8::10')
        resolve.assert_called_once()
        routes = self.routes(text)
        for address, tunneled in (
            ('203.0.113.5', True), ('203.0.113.6', False), ('192.0.2.42', True),
            ('2001:db8::5', True), ('2001:db8::10', False), ('2001:db8::11', True),
            ('2001:db9::1', False), ('1.1.1.1', True), ('2606:4700:4700::1111', True),
        ):
            self.assert_route(routes, address, tunneled)

    def test_include_explicit_defaults_never_emit_zero_prefix(self):
        routes = self.routes(self.config('win32', 'include', '0.0.0.0/0, ::/0'))
        self.assertTrue(all(network.prefixlen > 0 for network in routes))
        self.assert_route(routes, '2001:db8::5', True)
        self.assert_route(routes, '192.0.2.5', True)

    def test_all_preserves_defaults_and_ignores_inactive_rules(self):
        with patch.object(backend.socket, 'getaddrinfo', side_effect=AssertionError('unexpected rule lookup')):
            text = self.config('win32', 'all', 'https://ignored.invalid/')
        self.assertEqual([str(route) for route in self.routes(text)], ['0.0.0.0/0', '::/0'])
        self.assertIn('\nDNS = 1.1.1.1, 1.0.0.1\n', text)

    def test_invalid_active_rules_are_not_partially_applied(self):
        for mode in ('include', 'bypass'):
            for rules in ('', ' , , \n', '203.0.113.0/33', '2001:db8::1%eth0',
                          '203.0.113.5, https://invalid.test/path', '*.example.test', '999.1.2.3'):
                with self.subTest(mode=mode, rules=rules), patch.object(backend.socket, 'getaddrinfo') as resolve:
                    with self.assertRaises(ValueError):
                        self.config('win32', mode, rules)
                    resolve.assert_not_called()
                    self.assertFalse(self.vpn.config_path.exists())

    def test_no_dns_answers_rejects_active_mode(self):
        for answer in ([], socket.gaierror('not found')):
            with self.subTest(answer=answer), patch.object(backend.socket, 'getaddrinfo') as resolve:
                if isinstance(answer, Exception):
                    resolve.side_effect = answer
                else:
                    resolve.return_value = answer
                with self.assertRaisesRegex(RuntimeError, 'домен'):
                    self.config('win32', 'bypass', 'missing.example.invalid')
                self.assertFalse(self.vpn.config_path.exists())

    def test_relay_on_tunnel_dns_address_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'DNS'):
            self.config('win32', 'bypass', '203.0.113.5', '2606:4700:4700::1111')

    def test_connect_pins_transport_ip_and_refreshes_domain_on_next_connect(self):
        self.vpn.set_settings({'split_mode': 'bypass', 'rules': 'site.example.invalid'})
        for platform, relay in (('win32', '2001:db8::d'), ('linux', '198.51.100.5')):
            addresses = iter(('203.0.113.5', '203.0.113.6'))
            answers = dns_answer(relay)
            if ':' in relay:
                answers[0] = (*answers[0][:4], (relay, 443, 0, 0))

            def resolve(host, *args):
                if host == self.profile.server_host:
                    return answers
                self.assertEqual(host, 'site.example.invalid')
                return dns_answer(next(addresses))

            with (
                patch.object(backend, 'sys', SimpleNamespace(platform=platform)),
                patch.object(backend.socket, 'getaddrinfo', side_effect=resolve),
                patch.object(backend.socket, 'socket'),
                patch.object(backend, 'bundled_binary', side_effect=Path),
                patch.object(backend, 'windows_amneziawg', return_value='amneziawg.exe'),
                patch.object(backend, 'tunnel_command', side_effect=lambda action, path: [action, str(path)]),
                patch.object(backend, 'run', return_value=SimpleNamespace(returncode=0)) as system,
                patch.object(backend.subprocess, 'Popen', return_value=Mock(poll=Mock(return_value=None))) as launch,
                patch.object(backend.subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True),
                patch.object(backend.time, 'sleep'), patch.object(self.vpn, 'watch_relay'),
            ):
                for index, kind in enumerate(('quic', 'tls')):
                    self.vpn.connect(self.profile, kind)
                    arguments = launch.call_args.args[0]
                    self.assertEqual(launch.call_args.kwargs.get('creationflags'),
                                     0x08000000 if platform == 'win32' else 0)
                    endpoint = f'[{relay}]' if ':' in relay else relay
                    self.assertEqual(arguments[arguments.index('-server') + 1], endpoint + ':443')
                    self.assertEqual(arguments[arguments.index('-server-name') + 1], self.profile.server_host)
                    self.assertEqual(system.call_args.args[0][0], 'amneziawg.exe' if platform == 'win32' else 'up')
                    routes = self.routes(self.vpn.config_path.read_text(encoding='utf-8'))
                    self.assert_route(routes, relay, False)
                    self.assert_route(routes, '203.0.113.5', bool(index))
                    self.assert_route(routes, '203.0.113.6', not index)
                self.vpn.disconnect()

    def test_unresolved_rules_do_not_launch_transport(self):
        self.vpn.set_settings({'split_mode': 'include', 'rules': 'missing.example.invalid'})
        with (
            patch.object(backend, 'bundled_binary', side_effect=Path),
            patch.object(backend.socket, 'getaddrinfo', side_effect=socket.gaierror('not found')),
            patch.object(backend.subprocess, 'Popen') as launch,
        ):
            with self.assertRaises(RuntimeError):
                self.vpn.connect(self.profile, 'quic')
        launch.assert_not_called()
        self.assertFalse(self.vpn.active)
