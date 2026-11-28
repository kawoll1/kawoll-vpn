import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from desktop.kawollvpn.profile import Profile
from desktop.kawollvpn.storage import ProfileStore


class SplitSettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        environ = patch.dict(os.environ, {"XDG_CONFIG_HOME": temporary.name, "LOCALAPPDATA": temporary.name})
        environ.start()
        self.addCleanup(environ.stop)
        self.store = ProfileStore()

    def test_legacy_nonblank_rules_use_include_and_blank_use_all(self):
        self.assertEqual(self.store.load_settings()['split_mode'], 'all')
        for rules, mode in [('198.51.100.7', 'include'), (' , ', 'include'), (' \n', 'all')]:
            with self.subTest(rules=rules):
                legacy = {'transport': 'tls', 'rules': rules}
                self.store.settings_path.write_text(json.dumps(legacy), encoding='utf-8')
                self.assertEqual(self.store.load_settings(), {**legacy, 'split_mode': mode})

    def test_explicit_all_keeps_inactive_rules_and_bypass_round_trips(self):
        for mode in ('all', 'bypass'):
            settings = {'transport': 'quic', 'rules': '198.51.100.0/24', 'split_mode': mode}
            self.store.save_settings(**settings)
            self.assertEqual(self.store.load_settings(), settings)

    def test_store_refuses_empty_active_list(self):
        with self.assertRaises(ValueError):
            self.store.save_settings('auto', ' , ', 'bypass')
        self.assertFalse(self.store.settings_path.exists())

    def test_ui_rejects_blank_active_mode_and_keeps_text_in_all(self):
        with patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtWidgets import QApplication
            from desktop.kawollvpn import ui
            app = QApplication.instance() or QApplication([])
        profile = Profile.generate()
        profile.address = '10.77.0.9/32'
        profile.server_key = profile.header_key = profile.public_key()
        profile.transport_path = '/test'
        self.store.save(profile)
        with patch.object(ui, 'ProfileStore', return_value=self.store):
            window = ui.MainWindow()
        try:
            self.assertFalse(window.rules.isEnabled())
            window.split_mode.setCurrentIndex(window.split_mode.findData('bypass'))
            self.assertTrue(window.rules.isEnabled())
            with patch.object(ui.QMessageBox, 'warning') as warning:
                window.connect()
            warning.assert_called_once()
            self.assertFalse(self.store.settings_path.exists())
            window.rules.setPlainText('198.51.100.0/24')
            self.assertTrue(window.save())
            self.assertEqual(self.store.load_settings()['split_mode'], 'bypass')
            window.split_mode.setCurrentIndex(window.split_mode.findData('all'))
            self.assertFalse(window.rules.isEnabled())
            self.assertTrue(window.save())
            self.assertEqual(self.store.load_settings()['rules'], '198.51.100.0/24')
        finally:
            window.close()
            from shiboken6 import delete
            delete(window)
