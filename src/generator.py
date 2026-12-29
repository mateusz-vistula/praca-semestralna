from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Optional

from src.etl import (
    GoldRecord,
    RateRecord,
    SUPPORTED_CURRENCIES,
    parse_currency_row,
    parse_gold_row,
    read_csv_records,
    recalculate_changes,
)


def generate_svg_sparkline(
    values: list[float],
    width: int = 160,
    height: int = 40,
    stroke_color: str = "#3b82f6",
) -> str:
    if len(values) < 2:
        return ""

    min_v = min(values)
    max_v = max(values)
    span = (max_v - min_v) if max_v != min_v else 1.0
    step = width / (len(values) - 1)
    points = [
        f"{i * step:.1f},{height - ((v - min_v) / span * (height - 8) + 4):.1f}"
        for i, v in enumerate(values)
    ]
    return (
        f'<svg viewBox="0 0 {width} {height}" class="sparkline" preserveAspectRatio="none">'
        f'<polyline fill="none" stroke="{stroke_color}" stroke-width="2" points="{" ".join(points)}" />'
        f"</svg>"
    )


def generate_html_dashboard(
    data_dir: Path,
    output_dir: Path,
    repo_url: str = "https://github.com",
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    now_cet = now_utc.astimezone()

    currencies_data = {
        code: recalculate_changes(
            read_csv_records(data_dir / f"kursy_{code.lower()}.csv", parse_currency_row),
            lambda r: r.kurs,
        )
        for code in SUPPORTED_CURRENCIES
    }
    gold_records = recalculate_changes(
        read_csv_records(data_dir / "ceny_zlota.csv", parse_gold_row),
        lambda r: r.cena,
    )

    chart_dates = [r.data for r in currencies_data["EUR"][-30:]] if currencies_data.get("EUR") else []
    chart_series = {code: [] for code in SUPPORTED_CURRENCIES}
    for code in SUPPORTED_CURRENCIES:
        by_date = {r.data: r.kurs for r in currencies_data.get(code, [])}
        chart_series[code] = [by_date.get(d, 0.0) for d in chart_dates]

    currency_names = {
        "EUR": "Euro",
        "USD": "Dolar amerykański",
        "GBP": "Funt szterling",
        "CHF": "Frank szwajcarski",
    }
    colors = {
        "EUR": "#2563eb",
        "USD": "#059669",
        "GBP": "#7c3aed",
        "CHF": "#dc2626",
    }

    cards_html = []
    for code in SUPPORTED_CURRENCIES:
        records = currencies_data.get(code, [])
        if not records:
            continue
        latest = records[-1]
        spark = generate_svg_sparkline([r.kurs for r in records[-15:]], stroke_color=colors[code])
        change_cls = "positive" if latest.zmiana_proc > 0 else ("negative" if latest.zmiana_proc < 0 else "neutral")
        arrow = "▲" if latest.zmiana_proc > 0 else ("▼" if latest.zmiana_proc < 0 else "—")
        cards_html.append(
            f'<div class="card" style="border-top: 4px solid {colors[code]}">'
            f'<div class="card-header"><div><span class="currency-code">{code}</span>'
            f'<span class="currency-name">{currency_names[code]}</span></div>'
            f'<span class="badge {change_cls}">{arrow} {latest.zmiana_proc:+.2f}%</span></div>'
            f'<div class="current-rate">{latest.kurs:.4f} <span class="currency-unit">PLN</span></div>'
            f'<div class="sparkline-wrapper">{spark}</div>'
            f'<div class="card-footer"><span>Tabela: <code>{latest.numer_tabeli}</code></span>'
            f"<span>Data: {latest.data}</span></div></div>"
        )

    gold_card = ""
    if gold_records:
        latest_g = gold_records[-1]
        g_spark = generate_svg_sparkline([r.cena for r in gold_records[-15:]], stroke_color="#d97706")
        g_cls = "positive" if latest_g.zmiana_proc > 0 else ("negative" if latest_g.zmiana_proc < 0 else "neutral")
        g_arrow = "▲" if latest_g.zmiana_proc > 0 else ("▼" if latest_g.zmiana_proc < 0 else "—")
        gold_card = (
            '<div class="card" style="border-top: 4px solid #d97706">'
            '<div class="card-header"><div><span class="currency-code">XAU</span>'
            '<span class="currency-name">Złoto (1 gram)</span></div>'
            f'<span class="badge {g_cls}">{g_arrow} {latest_g.zmiana_proc:+.2f}%</span></div>'
            f'<div class="current-rate">{latest_g.cena:.2f} <span class="currency-unit">PLN/g</span></div>'
            f'<div class="sparkline-wrapper">{g_spark}</div>'
            f'<div class="card-footer"><span>Cena 1g złota (NBP)</span><span>Data: {latest_g.data}</span></div></div>'
        )

    table_rows = []
    for d in reversed(chart_dates[-10:]):
        def fmt_rate(rec: Optional[RateRecord]) -> str:
            if not rec:
                return "-"
            return f"<strong>{rec.kurs:.4f}</strong> <small>({rec.zmiana_proc:+.2f}%)</small>"

        def fmt_gold(rec: Optional[GoldRecord]) -> str:
            if not rec:
                return "-"
            return f"<strong>{rec.cena:.2f}</strong> <small>({rec.zmiana_proc:+.2f}%)</small>"

        eur = next((r for r in currencies_data.get("EUR", []) if r.data == d), None)
        usd = next((r for r in currencies_data.get("USD", []) if r.data == d), None)
        gbp = next((r for r in currencies_data.get("GBP", []) if r.data == d), None)
        chf = next((r for r in currencies_data.get("CHF", []) if r.data == d), None)
        gold = next((r for r in gold_records if r.data == d), None)
        table_rows.append(
            f"<tr><td><code>{d}</code></td><td>{fmt_rate(eur)}</td><td>{fmt_rate(usd)}</td>"
            f"<td>{fmt_rate(gbp)}</td><td>{fmt_rate(chf)}</td><td>{fmt_gold(gold)}</td></tr>"
        )

    html = f"""<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bezserwerowy Potok Danych NBP · Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
    <style>
        body {{ font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; padding: 24px; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
        .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 16px; }}
        .card-header, .card-footer {{ display: flex; justify-content: space-between; }}
        .sparkline-wrapper {{ height: 40px; margin: 8px 0; }}
        .sparkline {{ width: 100%; height: 100%; }}
        .chart-container {{ position: relative; height: 320px; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 10px; border-bottom: 1px solid #334155; text-align: left; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Kursy Walut i Złota NBP</h1>
        <p>Ostatnia synchronizacja: {now_cet.strftime('%Y-%m-%d %H:%M:%S')} CET ({now_utc.strftime('%Y-%m-%d %H:%M:%S')} UTC)</p>
        <div class="grid">{''.join(cards_html)}{gold_card}</div>
        <div class="chart-container"><canvas id="currencyChart"></canvas></div>
        <table>
            <thead><tr><th>Data</th><th>EUR</th><th>USD</th><th>GBP</th><th>CHF</th><th>Złoto</th></tr></thead>
            <tbody>{''.join(table_rows)}</tbody>
        </table>
    </div>
    <script>
        const ctx = document.getElementById('currencyChart');
        if (ctx) {{
            new Chart(ctx, {{
                type: 'line',
                data: {{
                    labels: {json.dumps(chart_dates)},
                    datasets: [
                        {{ label: 'EUR/PLN', data: {json.dumps(chart_series["EUR"])}, borderColor: '#2563eb' }},
                        {{ label: 'USD/PLN', data: {json.dumps(chart_series["USD"])}, borderColor: '#059669' }},
                        {{ label: 'GBP/PLN', data: {json.dumps(chart_series["GBP"])}, borderColor: '#7c3aed' }},
                        {{ label: 'CHF/PLN', data: {json.dumps(chart_series["CHF"])}, borderColor: '#dc2626' }}
                    ]
                }}
            }});
        }}
    </script>
</body>
</html>
"""
    index_path = output_dir / "index.html"
    index_path.write_text(html, encoding="utf-8")
    return index_path
