from __future__ import annotations

from dataclasses import dataclass

from wallet.domain.amount import Amount


@dataclass(frozen=True)
class Utxo:
    """Datenklasse für einen noch nicht ausgegbenen Ausgang einer Transaktion"""

    txid: str
    """Transaction Id der Transaktion als String"""
    output_n: int
    """Nummer des Outputs als int"""
    address: str
    """Adresse auf der die Bitcoins liegen als str"""
    value: Amount
    """Betrag der Bitcoins als Amountobjekt"""
    confirmations: int
    """Anzahl der Blöcke hinter dem Block mit der Transaktion als int"""
