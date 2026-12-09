"""Demonstracja problemu N+1 dla aktualnie aktywnego wariantu."""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_URL = "http://localhost:8000"
ORDER_LIMIT = 10
REPORTS_DIR = ROOT / "scripts" / "reports"
SQL_MARKERS = ("SELECT", "INSERT", "UPDATE", "DELETE", "BEGIN", "COMMIT", "ROLLBACK")


def capture_api_logs() -> str:
    docker = shutil.which("docker")
    if docker is None:
        return ""

    completed = subprocess.run(  # noqa: S603
        [docker, "compose", "logs", "--tail=500", "api"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout + completed.stderr


def find_new_sql_lines(before: str, after: str) -> list[str]:
    before_lines = set(before.splitlines())
    return [
        line
        for line in after.splitlines()
        if line not in before_lines and any(marker in line.upper() for marker in SQL_MARKERS)
    ]


def get_json(path: str) -> tuple[object, object]:
    request = urllib.request.Request(f"{API_URL}{path}", method="GET")  # noqa: S310
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        body = json.loads(response.read().decode("utf-8"))
        return body, response.headers


def format_orders(orders: list[object], limit: int) -> list[str]:
    lines: list[str] = []
    for order in orders[:limit]:
        if not isinstance(order, dict):
            continue

        lines.append(
            f"- #{order.get('id')} | {order.get('customer_name')} "
            f"| utworzono: {order.get('created_at')}"
        )
        items = order.get("items")
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict):
                lines.append(
                    f"  - produkt #{item.get('product_id')}, "
                    f"ilość: {item.get('quantity')}, "
                    f"cena: {item.get('unit_price')}"
                )
    return lines


def main() -> None:
    modules, _ = get_json("/api/modules")
    if not isinstance(modules, list):
        raise RuntimeError("Niepoprawna odpowiedź /api/modules")

    active = next(
        (
            module
            for module in modules
            if isinstance(module, dict) and module.get("name") == "nplusone"
        ),
        None,
    )
    actual_variant = active.get("variant") if active is not None else None
    if actual_variant not in {"vulnerable", "secure"}:
        raise RuntimeError(f"Nie można odczytać aktywnego wariantu N+1: {actual_variant!r}")
    variant = str(actual_variant)

    logs_before = capture_api_logs()
    body, headers = get_json("/api/orders")
    logs_after = capture_api_logs()
    sql_lines = find_new_sql_lines(logs_before, logs_after)
    if not isinstance(body, list):
        raise RuntimeError("Endpoint /api/orders nie zwrócił listy")

    query_count_header = headers.get("X-SQL-Query-Count")
    query_time_header = headers.get("X-SQL-Query-Time-Ms")
    if query_count_header is None or query_time_header is None:
        raise RuntimeError("Brakuje nagłówków SQL. Ustaw BBQ_DB_METRICS=true i przeładuj API.")

    query_count = int(query_count_header)
    query_time = float(query_time_header)
    order_count = len(body)
    expected = order_count + 1 if variant == "vulnerable" else (2 if order_count else 1)

    print(f"\nDemonstracja N+1 - wariant {variant}")
    print(f"Liczba zamówień: {order_count}")
    print(f"Liczba zapytań SQL: {query_count}")
    print(f"Oczekiwana liczba: {expected}")
    print(f"Czas zapytań SQL: {query_time:.2f} ms")

    if query_count != expected:
        raise RuntimeError(f"Otrzymano {query_count} zapytań, oczekiwano {expected}")

    order_lines = format_orders(body, ORDER_LIMIT)
    print(f"\nPierwsze zamówienia (limit: {ORDER_LIMIT}):")
    for line in order_lines:
        print(line)

    if variant == "vulnerable":
        print("Wynik: PODATNOŚĆ WYKRYTA")
        print("Działanie: 1 zapytanie o zamówienia + osobne zapytanie dla każdego zamówienia")
    else:
        print("Wynik: PODATNOŚĆ NIEOBECNA")
        print("Działanie: selectinload pobiera pozycje w jednym dodatkowym zapytaniu")

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"nplusone-{variant}-{timestamp}.txt"

    report_lines = [
        "Demonstracja problemu N+1",
        f"Czas: {datetime.now().isoformat(timespec='seconds')}",
        f"Wariant: {variant}",
        f"Liczba zamówień: {order_count}",
        f"Liczba zapytań SQL: {query_count}",
        f"Oczekiwana liczba: {expected}",
        f"Czas zapytań SQL: {query_time:.2f} ms",
        "",
        "Logi SQL z wykonania:",
    ]
    if sql_lines:
        report_lines.extend(sql_lines)
    else:
        report_lines.append(
            "(Nie znaleziono nowych linii SQL. Sprawdź, czy BBQ_DB_METRICS=true "
            "i czy echo SQL jest włączone w konfiguracji Docker)"
        )

    report_lines.extend(["", "Zamówienia i pozycje:", *order_lines])

    report_path.write_text("\n".join(report_lines).rstrip() + "\n", encoding="utf-8")
    print(f"\nRaport zapisano: {report_path}")


if __name__ == "__main__":
    main()
