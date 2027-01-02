from __future__ import annotations

from enum import Enum


class Network(Enum):
    """Netzwerk in dem gearbeitet wird."""

    TESTNET = "testnet4"
    MAINNET = "bitcoin"


class TxStatus(Enum):
    """Status einer Transaktion"""

    DRAFT = "DRAFT"
    BROADCAST = "BROADCAST"
    CONFIRMED = "CONFIRMED"
