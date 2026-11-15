from abc import ABC, abstractmethod
from enum import Enum, auto


class TransportState(Enum):
    DISCONNECTED = auto()
    CONNECTING = auto()
    CONNECTED = auto()
    FAILED = auto()


class PacketTransport(ABC):
    @property
    @abstractmethod
    def state(self) -> TransportState:
        pass

    @abstractmethod
    async def connect(self) -> None:
        pass

    @abstractmethod
    async def send(self, packet: bytes) -> None:
        pass

    @abstractmethod
    async def receive(self) -> bytes:
        pass

    @abstractmethod
    async def close(self) -> None:
        pass
