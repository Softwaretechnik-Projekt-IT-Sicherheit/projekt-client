"""Fortlaufend neue Adressen aus dem xpub ableiten und atomar speichern."""

from __future__ import annotations

import re
from unittest.mock import MagicMock

import pytest

from wallet.application import Session, TransactionValidator, WalletService
from wallet.domain import Address, Amount, Network, User, Wallet
from wallet.domain.enums import CHANGE_CHAIN, RECEIVE_CHAIN
from wallet.infrastructure import BlockchainClient, CryptoService, Database, KeyManager
from wallet.presentation import CLI, Locale
from wallet.presentation.cli import ExitCode

BECH32_TESTNET = re.compile(r"tb1q[02-9ac-hj-np-z]{38}")


class FakeDatabase(Database):
    """Datenbank-Attrappe: vergibt ids und merkt sich die save_new_address-Aufrufe."""

    def __init__(self) -> None:
        self.new_addresses: list[tuple[str, str, int]] = []  # (Wallet-Name, Adresse, Chain)
        self._next_id = 1

    def __del__(self) -> None:  # keine Verbindung, die geschlossen werden müsste
        pass

    def save_wallet(self, user: User) -> None:
        for wallet in user.get_wallets():
            if wallet.get_id() is None:
                wallet.set_id(self._next_id)
                self._next_id += 1

    def save_new_address(self, wallet: Wallet, address: Address, chain: int) -> None:
        address.set_id(self._next_id)
        self._next_id += 1
        self.new_addresses.append((wallet.get_name(), address.get_address(), chain))


class FakeBlockchainClient(BlockchainClient):
    def __init__(self) -> None:
        pass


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
def crypto() -> CryptoService:
    return CryptoService()


@pytest.fixture
def session(crypto: CryptoService) -> Session:
    user = User("alice", b"\x00" * 32, b"\x01" * 16, id=1)
    return Session(user, b"\x03" * 32, crypto)


def feed(monkeypatch: pytest.MonkeyPatch, *lines: str) -> None:
    """Simuliert Tastatureingaben; danach folgt EOF wie bei Strg+D."""
    answers = list(lines)

    def fake_input(_prompt: str = "") -> str:
        if not answers:
            raise EOFError
        return answers.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)


# Dreimal new_address liefert drei verschiedene Adressen mit jeweils eigenem privatem Schlüssel.
# Die Keys entsprechen der unabhängigen Ableitung aus dem xprv des Wallets.
def test_three_new_addresses_are_distinct(service: WalletService, session: Session, keys: KeyManager) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)
    first = wallet.get_addresses()[0]

    addresses = [first] + [service.new_address(session, wallet) for _ in range(3)]

    assert len({a.get_address() for a in addresses}) == 4
    expected = [keys.derive_address(wallet.get_xpub(), 0, index) for index in range(4)]
    assert [a.get_address() for a in addresses] == expected
    for address in addresses:
        assert BECH32_TESTNET.match(address.get_address())

    prkeys = [a.get_prkey() for a in addresses]
    assert len(set(prkeys)) == len(prkeys)
    assert prkeys == [keys.derive_private_key(wallet.get_prkey(), 0, index) for index in range(4)]


# new_address speichert über die DB, hängt die Adresse ans Wallet und zählt den Empfangs-Index hoch
def test_new_address_persists_and_counts_up(service: WalletService, session: Session, db: FakeDatabase) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)

    address = service.new_address(session, wallet)

    assert address.get_id() is not None
    assert wallet.get_addresses()[-1] is address
    assert wallet.get_index() == 1
    assert wallet.next_index(0) == 2
    assert db.new_addresses == [("Sparen", address.get_address(), 0)]
    assert address.is_refund_address() is False
    assert address.get_balance() == Amount(0)
    # Privater Schlüssel der Adresse wie bei create_wallet aus dem xprv des Wallets abgeleitet
    assert address.get_prkey() == service._keys.derive_private_key(wallet.get_prkey(), 0, 1)


# Wechselgeldadressen (change=True), refund_address=True, eigener unabhängiger Zähler
def test_new_change_address_uses_change_chain(
    service: WalletService, session: Session, keys: KeyManager, db: FakeDatabase
) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)

    change = service.new_address(session, wallet, change=True)

    assert change.is_refund_address() is True
    assert change.get_address() == keys.derive_address(wallet.get_xpub(), 1, 0)
    assert change.get_prkey() == keys.derive_private_key(wallet.get_prkey(), 1, 0)
    assert change.get_prkey() != wallet.get_addresses()[0].get_prkey()  # anderer Key als (0,0) trotz gleichem Index
    assert wallet.get_change_index() == 0
    assert wallet.get_index() == 0  # Empfangs-Zähler unverändert
    assert db.new_addresses == [("Sparen", change.get_address(), CHANGE_CHAIN)]

    # Empfangs- und Wechselgeld-Zähler laufen unabhängig voneinander
    receive = service.new_address(session, wallet)
    assert receive.get_address() == keys.derive_address(wallet.get_xpub(), RECEIVE_CHAIN, 1)
    assert wallet.get_change_index() == 0

    second_change = service.new_address(session, wallet, change=True)
    assert second_change.get_address() == keys.derive_address(wallet.get_xpub(), CHANGE_CHAIN, 1)
    assert second_change.get_address() != change.get_address()
    assert wallet.get_index() == 1


# Schlägt das Speichern in der DB fehl, bleiben Adressliste und Zähler der Domain unverändert
def test_new_address_db_error_leaves_domain_untouched(
    service: WalletService, session: Session, db: FakeDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    wallet, _ = service.create_wallet(session, "Sparen", Network.TESTNET)

    def fail(_wallet: Wallet, _address: Address, _chain: int) -> None:
        raise RuntimeError("DB kaputt")

    monkeypatch.setattr(db, "save_new_address", fail)
    with pytest.raises(RuntimeError, match="DB kaputt"):
        service.new_address(session, wallet)

    assert wallet.get_index() == 0
    assert len(wallet.get_addresses()) == 1
    assert db.new_addresses == []


# Dreimal "address <wallet> --new" zeigt drei verschiedene Adressen
def test_cli_address_new_three_times(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    service: WalletService,
    session: Session,
) -> None:
    service.create_wallet(session, "spar", Network.TESTNET)
    wallet = session.user.get_wallet("spar")
    assert wallet is not None
    first = wallet.get_addresses()[0].get_address()

    auth = MagicMock()
    auth.login.return_value = session
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": "geheim")
    cli = CLI(Locale(), auth, service)

    feed(monkeypatch, "address spar --new", "address spar --new", "address spar --new", "logout")
    assert cli.main(["login", "alice"]) == ExitCode.OK

    shown = BECH32_TESTNET.findall(capsys.readouterr().out)
    assert len(shown) == 3
    assert len(set(shown)) == 3
    assert first not in shown
