from __future__ import annotations

import json
from typing import Any
import urllib.error
import urllib.request

NBP_API_BASE = "https://api.nbp.pl/api"


class NBPClientError(Exception):
    pass


class NBPClient:
    def __init__(self, base_url: str = NBP_API_BASE, timeout: int = 10) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def get_currency_rates_last_n(self, currency_code: str, count: int = 10) -> list[dict[str, Any]]:
        code = currency_code.strip().lower()
        url = f"{self.base_url}/exchangerates/rates/a/{code}/last/{count}/?format=json"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                return payload.get("rates", [])
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return []
            raise NBPClientError(f"Błąd HTTP {exc.code}: {exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise NBPClientError(f"Błąd połączenia z API NBP: {exc.reason}") from exc
