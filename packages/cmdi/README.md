# bbq-cmdi: Command Injection

Moduł demonstruje Command Injection w diagnostycznym endpoincie:

```text
GET /api/cmdi/ping?host=127.0.0.1
```

Wariant `vulnerable` dołącza `host` do polecenia wykonywanego przez shell.
Wariant `secure` dopuszcza adres IP lub nazwę hosta i uruchamia `ping`
argumentami procesu, bez shella.

Wybór wariantu w `.env`:

```dotenv
BBQ_MODULE_CMDI=vulnerable
```

Do lokalnej demonstracji użyj:

```powershell
pwsh ./scripts/scan-cmdi.ps1
```

Skaner wysyła nieszkodliwy znacznik `echo` i sprawdza, czy pojawia się
w odpowiedzi. Testy:

```powershell
uv run pytest packages/cmdi -v
```
