from __future__ import annotations


class WalletError(Exception):
    """Basisklasse für Wallet Errors"""

class NotEnoughMoneyError(WalletError):
    def __init__(self) -> None:
        super().__init__("Nicht genug Geld vorhanden, Transaktion nicht möglich")

class NoMoneyError(WalletError):
    def __init__(self) -> None:
        super().__init__("Transaktion überweist keine Geld")