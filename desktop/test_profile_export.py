import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from desktop.kawollvpn.profile import Profile
from desktop.kawollvpn.storage import ProfileStore


class ProfileExportTests(unittest.TestCase):
    def setUp(self):
        self.profile = Profile.generate()
        self.profile.address = "10.77.0.9/32"
        self.profile.transport_path = "/test"
        self.profile.server_key = self.profile.header_key = self.profile.public_key()

    def test_export_omits_device_private_key(self):
        payload = self.profile.export_dict()
        self.assertNotIn("privateKey", payload)
        self.assertNotIn(self.profile.private_key, json.dumps(payload))
        self.assertEqual(payload["serverKey"], self.profile.server_key)

    def test_import_keeps_local_key_even_for_legacy_file(self):
        local = Profile.generate()
        for data in (self.profile.to_dict(), self.profile.export_dict()):
            imported = Profile.import_json(json.dumps(data), local.private_key)
            self.assertTrue(imported.private_key == local.private_key)
            self.assertEqual(imported.address, self.profile.address)

    def test_storage_round_trip_keeps_its_own_key(self):
        restored = Profile.from_json(json.dumps(self.profile.to_dict()))
        self.assertTrue(restored.private_key == self.profile.private_key)

    def test_export_cannot_overwrite_saved_profile(self):
        with TemporaryDirectory() as directory, patch.dict(
            "os.environ", {"XDG_CONFIG_HOME": directory, "LOCALAPPDATA": directory}
        ):
            store = ProfileStore()
            store.save(self.profile)
            alias = Path(directory) / "alias.json"
            alias.hardlink_to(store.path)
            for destination in (store.path, alias):
                with self.subTest(destination=destination):
                    with self.assertRaises(ValueError):
                        store.export(self.profile, destination)
            self.assertTrue(store.load().private_key == self.profile.private_key)
            destination = Path(directory) / "shared.json"
            store.export(self.profile, destination)
            self.assertNotIn("privateKey", json.loads(destination.read_text(encoding="utf-8")))
