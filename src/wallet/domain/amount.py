from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from threading import Lock

from wallet.domain.amount_errors import InvalidAmountError, NegativeAmountError

COIN_IN_SATS = 100_000_000
MAX_BTC = 21_000_000
MAX_SATS = MAX_BTC * COIN_IN_SATS


@dataclass(frozen=True)
class Amount:
    """Datenklasse für Bitcoinbeträge"""
    sats: int
    _lock: Lock = field(
        default_factory=Lock,
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        """Stellt sicher, dass nach dem erzeugen eines Objekts ein möglicher Bitcoinbetrag enthalten ist

        Raises:
            InvalidAmountError: Wenn Satoshi-Betrag keine ganze Zahl ist, oder zu hoch ist
            NegativeAmountError: Wenn Satoshi-Betrag negativ ist
        """
        # ist Übergabe wirklich int(bool erbt von int)?
        if not isinstance(self.sats, int) or isinstance(self.sats, bool):
            raise InvalidAmountError("Satoshi-Betrag muss eine ganze Zahl sein.")
        # Invariante >= 0
        if self.sats < 0:
            raise NegativeAmountError(f"Satoshi-Betrag darf nicht negativ sein: '{self.sats}'")
        # Obergrenze Sats
        if self.sats > MAX_SATS:
            raise InvalidAmountError(f"Betrag übersteigt das Bitcoin-Limit: '{self.sats}'")

    @classmethod
    def from_str(cls, text: str) -> Amount:
        """
        Erzeugt ein Amount-Objekt aus einem String wie bspw. '1.5' oder '0,0002'.
        Wandelt den Wert exakt in Satoshi um (deswegen ohne floats).

        Args:
            text: Eingabetext als String
        
        Returns:
            Amountobjekt mit gegeben Bitcoinbetrag

        Raises:
            InvalidAmountError: Wenn ein ungültiger Text übergeben wird
        """
        if not isinstance(text, str):
            raise InvalidAmountError(f"Eingabe muss ein String sein, nicht '{type(text).__name__}'.")
        cleaned_text = text.strip().replace(",", ".")
        if not cleaned_text:
            raise InvalidAmountError("Eingabe darf nicht leer sein.")
        # parsen ohne float
        try:
            decimal = Decimal(cleaned_text)
        except InvalidOperation:
            raise InvalidAmountError(f"Ungültiges Zahlenformat: '{text}'") from None
        # Endlichkeitsprüfung
        if not decimal.is_finite():
            raise InvalidAmountError(f"Ungültiges Zahlenformat: '{text}'")
        # Negativprüfung
        if decimal < 0:
            raise NegativeAmountError(f"Betrag darf nicht negativ sein: '{text}'")
        # Obergrenzenprüfung
        if decimal > MAX_BTC:
            raise InvalidAmountError(f"Betrag übersteigt das Bitcoin-Limit: '{text}'")
        # max 8 Nachkommastellen
        exp = decimal.as_tuple().exponent
        if isinstance(exp, int) and exp < -8:
            raise InvalidAmountError(f"Maximal 8 Nachkommastellen erlaubt: '{text}'")
        # in Satoshis
        sats_decimal = decimal * Decimal(COIN_IN_SATS)
        # Überprüfung ob richtig abgebildet
        if sats_decimal != sats_decimal.to_integral_value():
            raise InvalidAmountError(f"Betrag konnte nicht exakt in Satoshis umgewandelt werden: '{text}'.")

        return cls(sats=int(sats_decimal))

    def to_btc(self) -> str:
        """Liefert den Betrag formatiert als BTC mit exakt 8 Nachkommastellen als String
        
        Returns:
            Bitcoinbetrag als String
        """
        with self._lock:
            decimal = Decimal(self.sats) / Decimal(COIN_IN_SATS)
            return f"{decimal:.8f}"

    def __add__(self, other: object) -> Amount:
        """Addiert zwei Amountobjekte.

        Args:
            other: anderes Objekt
        
        Returns:
            Neues Amount Objekt, das die Summe dieses und des übertragenen Objekts enthält

        Raises:
            TypeError: Wenn übergebenes Objekt nicht vom Type Amount ist
        """
        with self._lock:
            if not isinstance(other, Amount):
                raise TypeError
            return Amount(self.sats + other.sats)

    def __sub__(self, other: object) -> Amount:
        """Subtrahiert dieses Amountobjekt vom übergebenen Amountobjekt

        Args:
            other: anderes Objekt

        Returns:
            Neues Amount Objekt, das die Differnez zwischen diesem und dem übergebenen Objekt enthält

        Raise:
            TypeError: Wenn übergebenes Objekt nicht vom Type Amount
            NegativeAmountError: Wenn der übergebene Bitcoinbetrag größer als der eigene ist
        """
        with self._lock:
            if not isinstance(other, Amount):
                raise TypeError
            if self.sats - other.sats < 0:
                raise NegativeAmountError(f"Subtraktion führt zu einem negativen Betrag: '{self.sats} - {other.sats}'")
            return Amount(self.sats - other.sats)
