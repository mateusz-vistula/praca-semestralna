from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Sequence

from src.etl import GoldRecord, RateRecord

DEFAULT_THRESHOLD_PERCENT = 1.0


@dataclass(frozen=True)
class Alert:
    asset_type: str
    symbol: str
    date: str
    current_value: float
    previous_value: float
    change_percent: float
    table_no: str | None = None

    @property
    def is_increase(self) -> bool:
        return self.change_percent > 0

    @property
    def title(self) -> str:
        direction = "wzrost" if self.is_increase else "spadek"
        arrow = "🔺" if self.is_increase else "🔻"
        return f"{arrow} Alert rynkowy: {direction} kursu {self.symbol} o {abs(self.change_percent):.2f}% ({self.date})"

    def to_markdown(self) -> str:
        val_unit = "PLN/g" if self.asset_type == "gold" else "PLN"
        direction_text = "wzrost" if self.is_increase else "spadek"
        table_info = f"- **Numer tabeli NBP:** `{self.table_no}`\n" if self.table_no else ""

        return f"""### ⚠️ Wykryto znaczną zmianę kursu dnia {self.date}

Automatyczny potok bezserwerowy zarejestrował **{direction_text}** wartości **{self.symbol}** przekraczający założony próg **{DEFAULT_THRESHOLD_PERCENT}%**.

#### Szczegóły notowania:
- **Aktywo:** `{self.symbol}`
- **Data notowania:** `{self.date}`
- **Aktualny kurs:** `{self.current_value:.4f} {val_unit}`
- **Poprzedni kurs:** `{self.previous_value:.4f} {val_unit}`
- **Zmiana dzienna:** **`{self.change_percent:+.2f}%`**
{table_info}
---
*Powiadomienie wygenerowane automatycznie przez bezserwerowy potok ETL (GitHub Actions).*
"""


def check_currency_alerts(
    currencies_data: dict[str, list[RateRecord]],
    threshold: float = DEFAULT_THRESHOLD_PERCENT,
) -> list[Alert]:
    alerts: list[Alert] = []
    for code, records in currencies_data.items():
        if len(records) < 2:
            continue
        latest, previous = records[-1], records[-2]
        if abs(latest.zmiana_proc) >= threshold:
            alerts.append(
                Alert(
                    asset_type="currency",
                    symbol=code,
                    date=latest.data,
                    current_value=latest.kurs,
                    previous_value=previous.kurs,
                    change_percent=latest.zmiana_proc,
                    table_no=latest.numer_tabeli,
                )
            )
    return alerts


def check_gold_alerts(
    gold_records: list[GoldRecord],
    threshold: float = DEFAULT_THRESHOLD_PERCENT,
) -> list[Alert]:
    if len(gold_records) < 2:
        return []
    latest, previous = gold_records[-1], gold_records[-2]
    if abs(latest.zmiana_proc) < threshold:
        return []
    return [
        Alert(
            asset_type="gold",
            symbol="ZŁOTO (1g)",
            date=latest.data,
            current_value=latest.cena,
            previous_value=previous.cena,
            change_percent=latest.zmiana_proc,
        )
    ]


def save_alerts_to_json(alerts: Sequence[Alert], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [
        {
            "symbol": a.symbol,
            "date": a.date,
            "title": a.title,
            "body": a.to_markdown(),
            "change_percent": a.change_percent,
        }
        for a in alerts
    ]
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
