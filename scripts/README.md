# scripts

Skrypty pomocnicze do demonstracji i weryfikacji podatności BBQShop.

## Detektory (skan działającej aplikacji)

Odpytują **aktualnie uruchomione API**. Jeśli moduł jest w trybie `vulnerable`,
skrypt zgłasza znalezisko; na `secure` nic nie wykrywa. Detektory poza FDLEAK są
nieniszczące (tylko odczyt / próba logowania). `scan-fdleak.ps1` wykonuje
ograniczone żądania, które w wariancie podatnym pozostawiają deskryptory otwarte;
wolno go uruchamiać wyłącznie na lokalnym API. Każdy skrypt działa samodzielnie.

| Skrypt | Podatność | Endpoint |
|---|---|---|
| `scan-nosqli.ps1` | NoSQL Injection | `POST /api/login` (operator `{"$ne": null}`) |
| `scan-sqli.ps1`   | SQL Injection   | `GET /api/products/search` (UNION z `admin_secrets`) |
| `scan-fileio.ps1` | Arbitrary File Read | `GET /api/storage` (`../secret.txt`) |
| `scan-fdleak.ps1` | FDLEAK | `GET /api/fdleak/{file,socket}` (wzrost `outstanding_count`) |
| `scan-cmdi.ps1` | Command Injection | `GET /api/cmdi/ping` (lokalny znacznik `echo`) |
| `scan-path-traversal.ps1` | Path Traversal | `GET /api/files` (`../schemas.py`) |
| `race_detector.py` | Race Condition | `POST /api/race/coupons/redeem` |

Kod wyjścia każdego: `1` = wykryto, `0` = czysto, `2` = API nie odpowiada lub wynik jest niejednoznaczny.

Wspólne funkcje HTTP są w `_scan-common.ps1` (dot-source, nie uruchamiać bezpośrednio).

## Runner

`scan-all.ps1` — odpala **wszystkie** `scan-*.ps1` z tego folderu i wypisuje zbiorcze
podsumowanie. Kod wyjścia: `1` = wykryto przynajmniej jedną, `0` = czysto,
`2` = API down lub przynajmniej jeden detektor nie mógł rozstrzygnąć wyniku.

```powershell
# wszystkie naraz:
pwsh ./scripts/scan-all.ps1

# pojedyncza podatność:
pwsh ./scripts/scan-nosqli.ps1
pwsh ./scripts/scan-fdleak.ps1

# pojedynczy typ zasobu; maksymalnie 3 na żądanie:
pwsh ./scripts/scan-fdleak.ps1 -ResourceType file -Count 2

# inny adres API:
pwsh ./scripts/scan-all.ps1 -BaseUrl http://localhost:8000
```

Wymaganie: działający stack (`docker compose up -d`, API na `localhost:8000`).
Skan FDLEAK przyjmuje wyłącznie `localhost` lub adres IP loopback. W wariancie
podatnym pozostawia zasoby otwarte w procesie API, dlatego po skanie uruchom
`docker compose restart api`.
