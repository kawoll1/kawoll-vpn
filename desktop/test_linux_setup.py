import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == 'posix' and shutil.which('bash'), 'Linux setup test')
class LinuxSetupTests(unittest.TestCase):
    def run_setup(self, installed, fail=False, skip=False):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            commands = root / 'commands'
            commands.mkdir()
            binary = root / 'KawollVPN'
            binary.touch(mode=0o755)
            log = root / 'apt.log'
            for name, body in {
                'sudo': 'exec "$@"\n',
                'apt-get': 'printf "%s\\n" "$*" >> "$LOG"\n[ "$FAIL" = 0 ]\n',
                'apt-cache': 'printf "  Candidate: 1.0\\n"\n',
                'dpkg-query': 'case " $INSTALLED " in *" ${!#} "*) printf "installed";; *) exit 1;; esac\n',
            }.items():
                shim = commands / name
                shim.write_text('#!/bin/bash\n' + body)
                shim.chmod(0o755)
            prefix = root / 'prefix'
            result = subprocess.run(
                ['bash', str(Path(__file__).with_name('install-linux.sh')), '--prefix', str(prefix),
                 *(['--skip-dependencies'] if skip else []), str(binary)],
                env=dict(os.environ, PATH=f'{commands}:{os.environ["PATH"]}', LOG=str(log),
                         INSTALLED=installed, FAIL=str(int(fail))), capture_output=True, text=True,
            )
            return result, log.read_text().splitlines() if log.exists() else [], (prefix / 'bin/KawollVPN').is_file()

    def test_installs_only_missing_packages(self):
        result, calls, present = self.run_setup('amneziawg amneziawg-tools pkexec systemd-resolved libgl1 libxkbcommon0 libxcb-cursor0 libxkbcommon-x11-0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, ['update', 'install -y libegl1'])
        self.assertTrue(present)

    def test_existing_packages_need_no_apt(self):
        result, calls, present = self.run_setup('amneziawg amneziawg-tools pkexec systemd-resolved libegl1 libgl1 libxkbcommon0 libxcb-cursor0 libxkbcommon-x11-0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [])
        self.assertTrue(present)

    def test_apt_failure_stops_before_copying_application(self):
        result, calls, present = self.run_setup('', fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ['update'])
        self.assertFalse(present)

    def test_explicit_package_smoke_mode_never_runs_apt(self):
        result, calls, present = self.run_setup('', skip=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [])
        self.assertTrue(present)
