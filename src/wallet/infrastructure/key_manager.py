from __future__ import annotations

import math

from bitcoinlib.keys import BKeyError, HDKey, Key
from bitcoinlib.mnemonic import Mnemonic

from wallet.domain import Network, Transaction, Wallet

ENTROPY_FRACTION = 32 / 33  # 32/33 Parts Entropy, 1/33 Parts checksum

# BIP84-Ableitungspfad m/84'/coin_type'/0' (Native SegWit, bech32-Adressen)
BIP84_PURPOSE = 84
ACCOUNT_INDEX = 0
COIN_TYPE_MAINNET = 0
COIN_TYPE_TESTNET = 1
RECEIVE_CHAIN = 0  # chain 0 = Empfangsadressen
CHANGE_CHAIN = 1  # chain 1 = Wechselgeldadressen
MAX_NORMAL_INDEX = 2**31 - 1  # obere Grenze nicht-gehärteter Indizes


class KeyManager:
    """Klasse für Bitcoinspezifische Kryptographie"""

    _mnemonic: Mnemonic

    def __init__(self, language: str = "english"):
        """Erzeugt neues Mnemonicobjekt aus der Bitcoinlib mit übergebener Sprache.

        Args:
            language: Sprache auf der die Mnemonic arbeiten soll als String
        """
        self._mnemonic = Mnemonic(language=language)

    def generate_mnemonic(self, words: int = 12) -> str:
        """Erzeugt eine neue Mnemonic.

        Args:
            words: Anzahl der Worte der Mnemonic als int

        Returns:
            Neue Menemonic als String
        """
        # Entropy calculation for 128/256 Bit Entropy
        strength = int(words * math.log2(len(self._mnemonic.wordlist())) * ENTROPY_FRACTION)
        return str(self._mnemonic.generate(strength=strength))

    def validate_mnemonic(self, mnemonic: str) -> bool:
        """Validiert eine gebene Mnemonic

        Args:
            mnemonic: Mnemonic als String

        Returns:
            Ist Mnemonic valide
        """
        worte = mnemonic.split()
        if len(worte) not in [12, 24]:  # In case you want to use a Mnemonic from another Wallet
            return False
        if not all(w in self._mnemonic.wordlist() for w in worte):
            return False
        try:
            self._mnemonic.to_entropy(mnemonic, includes_checksum=True)
            return True
        except ValueError:
            return False

    def derive_xpub(self, mnemonic: str, network: Network) -> str:
        """Leitet aus der Mnemonic den öffentlichen Walletschlüssel ab.

        Args:
            mnemonic: Mnemonic als String
            network: Netzwerk in dem gearbeitet wird als Network

        Returns:
            Öffentlichen Schlüssel als String
        """
        if not self.validate_mnemonic(mnemonic):
            raise ValueError("Ungültige Seed-Phrase: Wortanzahl oder Prüfsumme falsch.")
        seed = self._mnemonic.to_seed(mnemonic)
        coin_type = COIN_TYPE_TESTNET if network is Network.TESTNET else COIN_TYPE_MAINNET
        path = f"m/{BIP84_PURPOSE}'/{coin_type}'/{ACCOUNT_INDEX}'"
        root = HDKey.from_seed(seed, network=network.value)
        account = root.key_for_path(path).public()
        return str(account.wif(witness_type="legacy"))

    def derive_address(self, xpub: str, chain: int, index: int) -> str:
        """Leitet aus dem öffentlichen Walletschlüssel eine neu Adresse ab.

        Args:
            xpub: Öffentlicher Schlüssel des Wallets als String
            chain: Angabe ob es eine Rückgeld- oder normale Adresse werden soll als int
            index: Index der Adresse als int

        Returns:
            Neue Adresse als String

        Raises:
            ValueError: Wenn chain falsch, xpub falsch oder index zu hoch
        """
        if chain not in (RECEIVE_CHAIN, CHANGE_CHAIN):
            raise ValueError("Ungültige chain")
        if not isinstance(index, int) or not 0 <= index <= MAX_NORMAL_INDEX:
            raise ValueError("Ungültiger index")
        try:
            account = HDKey.from_wif(xpub)
        except (BKeyError, TypeError, ValueError) as exc:
            raise ValueError("Ungültiger Account-xpub.") from exc
        child = account.key_for_path(f"{chain}/{index}")
        return str(child.address(encoding="bech32"))

    def derive_xprv(self, mnemonic: str, network: Network) -> str:
        """Privater HD-Account-Key m/84'/coin'/0' (xprv… Mainnet, tprv… Testnet, Base58).

        Wird verschlüsselt in Wallet.prkey gespeichert.

        Args:
            mnemonic: Menemonic als String
            network: Netzwerk als Netzwerk

        Returns:
            Privaten Walletschlüssel als String

        Raises:
            ValueError: Wenn Mnemonic falsch
        """
        if not self.validate_mnemonic(mnemonic):
            raise ValueError("Ungültige Seed-Phrase")
        seed = self._mnemonic.to_seed(mnemonic)
        coin_type = COIN_TYPE_TESTNET if network is Network.TESTNET else COIN_TYPE_MAINNET
        path = f"m/{BIP84_PURPOSE}'/{coin_type}'/{ACCOUNT_INDEX}'"
        root = HDKey.from_seed(seed, network=network.value)
        account = root.key_for_path(path)
        return str(account.wif(is_private=True, witness_type="legacy"))

    def derive_private_key(self, xprv: str, chain: int, index: int) -> str:
        """Privater Schlüssel (WIF) zur Adresse chain/index – für Address.prkey.

        Pfad m/84'/coin'/0'/chain/index; chain 0 = Empfang, 1 = Wechselgeld.

        Args:
            xprv: Privater Walletschlüssel als String
            chain: Handelt es sich um Rückgeld- oder normale Adresse als int
            index: Index der Adresse als int

        Returns:
            Privaten Adressschlüssel als String

        Raises:
            ValueError: Bei Parameterfehler
        """
        if chain not in (RECEIVE_CHAIN, CHANGE_CHAIN):
            raise ValueError("Ungültige chain")
        if not isinstance(index, int) or not 0 <= index <= MAX_NORMAL_INDEX:
            raise ValueError("Ungültiger index")
        try:
            account = HDKey.from_wif(xprv)
        except (BKeyError, TypeError, ValueError) as exc:
            raise ValueError("Ungültiger Account-xprv.") from exc
        if not account.is_private:
            raise ValueError("Ungültiger Account-xprv: privater Schlüssel (xprv/tprv) erwartet.")
        child = account.key_for_path(f"{chain}/{index}")
        return str(Key(child.private_byte, network=account.network, compressed=True).wif())  # BIP84 uses compressed keys

    def sign(self, tx: Transaction, mnemonic: str, wallet: Wallet) -> str:
        raise NotImplementedError
