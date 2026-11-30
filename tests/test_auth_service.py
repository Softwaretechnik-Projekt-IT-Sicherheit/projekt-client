"""Tests für den AuthService: Registrierung, Login, Brute-Force-Schutz.

Die Zeit wird über eine FakeClock eingefroren – in der Testsuite wird nie echt gewartet.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import apply_migrations
from wallet.application import (
    AccountLockedError,
    AuthService,
    InvalidCredentialsError,
    InvalidUsernameError,
    PasswordTooShortError,
    UsernameTakenError,
)
from wallet.application.auth_service import (
    LOCKOUT_SECONDS,
    MAX_FAILED_ATTEMPTS,
    MIN_PASSWORD_LENGTH,
)
from wallet.infrastructure import CryptoService, Database, crypto_service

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


def make_service(path: str, clock: FakeClock, migrate: bool = True) -> AuthService:
    crypto = CryptoService()
    db = Database(path, crypto)
    if migrate:
        apply_migrations(db._conn)
    return AuthService(db, crypto, clock=clock)


@pytest.fixture
def auth(clock: FakeClock) -> AuthService:
    return make_service(":memory:", clock)


def fail(auth: AuthService, username: str = "alice", times: int = 1) -> None:
    for _ in range(times):
        with pytest.raises(InvalidCredentialsError):
            auth.login(username, WRONG)


# --- Registrierung -----------------------------------------------------------


def test_register_persists_user(auth: AuthService) -> None:
    user = auth.register("alice", PASSWORD)

    assert user.get_id() is not None
    stored = auth._db.get_user("alice")
    assert stored is not None
    assert stored.get_password_hash() == user.get_password_hash()
    assert PASSWORD.encode() not in stored.get_password_hash()
    assert auth._crypto.masterkey is None


def test_register_duplicate_username_rejected(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)
    with pytest.raises(UsernameTakenError):
        auth.register("alice", "another long password")
    with pytest.raises(UsernameTakenError):
        auth.register("  alice ", "another long password")


def test_register_password_too_short(auth: AuthService) -> None:
    with pytest.raises(PasswordTooShortError):
        auth.register("alice", "x" * (MIN_PASSWORD_LENGTH - 1))
    assert auth._db.get_user("alice") is None


def test_register_empty_username(auth: AuthService) -> None:
    with pytest.raises(InvalidUsernameError):
        auth.register("   ", PASSWORD)


# --- Login & Session ---------------------------------------------------------


def test_login_returns_session_with_key(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)

    session = auth.login("alice", PASSWORD)

    assert session.user.get_username() == "alice"
    assert len(session.key) == 32
    assert session.key == auth._crypto.derive_encryption_key()
    assert session.is_open


def test_session_close_discards_key(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)
    session = auth.login("alice", PASSWORD)
    raw = session._key
    assert raw is not None

    session.close()

    assert not session.is_open
    assert raw == bytearray(len(raw))  # mit Nullen überschrieben
    assert auth._crypto.masterkey is None
    with pytest.raises(RuntimeError):
        _ = session.key
    session.close()  # idempotent
    assert repr(session) == "Session(user='alice', closed)"


def test_session_context_manager(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)
    with auth.login("alice", PASSWORD) as session:
        assert session.is_open
    assert not session.is_open


def test_same_error_for_unknown_user_and_wrong_password(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)

    with pytest.raises(InvalidCredentialsError) as wrong_pw:
        auth.login("alice", WRONG)
    with pytest.raises(InvalidCredentialsError) as unknown:
        auth.login("bob", PASSWORD)

    assert type(wrong_pw.value) is type(unknown.value)
    assert str(wrong_pw.value) == str(unknown.value)
    assert auth._crypto.masterkey is None


# --- Brute-Force-Schutz (/PAK050/) -------------------------------------------


def test_lockout_after_three_failures(auth: AuthService, clock: FakeClock) -> None:
    auth.register("alice", PASSWORD)
    fail(auth, times=MAX_FAILED_ATTEMPTS)

    # gesperrt – auch das richtige Passwort wird abgelehnt
    with pytest.raises(AccountLockedError) as exc:
        auth.login("alice", PASSWORD)
    assert exc.value.remaining_seconds == pytest.approx(LOCKOUT_SECONDS)

    clock.advance(LOCKOUT_SECONDS - 1)
    with pytest.raises(AccountLockedError):
        auth.login("alice", PASSWORD)
    assert auth._backoff("alice") == pytest.approx(1.0)

    clock.advance(1)
    assert auth._backoff("alice") == 0.0
    assert auth.login("alice", PASSWORD).user.get_username() == "alice"


def test_no_lockout_before_third_failure(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)
    fail(auth, times=MAX_FAILED_ATTEMPTS - 1)
    assert auth._backoff("alice") == 0.0
    auth.login("alice", PASSWORD)


def test_successful_login_resets_counter(auth: AuthService) -> None:
    auth.register("alice", PASSWORD)
    fail(auth, times=2)
    auth.login("alice", PASSWORD).close()
    fail(auth, times=2)

    assert auth._backoff("alice") == 0.0
    auth.login("alice", PASSWORD)


def test_counter_restarts_after_lockout_expires(auth: AuthService, clock: FakeClock) -> None:
    auth.register("alice", PASSWORD)
    fail(auth, times=3)
    clock.advance(LOCKOUT_SECONDS)

    fail(auth, times=2)
    assert auth._backoff("alice") == 0.0
    fail(auth, times=1)
    assert auth._backoff("alice") == pytest.approx(LOCKOUT_SECONDS)


def test_unknown_user_is_locked_as_well(auth: AuthService) -> None:
    fail(auth, username="mallory", times=3)
    with pytest.raises(AccountLockedError):
        auth.login("mallory", WRONG)


def test_lockout_survives_restart(tmp_path: Path, clock: FakeClock) -> None:
    db_path = str(tmp_path / "wallet.db")
    first = make_service(db_path, clock)
    first.register("alice", PASSWORD)
    fail(first, times=3)
    del first

    # "Neustart": komplett neue Instanzen auf derselben DB-Datei
    restarted = make_service(db_path, clock, migrate=False)
    with pytest.raises(AccountLockedError):
        restarted.login("alice", PASSWORD)

    clock.advance(LOCKOUT_SECONDS)
    restarted.login("alice", PASSWORD)
