from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from src.etl import run_etl


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bezserwerowy potok ETL: kursy walut NBP")
    parser.add_argument("--data-dir", type=Path, default=Path("dane"))
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    run_etl(data_dir=args.data_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
