from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.etl import CURRENCY_CSV_HEADER, RateRecord, write_csv
from src.generator import generate_html_dashboard, generate_svg_sparkline


class TestGenerator(unittest.TestCase):
    def test_generate_svg_sparkline(self) -> None:
        svg = generate_svg_sparkline([4.20, 4.22, 4.19, 4.25, 4.30])
        self.assertIn("<svg", svg)
        self.assertIn("<polyline", svg)
        self.assertIn("</svg>", svg)

    def test_generate_html_dashboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir) / "dane"
            output_dir = Path(tmpdir) / "public"
            sample_eur = [
                RateRecord("2026-11-01", 4.3000, "001/A/2026", 0.0),
                RateRecord("2026-11-02", 4.3150, "002/A/2026", 0.35),
            ]
            write_csv(data_dir / "kursy_eur.csv", CURRENCY_CSV_HEADER, sample_eur)

            index_file = generate_html_dashboard(data_dir, output_dir)
            self.assertTrue(index_file.exists())
            content = index_file.read_text(encoding="utf-8")
            self.assertIn("Kursy Walut i Złota NBP", content)
            self.assertIn("EUR", content)
            self.assertIn("4.3150", content)
            self.assertIn("Chart", content)


if __name__ == "__main__":
    unittest.main()
