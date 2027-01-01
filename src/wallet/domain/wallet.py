from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock

from wallet.domain.address import Address
from wallet.domain.amount import Amount
from wallet.domain.enums import CHANGE_CHAIN, RECEIVE_CHAIN, Network


@dataclass
class Wallet:
    _name: str
    _network: Network
    _xpub: str
    _prkey: str  # in WIF (Wallet import Format)
    _id: int | None = None
    _addresses: list[Address] = field(default_factory=list)
    _index: int = 0
    _change_index: int = -1
    _lock_address_change: Lock = field(default_factory=Lock)

    def __init__(
        self,
        name: str,
        network: Network,
        xpub: str,
        prkey: str,
        index: int = 0,
        id: int | None = None,
        change_index: int = -1,
    ):
        self._name = name
        self._network = network
        self._id = id
        self._xpub = xpub
        self._prkey = prkey
        # Zähler je Chain = zuletzt vergebener Index der Chain.
        # Empfang: create_wallet vergibt sofort Index 0, daher Start 0.
        # Wechselgeld: frisch angelegte Wallets haben noch keine Change-Adresse, daher Start -1.
        self._index = index
        self._change_index = change_index
        self._addresses = []
        self._lock_address_change = Lock()

    def next_index(self, chain: int = RECEIVE_CHAIN) -> int:
        """Nächster freier Ableitungsindex der Chain (zuletzt vergebener Index + 1)."""
        if chain == RECEIVE_CHAIN:
            return self._index + 1
        if chain == CHANGE_CHAIN:
            return self._change_index + 1
        raise ValueError("Ungültige chain")

    def increment_index(self, chain: int = RECEIVE_CHAIN) -> None:
        """Zähler der Chain um eins erhöhen (nach erfolgreichem Speichern einer neuen Adresse)."""
        if chain == RECEIVE_CHAIN:
            self._index += 1
        elif chain == CHANGE_CHAIN:
            self._change_index += 1
        else:
            raise ValueError("Ungültige chain")

    def total_balance(self) -> Amount:
        with self._lock_address_change:
            amount = Amount.from_str("0")
            for address in self._addresses:
                amount += address.get_balance()
            return amount

    ###################################
    # Getter
    ###################################

    def get_id(self) -> int | None:
        return self._id

    def get_name(self) -> str:
        return self._name

    def get_network(self) -> Network:
        return self._network

    def get_xpub(self) -> str:
        return self._xpub

    def get_prkey(self) -> str:
        return self._prkey

    def get_addresses(self) -> list[Address]:
        with self._lock_address_change:
            # Avoid giving out Addresses if Amount is culculated
            return self._addresses

    def get_index(self) -> int:
        """Zuletzt vergebener Index der Empfangs-Chain (chain 0)."""
        return self._index

    def get_change_index(self) -> int:
        """Zuletzt vergebener Index der Wechselgeld-Chain (chain 1), -1 wenn noch keine vergeben."""
        return self._change_index

    ###################################
    # Setter
    ###################################

    # Used after saving newly created Wallet
    def set_id(self, id: int) -> None:
        self._id = id

    # Used by name change
    def set_name(self, name: str) -> None:
        self._name = name

    # Network and Keys can not be changed

    # add Address to Wallet
    def add_address(self, address: Address) -> None:
        with self._lock_address_change:
            self._addresses.append(address)
