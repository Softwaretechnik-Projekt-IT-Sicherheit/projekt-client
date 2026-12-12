"""Prozess-Einstieg und Composition Root (Konsole, `python -m wallet`, Exe).

Nicht zu verwechseln mit `wallet.presentation.cli.CLI` – dieses Modul baut die
Objekte nur zusammen und reicht konkrete Befehle an die Presentation-Schicht weiter.
"""

from __future__ import annotations

import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from platformdirs import user_data_dir

from wallet.application import AuthService, TransactionValidator, WalletService
from wallet.domain import Network
from wallet.infrastructure import BlockchainClient, CryptoService, Database, KeyManager
from wallet.presentation import CLI, Locale


def _version() -> str:
    try:
        return version("wallet")
    except PackageNotFoundError:  # z. B. in einer Exe ohne mitkopierte Metadaten
        return Locale().get("app.version_unknown")


def build_app(network: Network = Network.TESTNET) -> CLI:
    """Composition Root: erzeugt alle Objekte einmalig und verbindet sie miteinander."""
    data_dir = Path(user_data_dir("wallet", appauthor=False))
    data_dir.mkdir(parents=True, exist_ok=True)

    # Infrastructure
    crypto = CryptoService()
    db = Database(str(data_dir / "wallet.db"), crypto)
    keys = KeyManager()
    chain = BlockchainClient(network)

    # Application
    validator = TransactionValidator()
    auth = AuthService(db, crypto)
    wallets = WalletService(db, keys, chain, validator)

    # Presentation
    return CLI(Locale(), auth, wallets, network)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--version"]:
        print(f"wallet {_version()}")
        return 0
    # Hilfe, Befehle und Shell übernimmt die Presentation-Schicht (Texte aus Locale)
    return build_app().main(args)
