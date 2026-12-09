# scripts

## Dema N+1 i concurrency

```powershell
uv run python scripts/nplusone_demo.py
uv run python scripts/concurrency_demo.py
```

N+1 wymaga działającego API i `BBQ_DB_METRICS=true`; wykonuje tylko odczyt.
Concurrency używa tymczasowej bazy Docker i usuwa ją po zakończeniu. Wariant
ustawiasz w `.env`. Raporty trafiają do `scripts/reports/`.

## Skanery

Skanery sprawdzają działające lokalne API (`localhost:8000`). Wariant
`vulnerable` pokazuje podatność, a `secure` — jej brak. Zmianę wariantu
ustawiasz w `.env` i przeładowujesz API (docker compose up --build api -d).

```powershell
pwsh ./scripts/scan-all.ps1
pwsh ./scripts/scan-nosqli.ps1
pwsh ./scripts/scan-sqli.ps1
pwsh ./scripts/scan-fileio.ps1
pwsh ./scripts/scan-fdleak.ps1
pwsh ./scripts/scan-cmdi.ps1
pwsh ./scripts/scan-path-traversal.ps1
uv run python scripts/race_detector.py
```

`scan-all.ps1` uruchamia skrypty `scan-*.ps1`, nie dema ani `race_detector.py`.
Detektor race resetuje kupon `GRILL10`; skan FDLEAK pozostawia otwarte
deskryptory, więc po nim zrestartuj API. `_scan-common.ps1` jest helperem.

Kod wyjścia skanów: `1` = wykryto podatność, `0` = czysto,
`2` = błąd lub wynik niejednoznaczny.
