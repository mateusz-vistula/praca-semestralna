from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from src.alerts import Alert, check_currency_alerts, check_gold_alerts, save_alerts_to_json
from src.etl import GoldRecord, RateRecord


class TestAlerts(unittest.TestCase):
    def test_alert_triggered_when_change_exceeds_threshold(self) -> None:
        records = [
            RateRecord("2026-11-01", 4.0000, "001", zmiana_proc=0.0),
            RateRecord("2026-11-02", 4.0600, "002", zmiana_proc=1.50),
        ]
        alerts = check_currency_alerts({"USD": records}, threshold=1.0)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].symbol, "USD")
        self.assertTrue(alerts[0].is_increase)
        self.assertIn("🔺", alerts[0].title)

    def test_custom_threshold_propagates_to_markdown(self) -> None:
        records = [
            RateRecord("2026-11-01", 4.0000, "001", zmiana_proc=0.0),
            RateRecord("2026-11-02", 4.1000, "002", zmiana_proc=2.50),
        ]
        alerts = check_currency_alerts({"EUR": records}, threshold=2.0)
        self.assertEqual(len(alerts), 1)
        self.assertIn("**2%**", alerts[0].to_markdown())

    def test_no_alert_when_below_threshold_or_insufficient_history(self) -> None:
        records = [
            RateRecord("2026-11-01", 4.3000, "001", zmiana_proc=0.0),
            RateRecord("2026-11-02", 4.3100, "002", zmiana_proc=0.23),
        ]
        self.assertEqual(len(check_currency_alerts({"EUR": records}, threshold=1.0)), 0)
        self.assertEqual(len(check_currency_alerts({"EUR": records[:1]}, threshold=0.1)), 0)
        self.assertEqual(len(check_gold_alerts([], threshold=1.0)), 0)

    def test_gold_alert_on_sharp_drop(self) -> None:
        records = [
            GoldRecord("2026-11-01", 350.00, zmiana_proc=0.0),
            GoldRecord("2026-11-02", 345.00, zmiana_proc=-1.43),
        ]
        alerts = check_gold_alerts(records, threshold=1.0)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].symbol, "ZŁOTO (1g)")
        self.assertFalse(alerts[0].is_increase)
        self.assertIn("🔻", alerts[0].title)

    def test_save_alerts_to_json(self) -> None:
        alerts = [
            Alert(
                asset_type="currency",
                symbol="EUR",
                date="2026-11-09",
                current_value=4.40,
                previous_value=4.30,
                change_percent=2.32,
                table_no="010/A/2026",
            )
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "alerts.json"
            save_alerts_to_json(alerts, out_file)
            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["symbol"], "EUR")


if __name__ == "__main__":
    unittest.main()
