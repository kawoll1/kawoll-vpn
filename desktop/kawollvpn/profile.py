import base64
import ipaddress
import json
import re
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption


@dataclass
class Profile:
    private_key: str
    server_host: str = "vvv.kawoll.pro"
    quic_port: str = "443"
    tls_port: str = "443"
    transport_path: str = ""
    address: str = ""
    server_key: str = ""
    header_key: str = ""

    @classmethod
    def generate(cls):
        key = X25519PrivateKey.generate()
        return cls(private_key=encode_key(key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())))

    @classmethod
    def from_dict(cls, values):
        if values.get("format") != 1:
            raise ValueError("Неподдерживаемый формат профиля")
        profile = cls(
            private_key=values["privateKey"],
            server_host=values["serverHost"],
            quic_port=str(values["quicPort"]),
            tls_port=str(values["tlsPort"]),
            transport_path=values["transportPath"],
            address=values["address"],
            server_key=values["serverKey"],
            header_key=values["headerKey"],
        )
        profile.validate()
        return profile

    @classmethod
    def from_json(cls, text):
        try:
            return cls.from_dict(json.loads(text))
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise ValueError("Неверный файл профиля") from error

    def to_dict(self):
        return {
            "format": 1,
            "privateKey": self.private_key,
            "serverHost": self.server_host,
            "quicPort": self.quic_port,
            "tlsPort": self.tls_port,
            "transportPath": self.transport_path,
            "address": self.address,
            "serverKey": self.server_key,
            "headerKey": self.header_key,
        }

    def public_key(self):
        private = X25519PrivateKey.from_private_bytes(decode_key(self.private_key))
        return encode_key(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))

    def native_config(self, endpoint_port="51821"):
        """Обычный конфиг AmneziaWG с прямым подключением к серверу.

        Нужен для клиентов, которые умеют раздельное туннелирование по
        приложениям, но не поддерживают наш QUIC/TLS-транспорт. Содержит
        закрытый ключ.
        """
        self.validate()
        address = ipaddress.ip_interface(self.address)
        ipv6 = "fd00:77::" + str(address.ip).replace(".", ":") + "/128"
        return f"""[Interface]
PrivateKey = {self.private_key}
Address = {self.address}, {ipv6}
DNS = 1.1.1.1, 1.0.0.1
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

[Peer]
PublicKey = {self.server_key}
Endpoint = {self.server_host}:{endpoint_port}
AllowedIPs = 0.0.0.0/0, ::/0
PersistentKeepalive = 5
"""

    def validate(self):
        decode_key(self.private_key)
        decode_key(self.server_key)
        decode_key(self.header_key)
        if not re.fullmatch(r"[A-Za-z0-9.-]+", self.server_host):
            raise ValueError("Неверный домен сервера")
        for port in (self.quic_port, self.tls_port):
            if not port.isdigit() or not 1 <= int(port) <= 65535:
                raise ValueError("Неверный порт")
        if not self.transport_path.startswith("/") or any(c in self.transport_path for c in "?#"):
            raise ValueError("Неверный HTTP-путь")
        address = ipaddress.ip_interface(self.address)
        if address.version != 4 or address.network.prefixlen != 32:
            raise ValueError("VPN-адрес должен быть IPv4 с маской /32")


def decode_key(value):
    try:
        decoded = base64.b64decode(value, validate=True)
    except Exception as error:
        raise ValueError("Неверный ключ") from error
    if len(decoded) != 32:
        raise ValueError("Неверный ключ")
    return decoded


def encode_key(value):
    return base64.b64encode(value).decode("ascii")
