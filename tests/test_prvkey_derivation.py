"""Tests für die private HD-Ableitung (T0009-b): Account-xprv und WIF je Adresse.

Es werden bewusst nur öffentliche Testvektoren (xpub, bech32-Adressen) als Sollwerte
hartkodiert — keine privaten Schlüssel (/PND020/). Die WIF-Keys werden über den
Rückweg WIF -> Pubkey -> Adresse gegen die offiziellen BIP84-Vektoren geprüft.
"""

from __future__ import annotations

import pytest
from bitcoinlib.keys import HDKey, Key

from wallet.domain import Network
from wallet.infrastructure.key_manager import KeyManager

# Offizielle BIP84-Testvektoren (github.com/bitcoin/bips/blob/master/bip-0084.mediawiki)
BIP84_MNEMONIC = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
# öffentlicher Account-Key m/84'/0'/0' (Base58); derselbe Schlüssel wie der zpub aus dem BIP84-Vektor
BIP84_XPUB_MAINNET = (
    "xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V"  # noqa: E501
)
# m/84'/0'/0'/chain/index – offizielle BIP84-Adressen
BIP84_ADDRESSES_MAINNET = {
    (0, 0): "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu",
    (0, 1): "bc1qnjg0jd8228aq7egyzacy8cys3knf9xvrerkf9g",
    (1, 0): "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el",
    (1, 1): "bc1qggnasd834t54yulsep6fta8lpjekv4zj6gv5rf",
}
# dasselbe Mnemonic mit coin_type 1 (m/84'/1'/0'), unabhängig per BIP32/bech32 nachgerechnet
ADDRESSES_TESTNET = {
    (0, 0): "tb1q6rz28mcfaxtmd6v789l9rrlrusdprr9pqcpvkl",
    (0, 1): "tb1qd7spv5q28348xl4myc8zmh983w5jx32cjhkn97",
    (1, 0): "tb1q9u62588spffmq4dzjxsr5l297znf3z6j5p2688",
    (1, 1): "tb1qkwgskuzmmwwvqajnyr7yp9hgvh5y45kg8wvdmd",
}

# BIP39-Vektor mit falscher Prüfsumme (letztes Wort falsch)
INVALID_MNEMONIC = "legal winner thank year wave sausage worth useful legal winner thank wrong"


@pytest.fixture
def key_manager() -> KeyManager:
    return KeyManager()


def address_from_wif(wif: str) -> str:
    """Leitet aus einem WIF die bech32-Adresse ab (Öffnen des Schlüssels nur im Test)."""
    return str(Key.from_wif(wif).address(encoding="bech32"))


def test_derive_xprv_mainnet_prefix_and_same_account_key_as_bip84_xpub(key_manager: KeyManager) -> None:
    xprv = key_manager.derive_xprv(BIP84_MNEMONIC, Network.MAINNET)
    assert xprv.startswith("xprv")
    # der private Account-Key muss zum offiziellen BIP84-xpub passen
    assert HDKey.from_wif(xprv).public().wif(witness_type="legacy") == BIP84_XPUB_MAINNET


def test_derive_xprv_testnet_prefix(key_manager: KeyManager) -> None:
    assert key_manager.derive_xprv(BIP84_MNEMONIC, Network.TESTNET).startswith("tprv")


def test_derive_xprv_is_deterministic(key_manager: KeyManager) -> None:
    assert key_manager.derive_xprv(BIP84_MNEMONIC, Network.MAINNET) == key_manager.derive_xprv(
        BIP84_MNEMONIC, Network.MAINNET
    )


@pytest.mark.parametrize(
    ("chain", "index", "expected"),
    [(chain, index, address) for (chain, index), address in sorted(BIP84_ADDRESSES_MAINNET.items())],
)
def test_derive_private_key_mainnet_matches_bip84_addresses(
    key_manager: KeyManager, chain: int, index: int, expected: str
) -> None:
    """WIF -> Pubkey -> Adresse muss die offizielle BIP84-Adresse ergeben."""
    xprv = key_manager.derive_xprv(BIP84_MNEMONIC, Network.MAINNET)
    wif = key_manager.derive_private_key(xprv, chain=chain, index=index)
    assert address_from_wif(wif) == expected


@pytest.mark.parametrize(
    ("chain", "index", "expected"),
    [(chain, index, address) for (chain, index), address in sorted(ADDRESSES_TESTNET.items())],
)
def test_derive_private_key_testnet(key_manager: KeyManager, chain: int, index: int, expected: str) -> None:
    xprv = key_manager.derive_xprv(BIP84_MNEMONIC, Network.TESTNET)
    wif = key_manager.derive_private_key(xprv, chain=chain, index=index)
    assert address_from_wif(wif) == expected
    assert address_from_wif(wif).startswith("tb1q")


def test_derive_private_key_works_for_24_word_mnemonic(key_manager: KeyManager) -> None:
    mnemonic = key_manager.generate_mnemonic(words=24)
    xprv = key_manager.derive_xprv(mnemonic, Network.MAINNET)
    wif = key_manager.derive_private_key(xprv, chain=0, index=0)
    assert address_from_wif(wif).startswith("bc1q")


def test_derive_xprv_rejects_invalid_mnemonic(key_manager: KeyManager) -> None:
    with pytest.raises(ValueError, match="Ungültige Seed-Phrase"):
        key_manager.derive_xprv(INVALID_MNEMONIC, Network.MAINNET)


def test_derive_private_key_rejects_public_xpub(key_manager: KeyManager) -> None:
    with pytest.raises(ValueError, match="xprv"):
        key_manager.derive_private_key(BIP84_XPUB_MAINNET, chain=0, index=0)


def test_derive_private_key_rejects_invalid_xprv(key_manager: KeyManager) -> None:
    with pytest.raises(ValueError, match="Ungültiger Account-xprv"):
        key_manager.derive_private_key("xprv123", chain=0, index=0)


def test_derive_private_key_rejects_invalid_chain(key_manager: KeyManager) -> None:
    xprv = key_manager.derive_xprv(BIP84_MNEMONIC, Network.MAINNET)
    with pytest.raises(ValueError, match="Ungültige chain"):
        key_manager.derive_private_key(xprv, chain=2, index=0)


def test_derive_private_key_rejects_out_of_range_index(key_manager: KeyManager) -> None:
    xprv = key_manager.derive_xprv(BIP84_MNEMONIC, Network.MAINNET)
    for bad_index in (-1, 2**31):
        with pytest.raises(ValueError, match="Ungültiger index"):
            key_manager.derive_private_key(xprv, chain=0, index=bad_index)


def test_error_messages_do_not_leak_secrets(key_manager: KeyManager) -> None:
    """Akzeptanzkriterium /PND020/: Keine Seeds/Schlüssel in Fehlermeldungen."""
    with pytest.raises(ValueError) as excinfo:
        key_manager.derive_xprv(INVALID_MNEMONIC, Network.MAINNET)
    assert INVALID_MNEMONIC not in str(excinfo.value)

    xprv = key_manager.derive_xprv(BIP84_MNEMONIC, Network.MAINNET)
    with pytest.raises(ValueError) as excinfo:
        key_manager.derive_private_key(xprv, chain=2, index=0)
    assert xprv not in str(excinfo.value)

    with pytest.raises(ValueError) as excinfo:
        key_manager.derive_private_key("xprv123", chain=0, index=0)
    assert "xprv123" not in str(excinfo.value)
