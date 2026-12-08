from wallet.application.session import Session
from wallet.application.transaction_validator import TransactionValidator
from wallet.application.wallet_errors import *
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
        raise NotImplementedError

    def restore_wallet(self, session: Session, name: str, mnemonic: str, network: Network) -> Wallet:
        raise NotImplementedError

    def new_address(self, session: Session, wallet: Wallet, change: bool = False) -> Address:
        raise NotImplementedError

    def discover_addresses(self, session: Session, wallet: Wallet, gap_limit: int = 20) -> list[Address]:
        raise NotImplementedError

    def get_balance(self, session: Session, wallet: Wallet) -> Amount:
        raise NotImplementedError

    def build_transaction(self, session: Session, wallet: Wallet, to: list[tuple[str, Amount]], fee) -> Transaction:
        
        lower_bound = Amount.from_str("0.0")
        for target in to:
            lower_bound += target[1]

        if lower_bound <= 0:
            raise NoMoneyError()

        reachable = {Amount.from_str("0.0"): []}
        best_summe = Amount.from_str("99999999999")
        best_choice = []

        for address in wallet.get_addresses():

            for value, choice in list(reachable.items()):
                new = value + address.get_balance()
                if new >= lower_bound:
                    if neu < best_summe:
                        best_summe = new
                        best_choice = choice + [address]
                elif neu not in reachable:
                    reachable[neu] = choice + [address]
        if best_summe == Amount.from_str("99999999999"):
            raise NotEnoughMoneyError()
                    
        raise NotImplementedError

    def broadcast(self, session: Session, wallet: Wallet, tx: Transaction) -> str:
        raise NotImplementedError
