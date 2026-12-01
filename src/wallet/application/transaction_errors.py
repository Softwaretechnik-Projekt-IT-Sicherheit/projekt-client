from __future__ import annotations


class TransactionValidationError(ValueError):
    """Basis-Fehler für alle Prüfungen im TransactionValidator"""

    pass


class InvalidAddressError(TransactionValidationError):
    """Adresse hat ein ungültiges Format oder eine falsche Prüfsumme"""

    pass


class WrongNetworkError(TransactionValidationError):
    """Adresse gehört zu einem anderen Bitcoin-Netz als die Wallet"""

    pass


class InvalidTransactionAmountError(TransactionValidationError):
    """Betrag ist <= 0 oder liegt unter dem Dust-Limit"""

    pass


class InsufficientFundsError(TransactionValidationError):
    """Guthaben der Wallet reicht nicht für Betrag und Gebühr"""

    pass
