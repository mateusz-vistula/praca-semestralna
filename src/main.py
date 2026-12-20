from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
from typing import Sequence

from src.etl import run_etl, SUPPORTED_CURRENCIES
from src.nbp_client import NBPClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("potok")


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bezserwerowy potok ETL: kursy walut NBP")
    parser.add_argument("--data-dir", type=Path, default=Path("dane"))
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    result = run_etl(data_dir=args.data_dir, client=NBPClient(), currencies=SUPPORTED_CURRENCIES)
    logger.info("Aktualizacja danych zakończona. Nowe dane: %s", result["any_changed"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
