from __future__ import annotations

import pytest

from wallet.application import Session, TransactionValidator, WalletService
from wallet.domain import Network, User
from wallet.infrastructure import BlockchainClient, CryptoService, Database, KeyManager

pytestmark = pytest.mark.testnet

MNEMONIC = "snack gym vault endless absorb ticket gadget cause hover chuckle never empty"
# Bitcoins should be send back to tb1qerzrlxcfu24davlur5sqmgzzgsal6wusda40er


@pytest.fixture
def crypto() -> CryptoService:
    return CryptoService()


@pytest.fixture
def db(crypto: CryptoService) -> Database:
    """In-Memory-DB mit gesetztem Masterkey; das Schema kommt automatisch aus Database.__init__."""
    crypto.set_masterkey("Dies ist ein Test", crypto.generate_salt())
    db = Database(":memory:", crypto)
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


def test_restore_wallet(session: Session, wallet_service: WalletService) -> None:
    wallet_service.restore_wallet(session, "Neues Wallet", MNEMONIC, Network.TESTNET)
    user = session.user
    assert len(user.get_wallets()) == 1
    wallet = user.get_wallet("Neues Wallet")
    assert (
        wallet.get_prkey()
        == "tprv8gU7QZi9jcQqcEp7knHHgrqTASqApWKvXFd2oBeNMWAh87GgRRLei8Ebso3RUeUuRC9dxknGk7qvvF5cFpmv9vkyCUCqxxXwCb51pVpSWYn"
    )
    assert (
        wallet.get_xpub()
        == "tpubDDA9YykPsz6WVhqueRwt6GVZjUM6yqWq6ZDp5hgfmmy5xbXT3pAEtcrU3ufLDYNxcyLJdW8GnQmg2FCCSVJyGjg6fL3Ckiwa6r8Vb7tZMgh"
    )
    assert wallet.get_index() == 1
    assert len(wallet.get_addresses()) == 1
    address = wallet.get_addresses()[0]
    assert address.get_address() == "tb1qnest52yt0jk3hg8qfg5c8xan9fstmk9kchdm0u"
    assert address.get_prkey() == "cNa4DGtqnaiUFtxWgrUeSagMiMsR5QtWHNHh1vzABF2C6wEP41QB"
    assert not address.is_refund_address()
    assert address.get_balance().to_btc() == "0.00249831"
    assert len(address.get_transactions()) == 1
    trans = address.get_transactions()[0]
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
