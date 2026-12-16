import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == 'posix' and shutil.which('bash'), 'Linux setup test')
class LinuxSetupTests(unittest.TestCase):
    def run_setup(self, installed, fail=False, skip=False, ask_password=False):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            commands = root / 'commands'
            commands.mkdir()
            binary = root / 'KawollVPN'
            binary.touch(mode=0o755)
            log = root / 'apt.log'
            helper = root / 'helper' / 'kawoll-tunnel'
            sudoers = root / 'sudoers.d' / 'kawoll-tunnel'
            for name, body in {
                'sudo': 'exec "$@"\n',
                'apt-get': 'printf "%s\\n" "$*" >> "$LOG"\n[ "$FAIL" = 0 ]\n',
                'apt-cache': 'printf "  Candidate: 1.0\\n"\n',
                'dpkg-query': 'case " $INSTALLED " in *" ${!#} "*) printf "installed";; *) exit 1;; esac\n',
                'visudo': 'exit 0\n',
            }.items():
                shim = commands / name
                shim.write_text('#!/bin/bash\n' + body)
                shim.chmod(0o755)
            prefix = root / 'prefix'
            args = ['bash', str(Path(__file__).with_name('install-linux.sh')), '--prefix', str(prefix)]
            if skip:
                args.append('--skip-dependencies')
            if ask_password:
                args.append('--ask-password')
            args.append(str(binary))
            env = dict(os.environ)
            env.update(PATH=f'{commands}:{os.environ["PATH"]}', LOG=str(log),
                       INSTALLED=installed, FAIL=str(int(fail)),
                       KAWOLL_HELPER_PATH=str(helper), KAWOLL_SUDOERS_PATH=str(sudoers),
                       USER='tester')
            env.pop('SUDO_USER', None)
            result = subprocess.run(args, env=env, capture_output=True, text=True)
            sudoers_text = sudoers.read_text(encoding='utf-8') if sudoers.exists() else ''
            return (result, log.read_text().splitlines() if log.exists() else [],
                    (prefix / 'bin/KawollVPN').is_file(), helper.is_file(), sudoers_text)

    def test_installs_only_missing_packages(self):
        result, calls, present, helper, sudoers = self.run_setup(
            'amneziawg amneziawg-tools pkexec systemd-resolved libgl1 libxkbcommon0 libxcb-cursor0 libxkbcommon-x11-0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, ['update', 'install -y libegl1'])
        self.assertTrue(present)
        self.assertTrue(helper, 'помощник должен ставиться по умолчанию')
        self.assertIn('NOPASSWD: KAWOL_TUNNEL', sudoers)

    def test_existing_packages_need_no_apt(self):
        result, calls, present, helper, sudoers = self.run_setup(
            'amneziawg amneziawg-tools pkexec systemd-resolved libegl1 libgl1 libxkbcommon0 libxcb-cursor0 libxkbcommon-x11-0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [])
        self.assertTrue(present)
        self.assertTrue(helper)
        self.assertIn('NOPASSWD: KAWOL_TUNNEL', sudoers)

    def test_apt_failure_stops_before_copying_application(self):
        result, calls, present, helper, sudoers = self.run_setup('', fail=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, ['update'])
        self.assertFalse(present)
        self.assertFalse(helper)

    def test_explicit_package_smoke_mode_never_runs_apt(self):
        result, calls, present, helper, sudoers = self.run_setup('', skip=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [])
        self.assertTrue(present)
        self.assertTrue(helper, 'даже в тестовом режиме помощник ставится по умолчанию')

    def test_ask_password_skips_helper(self):
        result, calls, present, helper, sudoers = self.run_setup('', skip=True, ask_password=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(present)
        self.assertFalse(helper, '--ask-password не должен ставить помощника')
        self.assertEqual(sudoers, '')
