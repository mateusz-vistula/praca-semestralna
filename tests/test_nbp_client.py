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
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps(payload).encode("utf-8")
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        rates = self.client.get_currency_rates_last_n("EUR", count=2)
        self.assertEqual(len(rates), 2)
        self.assertEqual(rates[1]["mid"], 4.3200)

    @patch("urllib.request.urlopen")
    def test_get_currency_rates_404_returns_empty(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://api.nbp.pl",
            code=404,
            msg="Not Found",
            hdrs={},
            fp=io.BytesIO(b""),
        )
        self.assertEqual(self.client.get_currency_rates_last_n("USD", count=5), [])

    @patch("urllib.request.urlopen")
    def test_get_currency_rates_500_raises_error(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://api.nbp.pl",
            code=500,
            msg="Internal Server Error",
            hdrs={},
            fp=io.BytesIO(b""),
        )
        with self.assertRaises(NBPClientError):
            self.client.get_currency_rates_last_n("CHF", count=5)

    @patch("urllib.request.urlopen")
    def test_get_gold_prices_success(self, mock_urlopen: MagicMock) -> None:
        payload = [
            {"data": "2026-11-05", "cena": 348.50},
            {"data": "2026-11-06", "cena": 350.10},
        ]
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps(payload).encode("utf-8")
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        gold = self.client.get_gold_prices_last_n(count=2)
        self.assertEqual(len(gold), 2)
        self.assertEqual(gold[1]["cena"], 350.10)

    @patch("urllib.request.urlopen")
    def test_get_gold_prices_404_returns_empty(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://api.nbp.pl",
            code=404,
            msg="Not Found",
            hdrs={},
            fp=io.BytesIO(b""),
        )
        self.assertEqual(self.client.get_gold_prices_last_n(count=2), [])

    def test_empty_currency_code_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.client.get_currency_rates_last_n("   ")


if __name__ == "__main__":
    unittest.main()
