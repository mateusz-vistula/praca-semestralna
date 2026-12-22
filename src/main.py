from __future__ import annotations

import argparse
import logging
from pathlib import Path
import shutil
import sys
from typing import Sequence

from src.alerts import check_currency_alerts, check_gold_alerts, save_alerts_to_json
from src.etl import run_etl, SUPPORTED_CURRENCIES
from src.generator import generate_html_dashboard
from src.nbp_client import NBPClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("potok")


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bezserwerowy potok ETL: kursy walut i złoto NBP")
    parser.add_argument("--data-dir", type=Path, default=Path("dane"))
    parser.add_argument("--public-dir", type=Path, default=Path("public"))
    parser.add_argument("--alerts-file", type=Path, default=Path(".alerts/alerts.json"))
    parser.add_argument("--threshold", type=float, default=1.0)
    return parser.parse_args(argv)


def copy_data_to_public(data_dir: Path, public_dir: Path) -> None:
    if not data_dir.exists():
        return
    dest_dir = public_dir / "dane"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for csv_file in data_dir.glob("*.csv"):
        shutil.copy2(csv_file, dest_dir / csv_file.name)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    result = run_etl(data_dir=args.data_dir, client=NBPClient(), currencies=SUPPORTED_CURRENCIES)
    logger.info("Aktualizacja danych zakończona. Nowe dane: %s", result["any_changed"])

    alerts = check_currency_alerts(result["currencies"], threshold=args.threshold)
    alerts.extend(check_gold_alerts(result["gold"], threshold=args.threshold))
    if alerts:
        logger.warning("Wykryto %d alertów o dużej zmienności!", len(alerts))
    save_alerts_to_json(alerts, args.alerts_file)

    copy_data_to_public(args.data_dir, args.public_dir)
    generate_html_dashboard(data_dir=args.data_dir, output_dir=args.public_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
