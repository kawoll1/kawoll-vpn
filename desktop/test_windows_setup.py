import unittest
from pathlib import Path

ROOT = Path(__file__).parent


class SetupContractTests(unittest.TestCase):
    def test_windows_setup_offers_optional_driver_and_retries_busy_msi(self):
        script = (ROOT / 'windows/KawollVPN.nsi').read_text(encoding='utf-8')
        self.assertIn('Section /o', script)
        self.assertIn('Install-BundledAppSplit.ps1', script)
        self.assertIn('--app-split-lab', script)
        self.assertIn('${LoopWhile} $0 == 1618', script)

    def test_windows_driver_is_verified_by_build_not_user_sdk(self):
        workflow = (ROOT.parent / '.github/workflows/desktop.yml').read_text(encoding='utf-8')
        self.assertIn('verify /kp /c', workflow)
        self.assertIn('mullvad-split-tunnel.cat', workflow)
