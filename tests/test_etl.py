from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from src.etl import (
    CURRENCY_CSV_HEADER,
    GOLD_CSV_HEADER,
    GoldRecord,
    RateRecord,
    parse_currency_row,
    parse_gold_row,
    parse_percent,
    read_csv_records,
    recalculate_changes,
    run_etl,
    write_csv,
)
from src.nbp_client import NBPClientError


class TestETL(unittest.TestCase):
    def test_parse_percent(self) -> None:
        self.assertAlmostEqual(parse_percent("+1.25%"), 1.25)
        self.assertAlmostEqual(parse_percent("-0.80%"), -0.80)
        self.assertAlmostEqual(parse_percent("0.00%"), 0.0)
        self.assertAlmostEqual(parse_percent("invalid"), 0.0)
        self.assertAlmostEqual(parse_percent(""), 0.0)

    def test_recalculate_changes_for_currency_and_gold(self) -> None:
        rates = {
            "2026-11-03": RateRecord("2026-11-03", 4.4000, "003/A/2026"),
            "2026-11-01": RateRecord("2026-11-01", 4.0000, "001/A/2026"),
            "2026-11-02": RateRecord("2026-11-02", 4.2000, "002/A/2026"),
        }
        recalculated = recalculate_changes(rates, lambda r: r.kurs)
        self.assertEqual([r.data for r in recalculated], ["2026-11-01", "2026-11-02", "2026-11-03"])
        self.assertEqual(recalculated[0].zmiana_proc, 0.0)
        self.assertAlmostEqual(recalculated[1].zmiana_proc, 5.0)
        self.assertAlmostEqual(recalculated[2].zmiana_proc, 4.7619, places=3)
        self.assertEqual(rates["2026-11-02"].zmiana_proc, 0.0)

        gold = {
            "2026-11-01": GoldRecord("2026-11-01", 500.0),
            "2026-11-02": GoldRecord("2026-11-02", 525.0),
        }
        gold_recalc = recalculate_changes(gold, lambda g: g.cena)
        self.assertAlmostEqual(gold_recalc[1].zmiana_proc, 5.0)

    def test_idempotence_and_no_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "kursy_eur.csv"
            records = {
                "2026-11-01": RateRecord("2026-11-01", 4.3000, "001/A/2026"),
                "2026-11-02": RateRecord("2026-11-02", 4.3200, "002/A/2026"),
            }
            ordered = recalculate_changes(records, lambda r: r.kurs)
            self.assertTrue(write_csv(csv_path, CURRENCY_CSV_HEADER, ordered))

            read_back = read_csv_records(csv_path, parse_currency_row)
            self.assertEqual(len(read_back), 2)
            self.assertFalse(
                write_csv(csv_path, CURRENCY_CSV_HEADER, recalculate_changes(read_back, lambda r: r.kurs))
            )

            read_back["2026-11-03"] = RateRecord("2026-11-03", 4.3100, "003/A/2026")
            self.assertTrue(
                write_csv(csv_path, CURRENCY_CSV_HEADER, recalculate_changes(read_back, lambda r: r.kurs))
            )
            self.assertEqual(len(read_csv_records(csv_path, parse_currency_row)), 3)

    def test_gold_csv_roundtrip_and_malformed_row_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "ceny_zlota.csv"
            gold = recalculate_changes(
                {"2026-11-01": GoldRecord("2026-11-01", 540.12)},
                lambda g: g.cena,
            )
            self.assertTrue(write_csv(csv_path, GOLD_CSV_HEADER, gold))
            with open(csv_path, mode="a", encoding="utf-8") as f:
                f.write("2026-11-02,not_a_number,+0.00%\n")

            parsed = read_csv_records(csv_path, parse_gold_row)
            self.assertEqual(list(parsed.keys()), ["2026-11-01"])

    def test_run_etl_merges_and_isolates_api_errors(self) -> None:
        mock_client = MagicMock()
        mock_client.get_currency_rates_last_n.side_effect = [
            [{"effectiveDate": "2026-11-12", "mid": 4.30, "no": "001/A/2026"}],
            NBPClientError("timeout"),
        ]
        mock_client.get_gold_prices_last_n.return_value = [
            {"data": "2026-11-12", "cena": 545.0},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            result = run_etl(Path(tmpdir), client=mock_client, currencies=["EUR", "USD"], count=5)
            self.assertTrue(result["any_changed"])
            self.assertIn("EUR", result["currencies"])
            self.assertNotIn("USD", result["currencies"])
            self.assertEqual(len(result["gold"]), 1)
            mock_client.get_gold_prices_last_n.assert_called_once_with(count=5)


if __name__ == "__main__":
    unittest.main()
