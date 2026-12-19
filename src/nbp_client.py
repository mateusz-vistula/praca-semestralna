import json
import urllib.error
import urllib.request

NBP_API_BASE = "https://api.nbp.pl/api"
DEFAULT_TIMEOUT_SEC = 10
USER_AGENT = "BezserwerowyPotokNBP/1.0"


class NBPClientError(Exception):
    pass


class NBPClient:

    def __init__(
        self,
        base_url=NBP_API_BASE,
        timeout=DEFAULT_TIMEOUT_SEC
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _fetch_json(self, url):

        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": USER_AGENT
            }
        )

        try:
            with urllib.request.urlopen(
                req, timeout=self.timeout
            ) as resp:

                return json.loads(
                    resp.read().decode("utf-8")
                )

        except urllib.error.HTTPError as exc:

            if exc.code == 404:
                return None

            raise NBPClientError(
                f"Błąd HTTP {exc.code}: {exc.reason}"
            ) from exc

        except (urllib.error.URLError, TimeoutError, OSError) as exc:

            raise NBPClientError(
                f"Błąd połączenia z API NBP: {exc}"
            ) from exc

        except json.JSONDecodeError as exc:

            raise NBPClientError(
                f"Nieprawidłowa odpowiedź JSON: {exc}"
            ) from exc

    def _fetch_records(self, path, key=None):

        url = f"{self.base_url}/{path.lstrip('/')}"
        data = self._fetch_json(url)

        if data is None:
            return []

        if key is None:
            return data if isinstance(data, list) else []

        return data.get(key, []) if isinstance(data, dict) else []

    def get_currency_rates_last_n(
        self, currency_code, count=10
    ):

        code = currency_code.strip().lower()

        if not code:
            raise ValueError("Kod waluty nie może być pusty")

        return self._fetch_records(
            f"exchangerates/rates/a/{code}/last/{count}/?format=json",
            key="rates"
        )