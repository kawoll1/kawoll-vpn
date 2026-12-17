"""Smoke-test an actual .run as a non-root user, with no system writes."""
import os, subprocess, sys, tempfile, hashlib
from pathlib import Path

assert os.getuid() != 0
setup = Path(sys.argv[1]).resolve()
assert setup.is_file(), 'missing self-extracting installer'
with tempfile.TemporaryDirectory(prefix='Mint upgrade ') as tmp:
    home = Path(tmp)
    fake = home/'commands'
    fake.mkdir()
    for cmd, body in {
        'sudo': '''case "$1" in
          -v) exit 0;;
          visudo) exit 0;;
          install) exit "${FAIL:-0}";;
          *) exit 99;; esac''',
        'dpkg-query': 'printf installed',
        'pgrep': 'exit 1',
        'desktop-file-validate': 'exit "${FAIL:-0}"',
    }.items():
        path = fake/cmd
        path.write_text('#!/bin/bash\n'+body+'\n')
        path.chmod(0o755)
    env = dict(HOME=tmp, USER='tester', PATH=f'{fake}:/usr/bin:/bin', TMPDIR=tmp,
               XDG_CONFIG_HOME=str(home/'custom'), XDG_CACHE_HOME=str(home/'cache'))
    profile = home/'custom/KawollVPN'
    profile.mkdir(parents=True)
    for f in ['profile.json','settings.json']:
        (profile/f).write_text('{"test":"keep"}')
    app = home/'.local/bin/KawollVPN'
    app.parent.mkdir(parents=True)
    app.write_text('old')
    def invoke(fail):
        result = subprocess.run([setup], env=dict(env, FAIL=str(fail)), capture_output=True, timeout=45)
        assert (result.returncode == 0) == (fail == 0), result.stderr
        for f in ['profile.json','settings.json']:
            assert (profile/f).read_text() == '{"test":"keep"}'
    invoke(1)
    assert app.read_text() == 'old'
    for _ in range(2):
        invoke(0)
        assert hashlib.sha256(app.read_bytes()).hexdigest() == sys.argv[2]
        assert str(app) in (home/'.local/share/applications/kawollvpn.desktop').read_text()
    print('PASS: failed upgrade rollback, update, reinstall, profile and settings intact')
