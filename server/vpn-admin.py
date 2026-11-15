#!/usr/bin/env python3
import argparse
import base64
import ipaddress
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys

STATE_DIR = pathlib.Path(os.environ.get("PROTOCOL_VPN_STATE_DIR", "/etc/amnezia/protocol-vpn"))
CONFIG_DIR = pathlib.Path(os.environ.get("AWG_CONFIG_DIR", "/etc/amnezia/amneziawg"))
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def fail(message):
    raise ValueError(message)


def read_env():
    path = STATE_DIR / "server.env"
    values = {}
    if not path.exists():
        fail(f"Нет файла {path}; выполните установку сервера")
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator:
            fail(f"Неверная строка в server.env: {key}")
        values[key] = value
    return values


def validate_key(value, label="публичный ключ"):
    try:
        decoded = base64.b64decode(value, validate=True)
    except Exception:
        fail(f"Неверный {label}: ожидается base64")
    if len(decoded) != 32:
        fail(f"Неверный {label}: ожидается 32 байта")
    return value


def load_peers():
    path = STATE_DIR / "peers.json"
    if not path.exists():
        return []
    peers = json.loads(path.read_text())
    if not isinstance(peers, list):
        fail("Неверный формат peers.json")
    return peers


def atomic_write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save_peers(peers):
    atomic_write(STATE_DIR / "peers.json", json.dumps(peers, indent=2) + "\n")


def generate_awg_key():
    try:
        result = subprocess.run(
            ["awg", "genkey"], check=True, capture_output=True, text=True
        )
    except FileNotFoundError:
        fail("Команда awg не найдена; установите AmneziaWG")
    return validate_key(result.stdout.strip(), "закрытый ключ")


def initialize(_args):
    STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o750)
    private_key_path = STATE_DIR / "server-private.key"
    header_key_path = STATE_DIR / "header-protection.key"
    if private_key_path.exists() or header_key_path.exists():
        fail("Сервер уже инициализирован; повторная генерация ключей запрещена")
    atomic_write(private_key_path, generate_awg_key() + "\n")
    atomic_write(
        header_key_path, base64.b64encode(secrets.token_bytes(32)).decode() + "\n"
    )
    if not (STATE_DIR / "peers.json").exists():
        save_peers([])
    print("Серверные ключи созданы. Значения ключей не выводятся.")


def add_peer(args):
    env = read_env()
    peers = load_peers()
    name = args.name.lower()
    if not NAME_PATTERN.fullmatch(name):
        fail("Имя должно начинаться с латинской буквы и содержать только a-z, 0-9, _, -")
    public_key = validate_key(args.public_key)
    if any(peer["name"] == name for peer in peers):
        fail("Пользователь уже существует")
    if any(peer["public_key"] == public_key for peer in peers):
        fail("Этот публичный ключ уже назначен другому пользователю")
    if len(peers) >= int(env["AWG_MAX_PEERS"]):
        fail(f"Достигнуто максимальное число peers: {env['AWG_MAX_PEERS']}")
    network = ipaddress.ip_network(env["AWG_NETWORK"])
    used = {ipaddress.ip_address(peer["address"].split("/")[0]) for peer in peers}
    available = next((address for address in network.hosts() if address not in used and address != network.network_address + 1), None)
    if available is None:
        fail("В сети не осталось адресов")
    peers.append({"name": name, "public_key": public_key, "address": f"{available}/32"})
    save_peers(peers)
    print(f"Добавлен {name}: {available}/32")


def revoke_peer(args):
    peers = load_peers()
    remaining = [peer for peer in peers if peer["name"] != args.name]
    if len(remaining) == len(peers):
        fail("Пользователь не найден")
    save_peers(remaining)
    print(f"Пользователь {args.name} отозван; выполните vpn-admin apply")


def list_peers(_args):
    for peer in load_peers():
        print(f"{peer['name']}\t{peer['address']}\t{peer['public_key']}")


def build_config():
    env = read_env()
    private_key = validate_key((STATE_DIR / "server-private.key").read_text().strip(), "закрытый ключ")
    header_key = validate_key((STATE_DIR / "header-protection.key").read_text().strip(), "ключ защиты заголовков")
    interface = env["AWG_INTERFACE"]
    if not re.fullmatch(r"[a-zA-Z0-9_=+.-]{1,15}", interface):
        fail("Недопустимое имя интерфейса")
    lines = [
        "[Interface]",
        f"PrivateKey = {private_key}",
        f"Address = {env['AWG_SERVER_ADDRESS']}",
        f"ListenPort = {env['AWG_LISTEN_PORT']}",
        f"MTU = {env['AWG_MTU']}",
        "Jc = 4",
        "Jmin = 8",
        "Jmax = 80",
        "S1 = 32",
        "S2 = 32",
        "S3 = 32",
        "S4 = 32",
        "H1 = 1",
        "H2 = 2",
        "H3 = 3",
        "H4 = 4",
        f"HeaderProtectionKey = {header_key}",
        "ContentPaddingAddition = 0-32",
        "RekeyAfterTime = 110-120",
        "RekeyTimeout = 5-10",
        "RejectAfterTime = 170-180",
        "KeepaliveTimeout = 20-30",
        "MaxHandshakeAttempts = 3-6",
        "RandomTrailers = on",
        "DisableCookies = on",
    ]
    for peer in load_peers():
        validate_key(peer["public_key"])
        address = ipaddress.ip_interface(peer["address"])
        if address.network.prefixlen != 32:
            fail(f"Адрес peer {peer['name']} должен иметь маску /32")
        lines.extend(["", f"# {peer['name']}", "[Peer]", f"PublicKey = {peer['public_key']}", f"AllowedIPs = {address}"])
    return "\n".join(lines) + "\n"


def write_config(_args):
    env = read_env()
    path = CONFIG_DIR / f"{env['AWG_INTERFACE']}.conf"
    atomic_write(path, build_config())
    print(f"Конфигурация записана в {path}")


def apply(args):
    write_config(args)
    env = read_env()
    subprocess.run(["systemctl", "restart", f"awg-quick@{env['AWG_INTERFACE']}"], check=True)
    subprocess.run(["systemctl", "enable", f"awg-quick@{env['AWG_INTERFACE']}"], check=True)
    print("Служба AmneziaWG перезапущена")


def check(_args):
    env = read_env()
    peers = load_peers()
    if len(peers) > int(env["AWG_MAX_PEERS"]):
        fail("Количество peers превышает AWG_MAX_PEERS")
    ipaddress.ip_interface(env["AWG_SERVER_ADDRESS"])
    int(env["AWG_LISTEN_PORT"])
    build_config()
    print(f"Конфигурация корректна; peers: {len(peers)}")


def main():
    parser = argparse.ArgumentParser(description="Управление частным AmneziaWG-сервером")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function in [("init", initialize), ("list", list_peers), ("write-config", write_config), ("apply", apply), ("check", check)]:
        subcommand = commands.add_parser(name)
        subcommand.set_defaults(func=function)
    add = commands.add_parser("add")
    add.add_argument("name")
    add.add_argument("public_key")
    add.set_defaults(func=add_peer)
    revoke = commands.add_parser("revoke")
    revoke.add_argument("name")
    revoke.set_defaults(func=revoke_peer)
    args = parser.parse_args()
    try:
        args.func(args)
    except (ValueError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
        print(f"vpn-admin: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
