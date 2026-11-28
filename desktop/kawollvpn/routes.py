"""Translate destination rules to a single peer's AllowedIPs."""

import ipaddress
import json
import re
import socket


MODES = ("all", "include", "bypass")
DEFAULTS = tuple(map(ipaddress.ip_network, ("0.0.0.0/0", "::/0")))
DNS4 = ("1.1.1.1", "1.0.0.1")
SPLIT_DNS = DNS4 + ("2606:4700:4700::1111", "2606:4700:4700::1001")
LOCAL_ENDPOINTS = tuple(map(ipaddress.ip_network, ("127.0.0.0/8", "::1/128")))
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE | re.ASCII)
MAX_ROUTES = 1024  # Keep the config under the Linux helper's 64 KiB limit.


def split_mode(settings):
    rules = settings.get("rules", "")
    # Legacy settings: a nonblank string enabled the include list implicitly.
    return settings.get("split_mode", "all" if isinstance(rules, str) and not rules.strip() else "include")


def parse_rules(mode, rules):
    if mode not in MODES:
        raise ValueError("Неизвестный режим раздельного туннелирования")
    if mode == "all":
        return []
    if not isinstance(rules, str):
        raise ValueError("Список доменов и IP должен быть текстом")
    entries = [item.strip() for item in re.split(r"[,\n]", rules) if item.strip()]
    if not entries:
        raise ValueError("Введите хотя бы один домен, IP-адрес или подсеть")
    if len(entries) > MAX_ROUTES:
        raise ValueError("Слишком много правил раздельного туннелирования")
    result = []
    for entry in entries:
        if "%" not in entry:  # Scoped IPv6 addresses cannot be routed by AllowedIPs.
            try:
                result.append(ipaddress.ip_network(entry, strict=False))
                continue
            except ValueError:
                pass
        try:
            domain = entry.encode("idna").decode("ascii").lower()
        except UnicodeError:
            domain = ""
        name = domain.removesuffix(".")
        labels = name.split(".")
        if len(name) > 253 or len(labels) < 2 or labels[-1].isdigit() or not all(map(LABEL.fullmatch, labels)):
            raise ValueError(f"Неверный домен, IP-адрес или подсеть: {entry[:100]}")
        result.append(domain)
    return list(dict.fromkeys(result))


def import_amnezia_sites(text, existing=""):
    data = json.loads(text)
    if not isinstance(data, list) or not data or len(data) > MAX_ROUTES:
        raise ValueError("Ожидается непустой список сайтов AmneziaVPN")
    entries = parse_rules("include", existing) if existing.strip() else []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("hostname"), str):
            raise ValueError("В записи списка сайтов отсутствует имя")
        ips = item.get("ips", [])
        single = item.get("ip", "")
        if not isinstance(ips, list) or not isinstance(single, str):
            raise ValueError("Неверный формат адресов списка сайтов")
        explicit = ips + ([single] if single else [])
        for value in explicit or [item["hostname"]]:
            if not isinstance(value, str) or len(parsed := parse_rules("include", value)) != 1:
                raise ValueError("Неверная запись списка сайтов")
            if explicit and isinstance(parsed[0], str):
                raise ValueError("В поле адресов разрешены только IP и подсети")
            entries.append(parsed[0])
        if len(entries) > 2 * MAX_ROUTES:
            raise ValueError("Слишком много адресов в списке сайтов")
    normalized = list(dict.fromkeys(str(entry.network_address) if not isinstance(entry, str) and
                                   entry.prefixlen == entry.max_prefixlen else str(entry) for entry in entries))
    result = "\n".join(normalized)
    parse_rules("include", result)
    return result


def lookup_networks(domain):
    try:
        answers = socket.getaddrinfo(domain, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise RuntimeError(f"Не удалось определить адреса домена {domain}") from error
    networks = set()
    for family, _, _, _, sockaddr in answers:
        if family in (socket.AF_INET, socket.AF_INET6) and "%" not in sockaddr[0]:
            address = ipaddress.ip_address(sockaddr[0])
            if not (address.is_unspecified or (len(sockaddr) == 4 and sockaddr[3])):
                networks.add(ipaddress.ip_network(address))
    if not networks:
        raise RuntimeError(f"Не удалось определить адреса домена {domain}")
    return networks


def subtract(networks, excluded):
    for hole in excluded:
        result = []
        for network in networks:
            if network.version != hole.version or not network.overlaps(hole):
                result.append(network)
            elif hole.subnet_of(network):
                result.extend(network.address_exclude(hole))
        networks = result
    return networks


def collapse(networks):
    return [network for version in (4, 6) for network in
            ipaddress.collapse_addresses(item for item in networks if item.version == version)]


def resolve_routes(rules, mode=None, *, relay_ip=None, force_split=False):
    if mode is None:  # Existing in-process callers without a mode.
        mode = split_mode({"rules": rules})
    entries = parse_rules(mode, rules)
    if mode == "all" and not force_split:
        return ", ".join(map(str, DEFAULTS))
    networks = set()
    for entry in entries:
        networks.update(lookup_networks(entry) if isinstance(entry, str) else (entry,))
        if len(networks) > MAX_ROUTES:
            raise ValueError("Слишком много адресов для раздельного туннелирования")

    reserved = list(LOCAL_ENDPOINTS)
    if relay_ip is not None:
        if str(relay_ip) in SPLIT_DNS:
            raise RuntimeError("Адрес транспорта совпадает с DNS-сервером туннеля")
        reserved.append(ipaddress.ip_network(relay_ip))
    listed = collapse(networks)
    selected = listed if mode == "include" else subtract(DEFAULTS, listed)
    dns = map(ipaddress.ip_network, SPLIT_DNS)
    selected = subtract(collapse([*selected, *dns]), reserved)
    # AmneziaWG Windows applies a tunnel-wide firewall if either family has
    # a /0, even if the other family has explicit exceptions. Never emit /0
    # in split mode, including after collapsing or adding DNS exceptions.
    selected = [part for network in selected
                for part in (network.subnets() if network.prefixlen == 0 else (network,))]
    selected.sort(key=lambda network: (network.version, int(network.network_address), network.prefixlen))
    if len(selected) > MAX_ROUTES:
        raise ValueError("Слишком много маршрутов; сократите список или объедините соседние подсети")
    return ", ".join(map(str, selected))
