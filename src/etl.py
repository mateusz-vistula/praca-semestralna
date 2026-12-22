from __future__ import annotations

import csv
from dataclasses import dataclass, replace
import logging
from pathlib import Path
from typing import Any

from src.nbp_client import NBPClient, NBPClientError

logger = logging.getLogger(__name__)

CURRENCY_CSV_HEADER = ["data", "kurs", "numer_tabeli", "zmiana_proc"]
GOLD_CSV_HEADER = ["data", "cena_pln_g", "zmiana_proc"]
SUPPORTED_CURRENCIES = ["EUR", "USD", "GBP", "CHF"]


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


def read_currency_csv(csv_path: Path) -> dict[str, RateRecord]:
    if not csv_path.exists():
        return {}

    records: dict[str, RateRecord] = {}
    with open(csv_path, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            date_str = (row.get("data") or "").strip()
            if not date_str:
                continue
            try:
                records[date_str] = RateRecord(
                    data=date_str,
                    kurs=float(row.get("kurs", 0.0)),
                    numer_tabeli=(row.get("numer_tabeli") or "").strip(),
                    zmiana_proc=parse_percent(row.get("zmiana_proc", "0.0")),
                )
            except (ValueError, TypeError) as exc:
                logger.warning("Pominięto uszkodzony wiersz: %s", exc)

    return records


def read_gold_csv(csv_path: Path) -> dict[str, GoldRecord]:
    if not csv_path.exists():
        return {}

    records: dict[str, GoldRecord] = {}
    with open(csv_path, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            date_str = (row.get("data") or "").strip()
            if not date_str:
                continue
            try:
                records[date_str] = GoldRecord(
                    data=date_str,
                    cena=float(row.get("cena_pln_g", 0.0)),
                    zmiana_proc=parse_percent(row.get("zmiana_proc", "0.0")),
                )
            except (ValueError, TypeError) as exc:
                logger.warning("Pominięto uszkodzony wiersz złota: %s", exc)

    return records


def recalculate_currency_records(records: dict[str, RateRecord]) -> list[RateRecord]:
    result: list[RateRecord] = []
    prev_rate: float | None = None

    for date_key in sorted(records):
        rec = records[date_key]
        change = ((rec.kurs - prev_rate) / prev_rate) * 100.0 if prev_rate else 0.0
        result.append(replace(rec, zmiana_proc=change))
        prev_rate = rec.kurs

    return result


def recalculate_gold_records(records: dict[str, GoldRecord]) -> list[GoldRecord]:
    result: list[GoldRecord] = []
    prev_price: float | None = None

    for date_key in sorted(records):
        rec = records[date_key]
        change = ((rec.cena - prev_price) / prev_price) * 100.0 if prev_price else 0.0
        result.append(replace(rec, zmiana_proc=change))
        prev_price = rec.cena

    return result


def write_currency_csv(csv_path: Path, records: list[RateRecord]) -> bool:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [CURRENCY_CSV_HEADER] + [r.to_row() for r in records]
    new_content = "\n".join(",".join(row) for row in rows) + "\n"

    if csv_path.exists() and csv_path.read_text(encoding="utf-8") == new_content:
        return False

    csv_path.write_text(new_content, encoding="utf-8")
    return True


def write_gold_csv(csv_path: Path, records: list[GoldRecord]) -> bool:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [GOLD_CSV_HEADER] + [r.to_row() for r in records]
    new_content = "\n".join(",".join(row) for row in rows) + "\n"

    if csv_path.exists() and csv_path.read_text(encoding="utf-8") == new_content:
        return False

    csv_path.write_text(new_content, encoding="utf-8")
    return True


def update_currency_file(
    currency_code: str,
    data_dir: Path,
    client: NBPClient,
    count: int = 10,
) -> tuple[bool, list[RateRecord]]:
    code = currency_code.strip().upper()
    csv_file = data_dir / f"kursy_{code.lower()}.csv"

    merged = read_currency_csv(csv_file)
    for item in client.get_currency_rates_last_n(code, count=count):
        date_str = item.get("effectiveDate")
        mid = float(item.get("mid", 0.0))
        if date_str and mid > 0:
            merged[date_str] = RateRecord(
                data=date_str,
                kurs=mid,
                numer_tabeli=item.get("no", ""),
            )

    processed = recalculate_currency_records(merged)
    changed = write_currency_csv(csv_file, processed)
    return changed, processed


def update_gold_file(
    data_dir: Path,
    client: NBPClient,
    count: int = 10,
) -> tuple[bool, list[GoldRecord]]:
    csv_file = data_dir / "ceny_zlota.csv"

    merged = read_gold_csv(csv_file)
    for item in client.get_gold_prices_last_n(count=count):
        date_str = item.get("data")
        cena = float(item.get("cena", 0.0))
        if date_str and cena > 0:
            merged[date_str] = GoldRecord(data=date_str, cena=cena)

    processed = recalculate_gold_records(merged)
    changed = write_gold_csv(csv_file, processed)
    return changed, processed


def run_etl(
    data_dir: Path,
    client: NBPClient | None = None,
    currencies: list[str] | None = None,
    count: int = 10,
) -> dict[str, Any]:
    active_client = client or NBPClient()
    active_currencies = currencies or SUPPORTED_CURRENCIES

    any_changed = False
    currency_results: dict[str, list[RateRecord]] = {}

    for code in active_currencies:
        try:
            changed, records = update_currency_file(code, data_dir, active_client, count=count)
            any_changed = any_changed or changed
            currency_results[code] = records
        except NBPClientError as exc:
            logger.error("Błąd podczas przetwarzania waluty %s: %s", code, exc)

    gold_records: list[GoldRecord] = []
    try:
        gold_changed, gold_records = update_gold_file(data_dir, active_client, count=count)
        any_changed = any_changed or gold_changed
    except NBPClientError as exc:
        logger.error("Błąd podczas przetwarzania złota: %s", exc)

    return {
        "any_changed": any_changed,
        "currencies": currency_results,
        "gold": gold_records,
    }
