"""Demonstracja wielokrotnego wykonania operacji skladania zamowienia."""

from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "scripts" / "concurrency-demo.compose.yml"
REPORTS_DIR = ROOT / "scripts" / "reports"
SQL_MARKERS = ("SELECT", "INSERT", "UPDATE", "DELETE", "BEGIN", "COMMIT", "ROLLBACK")
REQUEST_COUNT = 10
ORDER = {
    "customer_name": "Concurrency demo",
    "items": [{"product_id": 1, "quantity": 1}],
}


def compose_command(docker: str, project_name: str, *args: str) -> list[str]:
    return [
        docker,
        "compose",
        "--project-name",
        project_name,
        "--project-directory",
        str(ROOT),
        "--file",
        str(COMPOSE_FILE),
        *args,
    ]


def run_compose(docker: str, project_name: str, *args: str) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(  # noqa: S603
        compose_command(docker, project_name, *args),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(f"docker compose {' '.join(args)} failed: {details}")
    return completed


def get_demo_base_url(docker: str, project_name: str) -> str:
    completed = run_compose(docker, project_name, "port", "api", "8000")
    address = completed.stdout.strip().splitlines()[-1]
    host, separator, port = address.rpartition(":")
    if not separator or host.strip("[]") not in {"127.0.0.1", "localhost"}:
        raise RuntimeError(f"Nieoczekiwany adres izolowanego API: {address!r}")
    try:
        port_number = int(port)
    except ValueError as error:
        raise RuntimeError(f"Niepoprawny port izolowanego API: {address!r}") from error
    if not 1 <= port_number <= 65535:
        raise RuntimeError(f"Niepoprawny port izolowanego API: {address!r}")
    return f"http://127.0.0.1:{port_number}"


def capture_api_logs(docker: str, project_name: str) -> str:
    completed = run_compose(docker, project_name, "logs", "--tail=500", "api")
    return completed.stdout + completed.stderr


def find_new_sql_lines(before: str, after: str) -> list[str]:
    before_lines = set(before.splitlines())
    return [
        line
        for line in after.splitlines()
        if line not in before_lines and any(marker in line.upper() for marker in SQL_MARKERS)
    ]


def get_json(base_url: str, path: str) -> tuple[object, object]:
    url = f"{base_url}{path}"
    request = urllib.request.Request(url, method="GET")  # noqa: S310
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        body = json.loads(response.read().decode("utf-8"))
        return body, response.headers


def wait_for_api(base_url: str) -> None:
    for _ in range(30):
        try:
            get_json(base_url, "/api/health")
            return
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            http.client.RemoteDisconnected,
            ConnectionResetError,
            ConnectionAbortedError,
        ):
            time.sleep(0.5)
    raise RuntimeError(f"API nie odpowiada pod {base_url}")


def post_order(
    base_url: str,
    idempotency_key: str,
) -> dict[str, object]:
    url = f"{base_url}/api/orders"
    data = json.dumps(ORDER).encode("utf-8")
    request = urllib.request.Request(  # noqa: S310
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Idempotency-Key": idempotency_key,
        },
    )

    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        status = response.status
        body = json.loads(response.read().decode("utf-8"))

    if not isinstance(body, dict):
        raise RuntimeError(f"Niepoprawna odpowiedź POST /api/orders: {body!r}")
    body["http_status"] = status
    return body


def main() -> None:
    docker = shutil.which("docker")
    if docker is None:
        raise SystemExit("Nie znaleziono Docker CLI; wymagany jest Docker z Compose.")

    project_name = f"bbqshop-concurrency-demo-{uuid.uuid4().hex[:8]}"
    print("Uruchamiam izolowaną bazę demonstracyjną (tmpfs)...")
    try:
        run_compose(docker, project_name, "up", "--build", "--detach", "api")
        run_demo(docker, project_name)
    except BaseException:
        cleanup = subprocess.run(  # noqa: S603
            compose_command(docker, project_name, "down", "--volumes", "--remove-orphans"),
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if cleanup.returncode != 0:
            print(
                f"Nie udało się posprzątać stacka demo: {cleanup.stderr or cleanup.stdout}",
                file=sys.stderr,
            )
        raise
    else:
        run_compose(docker, project_name, "down", "--volumes", "--remove-orphans")
        print("Tymczasowy stack i baza demonstracyjna zostały usunięte.")


def run_demo(docker: str, project_name: str) -> None:
    base_url = get_demo_base_url(docker, project_name)
    wait_for_api(base_url)

    modules, _ = get_json(base_url, "/api/modules")
    if not isinstance(modules, list):
        raise RuntimeError("Niepoprawna odpowiedź /api/modules")

    active = next(
        (
            module
            for module in modules
            if isinstance(module, dict) and module.get("name") == "concurrency"
        ),
        None,
    )
    actual_variant = active.get("variant") if active is not None else None
    if actual_variant not in {"vulnerable", "secure"}:
        raise RuntimeError(f"Nie można odczytać aktywnego wariantu concurrency: {actual_variant!r}")
    variant = str(actual_variant)

    idempotency_key = str(uuid.uuid4())

    logs_before = capture_api_logs(docker, project_name)
    responses: list[dict[str, object]] = []
    started = time.monotonic()

    with ThreadPoolExecutor(max_workers=REQUEST_COUNT) as executor:
        futures = [
            executor.submit(post_order, base_url, idempotency_key) for _ in range(REQUEST_COUNT)
        ]
        for future in as_completed(futures):
            responses.append(future.result())

    elapsed_ms = (time.monotonic() - started) * 1000
    logs_after = capture_api_logs(docker, project_name)
    sql_lines = find_new_sql_lines(logs_before, logs_after)

    order_ids = {response["order"]["id"] for response in responses}
    statuses = [response["http_status"] for response in responses]
    created_count = sum(response["created"] is True for response in responses)

    expected_unique = REQUEST_COUNT if variant == "vulnerable" else 1
    expected_statuses = (
        [201] * REQUEST_COUNT if variant == "vulnerable" else [201] + [200] * (REQUEST_COUNT - 1)
    )
    unique_count = len(order_ids)
    if (
        len(responses) != REQUEST_COUNT
        or unique_count != expected_unique
        or sorted(statuses) != sorted(expected_statuses)
        or created_count != expected_unique
    ):
        raise RuntimeError(
            f"Niespodziewany wynik wariantu {variant}: "
            f"odpowiedzi={len(responses)}/{REQUEST_COUNT}, "
            f"unikalne zamówienia={unique_count}/{expected_unique}, "
            f"nowe zamówienia={created_count}/{expected_unique}"
        )

    print(f"\nDemonstracja współbieżności - wariant {variant}")
    print(f"Liczba równoległych żądań: {REQUEST_COUNT}")
    print(f"Idempotency-Key: {idempotency_key}")
    print(f"Unikalne zamówienia: {unique_count}")
    print(f"Czas całej demonstracji: {elapsed_ms:.2f} ms")
    status_counts = {status: statuses.count(status) for status in sorted(set(statuses))}
    print(f"Kody HTTP: {status_counts}")
    print(f"Nowe zamówienia: {created_count}")
    print(f"ID zamówień: {', '.join(str(order_id) for order_id in sorted(order_ids))}")

    if variant == "vulnerable":
        print("Wynik: Wielokrotne wykonanie wykryte")
        print("Działanie: każdy równoległy request utworzył osobne zamówienie")
    else:
        print("Wynik: Wielokrotne wykonanie ograniczone")
        print("Działanie: jeden klucz idempotencji zwrócił jedno zamówienie")

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"concurrency-{variant}-{timestamp}.txt"

    report_lines = [
        "Demonstracja wielokrotnego wykonania operacji",
        f"Czas: {datetime.now().isoformat(timespec='seconds')}",
        f"Wariant: {variant}",
        f"Liczba równoległych żądań: {REQUEST_COUNT}",
        f"Idempotency-Key: {idempotency_key}",
        f"Unikalne zamówienia: {unique_count}",
        f"Oczekiwana liczba unikalnych zamówień: {expected_unique}",
        f"Czas całej demonstracji: {elapsed_ms:.2f} ms",
        f"Kody HTTP: {dict(sorted((status, statuses.count(status)) for status in set(statuses)))}",
        f"Nowe zamówienia: {created_count}",
        f"ID zamówień: {', '.join(str(order_id) for order_id in sorted(order_ids))}",
        "",
        "Logi SQL z wykonania:",
    ]
    if sql_lines:
        report_lines.extend(sql_lines)
    else:
        report_lines.append(
            "(Nie znaleziono nowych linii SQL. "
            "Sprawdź BBQ_DB_METRICS=true i konfigurację logowania SQL)"
        )

    report_path.write_text("\n".join(report_lines).rstrip() + "\n", encoding="utf-8")
    print(f"\nRaport zapisano: {report_path}")


if __name__ == "__main__":
    main()
