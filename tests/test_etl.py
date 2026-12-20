from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.etl import (
    RateRecord,
    parse_percent,
    read_currency_csv,
    recalculate_currency_records,
    write_currency_csv,
)


class TestETL(unittest.TestCase):
    def test_parse_percent(self) -> None:
        self.assertAlmostEqual(parse_percent("+1.25%"), 1.25)
        self.assertAlmostEqual(parse_percent("-0.80%"), -0.80)
        self.assertAlmostEqual(parse_percent("0.00%"), 0.0)
        self.assertAlmostEqual(parse_percent("invalid"), 0.0)

    def test_recalculate_currency_records_math_and_order(self) -> None:
        records = {
            "2026-11-03": RateRecord("2026-11-03", 4.4000, "003/A/2026"),
            "2026-11-01": RateRecord("2026-11-01", 4.0000, "001/A/2026"),
            "2026-11-02": RateRecord("2026-11-02", 4.2000, "002/A/2026"),
        }
        recalculated = recalculate_currency_records(records)
        self.assertEqual([r.data for r in recalculated], ["2026-11-01", "2026-11-02", "2026-11-03"])
        self.assertEqual(recalculated[0].zmiana_proc, 0.0)
        self.assertAlmostEqual(recalculated[1].zmiana_proc, 5.0)
        self.assertAlmostEqual(recalculated[2].zmiana_proc, 4.7619, places=3)

    def test_idempotence_and_no_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "kursy_eur.csv"
            records = {
                "2026-11-01": RateRecord("2026-11-01", 4.3000, "001/A/2026"),
                "2026-11-02": RateRecord("2026-11-02", 4.3200, "002/A/2026"),
            }
            self.assertTrue(write_currency_csv(csv_path, recalculate_currency_records(records)))

            read_back = read_currency_csv(csv_path)
            self.assertEqual(len(read_back), 2)
            self.assertFalse(write_currency_csv(csv_path, recalculate_currency_records(read_back)))

            read_back["2026-11-03"] = RateRecord("2026-11-03", 4.3100, "003/A/2026")
            self.assertTrue(write_currency_csv(csv_path, recalculate_currency_records(read_back)))
            self.assertEqual(len(read_currency_csv(csv_path)), 3)


if __name__ == "__main__":
    unittest.main()
