from __future__ import annotations

import hashlib

from wallet.application.transaction_errors import (
    InsufficientFundsError,
    InvalidAddressError,
    InvalidTransactionAmountError,
    WrongNetworkError,
)
from wallet.domain.amount import Amount
from wallet.domain.enums import Network
from wallet.domain.wallet import Wallet

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BASE58_INDEX = {char: idx for idx, char in enumerate(BASE58_ALPHABET)}
MAINNET_BASE58_VERSIONS = {0x00, 0x05}
TESTNET_BASE58_VERSIONS = {0x6F, 0xC4}

BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
BECH32_CONST = 1
BECH32M_CONST = 0x2BC830A3
BECH32_GENERATOR = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)

DUST_LIMIT_P2WPKH_SATS = 294
DUST_LIMIT_P2WSH_SATS = 330
DUST_LIMIT_P2TR_SATS = 330
DUST_LIMIT_P2SH_SATS = 540
DUST_LIMIT_P2PKH_SATS = 546
DEFAULT_DUST_LIMIT_SATS = DUST_LIMIT_P2PKH_SATS


class TransactionValidator:
    def validate_address(self, address: str, network: Network) -> None:
        detected_network, _ = self._detect_and_verify_address(address)
        if detected_network != network:
            raise WrongNetworkError(f"Adresse gehört zu '{detected_network.value}', erwartet wurde '{network.value}'.")

    def _detect_and_verify_address(self, address: str) -> tuple[Network, int]:
        if not isinstance(address, str) or not address or address != address.strip():
            raise InvalidAddressError("Adresse muss ein nicht-leerer String ohne Leerzeichen sein.")
        bech32_info = self._verify_bech32(address)
        if bech32_info is not None:
            return bech32_info
        base58_info = self._verify_base58(address)
        if base58_info is not None:
            return base58_info
        raise InvalidAddressError(f"Ungültige Bitcoin-Adresse oder falsche Prüfsumme: '{address}'.")

    def _verify_base58(self, address: str) -> tuple[Network, int] | None:
        if any(char not in BASE58_INDEX for char in address):
            return None
        num = 0
        for char in address:
            num = num * 58 + BASE58_INDEX[char]

        byte_length = (num.bit_length() + 7) // 8
        decoded = num.to_bytes(byte_length, "big") if num > 0 else b""
        leading_zeros = len(address) - len(address.lstrip("1"))
        raw = (b"\x00" * leading_zeros) + decoded

        if len(raw) != 25:
            return None
        payload, checksum = raw[:-4], raw[-4:]
        expected_checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
        if checksum != expected_checksum:
            return None

        version = payload[0]
        if version in MAINNET_BASE58_VERSIONS:
            dust_limit = DUST_LIMIT_P2PKH_SATS if version == 0x00 else DUST_LIMIT_P2SH_SATS
            return (Network.MAINNET, dust_limit)
        if version in TESTNET_BASE58_VERSIONS:
            dust_limit = DUST_LIMIT_P2PKH_SATS if version == 0x6F else DUST_LIMIT_P2SH_SATS
            return (Network.TESTNET, dust_limit)
        return None

    def _verify_bech32(self, address: str) -> tuple[Network, int] | None:
        if address != address.lower() and address != address.upper():
            return None
        lower = address.lower()
        if not (8 <= len(lower) <= 90):
            return None
        sep_pos = lower.rfind("1")
        if sep_pos < 1 or sep_pos + 7 > len(lower):
            return None
        hrp = lower[:sep_pos]
        if hrp not in ("bc", "tb"):
            return None
        data_part = lower[sep_pos + 1 :]
        if any(char not in BECH32_CHARSET for char in data_part):
            return None

        data = [BECH32_CHARSET.index(char) for char in data_part]
        const = _bech32_polymod(_bech32_hrp_expand(hrp) + data)
        witness_version = data[0]

        if witness_version == 0 and const != BECH32_CONST:
            return None
        if witness_version == 1 and const != BECH32M_CONST:
            return None
        if witness_version not in (0, 1):
            return None

        program = _convertbits(data[1:-6], 5, 8, pad=False)
        if program is None:
            return None

        network = Network.MAINNET if hrp == "bc" else Network.TESTNET
        if witness_version == 0:
            if len(program) == 20:
                return (network, DUST_LIMIT_P2WPKH_SATS)
            if len(program) == 32:
                return (network, DUST_LIMIT_P2WSH_SATS)
            return None
        if len(program) == 32:
            return (network, DUST_LIMIT_P2TR_SATS)
        return None

    def validate_funds(
        self,
        wallet: Wallet,
        amount: Amount,
        fee: Amount,
        address: str | None = None,
    ) -> None:
        if amount.sats <= 0:
            raise InvalidTransactionAmountError(f"Betrag muss größer als 0 sein: {amount.sats}")
        if fee.sats <= 0:
            raise InvalidTransactionAmountError(f"Gebühr muss größer als 0 sein: {fee.sats}")
        if address is not None:
            _, dust_limit = self._detect_and_verify_address(address)
        else:
            dust_limit = DEFAULT_DUST_LIMIT_SATS
        if amount.sats < dust_limit:
            raise InvalidTransactionAmountError(f"{amount.sats} liegt unter dem Dust-Limit von {dust_limit}")
        total_required_sats = amount.sats + fee.sats
        available_sats = wallet.total_balance().sats
        if available_sats < total_required_sats:
            raise InsufficientFundsError(
                f"Nicht genügend Guthaben: benötigt {total_required_sats} sat, verfügbar: {available_sats} sat."
            )


def _bech32_polymod(values: list[int]) -> int:
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for i in range(5):
            if (top >> i) & 1:
                chk ^= BECH32_GENERATOR[i]
    return chk


def _bech32_hrp_expand(hrp: str) -> list[int]:
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def _convertbits(data: list[int], frombits: int, tobits: int, pad: bool = True) -> list[int] | None:
    acc = 0
    bits = 0
    ret: list[int] = []
    maxv = (1 << tobits) - 1
    max_acc = (1 << (frombits + tobits - 1)) - 1
    for value in data:
        if value < 0 or (value >> frombits):
            return None
        acc = ((acc << frombits) | value) & max_acc
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            ret.append((acc >> bits) & maxv)
    if pad:
        if bits:
            ret.append((acc << (tobits - bits)) & maxv)
    elif bits >= frombits or ((acc << (tobits - bits)) & maxv):
        return None
    return ret
