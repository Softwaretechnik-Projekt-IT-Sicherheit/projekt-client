from __future__ import annotations

import math

from bitcoinlib.mnemonic import Mnemonic

from wallet.domain import Network, Transaction, Wallet


class KeyManager:
    _mnemonic: Mnemonic

    def __init__(self, language: str = "english"):
        self._mnemonic = Mnemonic(language=language)

    def generate_mnemonic(self, words: int = 12) -> str:
        strength = int(words * math.log2(len(self._mnemonic.wordlist())) * 32 / 33) # Entropy calculation for 128/256 Bit Entropy
        return str(self._mnemonic.generate(strength=strength))

    def validate_mnemonic(self, mnemonic: str) -> bool:
        worte = mnemonic.split()
        if len(worte) not in [12, 24]:  # In case you want to use a Mnemonic from another Wallet
            return False
        if not all(w in self._mnemonic.wordlist() for w in worte):
            return False
        try:
            self._mnemonic.to_entropy(mnemonic, includes_checksum=True)
            return True
        except Exception:
            return False

    def derive_xpub(self, mnemonic: str, network: Network) -> str:
        raise NotImplementedError

    def derive_address(self, xpub: str, chain: int, index: int) -> str:
        raise NotImplementedError

    def sign(self, tx: Transaction, mnemonic: str, wallet: Wallet) -> str:
        raise NotImplementedError
