"""Tests für WalletService.create_wallet (T0012 – Initiale Wallet-Erstellung).

Anforderungen: /PF 010/, /PF 020/, /PAK010/, /PNL 010/, /PND 020/

Der WalletService verbindet Database, KeyManager, BlockchainClient und TransactionValidator.
Diese Abhängigkeiten sind noch nicht fertig – deshalb werden sie hier durch einfache
Fakes ersetzt. So wird nur die Logik des WalletService getestet.

Ausnahme: Die Integrationstests am Ende nutzen den echten KeyManager. Solange der noch
`NotImplementedError` wirft, werden sie automatisch als xfail gewertet (siehe conftest.py)
und werden grün, sobald der KeyManager fertig ist.
"""

from __future__ import annotations

import pytest

from wallet.application import Session, TransactionValidator, WalletService
from wallet.domain import Amount, Network, User, Wallet
from wallet.infrastructure import BlockchainClient, Database, KeyManager

# Gültige Test-Mnemonics (bekannte BIP39-Testvektoren, KEINE echten Wallets)
MNEMONIC_12 = " ".join(["abandon"] * 11 + ["about"])
MNEMONIC_24 = " ".join(["abandon"] * 23 + ["art"])


# --------------------------------------------------------------------------------------
# Fakes
# --------------------------------------------------------------------------------------


class FakeKeyManager(KeyManager):
    """Deterministischer KeyManager ohne echte Kryptografie, merkt sich Aufrufe."""

    def __init__(self) -> None:
        self.address_calls: list[tuple[str, int, int]] = []

    def generate_mnemonic(self, words: int = 12) -> str:
        return MNEMONIC_24 if words == 24 else MNEMONIC_12

    def validate_mnemonic(self, mnemonic: str) -> bool:
        return mnemonic in (MNEMONIC_12, MNEMONIC_24)

    def derive_xpub(self, mnemonic: str, network: Network) -> str:
        return f"tpub-{len(mnemonic.split())}"

    def derive_xprv(self, mnemonic: str, network: Network) -> str:
        return f"tprv-{len(mnemonic.split())}"

    def derive_address(self, xpub: str, chain: int, index: int) -> str:
        self.address_calls.append((xpub, chain, index))
        return f"tb1q-fake-{chain}-{index}"

    def derive_private_key(self, xprv: str, chain: int, index: int) -> str:
        return f"wif-{chain}-{index}"


class FakeDatabase(Database):
    """Speichert nichts wirklich, sondern merkt sich, was zum Speicherzeitpunkt vorlag."""

    def __init__(self) -> None:
        # pro save_wallet-Aufruf: {Wallet-Name: [Adressen]}
        self.saved: list[dict[str, list[str]]] = []

    def __del__(self) -> None:  # keine Verbindung, die geschlossen werden müsste
        pass

    def save_wallet(self, user: User) -> None:
        self.saved.append(
            {w.get_name(): [a.get_address() for a in w.get_addresses()] for w in user.get_wallets()}
        )


class FakeBlockchainClient(BlockchainClient):
    def __init__(self, network: Network = Network.TESTNET) -> None:
        self._network = network


# --------------------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------------------


@pytest.fixture
def keys() -> FakeKeyManager:
    return FakeKeyManager()


@pytest.fixture
def db() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
def service(db: FakeDatabase, keys: FakeKeyManager) -> WalletService:
    return WalletService(db, keys, FakeBlockchainClient(), TransactionValidator())


@pytest.fixture
def session() -> Session:
    user = User("alice", b"\x00" * 32, b"\x01" * 16, id=1)
    return Session(user)


# --------------------------------------------------------------------------------------
# Grundfunktion
# --------------------------------------------------------------------------------------


# Neue Wallet wird mit Name, Netzwerk und abgeleiteten Schlüsseln erzeugt,
# und die Mnemonic wird an den Aufrufer zurückgegeben
def test_create_wallet_returns_wallet_and_mnemonic(
    service: WalletService, session: Session
) -> None:
    wallet, mnemonic = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert isinstance(wallet, Wallet)
    assert wallet.get_name() == "Sparen"
    assert wallet.get_network() is Network.TESTNET
    assert wallet.get_xpub() == "tpub-12"
    assert wallet.get_prkey() == "tprv-12"
    assert mnemonic == MNEMONIC_12


# /PAK010/: Standard sind 12 Wörter
def test_create_wallet_default_is_12_words(service: WalletService, session: Session) -> None:
    _, mnemonic = service.create_wallet(session, "Sparen", Network.TESTNET)
    assert len(mnemonic.split()) == 12


# 24 Wörter werden an den KeyManager durchgereicht
def test_create_wallet_with_24_words(service: WalletService, session: Session) -> None:
    _, mnemonic = service.create_wallet(session, "Lang", Network.TESTNET, words=24)
    assert len(mnemonic.split()) == 24


# --------------------------------------------------------------------------------------
# Erste Empfangsadresse (chain 0, index 0)
# --------------------------------------------------------------------------------------


# Genau eine Adresse wird erzeugt – abgeleitet aus dem xpub mit chain 0 (extern) und index 0
def test_create_wallet_creates_first_receive_address(
    service: WalletService, session: Session, keys: FakeKeyManager
) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert keys.address_calls == [("tpub-12", 0, 0)]
    assert len(wallet.get_addresses()) == 1

    address = wallet.get_addresses()[0]
    assert address.get_address() == "tb1q-fake-0-0"
    assert address.get_prkey() == "wif-0-0"
    assert address.get_balance() == Amount(0)
    # Empfangsadresse, keine Wechselgeld-Adresse
    assert address.is_refund_address() is False


# --------------------------------------------------------------------------------------
# Speichern
# --------------------------------------------------------------------------------------


# Wallet hängt am User der Session und wird MIT der ersten Adresse gespeichert
def test_create_wallet_persists_wallet_with_first_address(
    service: WalletService, session: Session, db: FakeDatabase
) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert session.user.get_wallet("Sparen") is wallet
    assert db.saved == [{"Sparen": ["tb1q-fake-0-0"]}]


# /PND 020/: Die Mnemonic darf nicht im Wallet- oder Adressobjekt landen (und damit
# nicht in der Datenbank). Gespeichert werden nur die abgeleiteten Schlüssel, die die
# Database verschlüsselt ablegt.
def test_create_wallet_does_not_store_mnemonic(service: WalletService, session: Session) -> None:
    wallet, mnemonic = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert mnemonic not in vars(wallet).values()
    for address in wallet.get_addresses():
        assert mnemonic not in vars(address).values()


# --------------------------------------------------------------------------------------
# Ungültige Eingaben – es darf jeweils nichts gespeichert werden
# --------------------------------------------------------------------------------------


# Release 1: nur Testnet
def test_create_wallet_rejects_mainnet(
    service: WalletService, session: Session, db: FakeDatabase
) -> None:
    with pytest.raises(ValueError):
        service.create_wallet(session, "Sparen", Network.MAINNET)
    assert session.user.get_wallets() == []
    assert db.saved == []


# Nur BIP39-konforme Wortanzahlen sind erlaubt
@pytest.mark.parametrize("words", [0, 11, 13, 25])
def test_create_wallet_rejects_invalid_word_count(
    service: WalletService, session: Session, db: FakeDatabase, words: int
) -> None:
    with pytest.raises(ValueError):
        service.create_wallet(session, "Sparen", Network.TESTNET, words=words)
    assert db.saved == []


# Leere Namen sind nicht erlaubt
@pytest.mark.parametrize("name", ["", "   "])
def test_create_wallet_rejects_empty_name(
    service: WalletService, session: Session, db: FakeDatabase, name: str
) -> None:
    with pytest.raises(ValueError):
        service.create_wallet(session, name, Network.TESTNET)
    assert db.saved == []


# Wallet-Namen sind pro User eindeutig
def test_create_wallet_rejects_duplicate_name(
    service: WalletService, session: Session, db: FakeDatabase
) -> None:
    service.create_wallet(session, "Sparen", Network.TESTNET)
    with pytest.raises(ValueError):
        service.create_wallet(session, "Sparen", Network.TESTNET)

    assert len(session.user.get_wallets()) == 1
    assert len(db.saved) == 1


# Ein anderer User darf denselben Wallet-Namen verwenden
def test_create_wallet_same_name_for_other_user_is_allowed(service: WalletService) -> None:
    alice = Session(User("alice", b"\x00" * 32, b"\x01" * 16, id=1))
    bob = Session(User("bob", b"\x00" * 32, b"\x02" * 16, id=2))

    service.create_wallet(alice, "Sparen", Network.TESTNET)
    service.create_wallet(bob, "Sparen", Network.TESTNET)

    assert bob.user.get_wallet("Sparen") is not None


# --------------------------------------------------------------------------------------
# Integration mit echtem KeyManager (/PAK010/) – xfail, bis der KeyManager fertig ist
# --------------------------------------------------------------------------------------


@pytest.fixture
def real_service(db: FakeDatabase) -> WalletService:
    return WalletService(db, KeyManager(), FakeBlockchainClient(), TransactionValidator())


# /PAK010/: 12 Wörter werden zurückgegeben, erste Adresse beginnt mit tb1q
def test_pak010_twelve_words_and_tb1q_address(
    real_service: WalletService, session: Session
) -> None:
    wallet, mnemonic = real_service.create_wallet(session, "Sparen", Network.TESTNET)

    assert len(mnemonic.split()) == 12
    assert wallet.get_addresses()[0].get_address().startswith("tb1q")


# Jede neue Wallet bekommt eine neue, zufällige Seed-Phrase
def test_mnemonics_are_random(real_service: WalletService, session: Session) -> None:
    _, first = real_service.create_wallet(session, "Eins", Network.TESTNET)
    _, second = real_service.create_wallet(session, "Zwei", Network.TESTNET)
    assert first != second
