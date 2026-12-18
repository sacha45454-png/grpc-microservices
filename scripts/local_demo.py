#!/usr/bin/env python3
"""Локальная демонстрация работы микросервисов без Docker.

Запускает Recommendations (gRPC) и Marketplace (FastAPI/uvicorn), проверяет REST API,
валидацию, HTML-страницу, ответ 503 при недоступном Recommendations и автоматическое
восстановление после его перезапуска.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import grpc
import requests

ROOT = Path(__file__).resolve().parent.parent
RECOMMENDATIONS_DIR = ROOT / "recommendations"
MARKETPLACE_DIR = ROOT / "marketplace"

RECOMMENDATIONS_HOST = "localhost"
RECOMMENDATIONS_PORT = 50051
MARKETPLACE_HOST = "127.0.0.1"
MARKETPLACE_PORT = 8000
BASE_URL = f"http://{MARKETPLACE_HOST}:{MARKETPLACE_PORT}"


def log(message: str = "") -> None:
    print(message, flush=True)


def section(title: str) -> None:
    log(f"\n=== {title} ===")


def start_process(
    command: list[str], cwd: Path, env: dict[str, str], log_path: Path
) -> tuple[subprocess.Popen, object]:
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    return process, log_file


def stop_process(handle: tuple[subprocess.Popen, object] | None) -> None:
    if handle is None:
        return
    process, log_file = handle
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
    if not log_file.closed:  # type: ignore[union-attr]
        log_file.close()  # type: ignore[union-attr]


def start_recommendations(log_path: Path) -> tuple[subprocess.Popen, object]:
    env = {**os.environ, "PORT": str(RECOMMENDATIONS_PORT), "PYTHONUNBUFFERED": "1"}
    return start_process(
        [sys.executable, "recommendations.py"], RECOMMENDATIONS_DIR, env, log_path
    )


def start_marketplace(log_path: Path) -> tuple[subprocess.Popen, object]:
    env = {
        **os.environ,
        "RECOMMENDATIONS_HOST": RECOMMENDATIONS_HOST,
        "RECOMMENDATIONS_PORT": str(RECOMMENDATIONS_PORT),
        "PYTHONUNBUFFERED": "1",
    }
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "marketplace:app",
        "--host",
        MARKETPLACE_HOST,
        "--port",
        str(MARKETPLACE_PORT),
    ]
    return start_process(command, MARKETPLACE_DIR, env, log_path)


def wait_for_grpc(host: str, port: int, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with grpc.insecure_channel(f"{host}:{port}") as channel:
            try:
                grpc.channel_ready_future(channel).result(timeout=0.5)
                return
            except grpc.FutureTimeoutError:
                time.sleep(0.2)
    raise TimeoutError(f"gRPC {host}:{port} does not respond within {timeout} s")


def wait_for_http(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            requests.get(url, timeout=1)
            return
        except requests.RequestException:
            time.sleep(0.2)
    raise TimeoutError(f"{url} does not respond within {timeout} s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--log-dir",
        default=None,
        help="Каталог для логов сервисов (по умолчанию .demo-logs в корне репозитория)",
    )
    parser.add_argument(
        "--with-pytest",
        action="store_true",
        help="Запустить интеграционные тесты Marketplace, пока сервисы запущены",
    )
    args = parser.parse_args()

    log_dir = Path(args.log_dir) if args.log_dir else ROOT / ".demo-logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    generated = [
        RECOMMENDATIONS_DIR / "recommendations_pb2.py",
        RECOMMENDATIONS_DIR / "recommendations_pb2_grpc.py",
        MARKETPLACE_DIR / "recommendations_pb2.py",
        MARKETPLACE_DIR / "recommendations_pb2_grpc.py",
    ]
    if not all(path.exists() for path in generated):
        log("Код из .proto ещё не сгенерирован. Выполните: python scripts/generate_proto.py")
        return 2

    recommendations: tuple[subprocess.Popen, object] | None = None
    marketplace: tuple[subprocess.Popen, object] | None = None
    try:
        section("1. Запуск Recommendations (gRPC, порт 50051)")
        recommendations = start_recommendations(log_dir / "recommendations.log")
        wait_for_grpc(RECOMMENDATIONS_HOST, RECOMMENDATIONS_PORT)
        log(f"Recommendations готов: {RECOMMENDATIONS_HOST}:{RECOMMENDATIONS_PORT}")

        section("2. Запуск Marketplace (FastAPI/uvicorn, порт 8000)")
        marketplace = start_marketplace(log_dir / "marketplace.log")
        wait_for_http(f"{BASE_URL}/openapi.json")
        log(f"Marketplace готов: {BASE_URL} (Swagger UI: {BASE_URL}/docs)")

        if args.with_pytest:
            section("3. Интеграционные тесты Marketplace")
            env = {**os.environ, "MARKETPLACE_URL": BASE_URL}
            completed = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "test_marketplace_integration.py"],
                cwd=MARKETPLACE_DIR,
                env=env,
            )
            if completed.returncode != 0:
                return completed.returncode

        section("4. REST API: рекомендации (REST -> gRPC)")
        response = requests.get(
            f"{BASE_URL}/api/v1/recommendations",
            params={"user_id": 1, "category": "science_fiction", "max_results": 2},
            timeout=10,
        )
        log(
            "GET /api/v1/recommendations?user_id=1&category=science_fiction&max_results=2"
            f" -> {response.status_code}"
        )
        log(json.dumps(response.json(), ensure_ascii=False, indent=2))
        if response.status_code != 200 or len(response.json()) != 2:
            raise AssertionError("Unexpected API response")

        section("5. Валидация FastAPI: max_results вне диапазона")
        bad = requests.get(
            f"{BASE_URL}/api/v1/recommendations",
            params={"user_id": 1, "max_results": 50},
            timeout=10,
        )
        log(
            "GET /api/v1/recommendations?user_id=1&max_results=50"
            f" -> {bad.status_code}: {bad.json()['detail'][0]['msg']}"
        )
        if bad.status_code != 422:
            raise AssertionError("Expected 422 for max_results=50")

        section("6. HTML-страница")
        home = requests.get(f"{BASE_URL}/", timeout=10)
        has_title = "<title>Online Books For You</title>" in home.text
        log(
            f"GET / -> {home.status_code}, title present: {has_title},"
            f" <li> count: {home.text.count('<li>')}"
        )
        log(home.text.strip())
        if home.status_code != 200 or not has_title or home.text.count("<li>") != 3:
            raise AssertionError("Unexpected homepage response")

        section("7. Отказоустойчивость: останавливаем Recommendations")
        stop_process(recommendations)
        recommendations = None
        response = requests.get(
            f"{BASE_URL}/api/v1/recommendations",
            params={"user_id": 1},
            timeout=10,
        )
        log(f"GET /api/v1/recommendations?user_id=1 -> {response.status_code}")
        log(json.dumps(response.json(), ensure_ascii=False))
        if response.status_code != 503:
            raise AssertionError("Expected 503 when Recommendations is down")

        section("8. Восстановление: перезапускаем Recommendations")
        recommendations = start_recommendations(log_dir / "recommendations-restart.log")
        wait_for_grpc(RECOMMENDATIONS_HOST, RECOMMENDATIONS_PORT)
        deadline = time.monotonic() + 20.0
        recovered = None
        while time.monotonic() < deadline:
            candidate = requests.get(
                f"{BASE_URL}/api/v1/recommendations",
                params={"user_id": 1, "category": "mystery", "max_results": 2},
                timeout=10,
            )
            if candidate.status_code == 200:
                recovered = candidate
                break
            time.sleep(0.5)
        if recovered is None:
            raise AssertionError("Marketplace did not reconnect to Recommendations in time")
        log(
            "GET /api/v1/recommendations?user_id=1&category=mystery&max_results=2"
            f" -> {recovered.status_code}"
        )
        log(json.dumps(recovered.json(), ensure_ascii=False, indent=2))
        log("\nДемонстрация завершена успешно.")
        return 0
    finally:
        stop_process(marketplace)
        stop_process(recommendations)


if __name__ == "__main__":
    raise SystemExit(main())
