from __future__ import annotations

import csv
from pathlib import Path

from src.nbp_client import NBPClient

SUPPORTED_CURRENCIES = ["EUR", "USD"]
CURRENCY_CSV_HEADER = ["data", "kurs", "numer_tabeli"]


def append_currency_rates(currency_code: str, data_dir: Path, client: NBPClient, count: int = 10) -> Path:
    code = currency_code.strip().upper()
    csv_path = data_dir / f"kursy_{code.lower()}.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    rates = client.get_currency_rates_last_n(code, count=count)
    write_header = not csv_path.exists()

    with open(csv_path, mode="a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(CURRENCY_CSV_HEADER)
        for item in rates:
            writer.writerow([item["effectiveDate"], f"{item['mid']:.4f}", item["no"]])

    return csv_path


def run_etl(data_dir: Path, client: NBPClient | None = None) -> None:
    active_client = client or NBPClient()
    for code in SUPPORTED_CURRENCIES:
        append_currency_rates(code, data_dir, active_client)
