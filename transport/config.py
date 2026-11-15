import base64
import ipaddress
from dataclasses import dataclass
from enum import Enum


class TransportKind(Enum):
    QUIC = "quic"
    TLS = "tls"


@dataclass(frozen=True)
class TransportConfig:
    kind: TransportKind
    host: str
    port: int
    server_public_key: str
    server_name: str
    connect_timeout_seconds: float = 10.0

    def __post_init__(self):
        if not 1 <= self.port <= 65535:
            raise ValueError("Порт должен находиться в диапазоне 1-65535")
        if not self.host or any(character.isspace() for character in self.host):
            raise ValueError("Недопустимый адрес сервера")
        if not self.server_name or any(character.isspace() for character in self.server_name):
            raise ValueError("Укажите домен для проверки TLS-сертификата")
        try:
            key = base64.b64decode(self.server_public_key, validate=True)
        except Exception as error:
            raise ValueError("Публичный ключ сервера должен быть в base64") from error
        if len(key) != 32:
            raise ValueError("Публичный ключ сервера должен содержать 32 байта")
        if not 1 <= self.connect_timeout_seconds <= 60:
            raise ValueError("Тайм-аут подключения должен находиться в диапазоне 1-60 секунд")

    @property
    def endpoint(self) -> str:
        try:
            address = ipaddress.ip_address(self.host)
        except ValueError:
            return f"{self.host}:{self.port}"
        if address.version == 6:
            return f"[{self.host}]:{self.port}"
        return f"{self.host}:{self.port}"
