from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
from typing import Sequence

from src.etl import SUPPORTED_CURRENCIES, run_etl
from src.nbp_client import NBPClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("backfill")


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Zasilenie zbioru danych historią z NBP.")
    parser.add_argument("--data-dir", type=Path, default=Path("dane"))
    parser.add_argument("--count", type=int, default=130)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    args.data_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Rozpoczęcie pobierania %d ostatnich notowań NBP", args.count)
    result = run_etl(
        data_dir=args.data_dir,
        client=NBPClient(),
        currencies=SUPPORTED_CURRENCIES,
        count=args.count,
    )
    for code, records in result["currencies"].items():
        logger.info("Waluta %s: %d rekordów", code, len(records))
    logger.info("Złoto: %d rekordów (zmiana danych: %s)", len(result["gold"]), result["any_changed"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
