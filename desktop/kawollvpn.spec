import sys
from pathlib import Path

binaries = []
for name in ("quic-relay-client", "tls-relay-client"):
    filename = name + (".exe" if sys.platform == "win32" else "")
    binaries.append((str(Path("bin") / filename), "."))

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=[("kawollvpn.svg", ".")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="KawollVPN",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    uac_admin=sys.platform == "win32",
)
