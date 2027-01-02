from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import TYPE_CHECKING

from wallet.domain.amount import Amount
from wallet.domain.enums import TxStatus

if TYPE_CHECKING:
    from wallet.domain.address import Address


@dataclass
class Transaction:
    """Datenklasse zur Repräsentation von Transaktionen"""

    _id: int | None = None
    _txid: str | None = None
    _to_address: list[str] = field(default_factory=list)
    _from_address: list[str] = field(default_factory=list)
    _amount: list[Amount] = field(default_factory=list)
    _from_amount: list[Amount] = field(default_factory=list)
    _fee: Amount = field(default_factory=lambda: Amount(0))
    _change_address: Address | None = None
    _status: TxStatus = TxStatus.DRAFT
    _created_at: datetime = field(default_factory=datetime.now)
    _lock_from_address: Lock = field(
        default_factory=Lock,
        init=False,
        repr=False,
        compare=False,
    )
    _lock_to_address: Lock = field(
        default_factory=Lock,
        init=False,
        repr=False,
        compare=False,
    )

    def __init__(
        self,
        fee: Amount,
        status: TxStatus,
        created_at: datetime,
        change_address: Address | None,
        txid: str | None = None,
        id: int | None = None,
    ):
        """Erzeugt ein neues Objekt, dass eine Bitcointransaktion repräsentiert.

        Args:
            fee: Bitcoinbetrag der als Gebühr gezahlt wird als Amountobjekt
            status: Zustand in dem sich die Transaktion befindet als TxStatus
            created_at: Zeitpunkt an dem die Transaktion erzeugt wurde als Datetime
            change_address: Adresse auf die das Rückgeld überwiesen wird als Address
            txid: Transaction ID der Transaktion als String
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._fee = fee
        self._status = status
        self._created_at = created_at
        self._txid = txid
        self._id = id
        self._change_address = change_address
        self._to_address = list()
        self._amount = list()
        self._from_address = list()
        self._from_amount = list()
        self._lock_from_address = Lock()
        self._lock_to_address = Lock()

    ###############################
    # Getter
    ###############################

    def get_id(self) -> int | None:
        """Getter für die Id des korrespondierenden Datenbankobjekts.

        Returns:
            Id des korrespondierenden Datenbankobjekts als int
        """
        return self._id

    def get_txid(self) -> str | None:
        """Getter für die Transaction Id bzw. den Hash der Transaktion.

        Returns:
            Transaction Id als String
        """
        return self._txid

    def get_to_address(self) -> list[str]:
        """Getter für die Zieladressen der Transaktion.

        Returns:
            Liste der Adressen an die Bitcoins überwiesen werden als Liste von Strings
        """
        return self._to_address

    def get_from_address(self) -> list[str]:
        """Getter für die Eingangsadressen der Transaktion.

        Returns:
            Liste der Adressen von denen die Bitcoins der Überweisung stammen als Liste von Strings
        """
        return self._from_address

    def get_amount(self) -> list[Amount]:
        """Getter für Zielbeträge der Transaktion.
        Der Betrag an n-ter Stelle dieser Liste geht an die Adresse an n-ter Position in der Liste von Zieladressen.

        Returns:
            Liste der Zielbeträge als Liste von Amountobjekten
        """
        return self._amount

    def get_from_amount(self) -> list[Amount]:
        """Getter für Eingangsbeträge der Transaktion.
        Der Betrag an n-ter Stelle dieser Liste stammt von der Adresse an n-ter Position in der Liste der Eingangsadressen.

        Returns:
            Liste der Eingangsbeträge als Liste von Amountobjekten
        """
        return self._from_amount

    def get_fee(self) -> Amount:
        """Getter für die Gebühren der Transaktion.

        Returns:
            Bitcoinbetrag der Transaktionsgebühr als Amountobjekt
        """
        return self._fee

    def get_change_address(self) -> Address | None:
        """Getter für Rückgeldadresse.

        Returns:
            Rückgeldadresse der Transaktion als Address
        """
        return self._change_address

    def get_status(self) -> TxStatus:
        """Getter für den Status der Adresse.

        Returns:
            Status der Adresse als TxStatus
        """
        return self._status

    def get_created_at(self) -> datetime:
        """Getter für die Erstellungszeit.

        Returns:
            Erstellungszeit als Datetime
        """
        return self._created_at

    #################################
    # Setter
    #################################

    def set_id(self, id: int) -> None:
        """Setter für die Id des korrespondierenden Datenbankobjekts.

        Args:
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._id = id

    def set_txid(self, txid: str) -> None:
        """Setter für die Transaction Id.

        Args:
            txid: Transaction Id als String
        """
        self._txid = txid

    def add_to_address(self, address: str, amount: Amount) -> None:
        """Fügt eine neue Zieladresse mit Bitcoinbetrag der Transaktion hinzu.

        Args:
            address: Adresse des Ziels als String
            amount: Bitcoinbetrag als Amountobjekt
        """
        with self._lock_to_address:
            self._to_address.append(address)
            self._amount.append(amount)

    def add_from_address(self, address: str, amount: Amount) -> None:
        """Fügt eine neue Eingangsadresse mit Bitcoinbetrag der Transaktion hinzu.

        Args:
            address: Adresse von der der Betrag stammt als String
            amount: Bitcoinbetrag als Amountobjekt
        """
        with self._lock_from_address:
            self._from_address.append(address)
            self._from_amount.append(amount)

    def set_fee(self, fee: Amount) -> None:
        """Setter für die Transaktionsgebühr.

        Args:
            fee: Bitcoinbetrag der Transaktionsgebühr als Amountobjekt
        """
        self._fee = fee

    def set_change_address(self, change_address: Address) -> None:
        """Setter für die Rückgeldadresse.

        Args:
            change_address: Rückgeldadresse als Addressobjekt
        """
        self._change_address = change_address

    def set_status(self, status: TxStatus) -> None:
        """Setter für den Status der Transaktion.

        Args:
            status: Staus als TxStatus
        """
        self._status = status
