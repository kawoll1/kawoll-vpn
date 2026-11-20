import base64
import importlib.util
import pathlib
import tempfile
import types
import unittest


def load_admin():
    path = pathlib.Path(__file__).with_name("vpn-admin.py")
    spec = importlib.util.spec_from_file_location("vpn_admin", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def key(seed):
    return base64.b64encode(bytes((seed + index) % 256 for index in range(32))).decode()


CONFIG = """[Interface]
Address = 10.77.0.1/24
Address = fd00:77::1/64
MTU = 1280
ListenPort = 51821
PrivateKey = {private}
Jc = 4
Jmin = 8
Jmax = 80
S1 = 32
S2 = 32
S3 = 0
S4 = 0
H1 = 1
H2 = 2
H3 = 3
H4 = 4
ContentPaddingAddition = 0
RekeyAfterTime = 110-120
RekeyTimeout = 5-10
RejectAfterTime = 170-180
KeepaliveTimeout = 20-30
MaxHandshakeAttempts = 3-6
RandomTrailers = off
DisableCookies = on

[Peer]
PublicKey = {first}
AdvancedSecurity = off
AllowedIPs = 10.77.0.2/32, fd00:77::10:77:0:2/128
Endpoint = 127.0.0.1:32976

# user3
[Peer]
PublicKey = {second}
AllowedIPs = 10.77.0.4/32, fd00:77::10:77:0:4/128
"""

ENV = """AWG_INTERFACE=awg0
AWG_LISTEN_PORT=51821
AWG_SERVER_ADDRESS=10.77.0.1/24, fd00:77::1/64
AWG_NETWORK=10.77.0.0/24
AWG_IPV6_NETWORK=fd00:77::/64
AWG_WAN_INTERFACE=eth0
AWG_MTU=1280
AWG_MAX_PEERS=6
"""


class VpnAdminTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.temporary.name)
        self.state = root / "state"
        self.config = root / "config"
        self.state.mkdir()
        self.config.mkdir()
        (self.state / "server.env").write_text(ENV)
        self.private = key(0)
        (self.state / "server-private.key").write_text(self.private + "\n")
        self.first = key(32)
        self.second = key(64)
        (self.config / "awg0.conf").write_text(
            CONFIG.format(private=self.private, first=self.first, second=self.second)
        )
        self.module = load_admin()
        self.module.STATE_DIR = self.state
        self.module.CONFIG_DIR = self.config

    def tearDown(self):
        self.temporary.cleanup()

    def test_import_reproduces_configuration(self):
        self.module.import_config(types.SimpleNamespace())
        peers = self.module.load_peers()
        self.assertEqual([peer["name"] for peer in peers], ["peer-2", "user3"])
        self.assertEqual(peers[0]["ipv6_address"], "fd00:77::10:77:0:2/128")
        generated = self.module.build_config()
        self.assertEqual(
            self.module.compare_configs((self.config / "awg0.conf").read_text(), generated),
            [],
        )

    def test_apply_refuses_unexpected_changes(self):
        self.module.import_config(types.SimpleNamespace())
        path = self.config / "awg0.conf"
        path.write_text(path.read_text().replace("S3 = 0", "S3 = 32"))
        before = path.read_text()
        with self.assertRaises(ValueError):
            self.module.apply(types.SimpleNamespace(force=False))
        self.assertEqual(path.read_text(), before)

    def test_add_peer_derives_ipv6(self):
        self.module.import_config(types.SimpleNamespace())
        args = types.SimpleNamespace(name="user4", public_key=key(96))
        self.module.add_peer(args)
        peer = self.module.load_peers()[-1]
        self.assertEqual(peer["address"], "10.77.0.3/32")
        self.assertEqual(peer["ipv6_address"], "fd00:77::10:77:0:3/128")


if __name__ == "__main__":
    unittest.main()
