"""Tests für die HD-Ableitung (T0009): Account-xpub und bech32-Adressen nach BIP84."""

from __future__ import annotations

import re
import time

import pytest

from wallet.domain import Network
from wallet.infrastructure.key_manager import KeyManager

# Offizielle BIP84-Testvektoren (github.com/bitcoin/bips/blob/master/bip-0084.mediawiki)
BIP84_MNEMONIC = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
# Account-xpub m/84'/0'/0' (Base58; derselbe Schlüssel wie das zpub aus dem BIP84-Vektor)
BIP84_XPUB_MAINNET = (
    "xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V"  # noqa: E501
)
BIP84_ZPUB_MAINNET = (
    "zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs"  # noqa: E501
)
# m/84'/0'/0'/chain/index – offizielle BIP84-Adressen
BIP84_ADDRESSES_MAINNET = {
    (0, 0): "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu",
    (0, 1): "bc1qnjg0jd8228aq7egyzacy8cys3knf9xvrerkf9g",
    (1, 0): "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el",
    (1, 1): "bc1qggnasd834t54yulsep6fta8lpjekv4zj6gv5rf",
}
# Dasselbe mnemonic mit coin_type 1 (m/84'/1'/0'), unabhängig per BIP32/bech32 nachgerechnet
XPUB_TESTNET = (
    "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M"  # noqa: E501
)
ADDRESSES_TESTNET = {
    (0, 0): "tb1q6rz28mcfaxtmd6v789l9rrlrusdprr9pqcpvkl",
    (0, 1): "tb1qd7spv5q28348xl4myc8zmh983w5jx32cjhkn97",
    (1, 0): "tb1q9u62588spffmq4dzjxsr5l297znf3z6j5p2688",
    (1, 1): "tb1qkwgskuzmmwwvqajnyr7yp9hgvh5y45kg8wvdmd",
}

# BIP39-Vektor mit falscher Prüfsumme (letztes Wort falsch)
INVALID_MNEMONIC = "legal winner thank year wave sausage worth useful legal winner thank wrong"

BECH32_V0_PATTERN = re.compile(r"^(bc|tb)1q[02-9ac-hj-np-z]{38}$")


@pytest.fixture
def key_manager() -> KeyManager:
    return KeyManager()


def test_derive_xpub_mainnet_matches_bip84(key_manager: KeyManager) -> None:
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.MAINNET)
    assert xpub == BIP84_XPUB_MAINNET
    assert xpub.startswith("xpub")


def test_derive_xpub_testnet_uses_coin_type_1(key_manager: KeyManager) -> None:
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.TESTNET)
    assert xpub == XPUB_TESTNET
    assert xpub.startswith("tpub")


@pytest.mark.parametrize(
    ("chain", "index", "expected"),
    [(chain, index, address) for (chain, index), address in sorted(BIP84_ADDRESSES_MAINNET.items())],
)
def test_derive_address_matches_bip84_test_vectors(key_manager: KeyManager, chain: int, index: int, expected: str) -> None:
    """Akzeptanzkriterium /PNK010/: Adressen stimmen mit den offiziellen BIP84-Testvektoren überein."""
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.MAINNET)
    assert key_manager.derive_address(xpub, chain=chain, index=index) == expected


@pytest.mark.parametrize(
    ("chain", "index", "expected"),
    [(chain, index, address) for (chain, index), address in sorted(ADDRESSES_TESTNET.items())],
)
def test_derive_address_testnet(key_manager: KeyManager, chain: int, index: int, expected: str) -> None:
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.TESTNET)
    address = key_manager.derive_address(xpub, chain=chain, index=index)
    assert address == expected
    assert BECH32_V0_PATTERN.match(address)


def test_first_testnet_address_starts_with_tb1q(key_manager: KeyManager) -> None:
    """Akzeptanzkriterium /PAK010/: erste Testnet-Adresse beginnt mit tb1q."""
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.TESTNET)
    address = key_manager.derive_address(xpub, chain=0, index=0)
    assert address.startswith("tb1q")


def test_derive_address_accepts_zpub_for_wallet_compatibility(key_manager: KeyManager) -> None:
    """Andere Wallets exportieren teils zpub statt xpub – die Adressen müssen identisch sein."""
    assert key_manager.derive_address(BIP84_ZPUB_MAINNET, chain=0, index=0) == BIP84_ADDRESSES_MAINNET[(0, 0)]


def test_many_addresses_are_unique_bech32(key_manager: KeyManager) -> None:
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.MAINNET)
    addresses = {key_manager.derive_address(xpub, chain=chain, index=i) for chain in (0, 1) for i in range(20)}
    assert len(addresses) == 40
    assert all(BECH32_V0_PATTERN.match(a) for a in addresses)


def test_derive_xpub_and_address_work_for_24_word_mnemonic(key_manager: KeyManager) -> None:
    mnemonic = key_manager.generate_mnemonic(words=24)
    xpub = key_manager.derive_xpub(mnemonic, Network.MAINNET)
    address = key_manager.derive_address(xpub, chain=0, index=0)
    assert xpub.startswith("xpub")
    assert BECH32_V0_PATTERN.match(address) and address.startswith("bc1q")


def test_seed_to_first_address_under_2_seconds_offline(key_manager: KeyManager) -> None:
    """Akzeptanzkriterium /PNL010/: Seed erzeugen + erste Adresse < 2 s ohne Netzwerk."""
    start = time.perf_counter()
    mnemonic = key_manager.generate_mnemonic()
    xpub = key_manager.derive_xpub(mnemonic, Network.TESTNET)
    address = key_manager.derive_address(xpub, chain=0, index=0)
    elapsed = time.perf_counter() - start
    assert address.startswith("tb1q")
    assert elapsed < 2.0


def test_derive_xpub_rejects_invalid_mnemonic(key_manager: KeyManager) -> None:
    with pytest.raises(ValueError, match="Ungültige Seed-Phrase"):
        key_manager.derive_xpub(INVALID_MNEMONIC, Network.MAINNET)


def test_derive_address_rejects_invalid_chain(key_manager: KeyManager) -> None:
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.MAINNET)
    with pytest.raises(ValueError, match="Ungültige chain"):
        key_manager.derive_address(xpub, chain=2, index=0)


def test_derive_address_rejects_out_of_range_index(key_manager: KeyManager) -> None:
    xpub = key_manager.derive_xpub(BIP84_MNEMONIC, Network.MAINNET)
    for bad_index in (-1, 2**31):
        with pytest.raises(ValueError, match="Ungültiger index"):
            key_manager.derive_address(xpub, chain=0, index=bad_index)


def test_derive_address_rejects_invalid_xpub(key_manager: KeyManager) -> None:
    with pytest.raises(ValueError, match="Ungültiger Account-xpub"):
        key_manager.derive_address("xpub123", chain=0, index=0)


def test_error_messages_do_not_leak_secrets(key_manager: KeyManager) -> None:
    """Akzeptanzkriterium /PND020/: Keine Seeds/Schlüssel in Fehlermeldungen."""
    with pytest.raises(ValueError) as excinfo:
        key_manager.derive_xpub(INVALID_MNEMONIC, Network.MAINNET)
    assert INVALID_MNEMONIC not in str(excinfo.value)

    with pytest.raises(ValueError) as excinfo:
        key_manager.derive_address("xpub123", chain=0, index=0)
    assert "xpub123" not in str(excinfo.value)
