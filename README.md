# ⏱️ Bezserwerowy Potok Danych: Kursy Walut i Notowania Złota NBP

[![🧪 Testy Jednostkowe](https://github.com/mateusz-vistula/praca-semestralna/actions/workflows/tests.yml/badge.svg)](https://github.com/mateusz-vistula/praca-semestralna/actions/workflows/tests.yml)
[![⏱️ Potok ETL & Deploy Pages](https://github.com/mateusz-vistula/praca-semestralna/actions/workflows/pipeline.yml/badge.svg)](https://github.com/mateusz-vistula/praca-semestralna/actions/workflows/pipeline.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> **W jednym zdaniu:** W pełni bezserwerowy potok ETL, który bez żadnego dedykowanego serwera, codziennie w dni robocze o ustalonej porze pobiera kursy walut oraz ceny złota z oficjalnego API Narodowego Banku Polskiego (NBP), idempotentnie aktualizuje zbiory danych CSV w repozytorium, wykrywa dzienne wahania kursów przekraczające próg 1.0% generując automatyczne zgłoszenia w GitHub Issues i publikuje interaktywny dashboard na GitHub Pages.

## 📑 Spis Treści

1. [Architektura Rozwiązania](#-architektura-rozwiązania)
2. [Schemat Potoku (ETL)](#-schemat-potoku-etl)
3. [Analiza Czasu i Harmonogramu UTC](#-analiza-czasu-i-harmonogramu-utc)
4. [Idempotentność i Obsługa Błędów](#-idempotentność-i-obsługa-błędów)
5. [Zasada Najmniejszych Uprawnień](#-zasada-najmniejszych-uprawnień)
6. [Zaimplementowane Rozszerzenia](#-zaimplementowane-rozszerzenia)
7. [Odpowiedniki u Dostawców Chmurowych i Kosztorys](#-odpowiedniki-u-dostawców-chmurowych-i-kosztorys)
8. [Instrukcja Uruchomienia Lokalnego](#-instrukcja-uruchomienia-lokalnego)

## 🏛️ Architektura Rozwiązania

Rozwiązanie realizuje wzorzec **Serverless Data Pipeline (ETL)**:
- **Compute (Obliczenia):** GitHub Actions Runner (maszyna wirtualna `ubuntu-latest` przydzielana *na żądanie* na czas kilkunastu sekund i niszczona natychmiast po zakończeniu).
- **Storage (Składowanie danych):** System kontroli wersji Git — pliki CSV w katalogu `dane/`.
- **Hosting / Prezentacja:** GitHub Pages serwujące responsywny dashboard HTML5 z wykresami Chart.js oraz wektorowymi grafikami SVG (sparklines).
- **Zero zewnętrznych zależności wykonawczych:** Kod klienta API został zrealizowany w oparciu o wbudowane biblioteki Pythona (`urllib.request`, `json`, `csv`), co eliminuje konieczność instalacji bibliotek zewnętrznych w środowisku produkcyjnym i gwarantuje błyskawiczny start potoku (< 2 s).

## 🔄 Schemat Potoku (ETL)

```mermaid
flowchart TD
    subgraph Trigger ["⏰ 1. Wyzwalacz (Trigger)"]
        T1["Harmonogram CRON<br/>(30 12 * * 1-5 UTC)"]
        T2["Ręczne wywołanie<br/>(workflow_dispatch)"]
    end

    subgraph Runner ["⚡ 2. GitHub Actions Runner (Ephemeral VM)"]
        E["Extract: NBP Web API<br/>(/exchangerates, /cenyzlota)"]
        T["Transform: Walidacja, Deduplikacja,<br/>Sortowanie i Zmiany %"]
        A{"Czy zmiana > 1.0%?"}
        Issue["Utwórz GitHub Issue<br/>(Automatyczny Alert)"]
        L["Load: Zapis do CSV w dane/"]
        G["Generator: Budowa public/index.html<br/>+ wykresy Chart.js/SVG"]
    end

    subgraph Storage ["💾 3. Składowanie i Publikacja"]
        Repo[("Repozytorium Git<br/>(Gałąź main / pliki CSV)")]
        Pages["🌐 GitHub Pages<br/>(Dashboard WWW)"]
    end

    T1 --> E
    T2 --> E
    E --> T
    T --> L
    T --> A
    A -- "TAK" --> Issue
    A -- "NIE" --> L
    L --> Repo
    L --> G
    G --> Pages

    style Trigger fill:#1e293b,stroke:#3b82f6,color:#fff
    style Runner fill:#0f172a,stroke:#10b981,color:#fff
    style Storage fill:#1e293b,stroke:#f59e0b,color:#fff
```

## ⏱️ Analiza Czasu i Harmonogramu UTC

W systemach bezserwerowych harmonogramy definiowane są w uniwersalnym czasie koordynowanym (**UTC**). Wdrożenie harmonogramu operującego na danych z polskiej instytucji (NBP) wymaga uwzględnienia specyfiki publikacji tabel oraz zmian czasu:

1. **Czas publikacji Tabeli A NBP:**
   - Zgodnie z uchwałą Zarządu NBP, Tabela A kursów średnich walut obcych jest wyliczana i publikowana w każdy **dzień roboczy pomiędzy godziną 11:45 a 12:15 czasu polskiego**.
   - W dni wolne od pracy, weekendy oraz święta państwowe nowa tabela nie jest publikowana.

2. **Czas zimowy (CET) vs Czas letni (CEST):**
   - **Czas zimowy (CET):** UTC+1. Publikacja 11:45–12:15 CET odpowiada **10:45–11:15 UTC**.
   - **Czas letni (CEST):** UTC+2. Publikacja 11:45–12:15 CEST odpowiada **09:45–10:15 UTC**.

3. **Wybór godziny uruchomienia potoku:**
   Zdefiniowano wyrażenie cron:
   ```cron
   30 12 * * 1-5
   ```
   - **12:30 UTC** odpowiada godzinie **13:30 CET** (zimą) oraz **14:30 CEST** (latem).
   - **Dlaczego taka rezerwa czasowa?**
     - Daje to minimum 1h15m (zimą) lub 2h15m (latem) marginesu po planowanym oknie publikacji NBP. Jeśli serwery NBP odnotują opóźnienie w wyliczeniu fixingu, potok i tak pobierze aktualne dane.
     - GitHub Actions uruchamia zadania harmonogramowe na maszynach współdzielonych. W godzinach szczytu start zadania może zostać opóźniony w kolejce o kilkanaście minut (a przy dużym obciążeniu platformy wyzwalacz `schedule` może zostać opóźniony jeszcze bardziej lub pominięty — GitHub nie gwarantuje ścisłego SLA dla `cron`). Wybrany bufor zwiększa szansę, że dane zostaną pobrane i opublikowane w tym samym dniu roboczym.
     - Filtr dni tygodnia `1-5` (poniedziałek–piątek) zapobiega niepotrzebnemu uruchamianiu maszyn w weekendy.

## 🛡️ Idempotentność i Obsługa Błędów

Trzy kluczowe wyzwania bezserwerowego potoku danych zostały zaadresowane w kodzie modułu [`src/etl.py`](file:///Users/nulestar/Documents/Chmura%20-%20Projekt/src/etl.py):

1. **Gwarancja Idempotentności:**
   - Odczyt istniejącego pliku CSV do mapy klucz-wartość, gdzie unikalnym kluczem jest data notowania `data` (`YYYY-MM-DD`).
   - Wprowadzenie nowych danych z API scala się z dotychczasową historią.
   - Całość jest sortowana chronologicznie, a dzienne stopy zwrotu przeliczane są dynamicznie względem poprzedniego notowania NBP.
   - **Brak pustych commitów:** Skrypt porównuje wygenerowaną zawartość CSV bajt po bajcie z plikiem na dysku. Jeżeli dane są identyczne (np. ponowne ręczne uruchomienie tego samego dnia), plik nie jest nadpisywany, a git nie wykonuje zbędnego zatwierdzenia.

2. **Obsługa Braku Danych (HTTP 404):**
   - API NBP zwraca kod odpowiedzi `404 Not Found`, jeśli dla wskazanego dnia lub zakresu nie ma notowań (np. święto w środku tygodnia).
   - Klient [`NBPClient`](file:///Users/nulestar/Documents/Chmura%20-%20Projekt/src/nbp_client.py) przechwytuje kod 404 i traktuje go jako prawidłowy stan pustej odpowiedzi (`[]`), nie powodując awarii potoku.

3. **Odporność na Błędy Sieciowe:**
   - W przypadku awarii sieci lub niedostępności API NBP (kody 5xx, timeout), potok rejestruje błąd w logach, zachowuje dotychczasowy stan plików CSV bez uszkodzenia bazy i generuje stronę na podstawie ostatnich dostępnych danych.

## 🔒 Zasada Najmniejszych Uprawnień

Workflow GitHub Actions został skonfigurowany zgodnie z zasadą najmniejszych uprawnień (*Least Privilege*):
```yaml
permissions:
  contents: write    # Wymagane wyłącznie do zatwierdzenia i wypchnięcia zmian w katalogu dane/
  pages: write       # Wymagane do wdrożenia statycznej strony na GitHub Pages
  id-token: write    # Wymagane do bezpiecznego uwierzytelnienia OIDC z GitHub Pages
  issues: write      # Wymagane do automatycznego zakładania zgłoszeń alertowych
```
Pozostałe uprawnienia (np. `actions: write`, `security-events: write`, dostęp do pull requestów) pozostają domyślnie zablokowane.

## 🚀 Zaimplementowane Rozszerzenia

W ramach projektu zrealizowano pełen pakiet rozszerzeń:

1. **🪙 Notowania Złota:** Pobieranie oficjalnej ceny 1 grama złota wyliczanego przez NBP (`/api/cenyzlota`) i archiwizacja w [`dane/ceny_zlota.csv`](file:///Users/nulestar/Documents/Chmura%20-%20Projekt/dane/ceny_zlota.csv).
2. **🚨 Automatyczne Zgłoszenia (GitHub Issues):** Skrypt [`src/alerts.py`](file:///Users/nulestar/Documents/Chmura%20-%20Projekt/src/alerts.py) analizuje dzienną zmienność. Jeśli zmiana kursu dowolnej waluty lub złota przekroczy **±1.00%**, w repozytorium automatycznie otwierane jest zgłoszenie (*Issue*) zawierające tabelę notowań i kierunek zmiany (z mechanizmem zapobiegania duplikatom).
3. **🧪 Testy Jednostkowe CI:** Zestaw 19 testów w katalogu [`tests/`](file:///Users/nulestar/Documents/Chmura%20-%20Projekt/tests/) weryfikujących poprawność matematyczną stóp zwrotu, idempotentność, brak duplikatów i obsługę błędów sieciowych — uruchamiany automatycznie przy każdym `push` i `pull_request` na macierzy wersji Pythona.
4. **📓 Notatnik Analityczny (Google Colab / Jupyter):** W katalogu [`docs/analiza_kursow.ipynb`](file:///Users/nulestar/Documents/Chmura%20-%20Projekt/docs/analiza_kursow.ipynb) przygotowano interaktywną analizę ekonometryczną czytającą pliki CSV bezpośrednio z repozytorium GitHub (statystyki opisowe, macierz korelacji walut ze złotem, histogram zmienności).
5. **📊 Historyczny Backfill:** Baza danych została zasilona danymi historycznymi za **ostatnie 6 miesięcy** (140 notowań NBP od `2026-05-14` do `2026-11-27`).
6. **🌐 Nowoczesny Dashboard:** Generowany do `public/index.html` z responsywnymi kartami, wektorowymi wykresami SVG (sparklines) oraz interaktywnym wykresem Chart.js.

## 💰 Odpowiedniki u Dostawców Chmurowych i Kosztorys

Jak wyglądałby identyczny potok danych wdrożony w komercyjnych chmurach publicznych (**Amazon Web Services** oraz **Microsoft Azure**)?

### 1. Architektura w Amazon Web Services (AWS)
- **Harmonogram:** **Amazon EventBridge Scheduler** z regułą CRON `cron(30 12 ? * MON-FRI *)`.
- **Obliczenia (Compute):** **AWS Lambda** (środowisko uruchomieniowe Python 3.12, 128 MB RAM, czas wykonania ~1.5 sekundy).
- **Składowanie danych (Storage):** Zasobnik **Amazon S3** (przechowywanie plików CSV oraz pliku `index.html`).
- **Publikacja WWW:** **Amazon CloudFront** (dystrybucja CDN z certyfikatem SSL z AWS Certificate Manager) wskazująca na zasobnik S3 jako *Origin*.
- **Powiadomienia (Alerty):** **Amazon SNS** (wysyłka SMS / e-mail przy zmianie >1%) lub wywołanie API GitHuba.

#### Kosztorys miesięczny w AWS (szacunek dla ~22 dni roboczych w miesiącu, bez opcjonalnych usług takich jak Route 53 czy CloudWatch Logs):

| Usługa AWS | Założenia kalkulacji | Cennik standardowy | Koszt w AWS Free Tier | Koszt po Free Tier |
|---|---|---|---|---|
| **EventBridge Scheduler** | 22 wywołania / miesiąc | \$1.00 / 1 000 000 wywołań | \$0.00 (14 mln gratis) | \$0.000022 |
| **AWS Lambda** | 22 wywołania $\times$ 1.5s = 33s, 128 MB RAM | \$0.0000166667 / GB-s + \$0.20 / 1M żądań | \$0.00 (1M żądań i 400 tys. GB-s gratis) | \$0.000073 |
| **Amazon S3** | Pojemność: < 2 MB, 22 operacje PUT, ~500 GET | \$0.023 / GB, \$0.005 / 1000 PUT, \$0.0004 / 1000 GET | \$0.00 (5 GB, 2 tys. PUT, 20 tys. GET gratis / 12 mies.) | \$0.000200 |
| **Amazon CloudFront** | Transfer: < 100 MB, ~500 żądań HTTPS / miesiąc | \$0.085 / GB + \$0.0100 / 10 000 żądań HTTPS | \$0.00 (1 TB i 10M żądań/mies. Always Free) | \$0.000500 |
| **Suma miesięczna:** | | | **\$0.00 / miesiąc** | **< \$0.01 / miesiąc** |

### 2. Architektura w Microsoft Azure
- **Harmonogram i Compute:** **Azure Functions** w planie *Consumption* z wyzwalaczem `TimerTrigger("0 30 12 * * 1-5")`.
- **Składowanie danych i Hosting:** **Azure Blob Storage** z włączoną funkcją kontenera `$web` (*Static website hosting*).
- **CDN (opcjonalnie):** **Azure Front Door** (uwaga: w przeciwieństwie do samego Blob Storage, Azure Front Door posiada stałą miesięczną opłatę podstawową od ~\$35/mies. w planie Standard).
- **Koszt miesięczny:** Bez Azure Front Door (samo Azure Functions Consumption + Blob Storage `$web`) koszt mieści się w darmowym limicie **1 000 000 wywołań funkcji/mies.** oraz kosztuje ułamek centa za kilka megabajtów w Storage (~**0.00 PLN**). Z włączonym Azure Front Door dochodzi stała opłata bazowa za profil CDN.

### 3. Porównanie z GitHub Actions
Rozwiązanie oparte o **GitHub Actions + GitHub Pages**:
- Dla repozytoriów publicznych jest **w 100% bezpłatne** (nielimitowane minuty dla standardowych runnerów).
- Posiada wbudowany system wersjonowania danych (każdy dzień to jednoznaczny punkt w historii gita).
- Nie wymaga podawania karty kredytowej ani zarządzania infrastrukturą chmurową (IAM, VPC, klucze dostępu).

## 💻 Instrukcja Uruchomienia Lokalnego

### 1. Klonowanie repozytorium i uruchomienie testów

```bash
git clone https://github.com/mateusz-vistula/praca-semestralna.git
cd praca-semestralna

# Uruchomienie pełnego pakietu testów jednostkowych (19 testów)
python3 -m unittest discover -s tests -v
```

### 2. Uruchomienie potoku ETL lokalnie

```bash
# Pobranie najnowszych notowań, przeliczenie stóp zwrotu i wygenerowanie dashboardu
PYTHONPATH=. python3 src/main.py
```

Po wykonaniu polecenia plik `public/index.html` można otworzyć w dowolnej przeglądarce internetowej.

### 3. Zasilenie bazy danymi historycznymi (Backfill)

```bash
# Pobranie np. 130 ostatnich notowań (ok. 6 miesięcy)
PYTHONPATH=. python3 scripts/backfill.py --count 130
```

**Autorzy:** Mateusz Abramek, Łukasz Charkot, Robert Tracz  
**Przedmiot:** Chmura obliczeniowa / Architektury bezserwerowe  
**Temat:** Temat 4 · Wykład 6 · Bezserwerowy potok danych: kursy walut NBP
