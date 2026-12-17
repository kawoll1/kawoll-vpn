"""python3 build-run.py KawollVPN-linux.tar.gz KawollVPN.run"""
from pathlib import Path
import hashlib, shutil, sys

archive, target = map(Path, sys.argv[1:])
header = Path(__file__).with_name('setup-run.sh').read_bytes()
with archive.open('rb') as source, target.open('xb') as out:
    sha = hashlib.sha256()
    for block in iter(lambda: source.read(1048576), b''):
        sha.update(block)
    source.seek(0)
    out.write(header.replace(b'@SHA256@', sha.hexdigest().encode()).replace(
        b'@LINE@', str(header.count(b'\n') + 1).encode()))
    shutil.copyfileobj(source, out)
target.chmod(0o755)
