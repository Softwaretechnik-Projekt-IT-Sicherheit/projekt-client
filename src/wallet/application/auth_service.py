from __future__ import annotations

import hmac
import sqlite3
import time
from collections.abc import Callable

from wallet.application.auth_errors import (
    AccountLockedError,
    InvalidCredentialsError,
    InvalidUsernameError,
    PasswordTooShortError,
    UsernameTakenError,
)
from wallet.application.session import Session
from wallet.domain import User
from wallet.infrastructure import CryptoService, Database

MIN_PASSWORD_LENGTH = 12
MAX_FAILED_ATTEMPTS = 3
LOCKOUT_SECONDS = 30.0


class AuthService:
    def __init__(
        self,
        db: Database,
        crypto: CryptoService,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._db: Database = db
        self._crypto: CryptoService = crypto
        self._clock: Callable[[], float] = clock

    def register(self, username: str, password: str) -> User:
        username = self._normalize(username)
        if len(password) < MIN_PASSWORD_LENGTH:
            raise PasswordTooShortError(MIN_PASSWORD_LENGTH)
        if self._db.get_user(username) is not None:
            raise UsernameTakenError()

        salt = self._crypto.generate_salt()
        try:
            self._crypto.set_masterkey(password, salt)
            password_hash = self._crypto.derive_password_hash()
        finally:
            self._crypto.clear_masterkey()

        user = User(username, password_hash, salt)
        try:
            self._db.save_user(user)
        except sqlite3.IntegrityError as e:  # Race: Name zwischenzeitlich vergeben
            raise UsernameTakenError() from e
        return user

    def login(self, username: str, password: str) -> Session:
        username = self._normalize(username)

        remaining = self._backoff(username)
        if remaining > 0:
            raise AccountLockedError(remaining)

        user = self._db.get_user(username)
        # Bei unbekanntem User trotzdem mit Dummy-Salt ableiten, damit die Laufzeit
        # nicht verrät, ob der Benutzername existiert (Timing-Seitenkanal).
        salt = user.get_salt() if user is not None else self._crypto.generate_salt()
        try:
            self._crypto.set_masterkey(password, salt)
            candidate = self._crypto.derive_password_hash()
        except BaseException:
            self._crypto.clear_masterkey()
            raise

        if user is None or not hmac.compare_digest(candidate, user.get_password_hash()):
            self._crypto.clear_masterkey()
            self._record_failure(username)
            raise InvalidCredentialsError()

        self._db.reset_login_attempts(username)
        # Masterkey bleibt im CryptoService gesetzt bis Session.close()
        self._db.load_wallets(user)
        for w in user.get_wallets():
            self._db.load_addresses_transactions(w)
        # Load Wallets in Memory
        return Session(user, self._crypto.derive_encryption_key(), self._crypto)

    def _backoff(self, username: str) -> float:
        _, locked_until = self._db.get_login_attempts(username)
        if locked_until is None:
            return 0.0
        return max(0.0, locked_until - self._clock())

    def _record_failure(self, username: str) -> None:
        attempts, _ = self._db.get_login_attempts(username)
        attempts += 1
        if attempts >= MAX_FAILED_ATTEMPTS:
            self._db.save_login_attempts(username, 0, self._clock() + LOCKOUT_SECONDS)
        else:
            self._db.save_login_attempts(username, attempts, None)

    @staticmethod
    def _normalize(username: str) -> str:
        username = username.strip()
        if not username:
            raise InvalidUsernameError()
        return username
