from __future__ import annotations

import pytest

from wallet.application import Session, TransactionValidator, WalletService
from wallet.domain import Amount, Network, User, Wallet
from wallet.infrastructure import BlockchainClient, Database, KeyManager

# --------------------------------------------------------------------------------------
# Fakes (nur für Infrastruktur mit Datei- bzw. Netzwerkzugriff)
# --------------------------------------------------------------------------------------


class FakeDatabase(Database):
    def __init__(self) -> None:
        # pro save_wallet-Aufruf: {Wallet-Name: [Adressen]}
        self.saved: list[dict[str, list[str]]] = []

    def __del__(self) -> None:  # keine Verbindung, die geschlossen werden müsste
        pass

    def save_wallet(self, user: User) -> None:
        self.saved.append({w.get_name(): [a.get_address() for a in w.get_addresses()] for w in user.get_wallets()})


class FakeBlockchainClient(BlockchainClient):
    def __init__(self) -> None:
        pass


# --------------------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------------------


@pytest.fixture
def keys() -> KeyManager:
    return KeyManager()


@pytest.fixture
def db() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
def service(db: FakeDatabase, keys: KeyManager) -> WalletService:
    return WalletService(db, keys, FakeBlockchainClient(), TransactionValidator())


@pytest.fixture
def session() -> Session:
    user = User("alice", b"\x00" * 32, b"\x01" * 16, id=1)
    return Session(user)


# --------------------------------------------------------------------------------------
# Grundfunktion
# --------------------------------------------------------------------------------------


# Neue Wallet wird mit Name, Netzwerk und den aus der Mnemonic abgeleiteten Schlüsseln
# erzeugt, und die (gültige) Mnemonic wird an den Aufrufer zurückgegeben
def test_create_wallet_returns_wallet_and_mnemonic(service: WalletService, session: Session, keys: KeyManager) -> None:
    wallet, mnemonic = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert isinstance(wallet, Wallet)
    assert wallet.get_name() == "Sparen"
    assert wallet.get_network() is Network.TESTNET
    assert keys.validate_mnemonic(mnemonic)
    assert wallet.get_xpub() == keys.derive_xpub(mnemonic, Network.TESTNET)
    assert wallet.get_prkey() == keys.derive_xprv(mnemonic, Network.TESTNET)


# /PAK010/: Standard sind 12 Wörter, erste Adresse beginnt mit tb1q
def test_pak010_twelve_words_and_tb1q_address(service: WalletService, session: Session) -> None:
    wallet, mnemonic = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert len(mnemonic.split()) == 12
    assert wallet.get_addresses()[0].get_address().startswith("tb1q")


# 24 Wörter werden an den KeyManager durchgereicht
def test_create_wallet_with_24_words(service: WalletService, session: Session, keys: KeyManager) -> None:
    _, mnemonic = service.create_wallet(session, "Lang", Network.TESTNET, words=24)

    assert len(mnemonic.split()) == 24
    assert keys.validate_mnemonic(mnemonic)


# Jede neue Wallet bekommt eine neue, zufällige Seed-Phrase
def test_mnemonics_are_random(service: WalletService, session: Session) -> None:
    _, first = service.create_wallet(session, "Eins", Network.TESTNET)
    _, second = service.create_wallet(session, "Zwei", Network.TESTNET)
    assert first != second


# --------------------------------------------------------------------------------------
# Erste Empfangsadresse (chain 0, index 0)
# --------------------------------------------------------------------------------------


# Genau eine Adresse wird erzeugt – abgeleitet mit chain 0 (extern) und index 0
def test_create_wallet_creates_first_receive_address(service: WalletService, session: Session, keys: KeyManager) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)

    assert len(wallet.get_addresses()) == 1
    address = wallet.get_addresses()[0]
    assert address.get_address() == keys.derive_address(wallet.get_xpub(), 0, 0)
    assert address.get_prkey() == keys.derive_private_key(wallet.get_prkey(), 0, 0)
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
    assert db.saved == [{"Sparen": [wallet.get_addresses()[0].get_address()]}]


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
def test_create_wallet_rejects_mainnet(service: WalletService, session: Session, db: FakeDatabase) -> None:
    with pytest.raises(ValueError):
        service.create_wallet(session, "Sparen", Network.MAINNET)
    assert session.user.get_wallets() == []
    assert db.saved == []


# Nur 12 oder 24 Wörter – wird vor dem Erzeugen der Seed-Phrase geprüft, es entsteht keine
# Wallet und keine interne bitcoinlib-Meldung ("Strength should be ...") kommt durch.
@pytest.mark.parametrize("words", [0, 11, 13, 15, 18, 21, 25])
def test_create_wallet_rejects_invalid_word_count(
    service: WalletService, session: Session, db: FakeDatabase, words: int
) -> None:
    with pytest.raises(ValueError) as excinfo:
        service.create_wallet(session, "Sparen", Network.TESTNET, words=words)

    assert "Strength" not in str(excinfo.value)
    assert session.user.get_wallets() == []
    assert db.saved == []


# Leere Namen sind nicht erlaubt
@pytest.mark.parametrize("name", ["", "   "])
def test_create_wallet_rejects_empty_name(service: WalletService, session: Session, db: FakeDatabase, name: str) -> None:
    with pytest.raises(ValueError):
        service.create_wallet(session, name, Network.TESTNET)
    assert db.saved == []


# Wallet-Namen sind pro User eindeutig
def test_create_wallet_rejects_duplicate_name(service: WalletService, session: Session, db: FakeDatabase) -> None:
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
