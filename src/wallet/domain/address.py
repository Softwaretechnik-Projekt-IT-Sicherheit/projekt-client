from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from wallet.domain.amount import Amount

if TYPE_CHECKING:
    from wallet.domain.transaction import Transaction


@dataclass
class Address:
    """Datenklasse zur Repräsentation von einzelnen Adressen"""

    _id: int | None
    _address: str
    _prkey: str
    _balance: Amount = field(default_factory=lambda: Amount(0))
    _updated_at: datetime = field(default_factory=datetime.now)
    _transactions: list[Transaction] = field(default_factory=list)
    _refund_address: bool = False

    def __init__(
        self,
        address: str,
        balance: Amount,
        updated_at: datetime,
        private_key: str,
        refund_address: bool = True,
        id: int | None = None,
    ):
        """Erzeugt ein neues Objekt, dass eine Bitcoinadresse repräsentiert.

        Args:
            address: Die Adresse als String
            balance: Der auf der Adresse hinterlegte Bitcoinbetrag als Amountobjekt
            updated_at: Das letzte Updatedatum als Datetimeobjekt
            private_key: Der private Schlüssel als String
            refund_address: Gibt an, ob es eine Wechselgeldadresse ist (Wechselgeldadresse = True)
            id: Die Id als Int des korrespondierenden Datenbankobjekts
        """
        self._id = id
        self._address = address
        self._balance = balance
        self._updated_at = updated_at
        self._refund_address = refund_address
        self._prkey = private_key
        self._transactions = list()

    ######################
    # Getter
    ######################

    def get_id(self) -> int | None:
        """Getter für die Id des korrespondierenden Datenbankobjekts.

        Returns:
            Die Id des korrespondierenden Datenbankobjekts als int
        """
        return self._id

    def get_address(self) -> str:
        """Getter für die Bitcoinadresse.

        Returns:
            Die Bitcoinadresse als String
        """
        return self._address

    def get_balance(self) -> Amount:
        """Getter für den Bitcoinbetrag auf der Adresse.

        Returns:
            Den Bitcoinbetrag als Amountobjekt
        """
        return self._balance

    def get_updated_at(self) -> datetime:
        """Getter für die letzte Synchronisation des Adressobjekts mit der Blockchain.

        Returns:
            Das letzte Updatedatum als datetime
        """
        return self._updated_at

    def get_transactions(self) -> list[Transaction]:
        """Getter für die Transaktionen an denen die Adresse beteiligt war.

        Returns:
            Liste aller Transaktionen, an denen die Adresse beteiligt war als Lister von Transactionobjekten
        """
        return self._transactions

    def is_refund_address(self) -> bool:
        """Gibt zurück ob die Adresse eine Rückgeldadresse ist.

        Returns:
            True: Rückgeldadresse; False: normale Adresse
        """
        return self._refund_address

    def get_prkey(self) -> str:
        """Getter für den privaten Schlüssel für die Adresse.

        Returns:
            Privaten Schlüssel der Adresse als String
        """
        return self._prkey

    ########################
    # Setter
    ########################

    def set_updated_at(self, utime: datetime) -> None:
        """Settter für die Updatezeit.

        Args:
            utime: Zeitpunkt des Updates als Datetime
        """
        self._updated_at = utime

    def add_transaction(self, transaction: Transaction) -> None:
        """Fügt eine Transaktion der Liste der Transaktionen der Adresse hinzu

        Args:
            transaction: Transaktion als Transactionobjekt
        """
        self._transactions.append(transaction)

    def set_id(self, id: int) -> None:
        """Setter für die Id des korrespondierenden Datenbankobjekts.

        Args:
            id: Id des korrespondierenden Datenbankobjekts als int
        """
        self._id = id

    def set_balance(self, balance: Amount) -> None:
        """Setter für den Bitcoinbetrag der Adresse

        Args:
            balance: Bitcoinbetrag als Amountobjekt
        """
        self._balance = balance
