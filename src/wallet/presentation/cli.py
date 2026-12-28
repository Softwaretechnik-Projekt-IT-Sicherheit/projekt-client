"""Presentation-Schicht: Befehls-Registry, Start-Befehle und interaktive Wallet-Shell."""

from __future__ import annotations

import getpass
import inspect
import math
import sys
import threading
import time
from collections.abc import Callable
from enum import IntEnum

from wallet.application import (
    AccountLockedError,
    AuthError,
    AuthService,
    InvalidCredentialsError,
    InvalidUsernameError,
    PasswordTooShortError,
    Session,
    UsernameTakenError,
    WalletService,
)
from wallet.domain import Amount, Network, Wallet
from wallet.domain.amount_errors import AmountError
from wallet.infrastructure import BlockchainError
from wallet.presentation.locale import Locale


class ExitCode(IntEnum):
    OK = 0
    ERROR = 1
    USAGE = 2  # unbekannter Befehl oder falsche Argumente
    ABORTED = 130  # Strg+C, Konvention 128 + SIGINT


class _CliError(Exception):
    """Fehler mit fertiger, lokalisierter Meldung für den Nutzer."""

    def __init__(self, message: str, code: ExitCode = ExitCode.ERROR) -> None:
        super().__init__(message)
        self.code: ExitCode = code


class CLI:
    def __init__(
        self,
        locator: Locale,
        auth: AuthService,
        wallets: WalletService,
        network: Network = Network.TESTNET,
    ) -> None:
        self._locator: Locale = locator
        self._auth: AuthService = auth
        self._wallets: WalletService = wallets
        self._network: Network = network
        self._session: Session | None = None
        self._stop_timer = threading.Event()

        # Zentrale Registry: Befehl -> Handler; Argumente werden gegen dessen Signatur geprüft
        self.start_commands: dict[str, Callable[..., None]] = {
            "help": self._help,
            "register": self.register,
            "login": self.login,
            "exit": lambda: None,  # ohne Session gibt es nichts zu beenden
        }
        self.shell_commands: dict[str, Callable[..., None]] = {
            "help": self._help,
            "create": self.create_wallet,
            "restore": self.restore_wallet,
            "address": self.show_address,
            "balance": self.show_balance,
            "send": self.send,
            "history": self.show_transactions,
            "logout": self.logout,
            "exit": self.logout,
        }

    def main(self, argv: list[str]) -> int:
        try:
            # Ohne Argumente oder mit den üblichen Hilfe-Flags nur die Befehlsübersicht zeigen
            if not argv or argv in (["--help"], ["-h"]):
                self._help()
                return ExitCode.OK
            code = self._dispatch(self.start_commands, argv)
            return self._shell() if self._session is not None else code
        except KeyboardInterrupt, EOFError:
            print()
            return ExitCode.ABORTED
        finally:
            # Egal wie das Programm endet: Schlüssel nicht im Speicher zurücklassen
            self._close_session()

    def _shell(self) -> int:
        if self._session is not None:
            self._wallets.start_updates(self._session)  # Updates of Wallets in Background

        while self._session is not None:
            prompt = self._locator.get("prompt.shell", username=self._session.user.get_username())
            try:
                words = input(prompt).split()
            except EOFError:  # Strg+D bzw. Eingabeende beendet die Shell regulär
                self.logout()
                break
            if words:
                self._dispatch(self.shell_commands, words)
        self._wallets.stop_updates()
        return ExitCode.OK

    def _dispatch(self, commands: dict[str, Callable[..., None]], words: list[str]) -> ExitCode:
        name, *args = words
        # Wörter mit "--" sind Flags, alle anderen Positionsargumente:
        #   ["spar", "--new"]  ->  positional=["spar"], flags={"new": True}
        # Beim Aufruf wird daraus command("spar", new=True).
        flags = {arg.removeprefix("--"): True for arg in args if arg.startswith("--")}
        positional = [arg for arg in args if not arg.startswith("--")]
        try:
            command = commands.get(name)
            if command is None:
                raise self._not_available(name)
            signature = inspect.signature(command)
            # Flags dürfen nur Schalter (Parameter mit bool-Default) setzen, sonst würde z.B.
            # "address --name" den Wallet-Namen auf True setzen
            switches = {p.name for p in signature.parameters.values() if isinstance(p.default, bool)}
            if not flags.keys() <= switches:
                raise self._usage(name)
            try:
                signature.bind(*positional, **flags)
            except TypeError:
                raise self._usage(name) from None
            command(*positional, **flags)
        except _CliError as error:
            return self._fail(str(error), error.code)
        except AuthError as error:
            return self._fail(self._auth_message(error))
        except AmountError:
            return self._fail(self._locator.get("error.invalid_amount"))
        except BlockchainError:
            return self._fail(self._locator.get("error.network"))
        except NotImplementedError:
            return self._fail(self._locator.get("error.not_available"))
        except EOFError:
            raise  # wie Strg+C: Abbruch, wird in main behandelt
        except Exception:
            # Nie str(e) oder Stacktrace ausgeben: könnte Seeds oder Passwörter enthalten
            return self._fail(self._locator.get("error.unexpected"))
        return ExitCode.OK

    def _fail(self, message: str, code: ExitCode = ExitCode.ERROR) -> ExitCode:
        print(message, file=sys.stderr)
        return code

    def _auth_message(self, error: AuthError) -> str:
        # Texte aus der Locale statt str(error), wie bei allen anderen Fehlern
        match error:
            case InvalidCredentialsError():
                return self._locator.get("error.invalid_credentials")
            case AccountLockedError():
                return self._locator.get("error.account_locked", seconds=math.ceil(error.remaining_seconds))
            case PasswordTooShortError():
                return self._locator.get("error.min_length", min_length=error.min_length)
            case UsernameTakenError():
                return self._locator.get("error.username_taken")
            case InvalidUsernameError():
                return self._locator.get("error.invalid_username")
            case _:
                return self._locator.get("error.unexpected")

    def _not_available(self, name: str) -> _CliError:
        # Shell-Befehl vor dem Login: auf die Anmeldung hinweisen statt "Unbekannter Befehl"
        if self._session is None and name in self.shell_commands:
            usage = self._locator.get("usage.login")
            return _CliError(self._locator.get("error.login_required", command=name, usage=usage), ExitCode.USAGE)
        return _CliError(self._locator.get("error.unknown_command", command=name), ExitCode.USAGE)

    def _usage(self, command: str) -> _CliError:
        usage = self._locator.get(f"usage.{command}")
        return _CliError(self._locator.get("error.usage", usage=usage), ExitCode.USAGE)

    def _help(self) -> None:
        commands = self.start_commands if self._session is None else self.shell_commands
        print(self._locator.get("app.help_title"))
        for name in commands:
            print(f"  {self._locator.get(f'usage.{name}'):<34} {self._locator.help(name)}")

    def _current_session(self) -> Session:
        if self._session is None:  # Shell-Befehle laufen nur mit Session; Absicherung für mypy
            raise RuntimeError
        return self._session

    def _wallet(self, name: str) -> Wallet:
        wallet = self._current_session().user.get_wallet(name)
        if wallet is None:
            raise _CliError(self._locator.get("error.wallet_not_found", name=name))
        return wallet

    def register(self, username: str) -> None:
        password = self._ask_password()
        # Zweimal abfragen: ein Tippfehler würde den Zugang zu den Wallets dauerhaft sperren
        if self._ask_password("prompt.password_repeat") != password:
            raise _CliError(self._locator.get("error.confirmation_mismatch"))
        self._auth.register(username, password)
        print(self._locator.get("msg.registered", username=username))

    def login(self, username: str) -> None:
        self._session = self._auth.login(username, self._ask_password())
        print(self._locator.get("msg.logged_in", username=username))

    def logout(self) -> None:
        self._close_session()
        print(self._locator.get("msg.logged_out"))

    def _close_session(self) -> None:
        # Session.close() überschreibt den Sitzungsschlüssel und löscht den Masterkey im CryptoService
        if self._session is not None:
            self._session.close()
            self._session = None

    def create_wallet(self, name: str, words: str = "12") -> None:
        if words not in ("12", "24"):
            raise self._usage("create")
        session = self._current_session()
        _, mnemonic = self._wallets.create_wallet(session, name, self._network, int(words))
        print(self._locator.get("msg.wallet_created", name=name))
        print(self._locator.get("msg.mnemonic", mnemonic=mnemonic))
        while not self._confirm(self._locator.get("msg.mnemonic_saved")):
            pass

    def restore_wallet(self, name: str) -> None:
        mnemonic = getpass.getpass(self._locator.get("prompt.mnemonic"))
        thread = threading.Thread(target=self._show_timer, daemon=True)
        thread.start()
        self._wallets.restore_wallet(self._current_session(), name, mnemonic, self._network)
        self._stop_timer.set()
        thread.join()
        print(self._locator.get("msg.wallet_restored", name=name))

    def _show_timer(self) -> None:
        start = time.time()
        while not self._stop_timer.is_set():
            total = int(time.time() - start)
            mins, sec = divmod(total, 60)
            h, mins = divmod(mins, 60)
            print(
                self._locator.get("msg.searches_since", hours=str(h), minutes=str(mins), seconds=str(sec)),
                end="\r",
                flush=True,
            )
            time.sleep(0.5)
        print()
        self._stop_timer.clear()

    def show_address(self, name: str, new: bool = False) -> None:
        wallet = self._wallet(name)
        receiving = [a for a in wallet.get_addresses() if not a.is_refund_address()]
        address = self._wallets.new_address(self._current_session(), wallet) if new or not receiving else receiving[-1]
        print(self._locator.get("msg.address", address=address.get_address()))

    def show_balance(self, name: str) -> None:
        balance = self._wallets.get_balance(self._current_session(), self._wallet(name))
        print(self._locator.get("msg.balance", btc=balance.to_btc()))

    def show_transactions(self, name: str) -> None:
        # shortcut: WalletService kann noch keine Transaktionen auflisten; mit dem History-Ticket
        raise NotImplementedError

    def send(self, name: str, to: str, amount: str) -> None:
        value = Amount.from_str(amount)
        session = self._current_session()
        wallet = self._wallet(name)
        tx = self._wallets.build_transaction(session, wallet, to, value)
        question = self._locator.get("msg.send_question", btc=value.to_btc(), to=to, fee=tx.get_fee().to_btc())
        if not self._confirm(question):
            print(self._locator.get("msg.aborted"))
            return
        txid = self._wallets.broadcast(session, wallet, tx)
        print(self._locator.get("msg.sent", txid=txid))

    def _confirm(self, prompt: str) -> bool:
        # Nur die exakte Eingabe "JA" bestätigt; "ja", "j" oder leer brechen ab
        return input(self._locator.get("prompt.confirm", question=prompt)) == "JA"

    def _ask_password(self, prompt: str = "prompt.password") -> str:
        # getpass: keine Anzeige im Terminal, landet nicht in der Shell-Historie
        return getpass.getpass(self._locator.get(prompt))
