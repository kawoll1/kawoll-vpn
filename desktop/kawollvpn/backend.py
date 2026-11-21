import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from .profile import Profile


class VpnBackend:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.relay = None
        self.kind = None
        self.active = False
        self.config_path = self.directory / "kawoll.conf"

    def connect(self, profile, kind):
        self.disconnect()
        executable = bundled_binary("quic-relay-client" if kind == "quic" else "tls-relay-client")
        port = profile.quic_port if kind == "quic" else profile.tls_port
        self.relay = subprocess.Popen(
            [str(executable), "-server", f"{profile.server_host}:{port}", "-server-name",
             profile.server_host, "-path", profile.transport_path, "-listen", "127.0.0.1:51820"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.kind = kind
        time.sleep(0.7)
        if self.relay.poll() is not None:
            self.stop_relay()
            raise RuntimeError(f"{kind.upper()}-транспорт не запустился. Проверьте параметры и сеть")
        try:
            self.active = True
            self.start_tunnel(profile)
        except Exception:
            self.disconnect()
            raise

    def start_tunnel(self, profile):
        self.write_config(profile)
        if sys.platform == "win32":
            executable = windows_amneziawg()
            result = run([str(executable), "/installtunnelservice", str(self.config_path)], 45)
        else:
            executable = shutil.which("awg-quick")
            if not executable:
                raise RuntimeError("Установите пакеты amneziawg и amneziawg-tools")
            elevation = shutil.which("pkexec")
            if not elevation:
                raise RuntimeError("Для запуска VPN требуется pkexec")
            result = run([elevation, executable, "up", str(self.config_path)], 60)
        if result.returncode:
            raise RuntimeError(clean_error(result))

    def disconnect(self):
        if self.active and sys.platform == "win32":
            executable = windows_amneziawg()
            run([str(executable), "/uninstalltunnelservice", "kawoll"], 45)
        elif self.active:
            executable = shutil.which("awg-quick")
            elevation = shutil.which("pkexec")
            if executable and elevation and self.config_path.exists():
                run([elevation, executable, "down", str(self.config_path)], 45)
        self.active = False
        self.stop_relay()

    def stop_relay(self):
        if self.relay is not None:
            self.relay.terminate()
            try:
                self.relay.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.relay.kill()
                self.relay.wait(timeout=3)
            self.relay = None
        self.kind = None

    def write_config(self, profile):
        settings = self.current_settings
        allowed = resolve_routes(settings["rules"])
        ipv4 = ipaddress.ip_interface(profile.address)
        ipv6 = "fd00:77::" + str(ipv4.ip).replace(".", ":") + "/128"
        dns = ("DNS = 1.1.1.1, 1.0.0.1" if sys.platform == "win32" else
               "PostUp = resolvectl dns %i 1.1.1.1 1.0.0.1\n"
               "PostUp = resolvectl domain %i '~.'\n"
               "PostDown = resolvectl revert %i")
        # Relay-клиент ходит к серверу по физическому интерфейсу. После поднятия
        # туннеля маршрут по умолчанию уводит его пакеты в туннель, и получается
        # петля: handshake проходит, данные — нет. Более specific /32 через
        # физический шлюз оставляет трафик relay снаружи туннеля.
        bypass = "\n".join(relay_endpoint_routes(profile.server_host)) if sys.platform != "win32" else ""
        # На Linux установленный модуль AmneziaWG отвергает HeaderProtectionKey
        # при awg setconf (Invalid argument), поэтому серверный профиль его не содержит.
        header = f"HeaderProtectionKey = {profile.header_key}\n" if sys.platform == "win32" else ""
        text = f"""[Interface]
PrivateKey = {profile.private_key}
Address = {profile.address}, {ipv6}
{dns}
{bypass}
MTU = 1280
Jc = 4
Jmin = 8
Jmax = 80
S1 = 32
S2 = 32
S3 = 0
S4 = 0
H1 = 1
H2 = 2
H3 = 3
H4 = 4
{header}
[Peer]
PublicKey = {profile.server_key}
Endpoint = 127.0.0.1:51820
AllowedIPs = {allowed}
PersistentKeepalive = 5
"""
        self.config_path.write_text(text, encoding="utf-8")
        if sys.platform != "win32":
            self.config_path.chmod(0o600)

    def set_settings(self, settings):
        self.current_settings = settings


def bundled_binary(name):
    if sys.platform == "win32":
        name += ".exe"
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent / "bin"))
    executable = base / name
    if not executable.is_file():
        raise RuntimeError(f"Транспортный модуль {name} не найден")
    return executable


def windows_amneziawg():
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    executable = program_files / "AmneziaWG" / "amneziawg.exe"
    if not executable.is_file():
        raise RuntimeError("Установите AmneziaWG для Windows и повторите подключение")
    return executable


def run(command, timeout):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)


def clean_error(result):
    text = (result.stderr or result.stdout or "Ошибка запуска AmneziaWG").strip()
    return text[-1500:]


def default_gateway(family):
    command = ["ip", "-6", "route", "show", "default"] if family == socket.AF_INET6 else \
        ["ip", "route", "show", "default"]
    try:
        output = subprocess.run(command, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in output.splitlines():
        parts = line.split()
        if "via" in parts and "dev" in parts:
            return parts[parts.index("via") + 1], parts[parts.index("dev") + 1]
    return None


def relay_endpoint_routes(host):
    """Маршруты к серверу через физический шлюз.

    Нужны, чтобы relay-клиент не уходил в собственный туннель после того, как
    awg-quick добавит маршрут по умолчанию через awg0.
    """
    try:
        addresses = socket.getaddrinfo(host, None, socket.AF_UNSPEC, socket.SOCK_DGRAM)
    except socket.gaierror:
        return []
    lines = []
    seen = set()
    for family, _, _, _, sockaddr in addresses:
        try:
            address = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            continue
        if address.is_loopback or address.is_link_local or address.is_unspecified:
            continue
        gateway = default_gateway(family)
        if gateway is None:
            continue
        via, device = gateway
        key = (str(address), via, device)
        if key in seen:
            continue
        seen.add(key)
        command = "ip -6 route" if family == socket.AF_INET6 else "ip route"
        prefix = 128 if family == socket.AF_INET6 else 32
        lines.append(f"PreUp = {command} replace {address}/{prefix} via {via} dev {device}")
        lines.append(f"PreDown = {command} del {address}/{prefix} via {via} dev {device} || true")
    return lines


def resolve_routes(rules):
    entries = [entry.strip() for line in rules.splitlines() for entry in line.split(",") if entry.strip()]
    if not entries:
        return "0.0.0.0/0, ::/0"
    routes = {"1.1.1.1/32", "1.0.0.1/32"}
    for entry in entries:
        try:
            routes.add(str(ipaddress.ip_network(entry, strict=False)))
            continue
        except ValueError:
            pass
        try:
            addresses = socket.getaddrinfo(entry, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        except socket.gaierror as error:
            raise RuntimeError(f"Не удалось определить адреса домена {entry}") from error
        for family, _, _, _, address in addresses:
            prefix = 32 if family == socket.AF_INET else 128
            routes.add(f"{address[0]}/{prefix}")
    return ", ".join(sorted(routes))


def monitor_process(process, callback):
    def wait():
        code = process.wait()
        callback(code)
    threading.Thread(target=wait, daemon=True).start()
