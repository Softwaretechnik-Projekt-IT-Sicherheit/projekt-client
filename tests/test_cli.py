"""Tests für das CLI-Grundgerüst: Registry, Shell, Bestätigung, Fehlerbehandlung."""

from datetime import datetime
from unittest.mock import MagicMock

import pytest

from wallet.application import (
    AccountLockedError,
    AuthError,
    InvalidCredentialsError,
    InvalidUsernameError,
    PasswordTooShortError,
    Session,
    UsernameTakenError,
)
from wallet.domain import Address, Amount, Network, Transaction, TxStatus, User, Wallet
from wallet.domain.amount_errors import InvalidAmountError
from wallet.infrastructure import CryptoService, NetworkUnavailableError
from wallet.presentation import CLI, Locale
from wallet.presentation.cli import ExitCode

SEED_WORDS = "abandon ability able about above absent absorb abstract absurd abuse access accident"


@pytest.fixture
def crypto() -> MagicMock:
    return MagicMock(spec=CryptoService)


@pytest.fixture
def transactions() -> list[Transaction]:
    t1 = Transaction(
        Amount.from_str("0.00012"),
        TxStatus.CONFIRMED,
        created_at=datetime.strptime("01.01.2020 01:12:24", "%d.%m.%Y %H:%M:%S"),
        change_address=None,
        txid="abcdefghijklmnopqrstuvwxyzäöüß,.",
    )
    t2 = Transaction(
        Amount.from_str("0.00024"),
        TxStatus.BROADCAST,
        created_at=datetime.strptime("01.03.2020 12:24:48", "%d.%m.%Y %H:%M:%S"),
        change_address=None,
        txid="ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜẞ;:",
    )
    t3 = Transaction(
        Amount.from_str("0.00021"),
        TxStatus.DRAFT,
        created_at=datetime.strptime("01.06.2020 13:36:55", "%d.%m.%Y %H:%M:%S"),
        change_address=None,
        txid="AbCdEfGhIjKlMnOpQrStUvWxYzÄöÜß;.",
    )
    t1.add_from_address("qwertzuiopü", Amount.from_str("2"))
    t1.add_to_address("address", Amount.from_str("1.9"))

    t2.add_from_address("address", Amount.from_str("1"))
    t2.add_to_address("asdfghjklöä", Amount.from_str("0.4"))
    t2.add_to_address("yxcvbnm,.-<", Amount.from_str("0.5"))

    t3.add_from_address("address", Amount.from_str("0.9"))
    t3.add_to_address("qwertzuiopü", Amount.from_str("0.8"))
    return [t1, t2, t3]


@pytest.fixture
def session(crypto: MagicMock, transactions: list[Transaction]) -> Session:
    user = User("alice", b"hash", b"salt")
    user.add_wallet(Wallet("spar", Network.TESTNET, "xpub", "prkey"))
    user.get_wallet("spar").add_address(Address("address", Amount.from_str("0,1"), 10, "prvkey", False))
    a = user.get_wallet("spar").get_addresses()[0]
    t1 = transactions[0]
    t2 = transactions[1]
    t3 = transactions[2]
    a.add_transaction(t1)
    a.add_transaction(t2)
    a.add_transaction(t3)
    return Session(user, bytes(32), crypto)


@pytest.fixture
def auth(session: Session) -> MagicMock:
    auth = MagicMock()
    auth.login.return_value = session
    return auth


@pytest.fixture
def wallets() -> MagicMock:
    return MagicMock()


@pytest.fixture
def cli(auth: MagicMock, wallets: MagicMock, monkeypatch: pytest.MonkeyPatch) -> CLI:
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": "geheim")
    return CLI(Locale(), auth, wallets)


def feed(monkeypatch: pytest.MonkeyPatch, *lines: str) -> None:
    """Simuliert Tastatureingaben; danach folgt EOF wie bei Strg+D."""
    answers = list(lines)

    def fake_input(_prompt: str = "") -> str:
        if not answers:
            raise EOFError
        return answers.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)


@pytest.mark.parametrize("argv", [[], ["--help"], ["-h"], ["help"]])
def test_help_shows_german_command_overview(cli: CLI, capsys: pytest.CaptureFixture[str], argv: list[str]) -> None:
    assert cli.main(argv) == ExitCode.OK
    out = capsys.readouterr().out
    assert "verfügbare Befehle" in out
    assert "login <benutzername>" in out


def test_unknown_command_points_to_help(cli: CLI, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["foo"]) == ExitCode.USAGE
    err = capsys.readouterr().err
    assert "Unbekannter Befehl: foo" in err
    assert "'help'" in err


def test_shell_command_before_login_asks_for_login(cli: CLI, wallets: MagicMock, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["balance", "spar"]) == ExitCode.USAGE
    err = capsys.readouterr().err
    assert "erst nach der Anmeldung verfügbar" in err
    assert "login <benutzername>" in err
    assert "Unbekannter Befehl" not in err
    wallets.get_balance.assert_not_called()


@pytest.mark.parametrize("argv", [["login"], ["login", "a", "b"], ["login", "a", "--x"]])
def test_wrong_arguments_show_usage(cli: CLI, capsys: pytest.CaptureFixture[str], argv: list[str]) -> None:
    assert cli.main(argv) == ExitCode.USAGE
    assert "login <benutzername>" in capsys.readouterr().err


@pytest.mark.parametrize(("answer", "expected"), [("JA", True), ("ja", False), ("j", False), ("", False)])
def test_confirm_only_accepts_exact_ja(cli: CLI, monkeypatch: pytest.MonkeyPatch, answer: str, expected: bool) -> None:
    feed(monkeypatch, answer)
    assert cli._confirm("Wirklich?") is expected


def test_ask_password_uses_getpass_not_input(cli: CLI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", MagicMock(side_effect=AssertionError("input benutzt")))
    assert cli._ask_password() == "geheim"


def test_register_uses_hidden_password(cli: CLI, auth: MagicMock, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["register", "alice"]) == ExitCode.OK
    auth.register.assert_called_once_with("alice", "geheim")
    assert "geheim" not in capsys.readouterr().out


def test_register_asks_password_twice(cli: CLI, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []
    monkeypatch.setattr("getpass.getpass", lambda prompt="": prompts.append(prompt) or "geheim")
    assert cli.main(["register", "alice"]) == ExitCode.OK
    assert prompts == ["Passwort: ", "Passwort wiederholen: "]


def test_register_rejects_mismatching_passwords(
    cli: CLI, auth: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = iter(["geheim-eins", "geheim-zwei"])
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": next(answers))
    assert cli.main(["register", "alice"]) == ExitCode.ERROR
    out, err = capsys.readouterr()
    assert "stimmen nicht überein" in err
    assert "geheim" not in out + err
    auth.register.assert_not_called()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (ValueError(SEED_WORDS), "unerwarteter Fehler"),
        (InvalidAmountError(SEED_WORDS), "Ungültiger Betrag"),
        (NetworkUnavailableError(SEED_WORDS), "Keine Verbindung"),
        (NotImplementedError(SEED_WORDS), "noch nicht verfügbar"),
    ],
)
def test_errors_show_locale_message_without_secrets(
    cli: CLI,
    auth: MagicMock,
    capsys: pytest.CaptureFixture[str],
    error: Exception,
    message: str,
) -> None:
    auth.register.side_effect = error
    assert cli.main(["register", "alice"]) == ExitCode.ERROR
    out, err = capsys.readouterr()
    assert message in err
    assert SEED_WORDS not in out + err
    assert "Traceback" not in out + err


def test_login_starts_shell_until_logout(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    wallets.get_balance.return_value = Amount.from_str("0.5")
    feed(monkeypatch, "balance spar", "logout", "balance spar")
    assert cli.main(["login", "alice"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "Kontostand" in out
    assert "Abgemeldet" in out
    wallets.get_balance.assert_called_once()  # nach logout keine weiteren Befehle


def test_shell_keeps_running_after_errors(
    cli: CLI, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    feed(monkeypatch, "foo", "balance gibtsnicht", "exit")
    assert cli.main(["login", "alice"]) == ExitCode.OK
    err = capsys.readouterr().err
    assert "Unbekannter Befehl: foo" in err
    assert "gibtsnicht wurde nicht gefunden" in err


def test_shell_help_lists_shell_commands(
    cli: CLI, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    feed(monkeypatch, "help")
    cli.main(["login", "alice"])
    assert "send <wallet> <adresse> <betrag>" in capsys.readouterr().out


def test_ctrl_c_aborts_and_ends_session(
    cli: CLI, session: Session, crypto: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("builtins.input", MagicMock(side_effect=KeyboardInterrupt))
    assert cli.main(["login", "alice"]) == ExitCode.ABORTED
    assert cli._session is None
    assert not session.is_open
    crypto.clear_masterkey.assert_called()


@pytest.mark.parametrize("lines", [("logout",), ("exit",), ()], ids=["logout", "exit", "strg-d"])
def test_leaving_shell_closes_session(
    cli: CLI,
    session: Session,
    crypto: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    lines: tuple[str, ...],
) -> None:
    feed(monkeypatch, *lines)
    assert cli.main(["login", "alice"]) == ExitCode.OK
    assert not session.is_open
    crypto.clear_masterkey.assert_called()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (InvalidCredentialsError(), "Benutzername oder Passwort falsch."),
        (AccountLockedError(12.3), "in 13 Sekunden"),
        (PasswordTooShortError(12), "mindestens 12 Zeichen"),
        (UsernameTakenError(), "bereits vergeben"),
        (InvalidUsernameError(), "darf nicht leer sein"),
        (AuthError("intern"), "unerwarteter Fehler"),
    ],
)
def test_auth_errors_show_locale_message(
    cli: CLI,
    auth: MagicMock,
    capsys: pytest.CaptureFixture[str],
    error: AuthError,
    message: str,
) -> None:
    auth.login.side_effect = error
    assert cli.main(["login", "alice"]) == ExitCode.ERROR
    assert message in capsys.readouterr().err
    assert cli._session is None  # keine Shell ohne erfolgreichen Login


def test_address_new_creates_address(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    wallets.new_address.return_value.get_address.return_value = "tb1qneu"
    feed(monkeypatch, "address spar --new")
    cli.main(["login", "alice"])
    assert "tb1qneu" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("line", "usage"),
    [
        ("address --name", "address <wallet> [--new]"),
        ("balance --name", "balance <wallet>"),
        ("create spar --words", "create <wallet> [12|24]"),
        ("send --name --to --amount", "send <wallet> <adresse> <betrag>"),
    ],
)
def test_flags_only_set_switches(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    line: str,
    usage: str,
) -> None:
    feed(monkeypatch, line)
    cli.main(["login", "alice"])
    assert usage in capsys.readouterr().err
    assert not wallets.method_calls  # kein Service-Aufruf mit True als Name/Adresse/Betrag


def test_create_rejects_invalid_word_count(cli: CLI, wallets: MagicMock, monkeypatch: pytest.MonkeyPatch) -> None:
    feed(monkeypatch, "create spar 13")
    cli.main(["login", "alice"])
    wallets.create_wallet.assert_not_called()


@pytest.mark.parametrize(("answer", "broadcast"), [("JA", True), ("ja", False)])
def test_send_broadcasts_only_after_ja(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    answer: str,
    broadcast: bool,
) -> None:
    wallets.build_transaction.return_value.get_fee.return_value = Amount.from_str("0.0001")
    wallets.broadcast.return_value = "txid123"
    feed(monkeypatch, "send spar tb1qziel 0.001", answer)
    cli.main(["login", "alice"])
    out = capsys.readouterr().out
    assert wallets.broadcast.called is broadcast
    assert ("txid123" in out) is broadcast
    assert ("Abgebrochen" in out) is not broadcast


def test_display_history(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    transactions: list[Transaction],
) -> None:
    t1, t2, t3 = transactions
    feed(monkeypatch, "history spar")
    cli.main(["login", "alice"])
    assert (
        f"{t1.get_created_at().strftime('%d.%m.%Y %H:%M:%S')}: {t1.get_txid()[:10]}"
        f" mit 2.00000000 BTC und einer Gebühr von {t1.get_fee().to_btc()} BTC (Status: {t1.get_status().value})\n"
        f"{t2.get_created_at().strftime('%d.%m.%Y %H:%M:%S')}: {t2.get_txid()[:10]}"
        f" mit 1.00000000 BTC und einer Gebühr von {t2.get_fee().to_btc()} BTC (Status: {t2.get_status().value})\n"
        f"{t3.get_created_at().strftime('%d.%m.%Y %H:%M:%S')}: {t3.get_txid()[:10]}"
        f" mit 0.90000000 BTC und einer Gebühr von {t3.get_fee().to_btc()} BTC (Status: {t3.get_status().value})"
        in capsys.readouterr().out
    )


def test_display_history_of_txid(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    transactions: list[Transaction],
) -> None:
    t1 = transactions[0]
    feed(monkeypatch, f"history spar {t1.get_txid()[:10]}")
    cli.main(["login", "alice"])
    assert (
        f"Transaktion: {t1.get_txid()}\nGesendet am: {t1.get_created_at().strftime('%d.%m.%Y %H:%M:%S')}\n"
        f"Status: {t1.get_status().value}\nVon:\n"
        f"\tAdresse: {t1.get_from_address()[0]}, {t1.get_from_amount()[0].to_btc()} BTC\n"
        f"Nach:\n"
        f"\tAdresse: {t1.get_to_address()[0]}, {t1.get_amount()[0].to_btc()} BTC\n"
        f"Gebühren: {t1.get_fee().to_btc()} BTC\nGesamteeinzahlungen: 2.00000000 BTC\nGesamtauszahlungen: 1.90000000 BTC"
        in capsys.readouterr().out
    )


def test_display_history_of_wrong_txid(
    cli: CLI,
    wallets: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    transactions: list[Transaction],
) -> None:
    feed(monkeypatch, "history spar zyxwvutsrq")
    cli.main(["login", "alice"])
    assert "Transaktion mit TXID zyxwvutsrq nicht in Wallet" in capsys.readouterr().out
