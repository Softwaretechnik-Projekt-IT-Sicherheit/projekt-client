from __future__ import annotations

from dataclasses import dataclass, field

from wallet.domain.wallet import Wallet


@dataclass
class User:
    """Datenklasse zur Repräsentation von Nutzern"""

    _id: int | None
    _username: str
    _password_hash: bytes
    _salt: bytes
    _wallets: list[Wallet] = field(default_factory=list)

    # creates Wallet object (if not from database: id not set yet)
    def __init__(
        self,
        username: str,
        password_hash: bytes,
        salt: bytes,
        id: int | None = None,
    ):
        """Erzeugt ein neues Objekt, das einen Nutzer repräsentiert.

        Args:
            username: Name des Nutzers als String
            password_hash: Passworthash als Bytearray
            salt: Zufällige Bytefolge um Brutforceangriffe zu erschweren als Bytearray
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._id = id
        self._username = username
        self._password_hash = password_hash
        self._salt = salt
        self._wallets = []

    ####################################
    # Getters
    ####################################
    def get_id(self) -> int | None:
        """Getter für die Id korrespondierenden Datenbankobjekts

        Returns:
            Id des korrespondierenden Datenbankobjekts als int
        """
        return self._id

    def get_username(self) -> str:
        """Getter für den Nutzernamen.

        Returns:
            Nutzername als String
        """
        return self._username

    def get_password_hash(self) -> bytes:
        """Getter für den Hashwert des Passworts.

        Returns:
            Passworthash als Bytearray
        """
        return self._password_hash

    def get_salt(self) -> bytes:
        """Getter für das individuelle Salt des Nutzers.

        Returns:
            Salt als Bytearray
        """
        return self._salt

    def get_wallets(self) -> list[Wallet]:
        """Getter für die Wallets des Nutzers.

        Returns:
            Liste aller Wallet des Nutzers als Liste von Walletobjekten
        """
        return self._wallets

    # Get a singel Wallet by its name
    def get_wallet(self, walletname: str) -> Wallet | None:
        """Getter für ein spezielles Wallet.

        Args:
            walletname: Name des gesuchten Wallets als string

        Returns:
            Wallet mit gegebenen Namen als Walletobjekt
        """
        for wallet in self._wallets:
            if wallet.get_name() == walletname:
                return wallet
        return None

    #####################################
    # Setter
    #####################################

    # used when newly created User user first saved in Database
    def set_id(self, id: int) -> None:
        """Setter für die Id des korrespondierenden Datenbankobjekts.

        Args:
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._id = id

    # used when username is changed
    def set_username(self, username: str) -> None:
        """Setter für den Nutzernamen.

        Args:
            username: Nutzername als String
        """
        self._username = username

    # used when password is changed
    def set_password_hash(self, password_hash: bytes) -> None:
        """Setter für das Passwort.

        Args:
            password_hash: Passworthash des neuen Passworts als Bytearray
        """
        self._password_hash = password_hash

    # Salt can not be changed

    # to add a new Wallet
    def add_wallet(self, wallet: Wallet) -> None:
        """Fügt ein neues Wallet dem Nutzer hinzu.

        Args:
            wallet: Wallet als Bytearray
        """
        self._wallets.append(wallet)

    # Wallet can not be removed, because it does not make sens in context of Blockchains
