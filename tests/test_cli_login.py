"""Integrationstests für den Use Case „Anmeldung" (T0021).

Anders als test_cli.py laufen hier CLI, AuthService, CryptoService und Database echt
zusammen (SQLite im Speicher). Gemockt werden nur die Tastatur (getpass/input), die Uhr
und der WalletService, der für die Anmeldung keine Rolle spielt.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from conftest import apply_migrations
from wallet.application import AuthService, Session
from wallet.application.auth_service import LOCKOUT_SECONDS, MAX_FAILED_ATTEMPTS
from wallet.infrastructure import CryptoService, Database, crypto_service
from wallet.presentation import CLI, Locale
from wallet.presentation.cli import ExitCode

PASSWORD = "correct horse battery staple"  # noqa: S105  # nur ein Testwert
WRONG = "wrong horse battery staple"


class FakeClock:
    """Eingefrorene Uhr; Zeit läuft nur per `advance()` weiter."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crypto_service, "SCRYPT_N", 2**14)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def crypto() -> CryptoService:
    return CryptoService()


@pytest.fixture
def auth(crypto: CryptoService, clock: FakeClock) -> AuthService:
    db = Database(":memory:", crypto)
    apply_migrations(db._conn)
    return AuthService(db, crypto, clock=clock)


@pytest.fixture
def cli(auth: AuthService) -> CLI:
    return CLI(Locale(), auth, MagicMock())


def type_passwords(monkeypatch: pytest.MonkeyPatch, *passwords: str) -> None:
    """Simuliert verdeckte Passworteingaben in der angegebenen Reihenfolge."""
    answers = list(passwords)

    def fake_getpass(_prompt: str = "") -> str:
        assert answers, "unerwartete Passwortabfrage"
        return answers.pop(0)

    monkeypatch.setattr("getpass.getpass", fake_getpass)


def type_lines(monkeypatch: pytest.MonkeyPatch, *lines: str) -> None:
    """Simuliert Eingaben in der Shell; danach folgt EOF wie bei Strg+D."""
    answers = list(lines)

    def fake_input(_prompt: str = "") -> str:
        if not answers:
            raise EOFError
        return answers.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)


def register_alice(cli: CLI, monkeypatch: pytest.MonkeyPatch) -> None:
    type_passwords(monkeypatch, PASSWORD, PASSWORD)
    assert cli.main(["register", "alice"]) == ExitCode.OK


def test_register_login_shell_logout(
    cli: CLI, crypto: CryptoService, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    register_alice(cli, monkeypatch)
    assert crypto.masterkey is None  # register hält keinen Schlüssel fest

    type_passwords(monkeypatch, PASSWORD)
    type_lines(monkeypatch, "help", "logout")
    assert cli.main(["login", "alice"]) == ExitCode.OK

    out, err = capsys.readouterr()
    assert "Benutzer alice wurde angelegt." in out
    assert "Angemeldet als alice." in out
    assert "send <wallet> <adresse> <betrag>" in out  # help in der Shell, also Shell offen
    assert "Abgemeldet." in out
    assert err == ""
    assert PASSWORD not in out + err
    assert crypto.masterkey is None


def test_logout_discards_key(
    cli: CLI, crypto: CryptoService, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    register_alice(cli, monkeypatch)
    type_passwords(monkeypatch, PASSWORD)
    cli.login("alice")
    session = cli._session
    assert isinstance(session, Session)
    assert session.is_open
    assert crypto.masterkey is not None

    cli.logout()

    assert cli._session is None
    assert not session.is_open
    with pytest.raises(RuntimeError):
        _ = session.key
    assert crypto.masterkey is None
    assert "Abgemeldet." in capsys.readouterr().out


def test_failed_logins_lock_and_show_remaining_time(
    cli: CLI,
    crypto: CryptoService,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    register_alice(cli, monkeypatch)
    capsys.readouterr()

    type_passwords(monkeypatch, *[WRONG] * MAX_FAILED_ATTEMPTS)
    for _ in range(MAX_FAILED_ATTEMPTS):
        assert cli.main(["login", "alice"]) == ExitCode.ERROR
        assert crypto.masterkey is None  # Fehlversuch hinterlässt keinen Schlüssel
    assert capsys.readouterr().err.count("Benutzername oder Passwort falsch.") == MAX_FAILED_ATTEMPTS

    # Gesperrt: auch das richtige Passwort wird abgelehnt, die Wartezeit wird angezeigt
    type_passwords(monkeypatch, PASSWORD, PASSWORD)
    assert cli.main(["login", "alice"]) == ExitCode.ERROR
    clock.advance(LOCKOUT_SECONDS - 10.5)
    assert cli.main(["login", "alice"]) == ExitCode.ERROR
    out, err = capsys.readouterr()
    assert f"in {int(LOCKOUT_SECONDS)} Sekunden" in err
    assert "in 11 Sekunden" in err  # Rest wird aufgerundet, nie 0 angezeigt
    assert cli._session is None

    clock.advance(10.5)
    type_passwords(monkeypatch, PASSWORD)
    type_lines(monkeypatch, "logout")
    assert cli.main(["login", "alice"]) == ExitCode.OK

    out_after, err_after = capsys.readouterr()
    everything = out + err + out_after + err_after
    assert "Angemeldet als alice." in out_after
    assert PASSWORD not in everything
    assert WRONG not in everything


def test_register_mismatch_creates_no_user(
    cli: CLI, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    type_passwords(monkeypatch, PASSWORD, WRONG)
    assert cli.main(["register", "alice"]) == ExitCode.ERROR

    type_passwords(monkeypatch, PASSWORD)
    assert cli.main(["login", "alice"]) == ExitCode.ERROR

    out, err = capsys.readouterr()
    assert "stimmen nicht überein" in err
    assert "Benutzername oder Passwort falsch." in err
    assert PASSWORD not in out + err
    assert WRONG not in out + err


def test_password_as_argument_is_rejected_without_echo(
    cli: CLI, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    register_alice(cli, monkeypatch)
    type_passwords(monkeypatch)  # jede Passwortabfrage würde den Test fehlschlagen lassen

    assert cli.main(["login", "alice", "Sup3rGeheim!pw"]) == ExitCode.USAGE

    out, err = capsys.readouterr()
    assert "login <benutzername>" in err
    assert "Sup3rGeheim!pw" not in out + err
    assert cli._session is None
