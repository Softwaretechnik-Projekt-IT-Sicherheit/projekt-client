from __future__ import annotations

from datetime import datetime

import pytest

from conftest import apply_migrations
from wallet.application import Session, TransactionValidator, WalletService
from wallet.domain import Address, Amount, Network, TxStatus, User, Wallet
from wallet.infrastructure import BlockchainClient, CryptoService, Database, KeyManager

pytestmark = pytest.mark.testnet

MNEMONIC = "snack gym vault endless absorb ticket gadget cause hover chuckle never empty"
# Bitcoins should be send back to tb1qerzrlxcfu24davlur5sqmgzzgsal6wusda40er


@pytest.fixture
def crypto() -> CryptoService:
    return CryptoService()


@pytest.fixture
def db(crypto: CryptoService) -> Database:
    crypto.set_masterkey("Dies ist ein Test", crypto.generate_salt())
    db = Database(":memory:", crypto)
    apply_migrations(db._conn)
    return db


@pytest.fixture
def keys() -> KeyManager:
    return KeyManager()


@pytest.fixture
def chain() -> BlockchainClient:
    return BlockchainClient(Network.TESTNET)


@pytest.fixture
def service(db: Database, keys: KeyManager, chain: BlockchainClient) -> WalletService:
    return WalletService(db, keys, chain, TransactionValidator())


@pytest.fixture
def wallet_service(db: Database, keys: KeyManager, chain: BlockchainClient) -> WalletService:
    return WalletService(db, keys, chain, TransactionValidator())


@pytest.fixture
def user(crypto: CryptoService) -> User:
    return User("Test", b"foo", crypto.generate_salt())


@pytest.fixture
def session(user: User, crypto: CryptoService) -> Session:
    return Session(user, crypto.derive_key("foo", crypto.generate_salt()), crypto)


def test_find_transactions(session, wallet_service):
    wallet = Wallet(
        "Testwallet",
        Network.TESTNET,
        wallet_service._keys.derive_xpub(MNEMONIC, Network.TESTNET),
        wallet_service._keys.derive_xprv(MNEMONIC, Network.TESTNET),
    )
    session.user.add_wallet(wallet)
    address = Address(
        wallet_service._keys.derive_address(wallet.get_xpub(), 0, wallet.get_index()),
        Amount.from_str("0.0"),
        datetime.now(),
        wallet_service._keys.derive_private_key(wallet.get_prkey(), 0, wallet.get_index()),
        refund_address=False,
    )
    wallet.increment_index()
    wallet.add_address(address)

    wallet_service.update_wallet(session, wallet, session.user)

    assert len(wallet.get_addresses()) == 1
    assert wallet.get_addresses()[0] == address
    assert len(address.get_transactions()) == 1
    trans = address.get_transactions()[0]
    assert trans.get_status() is TxStatus.CONFIRMED
    assert trans.get_txid() == "88daa549f6e607bdc644cc0cf17d07a9140729c17bc6bc714f88fe5b9e84425c"
    assert trans.get_fee().to_btc() == "0.00000143"
    assert trans.get_change_address() is None
    assert len(trans.get_to_address()) == 2
    assert trans.get_to_address()[0] == "tb1qjgv0s6t3n3hxfetk3t6d8rp9zpwwl88cr69jad"
    assert trans.get_to_address()[1] == "tb1qnest52yt0jk3hg8qfg5c8xan9fstmk9kchdm0u"
    assert trans.get_amount()[0].to_btc() == "24.89293959"
    assert trans.get_amount()[1].to_btc() == "0.00249831"
    assert len(trans.get_from_address()) == 1
    assert trans.get_from_address()[0] == "tb1qjeep6sd05zwefntdpruudzrw3c9762wpnughjy"
    assert trans.get_from_amount()[0].to_btc() == "24.89543933"
