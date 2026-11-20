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

# Параметры обфускации должны совпадать с профилями клиентов.
# Менять их можно только одновременно с выпуском новых профилей.
AWG_PARAMETERS = (
    ("Jc", "4"),
    ("Jmin", "8"),
    ("Jmax", "80"),
    ("S1", "32"),
    ("S2", "32"),
    ("S3", "0"),
    ("S4", "0"),
    ("H1", "1"),
    ("H2", "2"),
    ("H3", "3"),
    ("H4", "4"),
    ("ContentPaddingAddition", "0"),
    ("RekeyAfterTime", "110-120"),
    ("RekeyTimeout", "5-10"),
    ("RejectAfterTime", "170-180"),
    ("KeepaliveTimeout", "20-30"),
    ("MaxHandshakeAttempts", "3-6"),
    ("RandomTrailers", "off"),
    ("DisableCookies", "on"),
)

SECRET_INTERFACE_KEYS = {"PrivateKey", "HeaderProtectionKey"}

# Эти ключи peer задаются во время работы или являются значением по умолчанию,
# поэтому их отсутствие в сгенерированном конфиге не считается изменением.
VOLATILE_PEER_KEYS = {"Endpoint", "AdvancedSecurity"}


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


def parse_config(contents):
    interface = {}
    peers = []
    section = None
    current_peer = None
    comment = None
    for raw_line in contents.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            comment = line[1:].strip()
            continue
        if line == "[Interface]":
            section = "interface"
            comment = None
            continue
        if line == "[Peer]":
            section = "peer"
            current_peer = {"comment": comment, "allowed_ips": []}
            peers.append(current_peer)
            comment = None
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if section == "interface":
            if key == "Address":
                interface.setdefault("Address", []).append(value)
            else:
                interface[key] = value
        elif section == "peer" and current_peer is not None:
            if key in VOLATILE_PEER_KEYS:
                continue
            if key == "AllowedIPs":
                current_peer["allowed_ips"] = [
                    item.strip() for item in value.split(",") if item.strip()
                ]
            else:
                current_peer[key.lower()] = value
    for peer in peers:
        peer["allowed_ips"].sort()
    return {"interface": interface, "peers": peers}


def canonical_config(contents):
    parsed = parse_config(contents)
    interface = {
        key: sorted(value) if isinstance(value, list) else value
        for key, value in parsed["interface"].items()
    }
    peers = sorted(parsed["peers"], key=lambda peer: peer.get("publickey", ""))
    return {"interface": interface, "peers": peers}


def format_value(key, value):
    if key in SECRET_INTERFACE_KEYS:
        return "<скрыто>"
    if isinstance(value, list):
        return ", ".join(value) if value else "<нет>"
    return str(value)


def compare_configs(current, generated):
    current_config = canonical_config(current)
    generated_config = canonical_config(generated)
    differences = []
    current_interface = current_config["interface"]
    generated_interface = generated_config["interface"]
    for key in sorted(set(current_interface) | set(generated_interface)):
        if current_interface.get(key) != generated_interface.get(key):
            differences.append(
                "Interface {}: сейчас {}, будет {}".format(
                    key,
                    format_value(key, current_interface.get(key)),
                    format_value(key, generated_interface.get(key)),
                )
            )
    current_peers = {peer.get("publickey"): peer for peer in current_config["peers"]}
    generated_peers = {peer.get("publickey"): peer for peer in generated_config["peers"]}
    for key in sorted(set(current_peers) | set(generated_peers)):
        current_peer = current_peers.get(key)
        generated_peer = generated_peers.get(key)
        if current_peer is None:
            differences.append("Peer {}: будет добавлен".format(key))
            continue
        if generated_peer is None:
            differences.append("Peer {}: будет удалён".format(key))
            continue
        for field in sorted(set(current_peer) | set(generated_peer)):
            if field == "comment":
                continue
            if current_peer.get(field) != generated_peer.get(field):
                differences.append(
                    "Peer {} {}: сейчас {}, будет {}".format(
                        key,
                        field,
                        format_value(field, current_peer.get(field)),
                        format_value(field, generated_peer.get(field)),
                    )
                )
    return differences


def peer_ipv6_address(env, address):
    network_value = env.get("AWG_IPV6_NETWORK", "")
    if not network_value:
        return None
    network = ipaddress.ip_network(network_value)
    if network.version != 6 or network.prefixlen != 64:
        fail("AWG_IPV6_NETWORK должен быть сетью IPv6 с маской /64")
    groups = network.network_address.exploded.split(":")
    groups[-4:] = str(address).split(".")
    return str(ipaddress.ip_interface(":".join(groups) + "/128"))


def unique_peer_name(peers, preferred):
    candidate = preferred
    suffix = 2
    while any(peer["name"] == candidate for peer in peers):
        candidate = f"{preferred}-{suffix}"
        suffix += 1
    return candidate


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
    available = next(
        (
            address
            for address in network.hosts()
            if address not in used and address != network.network_address + 1
        ),
        None,
    )
    if available is None:
        fail("В сети не осталось адресов")
    peer = {
        "name": name,
        "public_key": public_key,
        "address": f"{available}/32",
    }
    ipv6_address = peer_ipv6_address(env, available)
    if ipv6_address:
        peer["ipv6_address"] = ipv6_address
    peers.append(peer)
    save_peers(peers)
    print(f"Добавлен {name}: {peer['address']}" + (f", {ipv6_address}" if ipv6_address else ""))


def revoke_peer(args):
    peers = load_peers()
    remaining = [peer for peer in peers if peer["name"] != args.name]
    if len(remaining) == len(peers):
        fail("Пользователь не найден")
    save_peers(remaining)
    print(f"Пользователь {args.name} отозван; выполните vpn-admin apply")


def list_peers(_args):
    for peer in load_peers():
        addresses = peer["address"]
        if peer.get("ipv6_address"):
            addresses = f"{addresses}, {peer['ipv6_address']}"
        print(f"{peer['name']}\t{addresses}\t{peer['public_key']}")


def interface_addresses(env):
    addresses = [
        value.strip()
        for value in env["AWG_SERVER_ADDRESS"].split(",")
        if value.strip()
    ]
    if not addresses:
        fail("AWG_SERVER_ADDRESS пуст")
    for address in addresses:
        ipaddress.ip_interface(address)
    return addresses


def build_config():
    env = read_env()
    private_key = validate_key(
        (STATE_DIR / "server-private.key").read_text().strip(), "закрытый ключ"
    )
    interface = env["AWG_INTERFACE"]
    if not re.fullmatch(r"[a-zA-Z0-9_=+.-]{1,15}", interface):
        fail("Недопустимое имя интерфейса")
    lines = ["[Interface]"]
    lines.extend(f"Address = {address}" for address in interface_addresses(env))
    lines.extend(
        [
            f"MTU = {env['AWG_MTU']}",
            f"ListenPort = {env['AWG_LISTEN_PORT']}",
            f"PrivateKey = {private_key}",
        ]
    )
    lines.extend(f"{key} = {value}" for key, value in AWG_PARAMETERS)
    seen_keys = set()
    seen_addresses = set()
    for peer in load_peers():
        validate_key(peer["public_key"])
        if peer["public_key"] in seen_keys:
            fail(f"Публичный ключ peer {peer['name']} повторяется")
        seen_keys.add(peer["public_key"])
        address = ipaddress.ip_interface(peer["address"])
        if address.network.prefixlen != 32:
            fail(f"Адрес peer {peer['name']} должен иметь маску /32")
        allowed = [str(address)]
        if peer.get("ipv6_address"):
            ipv6 = ipaddress.ip_interface(peer["ipv6_address"])
            if ipv6.version != 6 or ipv6.network.prefixlen != 128:
                fail(f"IPv6-адрес peer {peer['name']} должен иметь маску /128")
            allowed.append(str(ipv6))
        for item in allowed:
            if item in seen_addresses:
                fail(f"Адрес {item} назначен более одного раза")
            seen_addresses.add(item)
        lines.extend(
            [
                "",
                f"# {peer['name']}",
                "[Peer]",
                f"PublicKey = {peer['public_key']}",
                f"AllowedIPs = {', '.join(allowed)}",
            ]
        )
    return "\n".join(lines) + "\n"


def config_path(env):
    return CONFIG_DIR / f"{env['AWG_INTERFACE']}.conf"


def write_config(args):
    env = read_env()
    contents = build_config()
    path = pathlib.Path(args.output) if args.output else config_path(env)
    atomic_write(path, contents)
    print(f"Конфигурация записана в {path}")


def import_config(_args):
    env = read_env()
    path = config_path(env)
    if not path.exists():
        fail(f"Нет файла {path}")
    parsed = parse_config(path.read_text())
    config_private_key = parsed["interface"].get("PrivateKey")
    if not config_private_key:
        fail("В конфигурации нет PrivateKey")
    private_key_path = STATE_DIR / "server-private.key"
    if private_key_path.exists():
        if private_key_path.read_text().strip() != config_private_key:
            fail("Приватный ключ сервера в state не совпадает с текущей конфигурацией")
    else:
        atomic_write(private_key_path, config_private_key + "\n")
    peers = []
    for peer in parsed["peers"]:
        public_key = validate_key(peer.get("publickey"))
        ipv4_address = None
        ipv6_address = None
        for allowed in peer["allowed_ips"]:
            address = ipaddress.ip_interface(allowed)
            if address.version == 4:
                ipv4_address = str(address)
            else:
                ipv6_address = str(address)
        if ipv4_address is None:
            fail(f"У peer {public_key} нет IPv4-адреса в AllowedIPs")
        comment = (peer.get("comment") or "").lower()
        name = comment if NAME_PATTERN.fullmatch(comment) else f"peer-{ipv4_address.split('.')[-1].split('/')[0]}"
        peers.append(
            {
                "name": unique_peer_name(peers, name),
                "public_key": public_key,
                "address": ipv4_address,
                "ipv6_address": ipv6_address,
            }
        )
    save_peers(peers)
    print(f"Импортировано peers: {len(peers)}")
    for peer in peers:
        print(f"{peer['name']}\t{peer['address']}")


def apply(args):
    env = read_env()
    contents = build_config()
    path = config_path(env)
    if path.exists() and not args.force:
        differences = compare_configs(path.read_text(), contents)
        if differences:
            print(
                "Конфигурация не применена: сгенерированный конфиг отличается от текущего.",
                file=sys.stderr,
            )
            for difference in differences:
                print(f"  {difference}", file=sys.stderr)
            fail(
                "Сверьте изменения с рабочим конфигом или используйте --force, если они ожидаемы"
            )
    atomic_write(path, contents)
    subprocess.run(["systemctl", "restart", f"awg-quick@{env['AWG_INTERFACE']}"], check=True)
    subprocess.run(["systemctl", "enable", f"awg-quick@{env['AWG_INTERFACE']}"], check=True)
    print("Служба AmneziaWG перезапущена")


def check(_args):
    env = read_env()
    peers = load_peers()
    if len(peers) > int(env["AWG_MAX_PEERS"]):
        fail("Количество peers превышает AWG_MAX_PEERS")
    for address in interface_addresses(env):
        ipaddress.ip_interface(address)
    int(env["AWG_LISTEN_PORT"])
    contents = build_config()
    path = config_path(env)
    if path.exists():
        differences = compare_configs(path.read_text(), contents)
        if differences:
            print("Расхождения с текущим конфигом:", file=sys.stderr)
            for difference in differences:
                print(f"  {difference}", file=sys.stderr)
            fail("Сгенерированная конфигурация не совпадает с рабочей")
    print(f"Конфигурация корректна; peers: {len(peers)}")


def main():
    parser = argparse.ArgumentParser(description="Управление частным AmneziaWG-сервером")
    commands = parser.add_subparsers(dest="command", required=True)
    simple_commands = [
        ("init", initialize),
        ("import", import_config),
        ("list", list_peers),
        ("apply", apply),
        ("check", check),
    ]
    for name, function in simple_commands:
        subcommand = commands.add_parser(name)
        subcommand.set_defaults(func=function)
    write = commands.add_parser("write-config")
    write.add_argument("--output", help="записать конфигурацию в указанный файл")
    write.set_defaults(func=write_config)
    apply_command = commands.choices["apply"]
    apply_command.add_argument(
        "--force", action="store_true", help="применить конфиг даже при отличиях от текущего"
    )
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
