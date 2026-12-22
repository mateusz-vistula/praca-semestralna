from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from src.alerts import check_currency_alerts, check_gold_alerts, save_alerts_to_json
from src.etl import GoldRecord, RateRecord


class TestAlertsEdgeCases(unittest.TestCase):
    def test_alert_triggered_when_change_equals_threshold(self) -> None:
        for change in (1.0, -1.0):
            with self.subTest(change=change):
                rates = [
                    RateRecord("2026-11-02", 4.0000, "001", zmiana_proc=0.0),
                    RateRecord("2026-11-03", 4.0000 * (1 + change / 100), "002", zmiana_proc=change),
                ]
                gold = [
                    GoldRecord("2026-11-02", 350.00, zmiana_proc=0.0),
                    GoldRecord("2026-11-03", 350.00 * (1 + change / 100), zmiana_proc=change),
                ]
                self.assertEqual(len(check_currency_alerts({"USD": rates}, threshold=1.0)), 1)
                self.assertEqual(len(check_gold_alerts(gold, threshold=1.0)), 1)

    def test_no_alert_without_previous_record(self) -> None:
        rate = RateRecord("2026-11-02", 4.0000, "001", zmiana_proc=5.0)
        gold = GoldRecord("2026-11-02", 350.00, zmiana_proc=5.0)
        self.assertEqual(check_currency_alerts({"USD": [], "EUR": [rate]}), [])
        self.assertEqual(check_gold_alerts([]), [])
        self.assertEqual(check_gold_alerts([gold]), [])

    def test_only_latest_change_is_checked(self) -> None:
        records = [
            RateRecord("2026-11-02", 4.0000, "001", zmiana_proc=0.0),
            RateRecord("2026-11-03", 4.1200, "002", zmiana_proc=3.0),
            RateRecord("2026-11-04", 4.1241, "003", zmiana_proc=0.1),
        ]
        self.assertEqual(check_currency_alerts({"CHF": records}, threshold=1.0), [])

    def test_empty_alert_list_is_saved_as_empty_json_array(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "raporty" / "alerts.json"
            save_alerts_to_json([], out_file)
            self.assertEqual(json.loads(out_file.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
