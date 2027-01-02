from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock

from wallet.domain.address import Address
from wallet.domain.amount import Amount
from wallet.domain.enums import Network


@dataclass
class Wallet:
    """Datenklasse zur Repräsentation von Wallets"""

    _name: str
    _network: Network
    _xpub: str
    _prkey: str  # in WIF (Wallet import Format)
    _id: int | None = None
    _addresses: list[Address] = field(default_factory=list)
    _index: int = 0
    _lock_address_change: Lock = field(default_factory=Lock)

    def __init__(
        self,
        name: str,
        network: Network,
        xpub: str,
        prkey: str,
        index: int = 0,
        id: int | None = None,
    ):
        """Erzeugt ein neues Objekt, das ein Wallet repräsentiert

        Args:
            name: Name des Wallet als String
            network: Netzwerk in dem das Wallet arbeitet als Network
            xpub: Öffentliche Schlüssel des Wallets, welcher zum Ableiten von Adressen benötig wird als String
            prkey: Priavter Schlüssel de Wallets, welcher zum Ableiten von privaten Adressschlüsseln benötig wird als String
            index: Anzahl der Adressen die bereits im Wallet erzeugt wurden als int
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._name = name
        self._network = network
        self._id = id
        self._xpub = xpub
        self._prkey = prkey
        self._index = index
        self._addresses = []
        self._lock_address_change = Lock()

    def next_index(self) -> int:
        """Liefert die Index der nächsten noch nicht genutzen Adresse

        Returns:
            Index der nächsten ungenutzten Adresse als int
        """
        return self._index + 1

    def increment_index(self) -> None:
        """Inkrementiert den Index"""
        self._index += 1

    def total_balance(self) -> Amount:
        """Liefert die Summe aller Adressen des Wallets zurück

        Returns:
            Gesamtbetrag des Wallets als Amountobjekt
        """
        with self._lock_address_change:
            amount = Amount.from_str("0")
            for address in self._addresses:
                amount += address.get_balance()
            return amount

    ###################################
    # Getter
    ###################################

    def get_id(self) -> int | None:
        """Getter für die Id des korrespondierenden Datenbankobjekts

        Returns:
            Id des korrespondierenden Datenbankobjekts als int
        """
        return self._id

    def get_name(self) -> str:
        """Getter für den Namen des Wallets.

        Returns:
            Name des Wallets als String
        """
        return self._name

    def get_network(self) -> Network:
        """Getter des Netzwerks in dem das Wallet arbeitet.

        Returns:
            Netzwerk als Network
        """
        return self._network

    def get_xpub(self) -> str:
        """Getter für öffentlichen Schlüssel des Wallets.

        Returns:
            Öffentlichen Schlüssel des Wallets als String
        """
        return self._xpub

    def get_prkey(self) -> str:
        """Getter für privaten Schlüssel des Wallets.

        Returns:
            Privaten Schlüssel des Wallets als String
        """
        return self._prkey

    def get_addresses(self) -> list[Address]:
        """Liefert Lister aller im Wallet enthaltener Adressen zurück.

        Returns:
            Adressen des Wallet als Liste von Addressobjekten
        """
        with self._lock_address_change:
            # Avoid giving out Addresses if Amount is culculated
            return self._addresses

    def get_index(self) -> int:
        """Liefert aktuellen Indes des Wallets zurück.

        Returns:
            Index als int
        """
        return self._index

    ###################################
    # Setter
    ###################################

    # Used after saving newly created Wallet
    def set_id(self, id: int) -> None:
        """Setter für die Id des korrespondierenden Datenbankobjekts.

        Args:
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._id = id

    # Used by name change
    def set_name(self, name: str) -> None:
        """Setter für den Namen des Wallet

        Args:
            name: Name des Wallets als String
        """
        self._name = name

    # Network and Keys can not be changed

    # add Address to Wallet
    def add_address(self, address: Address) -> None:
        """Fügt eine neue Adresse dem Wallet hinzu.

        Args:
            address: Adresse als Addressobjekt
        """
        with self._lock_address_change:
            self._addresses.append(address)
