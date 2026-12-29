from __future__ import annotations

import io
import json
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

from src.nbp_client import NBPClient, NBPClientError


class TestNBPClient(unittest.TestCase):
    def setUp(self) -> None:
        self.client = NBPClient()

    def _mock_http_error(self, code: int, msg: str) -> urllib.error.HTTPError:
        err = urllib.error.HTTPError(
            url="https://api.nbp.pl",
            code=code,
            msg=msg,
            hdrs={},
            fp=io.BytesIO(b""),
        )
        self.addCleanup(err.close)
        return err

    @staticmethod
    def _mock_json_response(payload: object) -> MagicMock:
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps(payload).encode("utf-8")
        mock_response.__enter__.return_value = mock_response
        return mock_response

    @patch("urllib.request.urlopen")
    def test_get_currency_rates_success(self, mock_urlopen: MagicMock) -> None:
        payload = {
            "table": "A",
            "code": "EUR",
            "rates": [
                {"no": "001/A/NBP/2026", "effectiveDate": "2026-11-05", "mid": 4.3120},
                {"no": "002/A/NBP/2026", "effectiveDate": "2026-11-06", "mid": 4.3200},
            ],
        }
        mock_urlopen.return_value = self._mock_json_response(payload)

        rates = self.client.get_currency_rates_last_n("EUR", count=2)
        self.assertEqual(len(rates), 2)
        self.assertEqual(rates[1]["mid"], 4.3200)

    @patch("urllib.request.urlopen")
    def test_get_currency_rates_date_range(self, mock_urlopen: MagicMock) -> None:
        payload = {"rates": [{"no": "010/A/NBP/2026", "effectiveDate": "2026-11-10", "mid": 4.05}]}
        mock_urlopen.return_value = self._mock_json_response(payload)

        rates = self.client.get_currency_rates_date_range("USD", "2026-11-01", "2026-11-10")
        self.assertEqual(len(rates), 1)
        called_req = mock_urlopen.call_args.args[0]
        self.assertIn("/exchangerates/rates/a/usd/2026-11-01/2026-11-10/", called_req.full_url)

    @patch("urllib.request.urlopen")
    def test_get_currency_rates_404_returns_empty(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = self._mock_http_error(404, "Not Found")
        self.assertEqual(self.client.get_currency_rates_last_n("USD", count=5), [])

    @patch("urllib.request.urlopen")
    def test_get_currency_rates_500_raises_error(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = self._mock_http_error(500, "Internal Server Error")
        with self.assertRaises(NBPClientError):
            self.client.get_currency_rates_last_n("CHF", count=5)

    @patch("urllib.request.urlopen")
    def test_network_and_json_errors_raise_client_error(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("DNS failure")
        with self.assertRaises(NBPClientError):
            self.client.get_gold_prices_last_n(count=2)

        bad_response = MagicMock()
        bad_response.read.return_value = b"{not-valid-json"
        bad_response.__enter__.return_value = bad_response
        mock_urlopen.side_effect = None
        mock_urlopen.return_value = bad_response
        with self.assertRaises(NBPClientError):
            self.client.get_gold_prices_date_range("2026-11-01", "2026-11-10")

    @patch("urllib.request.urlopen")
    def test_get_gold_prices_success_and_404(self, mock_urlopen: MagicMock) -> None:
        payload = [
            {"data": "2026-11-05", "cena": 348.50},
            {"data": "2026-11-06", "cena": 350.10},
        ]
        mock_urlopen.return_value = self._mock_json_response(payload)

        gold = self.client.get_gold_prices_last_n(count=2)
        self.assertEqual(len(gold), 2)
        self.assertEqual(gold[1]["cena"], 350.10)

        mock_urlopen.side_effect = self._mock_http_error(404, "Not Found")
        self.assertEqual(self.client.get_gold_prices_last_n(count=2), [])

    def test_empty_currency_code_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.client.get_currency_rates_last_n("   ")
        with self.assertRaises(ValueError):
            self.client.get_currency_rates_date_range("", "2026-11-01", "2026-11-10")


if __name__ == "__main__":
    unittest.main()
