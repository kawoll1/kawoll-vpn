"""Experimental adapter for the Mullvad 1.2.5 x64 split-tunnel ABI.

Driver ABI: mullvad/win-split-tunnel at 198ecde6e8cf547a01810b9ae87cefba562f7f99.
No driver is installed by the application. Only the pinned lab service is used.
"""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import ipaddress
import ntpath
import os
from pathlib import Path
import socket
import struct
import sys
import time

SERVICE = "KawollVPNSplitTunnel"
# Keep in sync with both Windows installer scripts. The app services can
# register the driver later, even if its service does not yet exist.
CONFLICTING_SERVICES = ('AmneziaVPN-service', 'AmneziaVPNSplitTunnel', 'MullvadVPN',
                        'mullvad-split-tunnel', 'mullvadsplittunnel')
DRIVER_SHA256 = "4056b22d08115c1a83bc2cafa17de0bb17db3705eac382de77fd7935eeff7edb"
DEVICE = r"\\.\MULLVADSPLITTUNNEL"


def lab_enabled():
    return sys.platform == "win32" and ("--app-split-lab" in sys.argv or
                                       os.environ.get("KAWOLL_EXPERIMENTAL_APP_SPLIT") == "1")


def normalize_apps(paths):
    if not isinstance(paths, list) or len(paths) > 128:
        raise ValueError("Укажите до 128 локальных файлов .exe")
    result = {}
    for entry in paths:
        if not isinstance(entry, str) or any(ord(char) < 32 for char in entry):
            raise ValueError("Недопустимый путь приложения")
        path = ntpath.normpath(entry.strip())
        drive, tail = ntpath.splitdrive(path)
        if (len(drive) != 2 or not drive[0].isascii() or not drive[0].isalpha()
                or drive[1] != ':' or not tail.startswith('\\') or ':' in tail
                or not path.lower().endswith('.exe')):
            raise ValueError("Укажите полный локальный путь к .exe")
        result.setdefault(ntpath.normcase(path), path)
    return list(result.values())


def _blob(rows, entry_format):
    entries, strings = bytearray(), bytearray()
    for fields, path in rows:
        encoded = path.encode('utf-16-le')
        if len(encoded) > 65534 or '\x00' in path:
            raise ValueError("Недопустимый путь для WFP")
        entries.extend(struct.pack(entry_format, *fields, len(strings) if encoded else 0, len(encoded)))
        strings.extend(encoded)
    return struct.pack('<QQ', len(rows), 16 + len(entries) + len(strings)) + entries + strings


def address_blob(tunnel4, direct4, tunnel6, direct6):
    return b''.join(kind(value if value is not None else 0).packed for kind, value in (
        (ipaddress.IPv4Address, tunnel4), (ipaddress.IPv4Address, direct4),
        (ipaddress.IPv6Address, tunnel6), (ipaddress.IPv6Address, direct6)))


def _state(ioctl, expected):
    if ioctl(9, size=8) != struct.pack('<Q', expected):
        raise RuntimeError("WFP: неожиданное состояние драйвера")


def activate(ioctl, paths, snapshot, addresses):
    if not paths or len(addresses) != 40:
        raise ValueError("WFP: нет списка приложений или адресов")
    _state(ioctl, 1)
    ioctl(1)
    try:
        _state(ioctl, 2)
        processes = snapshot()
        if not processes:
            raise RuntimeError("WFP: список процессов недоступен")
        ioctl(3, _blob([((pid, parent), path) for pid, parent, path in processes], '<QQQH6x'))
        _state(ioctl, 3)
        ioctl(4, addresses)
        ioctl(6, _blob([((), path) for path in paths], '<QH6x'))
        _state(ioctl, 4)
    except Exception:
        reset(ioctl)
        raise


def reset(ioctl):
    ioctl(11)
    _state(ioctl, 1)


class _ProcessEntry(c.Structure):
    _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('pid', w.DWORD), ('heap', c.c_size_t),
                ('module', w.DWORD), ('threads', w.DWORD), ('parent', w.DWORD),
                ('priority', w.LONG), ('flags', w.DWORD), ('name', w.WCHAR * 260)]


class Driver:
    def __init__(self):
        if not lab_enabled() or c.sizeof(c.c_void_p) != 8:
            raise RuntimeError("WFP: экспериментальный драйвер недоступен")
        self.api = c.WinDLL('kernel32', use_last_error=True)
        self.handle = None
        self.engaged = False

    def _fn(self, name, result, *args):
        fn = getattr(self.api, name)
        fn.restype, fn.argtypes = result, args
        return fn

    def open(self):
        create = self._fn('CreateFileW', w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                          w.DWORD, w.DWORD, w.HANDLE)
        handle = create(DEVICE, 0xc0000000, 0, None, 3, 0, None)
        if handle == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        self.handle = handle

    def _close_handle(self, handle):
        self._fn('CloseHandle', w.BOOL, w.HANDLE)(handle)

    def ioctl(self, function, payload=b'', size=0):
        control = self._fn('DeviceIoControl', w.BOOL, w.HANDLE, w.DWORD, w.LPVOID, w.DWORD,
                           w.LPVOID, w.DWORD, c.POINTER(w.DWORD), w.LPVOID)
        source = c.create_string_buffer(payload) if payload else None
        target = c.create_string_buffer(size) if size else None
        count = w.DWORD()
        code = 0x80000000 | (function << 2) | (3 if function in (1, 11) else 0)
        if not control(self.handle, code, source, len(payload), target, size, c.byref(count), None):
            raise c.WinError(c.get_last_error())
        return target.raw[:count.value] if target else b''

    def nt_path(self, value):
        path = str(Path(value).resolve(strict=True))
        drive, suffix = ntpath.splitdrive(path)
        if not Path(path).is_file() or not normalize_apps([path]):
            raise ValueError("WFP: приложение не найдено")
        target = c.create_unicode_buffer(32768)
        query = self._fn('QueryDosDeviceW', w.DWORD, w.LPCWSTR, w.LPWSTR, w.DWORD)
        if not query(drive, target, len(target)):
            raise c.WinError(c.get_last_error())
        if not target.value.lower().startswith('\\device\\harddiskvolume'):
            raise ValueError("WFP: нужен файл на локальном диске")
        return target.value + suffix

    def snapshot(self):
        take = self._fn('CreateToolhelp32Snapshot', w.HANDLE, w.DWORD, w.DWORD)
        first = self._fn('Process32FirstW', w.BOOL, w.HANDLE, c.POINTER(_ProcessEntry))
        next_ = self._fn('Process32NextW', w.BOOL, w.HANDLE, c.POINTER(_ProcessEntry))
        open_ = self._fn('OpenProcess', w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        query = self._fn('QueryFullProcessImageNameW', w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR,
                         c.POINTER(w.DWORD))
        handle = take(2, 0)
        if handle == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        rows = []
        try:
            entry = _ProcessEntry()
            entry.size = c.sizeof(entry)
            available = first(handle, c.byref(entry))
            while available:
                proc = open_(0x1000, False, entry.pid)
                if proc:
                    try:
                        image = c.create_unicode_buffer(32768)
                        length = w.DWORD(len(image))
                        if query(proc, 1, image, c.byref(length)):
                            rows.append((entry.pid, entry.parent, image.value))
                    finally:
                        self._close_handle(proc)
                available = next_(handle, c.byref(entry))
            if c.get_last_error() != 18:  # ERROR_NO_MORE_FILES
                raise c.WinError(c.get_last_error())
        finally:
            self._close_handle(handle)
        return rows

    def configure(self, paths, addresses):
        activate(self.ioctl, paths, self.snapshot, addresses)
        self.engaged = True

    def close(self):
        if self.handle is not None:
            try:
                if self.engaged:
                    reset(self.ioctl)
            finally:
                self.engaged = False
                self._close_handle(self.handle)
                self.handle = None


def verify_service():
    import winreg

    services = r'SYSTEM\CurrentControlSet\Services'
    for name in CONFLICTING_SERVICES:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf'{services}\{name}'):
                pass
        except FileNotFoundError:
            continue
        raise RuntimeError(
            f"WFP: служба {name} конфликтует с исключениями по приложениям. "
            "Очистите список исключений, чтобы подключиться в обычном режиме."
        )

    expected = Path(os.environ['SystemRoot']) / 'System32' / 'drivers' / 'kawoll-split-tunnel.sys'
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf'{services}\{SERVICE}') as key:
        path, _ = winreg.QueryValueEx(key, 'ImagePath')
        kind, _ = winreg.QueryValueEx(key, 'Type')
    raw = os.path.expandvars(path).strip('"')
    if raw.startswith('\\??\\'):
        raw = raw[4:]
    if raw.lower().startswith('\\systemroot\\'):
        raw = os.environ['SystemRoot'] + raw[11:]
    if kind != 1 or ntpath.normcase(raw) != ntpath.normcase(str(expected)):
        raise RuntimeError("WFP: путь службы не соответствует тестовому пакету")
    with expected.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != DRIVER_SHA256:
        raise RuntimeError("WFP: контрольная сумма драйвера не совпадает")


def uplink_address(family):
    target = ('1.1.1.1', 443) if family == socket.AF_INET else ('2606:4700:4700::1111', 443)
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.connect(target)
            return sock.getsockname()[0]
    except OSError:
        return None


def wait_for_adapter(ipv4, ipv6):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as v4:
                v4.bind((ipv4, 0))
            with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as v6:
                v6.bind((ipv6, 0))
            return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("WFP: адреса туннеля не появились")
