import time
from datetime import datetime, timezone
from threading import Thread

from wallet.application.session import Session
from wallet.application.transaction_validator import TransactionValidator
from wallet.domain.address import Address
from wallet.domain.amount import Amount
from wallet.domain.enums import Network, TxStatus
from wallet.domain.transaction import Transaction
from wallet.domain.wallet import Wallet
from wallet.infrastructure.blockchain_client import BlockchainClient
from wallet.infrastructure.database import Database
from wallet.infrastructure.key_manager import CHANGE_CHAIN, RECEIVE_CHAIN, KeyManager

ALLOWED_WORD_COUNTS = (12, 24)
FIRST_ADDRESS_INDEX = 0
UPDATE_RATE = 60  # update rate in seconds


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
        self._update_thread: Thread | None = None
        self._stop_thread = False
        self._db_for_thread: Database | None = None  # needed because SQLite connection works only in one thread

    def create_wallet(self, session: Session, name: str, network: Network, words: int = 12) -> tuple[Wallet, str]:

        if network is not Network.TESTNET:
            raise ValueError("Nur Testnet erlaubt")

        if words not in ALLOWED_WORD_COUNTS:
            raise ValueError("Nur 12 oder 24 Wörter erlaubt")

        name = name.strip()
        if not name:
            raise ValueError("Name darf nicht leer sein")
        if session.user.get_wallet(name) is not None:
            raise ValueError(f"Wallet mit Name '{name}' existiert bereits")

        mnemonic = self._keys.generate_mnemonic(words)
        xpub = self._keys.derive_xpub(mnemonic, network)
        xprv = self._keys.derive_xprv(mnemonic, network)

        wallet = Wallet(name, network, xpub, xprv)

        address = Address(
            self._keys.derive_address(xpub, RECEIVE_CHAIN, FIRST_ADDRESS_INDEX),
            Amount(0),
            datetime.now(),
            self._keys.derive_private_key(xprv, RECEIVE_CHAIN, FIRST_ADDRESS_INDEX),
            refund_address=False,
        )
        wallet.add_address(address)

        session.user.add_wallet(wallet)
        self._db.save_wallet(session.user)
        return wallet, mnemonic

    def restore_wallet(self, session: Session, name: str, mnemonic: str, network: Network) -> Wallet:
        if network is not Network.TESTNET:
            raise ValueError("Nur Testnet erlaubt")

        if not self._keys.validate_mnemonic(mnemonic):
            raise ValueError("Ungültige Mnemonic")

        name = name.strip()
        if not name:
            raise ValueError("Name darf nicht leer sein")
        if session.user.get_wallet(name) is not None:
            raise ValueError(f"Wallet mit Name '{name}' existiert bereits")

        # Create Wallet
        xpub = self._keys.derive_xpub(mnemonic, network)
        xprv = self._keys.derive_xprv(mnemonic, network)

        w = Wallet(name, network, xpub, xprv)

        # Search Addresses
        addresses = self.discover_addresses(session, w)

        for address in addresses:
            w.add_address(address)
            w.increment_index()

        self._chain.collect_transactions(w.get_addresses())

        session.user.add_wallet(w)
        self._db.save_user(session.user)
        return w

    def new_address(self, session: Session, wallet: Wallet, change: bool = False) -> Address:
        raise NotImplementedError

    def discover_addresses(self, session: Session, wallet: Wallet, gap_limit: int = 20) -> list[Address]:
        addresses = list()
        search_chains = {RECEIVE_CHAIN: False, CHANGE_CHAIN: True}
        # Loop until gap_limit times unused address was found
        for search_chain in search_chains:
            address_counter = 0
            nothing_found = 0
            while nothing_found < gap_limit:
                address = self._keys.derive_address(wallet.get_xpub(), search_chain, address_counter)
                if self._chain.has_history(address):
                    addresses.append(
                        Address(
                            address,
                            self._chain.get_balances([address])[address],
                            datetime.now(),
                            self._keys.derive_private_key(wallet.get_prkey(), search_chain, address_counter),
                            search_chains[search_chain],
                        ),
                    )
                    nothing_found = 0
                else:
                    nothing_found += 1
                address_counter += 1
        return addresses

    def get_balance(self, session: Session, wallet: Wallet) -> Amount:
        raise NotImplementedError

    def build_transaction(self, session: Session, wallet: Wallet, to: str, amount: Amount) -> Transaction:
        raise NotImplementedError

    def broadcast(self, session: Session, wallet: Wallet, tx: Transaction) -> str:
        raise NotImplementedError

    # Can be run as Thread
    def update_wallet(self, session: Session, wallet: Wallet) -> None:
        user = session.user
        for address in wallet.get_addresses():
            # Change-Addresses with no money are ignored
            if address.is_refund_address() and address.get_balance().to_btc() == "0.00000000":
                continue
            max_txid = ""
            newest_creation_time = datetime.strptime("2000", "%Y")  # Time before Bitcoin
            newest_creation_time = newest_creation_time.replace(tzinfo=timezone.utc)
            for trans in address.get_transactions():
                # Look if broadcasted transaction got confirmed
                if (
                    trans.get_status() == TxStatus.BROADCAST
                    and (txid := trans.get_txid()) is not None
                    and self._chain.transaction_confirmed(txid)
                ):
                    trans.set_status(TxStatus.CONFIRMED)

                if (txid := trans.get_txid()) is not None and trans.get_created_at() > newest_creation_time:
                    max_txid = txid
                    newest_creation_time = trans.get_created_at()

            self._chain.collect_transactions([address], [max_txid])
            address.set_balance(self._chain.get_balances([address.get_address()])[address.get_address()])
            address.set_updated_at(datetime.now())
        if self._db_for_thread is not None:
            self._db_for_thread.save_user(user)

    def start_updates(self, session: Session) -> None:
        self._update_thread = Thread(target=self.update_user, args=(session,), daemon=True)
        self._update_thread.start()

    def stop_updates(self) -> None:
        if self._update_thread is not None:
            self._stop_thread = True  # In Python no direct way to kill thread

    def update_user(self, session: Session) -> None:
        if self._db_for_thread is None:
            self._db_for_thread = Database(self._db.get_path(), session._crypto)
        while True:
            start = time.time()  # Time for delay culculation
            for wallet in session.user.get_wallets():
                if not session.is_open or self._stop_thread:  # If session is closed, stop thread
                    return
                self.update_wallet(session, wallet)

            if time.time() - start < UPDATE_RATE:
                time.sleep(UPDATE_RATE - (time.time() - start))  # wait until Updatetime is up
