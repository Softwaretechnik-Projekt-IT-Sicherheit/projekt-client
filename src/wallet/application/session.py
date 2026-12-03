from __future__ import annotations

from types import TracebackType

from wallet.domain import User
from wallet.infrastructure import CryptoService


class Session:
    # Angemeldeter Nutzer samt abgeleitetem Schlüssel – nur im Speicher

    def __init__(self, user: User, key: bytes, crypto: CryptoService) -> None:
        self.user: User = user
        self._key: bytearray | None = bytearray(key)
        self._crypto: CryptoService = crypto

    @property
    def key(self) -> bytes:
        if self._key is None:
            raise RuntimeError("Session ist geschlossen")
        return bytes(self._key)

    @property
    def is_open(self) -> bool:
        return self._key is not None

    def close(self) -> None:
        # Verwirft den Schlüssel Mehrfacher Aufruf ist harmlos
        if self._key is not None:
            for i in range(len(self._key)):
                self._key[i] = 0
            self._key = None
        self._crypto.clear_masterkey()

    def __enter__(self) -> Session:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        state = "open" if self.is_open else "closed"
        return f"Session(user={self.user.get_username()!r}, {state})"
