from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Sequence

from src.etl import (
    GoldRecord,
    RateRecord,
    SUPPORTED_CURRENCIES,
    parse_currency_row,
    parse_gold_row,
    read_csv_records,
    recalculate_changes,
)


@dataclass(frozen=True)
class AssetSpec:
    code: str
    name: str
    unit: str
    precision: int
    color: str
    fill_color: str
    slug: str


CURRENCY_SPECS: dict[str, AssetSpec] = {
    "EUR": AssetSpec("EUR", "Euro", "PLN", 4, "#2563eb", "rgba(37, 99, 235, 0.1)", "eur"),
    "USD": AssetSpec("USD", "Dolar amerykański", "PLN", 4, "#059669", "rgba(5, 150, 105, 0.1)", "usd"),
    "GBP": AssetSpec("GBP", "Funt szterling", "PLN", 4, "#7c3aed", "rgba(124, 58, 237, 0.1)", "gbp"),
    "CHF": AssetSpec("CHF", "Frank szwajcarski", "PLN", 4, "#dc2626", "rgba(220, 38, 38, 0.1)", "chf"),
}
GOLD_SPEC = AssetSpec("XAU", "Złoto (1 gram)", "PLN/g", 2, "#d97706", "rgba(217, 119, 6, 0.1)", "xau")


def generate_svg_sparkline(
    values: Sequence[float],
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
        f'<svg viewBox="0 0 {width} {height}" class="sparkline" preserveAspectRatio="none" aria-hidden="true">'
        f'<polyline fill="none" stroke="{stroke_color}" stroke-width="2" points="{" ".join(points)}" />'
        "</svg>"
    )


def _change_appearance(change_percent: float) -> tuple[str, str, str]:
    if change_percent > 0:
        return "positive", "pos-text", "▲"
    if change_percent < 0:
        return "negative", "neg-text", "▼"
    return "neutral", "neu-text", "—"


def _render_asset_card(
    spec: AssetSpec,
    latest_value: float,
    change_percent: float,
    date_str: str,
    footer_meta: str,
    history_values: Sequence[float],
) -> str:
    badge_cls, _, arrow = _change_appearance(change_percent)
    spark_svg = generate_svg_sparkline(history_values[-15:], stroke_color=spec.color)
    return (
        f'<article class="card card-{spec.slug}">'
        '<header class="card-header">'
        f'<hgroup><span class="currency-code">{spec.code}</span>'
        f'<span class="currency-name">{spec.name}</span></hgroup>'
        f'<span class="badge {badge_cls}">{arrow} {change_percent:+.2f}%</span>'
        "</header>"
        f'<p class="current-rate">{latest_value:.{spec.precision}f} '
        f'<span class="currency-unit">{spec.unit}</span></p>'
        f"{spark_svg}"
        f'<footer class="card-footer"><span>{footer_meta}</span><span>Data: {date_str}</span></footer>'
        "</article>"
    )


def _format_table_cell(value: float | None, change: float | None, precision: int) -> str:
    if value is None or change is None:
        return "<td>-</td>"
    _, text_cls, _ = _change_appearance(change)
    return f'<td><strong>{value:.{precision}f}</strong> <small class="{text_cls}">({change:+.2f}%)</small></td>'


def _render_history_rows(
    currencies_data: dict[str, list[RateRecord]],
    gold_records: list[GoldRecord],
    dates: Sequence[str],
) -> str:
    rate_maps = {
        code: {r.data: r for r in currencies_data.get(code, [])}
        for code in SUPPORTED_CURRENCIES
    }
    gold_map = {g.data: g for g in gold_records}

    rows: list[str] = []
    for date_str in reversed(dates[-10:]):
        currency_cells = "".join(
            _format_table_cell(
                rate_maps[code][date_str].kurs if date_str in rate_maps[code] else None,
                rate_maps[code][date_str].zmiana_proc if date_str in rate_maps[code] else None,
                CURRENCY_SPECS[code].precision,
            )
            for code in SUPPORTED_CURRENCIES
        )
        gold_rec = gold_map.get(date_str)
        gold_cell = _format_table_cell(
            gold_rec.cena if gold_rec else None,
            gold_rec.zmiana_proc if gold_rec else None,
            GOLD_SPEC.precision,
        )
        rows.append(f"<tr><td><code>{date_str}</code></td>{currency_cells}{gold_cell}</tr>")

    return "".join(rows)


def _build_chart_datasets(
    currencies_data: dict[str, list[RateRecord]],
    chart_dates: Sequence[str],
) -> list[dict[str, object]]:
    datasets: list[dict[str, object]] = []
    for code in SUPPORTED_CURRENCIES:
        spec = CURRENCY_SPECS[code]
        by_date = {r.data: r.kurs for r in currencies_data.get(code, [])}
        datasets.append(
            {
                "label": f"{code}/PLN",
                "data": [by_date.get(d, 0.0) for d in chart_dates],
                "borderColor": spec.color,
                "backgroundColor": spec.fill_color,
                "borderWidth": 2,
                "tension": 0.25,
                "pointRadius": 2,
            }
        )
    return datasets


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
    chart_datasets = _build_chart_datasets(currencies_data, chart_dates)

    cards: list[str] = []
    for code in SUPPORTED_CURRENCIES:
        records = currencies_data.get(code, [])
        if not records:
            continue
        latest = records[-1]
        cards.append(
            _render_asset_card(
                CURRENCY_SPECS[code],
                latest.kurs,
                latest.zmiana_proc,
                latest.data,
                f"Tabela: <code>{latest.numer_tabeli}</code>",
                [r.kurs for r in records],
            )
        )

    if gold_records:
        latest_g = gold_records[-1]
        cards.append(
            _render_asset_card(
                GOLD_SPEC,
                latest_g.cena,
                latest_g.zmiana_proc,
                latest_g.data,
                "Cena 1g złota (NBP)",
                [g.cena for g in gold_records],
            )
        )

    table_rows_html = _render_history_rows(currencies_data, gold_records, chart_dates)
    download_links = "".join(
        f'<a class="btn" href="dane/kursy_{code.lower()}.csv" download>kursy_{code.lower()}.csv</a>'
        for code in SUPPORTED_CURRENCIES
    ) + '<a class="btn" href="dane/ceny_zlota.csv" download>ceny_zlota.csv</a>'

    html_content = f"""<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bezserwerowy Potok Danych NBP · Dashboard</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
    <style>
        :root {{
            --bg-body: #0f172a;
            --bg-card: #1e293b;
            --border-color: #334155;
            --text-primary: #f8fafc;
            --text-secondary: #94a3b8;
            --text-muted: #64748b;
            --success: #34d399;
            --danger: #f87171;
        }}
        body {{
            margin: 0;
            padding: 24px;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            background-color: var(--bg-body);
            color: var(--text-primary);
            line-height: 1.5;
        }}
        h1, h2, p {{ margin: 0; }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            display: grid;
            gap: 28px;
        }}
        .site-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            padding-bottom: 20px;
            border-bottom: 1px solid var(--border-color);
        }}
        .header-intro {{
            display: grid;
            gap: 6px;
        }}
        .sync-meta {{
            text-align: right;
            display: grid;
            gap: 2px;
        }}
        .sync-label {{ font-size: 12px; color: var(--text-muted); }}
        .sync-cet {{ font-size: 14px; font-weight: 600; }}
        .sync-utc {{ font-size: 11px; color: var(--text-muted); }}
        .badge-live {{
            width: fit-content;
            background: rgba(16, 185, 129, 0.14);
            color: var(--success);
            border: 1px solid rgba(16, 185, 129, 0.3);
            padding: 4px 10px;
            border-radius: 9999px;
            font-size: 12px;
            font-weight: 600;
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }}
        .badge-live::before {{
            content: '';
            width: 8px;
            height: 8px;
            background: #10b981;
            border-radius: 50%;
        }}
        h1 {{ font-size: 26px; font-weight: 700; }}
        .subtitle {{ color: var(--text-secondary); font-size: 14px; }}
        .cards-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
        }}
        .card {{
            background: var(--bg-card);
            border-radius: 12px;
            border: 1px solid var(--border-color);
            border-top-width: 4px;
            padding: 18px;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}
        .card-eur {{ border-top-color: #2563eb; }}
        .card-usd {{ border-top-color: #059669; }}
        .card-gbp {{ border-top-color: #7c3aed; }}
        .card-chf {{ border-top-color: #dc2626; }}
        .card-xau {{ border-top-color: #d97706; }}
        .card-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 8px;
        }}
        .currency-code {{ font-size: 18px; font-weight: 700; display: block; }}
        .currency-name {{ font-size: 12px; color: var(--text-muted); }}
        .badge {{
            font-size: 12px;
            font-weight: 600;
            padding: 3px 8px;
            border-radius: 6px;
            white-space: nowrap;
        }}
        .badge.positive {{ background: rgba(16, 185, 129, 0.2); color: var(--success); }}
        .badge.negative {{ background: rgba(239, 68, 68, 0.2); color: var(--danger); }}
        .badge.neutral {{ background: rgba(148, 163, 184, 0.2); color: #cbd5e1; }}
        .current-rate {{ font-size: 24px; font-weight: 700; }}
        .currency-unit {{ font-size: 14px; color: var(--text-muted); font-weight: 400; }}
        .sparkline {{ width: 100%; height: 40px; display: block; }}
        .card-footer {{
            display: flex;
            justify-content: space-between;
            gap: 8px;
            font-size: 11px;
            color: var(--text-muted);
            border-top: 1px solid rgba(255, 255, 255, 0.06);
            padding-top: 8px;
            margin-top: auto;
        }}
        .panel {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 22px;
            display: grid;
            gap: 16px;
        }}
        .section-title {{ font-size: 18px; font-weight: 600; }}
        .chart-box {{ position: relative; height: 320px; width: 100%; }}
        .table-scroll {{ overflow-x: auto; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
            text-align: left;
        }}
        th, td {{
            padding: 12px 14px;
            border-bottom: 1px solid var(--border-color);
        }}
        th {{
            color: var(--text-secondary);
            font-weight: 500;
            background: rgba(0, 0, 0, 0.15);
        }}
        tr:hover td {{ background: rgba(255, 255, 255, 0.02); }}
        code {{
            font-family: 'JetBrains Mono', monospace;
            background: rgba(0, 0, 0, 0.25);
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 12px;
        }}
        .pos-text {{ color: var(--success); font-weight: 500; }}
        .neg-text {{ color: var(--danger); font-weight: 500; }}
        .neu-text {{ color: var(--text-muted); }}
        .downloads {{
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
        }}
        .btn {{
            display: inline-flex;
            align-items: center;
            padding: 8px 14px;
            border-radius: 8px;
            font-size: 13px;
            font-weight: 500;
            text-decoration: none;
            color: var(--text-primary);
            background: var(--border-color);
        }}
        .btn:hover {{ background: #475569; }}
        .site-footer {{
            text-align: center;
            color: var(--text-muted);
            font-size: 13px;
            padding-top: 20px;
            border-top: 1px solid var(--border-color);
        }}
    </style>
</head>
<body>
    <main class="container">
        <header class="site-header">
            <section class="header-intro">
                <span class="badge-live">Serverless ETL · GitHub Actions</span>
                <h1>Kursy Walut i Złota NBP</h1>
                <p class="subtitle">Bezserwerowy potok pobierający oficjalną Tabelę A kursów średnich Narodowego Banku Polskiego</p>
            </section>
            <aside class="sync-meta">
                <span class="sync-label">Ostatnia synchronizacja:</span>
                <span class="sync-cet">{now_cet.strftime('%Y-%m-%d %H:%M:%S')} CET</span>
                <span class="sync-utc">{now_utc.strftime('%Y-%m-%d %H:%M:%S')} UTC</span>
            </aside>
        </header>

        <section class="cards-grid" aria-label="Aktualne notowania">
            {''.join(cards)}
        </section>

        <section class="panel">
            <header>
                <h2 class="section-title">Wykres kursów walut (ostatnie 30 notowań)</h2>
                <p class="subtitle">Dane historyczne zagregowane z plików CSV w repozytorium</p>
            </header>
            <div class="chart-box">
                <canvas id="currencyChart"></canvas>
            </div>
        </section>

        <section class="panel">
            <header>
                <h2 class="section-title">Ostatnie notowania (Tabela A)</h2>
                <p class="subtitle">Zestawienie kursów wraz ze zmianą dzienną</p>
            </header>
            <div class="table-scroll">
                <table>
                    <thead>
                        <tr>
                            <th>Data</th>
                            <th>EUR (Euro)</th>
                            <th>USD (Dolar)</th>
                            <th>GBP (Funt)</th>
                            <th>CHF (Frank)</th>
                            <th>Złoto (1g PLN)</th>
                        </tr>
                    </thead>
                    <tbody>
                        {table_rows_html}
                    </tbody>
                </table>
            </div>
        </section>

        <section class="panel">
            <header>
                <h2 class="section-title">Surowe zbiory danych (CSV)</h2>
                <p class="subtitle">Pliki zasilane codziennie w procesie ETL. Można je wczytywać bezpośrednio np. w Pythonie lub Google Colab.</p>
            </header>
            <nav class="downloads" aria-label="Surowe pliki CSV">
                {download_links}
            </nav>
        </section>

        <footer class="site-footer">
            Projekt: <strong>Temat 4 · Bezserwerowy potok danych: kursy walut NBP</strong><br>
            Autorzy: Mateusz Abramek, Łukasz Charkot, Robert Tracz &bull; Repozytorium zasilane automatycznie przez GitHub Actions (cron: <code>30 12 * * 1-5</code> UTC)
        </footer>
    </main>

    <script>
        const ctx = document.getElementById('currencyChart');
        if (ctx) {{
            const labels = {json.dumps(chart_dates)};
            const datasets = {json.dumps(chart_datasets)};

            new Chart(ctx, {{
                type: 'line',
                data: {{ labels, datasets }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: {{ mode: 'index', intersect: false }},
                    plugins: {{
                        legend: {{
                            labels: {{ color: '#94a3b8', font: {{ family: 'Inter', size: 12 }} }}
                        }},
                        tooltip: {{
                            backgroundColor: '#1e293b',
                            titleColor: '#f8fafc',
                            bodyColor: '#cbd5e1',
                            borderColor: '#334155',
                            borderWidth: 1
                        }}
                    }},
                    scales: {{
                        x: {{
                            grid: {{ color: 'rgba(255, 255, 255, 0.05)' }},
                            ticks: {{ color: '#64748b', maxTicksLimit: 12 }}
                        }},
                        y: {{
                            grid: {{ color: 'rgba(255, 255, 255, 0.05)' }},
                            ticks: {{ color: '#64748b' }}
                        }}
                    }}
                }}
            }});
        }}
    </script>
</body>
</html>
"""
    index_path = output_dir / "index.html"
    index_path.write_text(html_content, encoding="utf-8")
    return index_path
