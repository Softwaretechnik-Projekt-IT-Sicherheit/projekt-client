from __future__ import annotations

from typing import Any
from unittest.mock import Mock

import pytest

from wallet.application.transaction_errors import (
    InsufficientFundsError,
    InvalidAddressError,
    InvalidTransactionAmountError,
    TransactionValidationError,
    WrongNetworkError,
)
from wallet.application.transaction_validator import DUST_LIMIT_P2WPKH_SATS, TransactionValidator
from wallet.domain.amount import Amount
from wallet.domain.enums import Network
from wallet.domain.wallet import Wallet


def _make_wallet(balance_sats: int) -> Mock:
    wallet = Mock(spec=Wallet)
    wallet.total_balance.return_value = Amount(balance_sats)
    return wallet


def test_exception_hierarchy() -> None:
    assert issubclass(InvalidAddressError, TransactionValidationError)
    assert issubclass(WrongNetworkError, TransactionValidationError)
    assert issubclass(InvalidTransactionAmountError, TransactionValidationError)
    assert issubclass(InsufficientFundsError, TransactionValidationError)
    assert issubclass(TransactionValidationError, ValueError)


@pytest.mark.parametrize(
    ("address", "network"),
    [
        # Mainnet: P2PKH (1...), P2SH (3...), Bech32 (bc1q...), Bech32m (bc1p...)
        ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", Network.MAINNET),
        ("3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy", Network.MAINNET),
        ("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", Network.MAINNET),
        ("BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KV8F3T4", Network.MAINNET),
        ("bc1p0xlxvlhemja6c4dqv22uapctqupfhlxm9h8z3k2e72q4k9hcz7vqzk5jj0", Network.MAINNET),
        # Testnet: P2PKH (m...), P2SH (2...), Bech32 (tb1q...), Bech32m (tb1p...)
        ("mipcBbFg9gMiCh81Kj8tqqdgoZub1ZJRfn", Network.TESTNET),
        ("2MzQwSSnBHWHqSAqtTVQ6v47XtaisrJa1Vc", Network.TESTNET),
        ("tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx", Network.TESTNET),
        ("tb1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3q0sl5k7", Network.TESTNET),
        ("tb1pqqqqp399et2xygdj5xreqhjjvcmzhxw4aywxecjdzew6hylgvsesf3hn0c", Network.TESTNET),
    ],
)
def test_validate_address_valid(address: str, network: Network) -> None:
    validator = TransactionValidator()
    validator.validate_address(address, network)


@pytest.mark.parametrize(
    ("address", "expected_network"),
    [
        ("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", Network.TESTNET),
        ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", Network.TESTNET),
        ("tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx", Network.MAINNET),
        ("mipcBbFg9gMiCh81Kj8tqqdgoZub1ZJRfn", Network.MAINNET),
    ],
)
def test_validate_address_wrong_network(address: str, expected_network: Network) -> None:
    validator = TransactionValidator()
    with pytest.raises(WrongNetworkError):
        validator.validate_address(address, expected_network)


@pytest.mark.parametrize(
    "bad_address",
    [
        "",
        "   ",
        " bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",
        "not-an-address",
        "Bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",  # gemischte Schreibweise
        "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb",  # falsche Base58-Prüfsumme
        "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5",  # falsche Bech32-Prüfsumme
        "tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsy",  # falsche Testnet-Bech32-Prüfsumme
        "bc1p0xlxvlhemja6c4dqv22uapctqupfhlxm9h8z3k2e72q4k9hcz7vqh2y7hd",  # Bech32 statt Bech32m
        "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kemeawh",  # Bech32m statt Bech32
        "ltc1qw508d6qejxtdg4y5r3zarvary0c5xw7kgmn4n9",  # fremdes Präfix
        "ltc1qw508d6qejxtdg4y5r3zarvary0c5xw7kgmn4n9",  # fremdes Präfix
        "bc1zw508d6qejxtdg4y5r3zarvaryvaxxpcs",  # Witness v2 nicht erlaubt
        "bc1pw508d6qejxtdg4y5r3zarvary0c5xw7kw508d6qejxtdg4y5r3zarvary0c5xw7kt5nd6y",  # v1 != 32 Bytes
    ],
)
def test_validate_address_invalid(bad_address: str) -> None:
    validator = TransactionValidator()
    with pytest.raises(InvalidAddressError):
        validator.validate_address(bad_address, Network.MAINNET)


@pytest.mark.parametrize("bad_input", [None, 123, 1.5])
def test_validate_address_rejects_non_string(bad_input: Any) -> None:
    validator = TransactionValidator()
    with pytest.raises(InvalidAddressError):
        validator.validate_address(bad_input, Network.TESTNET)


def test_validate_funds_valid() -> None:
    validator = TransactionValidator()
    wallet = _make_wallet(1_000)

    validator.validate_funds(
        wallet,
        Amount(DUST_LIMIT_P2WPKH_SATS),
        Amount(1),
        address="bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",
    )
    validator.validate_funds(wallet, Amount(700), Amount(300))


@pytest.mark.parametrize("bad_sats", [0, 1, DUST_LIMIT_P2WPKH_SATS - 1])
def test_validate_funds_rejects_zero_and_dust(bad_sats: int) -> None:
    validator = TransactionValidator()
    wallet = _make_wallet(100_000)

    with pytest.raises(InvalidTransactionAmountError):
        validator.validate_funds(wallet, Amount(bad_sats), Amount(200))


def test_validate_funds_insufficient_balance() -> None:
    validator = TransactionValidator()
    wallet = _make_wallet(1_000)
    with pytest.raises(InsufficientFundsError):
        validator.validate_funds(wallet, Amount(900), Amount(200))


@pytest.mark.parametrize(
    ("address", "dust_limit"),
    [
        ("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", 294),  # P2WPKH
        ("tb1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3q0sl5k7", 330),  # P2WSH
        ("bc1p0xlxvlhemja6c4dqv22uapctqupfhlxm9h8z3k2e72q4k9hcz7vqzk5jj0", 330),  # P2TR
        ("3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy", 540),  # P2SH
        ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", 546),  # P2PKH
        (None, 546),  # Fallback ohne Adresse
    ],
)
def test_validate_funds_dynamic_dust_limit(address: str | None, dust_limit: int) -> None:
    validator = TransactionValidator()
    wallet = _make_wallet(100_000)

    validator.validate_funds(wallet, Amount(dust_limit), Amount(200), address=address)
    with pytest.raises(InvalidTransactionAmountError):
        validator.validate_funds(wallet, Amount(dust_limit - 1), Amount(200), address=address)


def test_validate_funds_rejects_zero_fee() -> None:
    validator = TransactionValidator()
    wallet = _make_wallet(100_000)

    with pytest.raises(InvalidTransactionAmountError):
        validator.validate_funds(wallet, Amount(1_000), Amount(0))
