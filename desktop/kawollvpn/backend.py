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
from . import windows_apps
from .routes import DNS4, SPLIT_DNS, parse_rules, resolve_routes, split_mode


class VpnBackend:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.relay = None
        self._relay_log = None
        self.kind = None
        self.active = False
        self.current_settings = {}
        self.app_driver = None
        self.config_path = self.directory / "kawoll.conf"
        # Вызывается из фонового потока, когда транспорт умирает сам.
        self.on_relay_exit = None

    def connect(self, profile, kind):
        settings = self.current_settings
        excluded = windows_apps.normalize_apps(settings.get("excluded_apps", []))
        if excluded and not windows_apps.lab_enabled():
            raise RuntimeError("WFP: режим приложений доступен только на тестовом стенде Windows")
        self.disconnect()
        try:
            self._connect(profile, kind, settings, excluded)
        except Exception:
            self.disconnect()
            raise

    def _connect(self, profile, kind, settings, excluded):
        app_paths = []
        driver = None
        addresses = b""
        if excluded:
            if split_mode(settings) != "all":
                raise RuntimeError("WFP: для теста приложений отключите раздельное туннелирование по сайтам")
            windows_apps.verify_service()
            direct4 = windows_apps.uplink_address(socket.AF_INET)
            direct6 = windows_apps.uplink_address(socket.AF_INET6)
            if direct4 is None:
                raise RuntimeError("WFP: нет прямого IPv4-маршрута")
            v4, v6 = tunnel_ips(profile)
            addresses = windows_apps.address_blob(v4, direct4, v6, direct6)
            driver = self.app_driver = windows_apps.Driver()
            driver.open()
            app_paths = [driver.nt_path(path) for path in excluded]
        executable = bundled_binary("quic-relay-client" if kind == "quic" else "tls-relay-client")
        port = profile.quic_port if kind == "quic" else profile.tls_port
        mode = split_mode(settings)
        relay_host = profile.server_host
        if mode != "all" or excluded:
            parse_rules(mode, settings.get("rules", ""))
            relay_ip = resolve_relay_ip(relay_host, port)
            self.write_config(profile, relay_ip=relay_ip, settings=settings, app_split=bool(excluded))
            relay_host = f"[{relay_ip}]" if relay_ip.version == 6 else str(relay_ip)
        log_path = self.directory / "relay.log"
        try:
            if log_path.exists() and log_path.stat().st_size > 1_000_000:
                log_path.replace(log_path.with_suffix(".log.1"))
        except OSError:
            pass
        self._relay_log = open(log_path, "a", encoding="utf-8", errors="replace")
        self._relay_log.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} {kind} {profile.server_host}:{port}\n")
        self._relay_log.flush()
        self.relay = subprocess.Popen(
            [str(executable), "-server", f"{relay_host}:{port}", "-server-name",
             profile.server_host, "-path", profile.transport_path, "-listen", "127.0.0.1:51820"],
            stdout=subprocess.DEVNULL,
            stderr=self._relay_log,
            text=True,
            creationflags=no_console_flags(),
        )
        self.kind = kind
        time.sleep(0.7)
        if self.relay.poll() is not None:
            detail = ""
            try:
                self._relay_log.flush()
                detail = log_path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                detail = ""
            self.stop_relay()
            message = f"{kind.upper()}-транспорт не запустился."
            if detail:
                message += " " + detail.splitlines()[-1][:300]
            raise RuntimeError(message)
        self.active = True
        if mode == "all" and not excluded:
            self.start_tunnel(profile)
        else:
            self.install_tunnel()
        if driver is not None:
            windows_apps.wait_for_adapter(*tunnel_ips(profile))
            driver.configure(app_paths, addresses)
        self.watch_relay(self.relay)

    def start_tunnel(self, profile):
        self.write_config(profile)
        self.install_tunnel()

    def install_tunnel(self):
        if sys.platform == "win32":
            executable = windows_amneziawg()
            result = run([str(executable), "/installtunnelservice", str(self.config_path)], 45)
        else:
            result = run(tunnel_command("up", self.config_path), 90)
        if result.returncode:
            raise RuntimeError(clean_error(result))

    def disconnect(self):
        try:
            if self.app_driver is not None:
                driver, self.app_driver = self.app_driver, None
                driver.close()
        finally:
            self._disconnect_tunnel()

    def _disconnect_tunnel(self):
        if self.active and sys.platform == "win32":
            executable = windows_amneziawg()
            run([str(executable), "/uninstalltunnelservice", "kawoll"], 45)
        elif self.active:
            if self.config_path.exists():
                run(tunnel_command("down", self.config_path), 90)
        self.active = False
        self.stop_relay()

    def stop_relay(self):
        if self.relay is not None:
            process, self.relay = self.relay, None
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        log = getattr(self, "_relay_log", None)
        if log is not None:
            try:
                log.close()
            except OSError:
                pass
            self._relay_log = None
        self.kind = None

    def watch_relay(self, process):
        """Следит за транспортным процессом после успешного старта.

        Раньше при его падении туннель оставался поднятым: интерфейс жив,
        а пакеты уже не идут — в интерфейсе «подключено», интернета нет.
        """

        def wait():
            code = process.wait()
            if self.relay is not process:
                return  # остановили сами во время отключения
            try:
                with open(self.directory / "relay.log", "a", encoding="utf-8", errors="replace") as log:
                    log.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} relay exited with code {code}\n")
            except OSError:
                pass
            try:
                self.disconnect()
            except Exception:
                pass
            callback = self.on_relay_exit
            if callback is not None:
                try:
                    callback(code)
                except Exception:
                    pass

        threading.Thread(target=wait, daemon=True).start()

    def write_config(self, profile, *, relay_ip=None, settings=None, app_split=False):
        if settings is None:
            settings = self.current_settings
        mode = split_mode(settings)
        if (mode != "all" or app_split) and relay_ip is None:
            raise RuntimeError("Не выбран адрес транспорта для раздельного туннелирования")
        allowed = resolve_routes(settings.get("rules", ""), mode, relay_ip=relay_ip, force_split=app_split)
        _, ipv6 = tunnel_ips(profile)
        dns_addresses = DNS4 if mode == "all" and not app_split else SPLIT_DNS
        dns = ("DNS = " + ", ".join(dns_addresses) if sys.platform == "win32" else
               "PostUp = resolvectl dns %i " + " ".join(dns_addresses) + "\n"
               "PostUp = resolvectl domain %i '~.'\n"
               # UFW по умолчанию блокирует входящие на новый интерфейс, из-за
               # чего отбрасываются DNS-ответы и данные, пришедшие из туннеля.
               "PostUp = command -v ufw >/dev/null 2>&1 && ufw --force allow in on %i >/dev/null 2>&1 || true\n"
               # awg-quick removes the link before PostDown. Revert while
               # the link exists, then regenerate resolved's uplink file.
               "PreDown = resolvectl revert %i || true\n"
               "PostDown = /usr/bin/systemctl try-restart systemd-resolved.service || true")
        # Relay-клиент ходит к серверу по физическому интерфейсу. После поднятия
        # туннеля маршрут по умолчанию уводит его пакеты в туннель, и получается
        # петля: handshake проходит, данные — нет. Более specific /32 через
        # физический шлюз оставляет трафик relay снаружи туннеля.
        bypass = ("\n".join(relay_endpoint_routes(profile.server_host))
                  if mode == "all" and sys.platform != "win32" else "")
        # На Linux установленный модуль AmneziaWG отвергает HeaderProtectionKey
        # при awg setconf (Invalid argument), поэтому серверный профиль его не содержит.
        header = f"HeaderProtectionKey = {profile.header_key}\n" if sys.platform == "win32" else ""
        text = f"""[Interface]
PrivateKey = {profile.private_key}
Address = {profile.address}, {ipv6}/128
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


def tunnel_ips(profile):
    address = str(ipaddress.ip_interface(profile.address).ip)
    return address, "fd00:77::" + address.replace(".", ":")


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


SUDO_HELPER = Path("/usr/local/libexec/kawoll-tunnel")


def tunnel_command(action, config_path):
    """Команда запуска/остановки туннеля на Linux.

    Если установлен ограниченный помощник kawoll-tunnel (NOPASSWD), он не
    спрашивает пароль. Иначе используется pkexec с обычным запросом пароля.
    """
    sudo = shutil.which("sudo")
    if sudo and SUDO_HELPER.is_file():
        return [sudo, "-n", str(SUDO_HELPER), action, str(config_path)]
    executable = shutil.which("awg-quick")
    if not executable:
        raise RuntimeError("Установите пакеты amneziawg и amneziawg-tools")
    elevation = shutil.which("pkexec")
    if not elevation:
        raise RuntimeError("Для запуска VPN требуется pkexec")
    return [elevation, executable, action, str(config_path)]


def run(command, timeout):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                          creationflags=no_console_flags())


def no_console_flags():
    return subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def clean_error(result):
    text = (result.stderr or result.stdout or "Ошибка запуска AmneziaWG").strip()
    lowered = text.lower()
    if any(marker in lowered for marker in
           ("a password is required", "no askpass program", "no tty present")):
        return ("Беспарольный запуск туннеля не настроен. Выполните ещё раз "
                "./install-linux.sh, чтобы установить помощник kawoll-tunnel.")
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


def resolve_relay_ip(host, port):
    try:
        answers = socket.getaddrinfo(host, int(port), socket.AF_UNSPEC, socket.SOCK_DGRAM)
    except socket.gaierror as error:
        raise RuntimeError("Не удалось определить адрес VPN-сервера") from error
    for family, kind, proto, _, sockaddr in answers:
        if family not in (socket.AF_INET, socket.AF_INET6):
            continue
        address = ipaddress.ip_address(sockaddr[0])
        if address.is_unspecified or address.is_loopback or address.is_link_local:
            continue
        try:
            # UDP connect only asks the OS for a route; it sends no packets.
            with socket.socket(family, kind, proto) as probe:
                probe.connect(sockaddr)
        except OSError:
            continue
        return address
    raise RuntimeError("Нет маршрута к VPN-серверу до запуска туннеля")


def monitor_process(process, callback):
    def wait():
        code = process.wait()
        callback(code)
    threading.Thread(target=wait, daemon=True).start()
