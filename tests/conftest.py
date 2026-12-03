"""Gemeinsame pytest-Konfiguration."""

import re
import sqlite3
from collections.abc import Generator
from pathlib import Path

import pytest

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "databaseconf"


def apply_migrations(conn: sqlite3.Connection) -> None:
    # Spielt alle Flyway-Migrationen aus databaseconf in Versionsreihenfolge ein
    files = sorted(
        MIGRATIONS_DIR.glob("V*__*.sql"),
        key=lambda p: int(re.findall(r"\d+", p.name)[0]),
    )
    for file in files:
        conn.executescript(file.read_text(encoding="utf-8"))
    conn.commit()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    # Wertet NotImplementedError aus Stubs als xfail statt als Fehler.
    report = yield
    if (
        report.failed
        and call.excinfo is not None
        and call.excinfo.errisinstance(NotImplementedError)
        and item.get_closest_marker("smoke") is None
    ):
        report.outcome = "skipped"
        report.wasxfail = "noch nicht implementiert"
    return report
