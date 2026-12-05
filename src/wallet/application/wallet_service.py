from datetime import datetime

from wallet.application.session import Session
from wallet.application.transaction_validator import TransactionValidator
from wallet.domain.address import Address
from wallet.domain.amount import Amount
from wallet.domain.enums import Network
from wallet.domain.transaction import Transaction
from wallet.domain.wallet import Wallet
from wallet.infrastructure.blockchain_client import BlockchainClient
from wallet.infrastructure.database import Database
from wallet.infrastructure.key_manager import KeyManager


class WalletService:
    def __init__(
        self,
        db: Database,
        keys: KeyManager,
        chain: BlockchainClient,
        validator: TransactionValidator,
    ) -> None:
        self._db: Database = db
        self._keys: KeyManager = keys
        self._chain: BlockchainClient = chain
        self._validator: TransactionValidator = validator

    def create_wallet(self, session: Session, name: str, network: Network, words: int = 12) -> tuple[Wallet, str]:
        # 1. Nur Testnet erlaubt (Release 1)
        if network is not Network.TESTNET:
            raise ValueError("Nur Testnet erlaubt")

        # 2. Name: Leerzeichen am Rand entfernen, darf nicht leer sein,
        #    darf beim User noch nicht existieren
        name = name.strip()
        if not name:
            raise ValueError("Name darf nicht leer sein")
        if session.user.get_wallet(name) is not None:
            raise ValueError(f"Wallet mit Name '{name}' existiert bereits")

        # 3. Seed-Phrase erzeugen und vom KeyManager prüfen lassen
        #    (ungültige Wortanzahl -> generische Fehlermeldung, keine Interna)
        try:
            mnemonic = self._keys.generate_mnemonic(words)
        except ValueError:
            raise ValueError("Wallet konnte nicht erstellt werden") from None
        if not self._keys.validate_mnemonic(mnemonic):
            raise ValueError("Wallet konnte nicht erstellt werden")

        # 4. Schlüssel ableiten
        xpub = self._keys.derive_xpub(mnemonic, network)
        xprv = self._keys.derive_xprv(mnemonic, network)

        # 5. Wallet-Objekt anlegen
        wallet = Wallet(name, network, xpub, xprv)

        # 6. Erste Empfangsadresse (chain 0, index 0) ableiten und anhängen
        address = Address(
            self._keys.derive_address(xpub, 0, 0),  # die Adresse als String
            Amount(0),  # Startguthaben
            datetime.now(),  # Zeitpunkt der Aktualisierung
            self._keys.derive_private_key(xprv, 0, 0),  # privater Schlüssel dieser Adresse
            refund_address=False,
        )
        wallet.add_address(address)

        # 7. Wallet dem User hinzufügen und speichern
        session.user.add_wallet(wallet)
        self._db.save_wallet(session.user)
        return wallet, mnemonic

    def restore_wallet(self, session: Session, name: str, mnemonic: str, network: Network) -> Wallet:
        raise NotImplementedError

    def new_address(self, session: Session, wallet: Wallet, change: bool = False) -> Address:
        raise NotImplementedError

    def discover_addresses(self, session: Session, wallet: Wallet, gap_limit: int = 20) -> list[Address]:
        raise NotImplementedError

    def get_balance(self, session: Session, wallet: Wallet) -> Amount:
        raise NotImplementedError

    def build_transaction(self, session: Session, wallet: Wallet, to: str, amount: Amount) -> Transaction:
        raise NotImplementedError

    def broadcast(self, session: Session, wallet: Wallet, tx: Transaction) -> str:
        raise NotImplementedError
