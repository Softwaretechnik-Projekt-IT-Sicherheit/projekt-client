from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Protocol

import requests
from bitcoinlib.services.services import Service, ServiceError
from bitcoinlib.values import Value

from wallet.domain import Address, Amount, Network, Transaction, TxStatus, Utxo
from wallet.infrastructure.blockchain_errors import NetworkUnavailableError

DEFAULT_TIMEOUT_S = 10
"""Timeout pro HTTP-Anfrage an einen Provider (Sekunden)."""

DEFAULT_MAX_ERRORS = 3
"""Anzahl fehlerhafter Provider, nach der eine Anfrage abgebrochen wird."""

CONFIRMATION_COUNT = 3
"""Number of Blocks after Transaction, to see Transaction as Confirmed"""

# bitcoinlib loggt jeden ServiceError auf ERROR-Level; das würde die CLI überfluten
# Die Fehler kommen stattdessen als NetworkUnavailableError beim Aufrufer an
logging.getLogger("bitcoinlib.services.services").setLevel(logging.CRITICAL)


class ChainService(Protocol):
    # Schnittstellenbeschreibung damit die Typisierung weiß welche Response sie erhält
    # --> auch für tests mit MagicMock notwendig

    def getutxos(self, address: str) -> list[dict[str, Any]]: ...

    def gettransactions(self, address: str, after_txid: str = "", *, limit: int) -> list[Any]: ...

    def gettransaction(self, txid: str) -> Any: ...


@contextmanager
def _network_errors() -> Iterator[None]:
    """Bildet alle Netzwerk-/Provider-Fehler auf NetworkUnavailableError ab."""
    try:
        yield
    except (ServiceError, requests.RequestException, OSError) as e:
        raise NetworkUnavailableError("Blockchain nicht erreichbar. Bitte Internetverbindung prüfen.") from e


class BlockchainClient:
    """Bildet Schnittstelle zwischen Programm und der Bitcoinblockchain"""

    def __init__(
        self,
        network: Network,
        *,
        timeout: int = DEFAULT_TIMEOUT_S,
        service_factory: Callable[[], ChainService] | None = None,
    ) -> None:
        """Erzeugt neues Verbindugsobjekt zwischen Programm und Datenbank

        Args:
            network: Netzwerk mit dem sich das Programm verbinden möchte als Network
            timeout: Zeit in Sekunden bis Verbindung bei keiner Antwort abgebrochen wird als int
            service_factory: Service der Bitcoinlib, mit der die Kommunikation mit der Blockchain erfolgen soll
        """
        self._network: Network = network
        self._timeout: int = timeout
        self._service_factory: Callable[[], ChainService] = service_factory or self._default_service
        self._service: ChainService | None = None

    def _default_service(self) -> ChainService:
        """Erzeugt einen normalen Service der Bitcoinlib

        Returns:
            Serviceobjekt der Bitcoinlib
        """
        service: ChainService = Service(
            network=self._network.value,
            timeout=self._timeout,
            max_errors=DEFAULT_MAX_ERRORS,
        )
        return service

    def _get_service(self) -> ChainService:
        """Erzeugt den Service beim ersten Zugriff. Schlägt das fehl, wird es beim
        nächsten Aufruf erneut versucht.

        Returns:
            Serviceobjekt
        """
        if self._service is None:
            with _network_errors():
                self._service = self._service_factory()
        return self._service

    def _get_btc_str(self, fee_int: int, network: Network) -> Amount:
        """Konverter für das Umwandeln von Intergers in echte Bitcoinbeträge

        Args:
            fee_int: Betrag der in Bitcoinbetrag umgewandelt werden soll als int
            network: Netzwerk für das die Umwandlung erfolgen soll als Network

        Returns:
            Bitcoinbetrag als Amountobjekt
        """
        value = Value.from_satoshi(fee_int, network=network)
        value = value.str_unit()  # ends on " BTC"
        value = Amount.from_str(value.split()[0])
        return value

    def get_utxos(self, addresses: list[str]) -> list[Utxo]:
        """Liefert alle UTXOs (bestätigt und unbestätigt) der übergebenen Adressen zurück

        Args:
            addresses: Liste von Adresse als Liste von Addressobjekten

        Returns:
            Liste von UTXO als Liste Utxoobjekten
        """
        service = self._get_service()
        utxos: list[Utxo] = []
        with _network_errors():
            for address in dict.fromkeys(addresses):  # Duplikate entfernen, Reihenfolge halten
                for raw in service.getutxos(address):
                    utxos.append(
                        Utxo(
                            txid=str(raw["txid"]),
                            output_n=int(raw["output_n"]),
                            address=address,
                            value=Amount(int(raw["value"])),
                            confirmations=int(raw.get("confirmations") or 0),
                        )
                    )
        return utxos

    def get_balances(self, addresses: list[str]) -> dict[str, Amount]:
        """Liefert den Saldo je Adresse in Satoshi, gebündelt über eine UTXO-Abfrage.

        Der Saldo enthält bestätigte und unbestätigte Beträge. Jede angefragte Adresse
        ist im Ergebnis enthalten (Amount(0), wenn keine UTXOs vorhanden sind).

        Args:
            addresses: Liste der Adressen als Liste von Strings

        Returns:
            Zuordnung von Adressen und Beträgen als Dict von Strings als Schlüssel und Amountobjekten
        """
        balances: dict[str, Amount] = {address: Amount(0) for address in addresses}
        if not balances:
            return balances
        for utxo in self.get_utxos(addresses):
            balances[utxo.address] = balances[utxo.address] + utxo.value
        return balances

    def has_history(self, address: str) -> bool:
        """True, wenn die Adresse mindestens eine Transaktion hat (auch bei Saldo 0).

        Wird für die Adresssuche (Gap Limit) benötigt, um genutzte Adressen zu erkennen.

        Args:
            address: zu Untersuchende Adresse als String

        Returns:
            Hat die Adresse bereits Transaktionen als Bool
        """
        service = self._get_service()
        with _network_errors():
            return len(service.gettransactions(address, limit=1)) > 0

    def collect_transactions(self, addresses: list[Address], after_txid: list[str] | None = None) -> None:
        """Sammelt für jede übergebene Adresse alle Transaktionen, die nach der übergebenen Transactione Id kommen.
        Dabei wird darauf geachtet, dass Transaktionen immer nur einmal erzeugt werden.
        Die Elemente der übergebenen Listen gehören Indexweise zusamen.

        Args:
            addresses: Liste der abzusuchenden Adressen als Liste von Addressobjekten
            after_txid: Lister von Transaction IDs nach welchen gesucht werden soll als Liste von Strings
        """
        if after_txid is None or len(addresses) != len(after_txid):
            after_txid = [""] * len(addresses)
        transactions: dict[str, Transaction] = dict()
        service = self._get_service()
        address_to_address_object = {address.get_address(): address for address in addresses}
        with _network_errors():
            for address, last_txid in zip(addresses, after_txid, strict=True):
                for t in service.gettransactions(address.get_address(), after_txid=last_txid, limit=20):
                    if t.txid not in transactions:
                        fee = Value.from_satoshi(t.fee, network=t.network)
                        fee = fee.str_unit()  # ends on " BTC"
                        fee = Amount.from_str(fee.split()[0])

                        change_address = None
                        for output_address in t.outputs:
                            if not output_address.change:
                                continue
                            change_address = address_to_address_object.get(output_address.address)
                            break

                        transactions[t.txid] = Transaction(
                            fee,
                            TxStatus.CONFIRMED if (t.confirmations or 0) >= CONFIRMATION_COUNT else TxStatus.BROADCAST,
                            t.date if t.date is not None else datetime.now(),  # Best Time we get
                            change_address,
                            t.txid,
                        )

                        input_addresses = [o.address for o in t.inputs]
                        output_addresses = [o.address for o in t.outputs]

                        for a in addresses:
                            if a.get_address() in input_addresses or a.get_address() in output_addresses:
                                a.add_transaction(transactions[t.txid])

                        for a in [o for o in t.outputs]:
                            transactions[t.txid].add_to_address(a.address, self._get_btc_str(a.value, t.network))

                        for a in [o for o in t.inputs]:
                            transactions[t.txid].add_from_address(a.address, self._get_btc_str(a.value, t.network))

    def transaction_confirmed(self, txid: str) -> bool:
        """Prüft ob die Transaktion mit der übergebenen Transaction ID bestätig wurde

        Args:
            txid: Transaction Id der Transaktion als String

        Returns:
            Ist die Transaktion bestätigt
        """
        service = self._get_service()
        with _network_errors():
            bitcoinlib_transaction = service.gettransaction(txid)
            return bool(bitcoinlib_transaction.confirmations >= CONFIRMATION_COUNT)

    def broadcast(self, raw_hex: str) -> str:
        raise NotImplementedError
