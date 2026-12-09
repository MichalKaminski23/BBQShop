# Path Traversal

## Podatność

Endpoint `GET /api/files?path=...` odczytuje plik z katalogu `public`.
Wariant `vulnerable` nie sprawdza, czy podana ścieżka pozostaje w tym
katalogu, więc sekwencja `..` pozwala odczytać plik spoza niego. Wariant
`secure` normalizuje ścieżkę i odrzuca wyjście poza katalog.

## Demonstracja

Uruchamiaj test wyłącznie na lokalnym API. Ustaw w `.env`:

```dotenv
BBQ_MODULE_PATH_TRAVERSAL=vulnerable
```

Przeładuj API i uruchom skaner:

```powershell
docker compose up -d --force-recreate api
pwsh ./scripts/scan-path-traversal.ps1
```

Skaner próbuje odczytać `../schemas.py` i sprawdza, czy odpowiedź zawiera
znany symbol `FileOut`. W wariancie podatnym odczyt się powiedzie. Po zmianie
na `secure` i ponownym przeładowaniu API ta sama próba zostanie odrzucona;
zwykły plik, np. `grill.svg`, nadal jest dostępny.

## Weryfikacja

```powershell
uv run pytest packages/path_traversal -v
```
