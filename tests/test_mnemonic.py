from __future__ import annotations

import pytest

from wallet.infrastructure.key_manager import KeyManager


@pytest.fixture
def create_key_manager() -> KeyManager:
    return KeyManager()


def test_mnemonic(create_key_manager) -> None:
    assert type(create_key_manager.generate_mnemonic()) is str
    assert len(create_key_manager.generate_mnemonic().split()) == 12
    for i in [12, 24]:
        phrase = create_key_manager.generate_mnemonic(words=i)
        assert i == len(phrase.split())
        assert create_key_manager.validate_mnemonic(mnemonic=phrase) is True
    text = "Dies ist ein dummer Text"
    assert create_key_manager.validate_mnemonic(text) is False

    assert (
        create_key_manager.validate_mnemonic(
            "abandon ability able about above absent absorb abstract absurd abuse access abandon"
        )
        is False
    )
