from __future__ import annotations


class AuthError(Exception):
    """Basisklasse aller Authentifizierungsfehler."""


class InvalidUsernameError(AuthError):
    def __init__(self) -> None:
        super().__init__("Benutzername darf nicht leer sein")


class PasswordTooShortError(AuthError):
    def __init__(self, min_length: int) -> None:
        super().__init__(f"Passwort muss mindestens {min_length} Zeichen lang sein")
        self.min_length = min_length


class UsernameTakenError(AuthError):
    def __init__(self) -> None:
        super().__init__("Benutzername ist bereits vergeben")


class InvalidCredentialsError(AuthError):
    """Gleiche Meldung für unbekannten Nutzer und falsches Passwort."""

    MESSAGE = "Benutzername oder Passwort falsch"

    def __init__(self) -> None:
        super().__init__(self.MESSAGE)


class AccountLockedError(AuthError):
    def __init__(self, remaining_seconds: float) -> None:
        super().__init__(f"Zu viele Fehlversuche – bitte {remaining_seconds:.0f} s warten")
        self.remaining_seconds = remaining_seconds
