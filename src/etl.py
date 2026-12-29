from __future__ import annotations

import csv
from dataclasses import dataclass, replace
import logging
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence, TypeVar

from src.nbp_client import NBPClient, NBPClientError

logger = logging.getLogger(__name__)

CURRENCY_CSV_HEADER = ["data", "kurs", "numer_tabeli", "zmiana_proc"]
GOLD_CSV_HEADER = ["data", "cena_pln_g", "zmiana_proc"]
SUPPORTED_CURRENCIES = ["EUR", "USD", "GBP", "CHF"]


class CsvRowSerializable(Protocol):
    data: str
    zmiana_proc: float

    def to_row(self) -> list[str]: ...


T = TypeVar("T", bound=CsvRowSerializable)


@dataclass(frozen=True)
class RateRecord:
    data: str
    kurs: float
    numer_tabeli: str
    zmiana_proc: float = 0.0

    def to_row(self) -> list[str]:
        return [
            self.data,
            f"{self.kurs:.4f}",
            self.numer_tabeli,
            f"{self.zmiana_proc:+.2f}%",
        ]


@dataclass(frozen=True)
class GoldRecord:
    data: str
    cena: float
    zmiana_proc: float = 0.0

    def to_row(self) -> list[str]:
        return [
            self.data,
            f"{self.cena:.2f}",
            f"{self.zmiana_proc:+.2f}%",
        ]


def parse_percent(val: str) -> float:
    cleaned = val.replace("%", "").replace("+", "").strip()
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_currency_row(row: Mapping[str, str]) -> RateRecord | None:
    date_str = (row.get("data") or "").strip()
    if not date_str:
        return None
    try:
        return RateRecord(
            data=date_str,
            kurs=float(row.get("kurs", 0.0)),
            numer_tabeli=(row.get("numer_tabeli") or "").strip(),
            zmiana_proc=parse_percent(row.get("zmiana_proc", "0.0")),
        )
    except (ValueError, TypeError) as exc:
        logger.warning("Pominięto uszkodzony wiersz waluty: %s", exc)
        return None


def parse_gold_row(row: Mapping[str, str]) -> GoldRecord | None:
    date_str = (row.get("data") or "").strip()
    if not date_str:
        return None
    try:
        return GoldRecord(
            data=date_str,
            cena=float(row.get("cena_pln_g", 0.0)),
            zmiana_proc=parse_percent(row.get("zmiana_proc", "0.0")),
        )
    except (ValueError, TypeError) as exc:
        logger.warning("Pominięto uszkodzony wiersz złota: %s", exc)
        return None


def read_csv_records(
    csv_path: Path,
    row_parser: Callable[[Mapping[str, str]], T | None],
) -> dict[str, T]:
    if not csv_path.exists():
        return {}

    records: dict[str, T] = {}
    with open(csv_path, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            parsed = row_parser(row)
            if parsed is not None:
                records[parsed.data] = parsed
    return records


def recalculate_changes(
    records: Mapping[str, T],
    value_getter: Callable[[T], float],
) -> list[T]:
    result: list[T] = []
    prev_value: float | None = None

    for date_key in sorted(records):
        rec = records[date_key]
        current = value_getter(rec)
        change = ((current - prev_value) / prev_value) * 100.0 if prev_value else 0.0
        result.append(replace(rec, zmiana_proc=change))
        prev_value = current

    return result


def write_csv(
    csv_path: Path,
    header: Sequence[str],
    records: Sequence[CsvRowSerializable],
) -> bool:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [list(header)] + [r.to_row() for r in records]
    new_content = "\n".join(",".join(row) for row in rows) + "\n"

    if csv_path.exists() and csv_path.read_text(encoding="utf-8") == new_content:
        return False

    csv_path.write_text(new_content, encoding="utf-8")
    return True


def _parse_api_currency(item: Mapping[str, Any]) -> RateRecord | None:
    date_str = item.get("effectiveDate")
    mid = float(item.get("mid", 0.0))
    if not date_str or mid <= 0:
        return None
    return RateRecord(data=date_str, kurs=mid, numer_tabeli=item.get("no", ""))


def _parse_api_gold(item: Mapping[str, Any]) -> GoldRecord | None:
    date_str = item.get("data")
    cena = float(item.get("cena", 0.0))
    if not date_str or cena <= 0:
        return None
    return GoldRecord(data=date_str, cena=cena)


def _sync_dataset(
    csv_path: Path,
    header: Sequence[str],
    row_parser: Callable[[Mapping[str, str]], T | None],
    api_items: Sequence[Mapping[str, Any]],
    api_parser: Callable[[Mapping[str, Any]], T | None],
    value_getter: Callable[[T], float],
) -> tuple[bool, list[T]]:
    existing = read_csv_records(csv_path, row_parser)
    incoming = {
        rec.data: rec
        for item in api_items
        if (rec := api_parser(item)) is not None
    }
    processed = recalculate_changes({**existing, **incoming}, value_getter)
    changed = write_csv(csv_path, header, processed)
    return changed, processed


def run_etl(
    data_dir: Path,
    client: NBPClient | None = None,
    currencies: Sequence[str] | None = None,
    count: int = 10,
) -> dict[str, Any]:
    active_client = client or NBPClient()
    active_currencies = currencies or SUPPORTED_CURRENCIES

    any_changed = False
    currency_results: dict[str, list[RateRecord]] = {}

    for raw_code in active_currencies:
        code = raw_code.strip().upper()
        try:
            items = active_client.get_currency_rates_last_n(code, count=count)
            changed, records = _sync_dataset(
                data_dir / f"kursy_{code.lower()}.csv",
                CURRENCY_CSV_HEADER,
                parse_currency_row,
                items,
                _parse_api_currency,
                lambda r: r.kurs,
            )
            any_changed = any_changed or changed
            currency_results[code] = records
        except NBPClientError as exc:
            logger.error("Błąd podczas przetwarzania waluty %s: %s", code, exc)

    gold_records: list[GoldRecord] = []
    try:
        gold_items = active_client.get_gold_prices_last_n(count=count)
        gold_changed, gold_records = _sync_dataset(
            data_dir / "ceny_zlota.csv",
            GOLD_CSV_HEADER,
            parse_gold_row,
            gold_items,
            _parse_api_gold,
            lambda r: r.cena,
        )
        any_changed = any_changed or gold_changed
    except NBPClientError as exc:
        logger.error("Błąd podczas przetwarzania złota: %s", exc)

    return {
        "any_changed": any_changed,
        "currencies": currency_results,
        "gold": gold_records,
    }
