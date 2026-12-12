"""Tests für die zentralen Nutzertexte (T0019)."""

from unittest.mock import MagicMock

import pytest

from wallet.presentation import CLI, Locale

# Alle in der Registry eingetragenen Befehle (vor dem Login und in der Shell)
_cli = CLI(Locale(), MagicMock(), MagicMock())
COMMANDS = sorted({*_cli.start_commands, *_cli.shell_commands})


def test_get_fills_placeholders() -> None:
    assert Locale().get("msg.registered", username="alice") == "Benutzer alice wurde angelegt."


def test_get_missing_key_returns_visible_fallback() -> None:
    assert Locale().get("gibt.es.nicht") == "[gibt.es.nicht]"


def test_get_group_instead_of_text_returns_visible_fallback() -> None:
    assert Locale().get("help") == "[help]"


def test_unknown_language_returns_visible_fallback() -> None:
    assert Locale("xx").help("send") == "[help.send]"


def test_get_missing_placeholder_value_does_not_crash() -> None:
    assert Locale().get("msg.registered") == "Benutzer {username} wurde angelegt."


def test_commands_found() -> None:
    assert COMMANDS


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_has_help_and_usage(command: str) -> None:
    assert Locale().help(command) != f"[help.{command}]"
    assert Locale().get(f"usage.{command}") != f"[usage.{command}]"
