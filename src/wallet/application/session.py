from __future__ import annotations

from types import TracebackType

from wallet.domain import User
from wallet.infrastructure import CryptoService


class Session:
    """Klasse die eine Session bestehend aus Nutzer, Schlüsseln und Ver- und Entschlüsselungsservice repräsentiert"""

    # Angemeldeter Nutzer samt abgeleitetem Schlüssel – nur im Speicher

    def __init__(self, user: User, key: bytes, crypto: CryptoService) -> None:
        """Erzeugt ein neues Objekt, das eine Session repräsentiert

        Args:
            user: Nutzer als Userobjekt
            key: Masterkey als Bytearray
            crypto: Ver- und Entschlüsselungsservice als CryptoService
        """
        self.user: User = user
        self._key: bytearray | None = bytearray(key)
        self._crypto: CryptoService = crypto

    @property
    def key(self) -> bytes:
        """Getter für Schlüssel.

        Returns:
            Masterkey als Bytearray
        """
        if self._key is None:
            raise RuntimeError("Session ist geschlossen")
        return bytes(self._key)

    @property
    def is_open(self) -> bool:
        """Liefert zurück ob Session aktuell ist.

        Returns:
            Session offen als Bool
        """
        return self._key is not None

    def close(self) -> None:
        """Beendet Session durch das Überschreiben des Schlüssels"""
        # Verwirft den Schlüssel Mehrfacher Aufruf ist harmlos
        if self._key is not None:
            for i in range(len(self._key)):
                self._key[i] = 0
            self._key = None
        self._crypto.clear_masterkey()

    def __enter__(self) -> Session:
        """Zum Arbeiten mit with.

        Returns:
            Gibt sich selbst zurück
        """
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Schließt Session durch aufruf von close()"""
        self.close()

    def __repr__(self) -> str:
        """Repräsentation von Session als String.

        Returns:
            String
        """
        state = "open" if self.is_open else "closed"
        return f"Session(user={self.user.get_username()!r}, {state})"
