import ctypes
import json
import os
import sys
from pathlib import Path

from .profile import Profile
from .windows_apps import normalize_apps
from .routes import parse_rules, split_mode as mode_from_settings


class DataBlob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_byte))]


class ProfileStore:
    def __init__(self):
        if sys.platform == "win32":
            base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        else:
            base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        self.directory = base / "KawollVPN"
        self.directory.mkdir(parents=True, exist_ok=True)
        if sys.platform != "win32":
            self.directory.chmod(0o700)
        self.path = self.directory / ("profile.dpapi" if sys.platform == "win32" else "profile.json")
        self.settings_path = self.directory / "settings.json"

    def load(self):
        if not self.path.exists():
            return Profile.generate()
        raw = self.path.read_bytes()
        if sys.platform == "win32":
            raw = dpapi(raw, False)
        return Profile.from_json(raw.decode("utf-8"))

    def save(self, profile):
        profile.validate()
        raw = json.dumps(profile.to_dict(), ensure_ascii=False).encode("utf-8")
        if sys.platform == "win32":
            raw = dpapi(raw, True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_bytes(raw)
        if sys.platform != "win32":
            temporary.chmod(0o600)
        os.replace(temporary, self.path)

    def export(self, profile, destination):
        path = Path(destination)
        for internal in (self.path, self.settings_path, self.path.with_suffix(".tmp")):
            if path.resolve() == internal.resolve() or (
                path.exists() and internal.exists() and path.samefile(internal)
            ):
                raise ValueError("Нельзя экспортировать поверх файлов локального профиля")
        path.write_text(json.dumps(profile.export_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def load_settings(self):
        try:
            values = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            values = {}
        except (OSError, ValueError):
            values = None
        if not isinstance(values, dict):
            return {"transport": "auto", "rules": "", "split_mode": "invalid"}
        settings = {"transport": values.get("transport", "auto"), "rules": values.get("rules", ""),
                    "split_mode": mode_from_settings(values)}
        if "excluded_apps" in values:
            settings["excluded_apps"] = values["excluded_apps"]
        return settings

    def save_settings(self, transport, rules, split_mode, excluded_apps=None):
        parse_rules(split_mode, rules)
        values = {"transport": transport, "rules": rules, "split_mode": split_mode}
        if excluded_apps is not None:
            values["excluded_apps"] = normalize_apps(excluded_apps)
        temporary = self.settings_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(values), encoding="utf-8")
        if sys.platform != "win32":
            temporary.chmod(0o600)
        os.replace(temporary, self.settings_path)


def dpapi(data, protect):
    if sys.platform != "win32":
        raise OSError("DPAPI доступен только в Windows")
    api = ctypes.windll.crypt32
    kernel = ctypes.windll.kernel32
    source = ctypes.create_string_buffer(data)
    input_blob = DataBlob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_byte)))
    output_blob = DataBlob()
    function = api.CryptProtectData if protect else api.CryptUnprotectData
    if not function(ctypes.byref(input_blob), None, None, None, None, 0, ctypes.byref(output_blob)):
        raise OSError("Не удалось обработать защищённый профиль")
    try:
        return ctypes.string_at(output_blob.data, output_blob.size)
    finally:
        kernel.LocalFree(output_blob.data)
