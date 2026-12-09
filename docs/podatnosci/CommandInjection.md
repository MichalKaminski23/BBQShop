# Command Injection

## Podatność

Endpoint `GET /api/cmdi/ping?host=...` uruchamia polecenie `ping`.
W wariancie `vulnerable` wartość `host` jest dołączana do polecenia
wykonywanego przez shell. Wariant `secure` waliduje host i uruchamia `ping`
bez shella.

## Demonstracja

Uruchamiaj test wyłącznie na lokalnym API. Ustaw w `.env`:

```dotenv
BBQ_MODULE_CMDI=vulnerable
```

Przeładuj API i uruchom skaner:

```powershell
docker compose up -d --force-recreate api
pwsh ./scripts/scan-cmdi.ps1
```

Skaner wysyła do `localhost` nieszkodliwy znacznik `echo`. W wariancie
`vulnerable` znacznik pojawi się w odpowiedzi i skaner zgłosi podatność.
Zmień wariant na `secure`, przeładuj API i uruchom skaner ponownie — wejście
z separatorem poleceń zostanie odrzucone.

## Weryfikacja

```powershell
uv run pytest packages/cmdi -v
```
