# gRPC-микросервисы: Recommendations и Marketplace

[![CI](https://github.com/sacha45454-png/grpc-microservices/actions/workflows/ci.yml/badge.svg)](https://github.com/sacha45454-png/grpc-microservices/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![gRPC](https://img.shields.io/badge/gRPC-Protobuf-244c5a)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688)

Два микросервиса на Python, связанные через **gRPC + Protobuf**:

- **Recommendations** — внутренний gRPC-сервис: по категории возвращает случайные книги из каталога.
- **Marketplace** — веб-приложение на FastAPI: снаружи отдаёт REST API, HTML-страницу и Swagger UI, а за рекомендациями ходит в Recommendations через асинхронный клиент `grpc.aio`.

## Архитектура

```text
Браузер / curl ──HTTP, REST, JSON──▶ Marketplace (FastAPI, :8000) ──gRPC, Protobuf──▶ Recommendations (:50051)
        Swagger UI /docs              один gRPC-канал на всё время работы        каталог книг
```

- Контракт описан в [`protos/recommendations.proto`](protos/recommendations.proto). Код стабов генерируется скриптом [`scripts/generate_proto.py`](scripts/generate_proto.py) локально и при сборке Docker-образов.
- gRPC-канал создаётся один раз в `lifespan` FastAPI и переиспользуется.
- Ошибки gRPC маппятся в HTTP: `INVALID_ARGUMENT` → `400`, недоступный Recommendations → `503`.
- Адрес Recommendations задаётся переменной окружения `RECOMMENDATIONS_HOST` (`localhost` локально, `recommendations` в Docker Compose).

## REST API Marketplace

| Метод | Путь | Описание |
|---|---|---|
| `GET` | `/` | HTML-страница «Mystery books you may like» |
| `GET` | `/api/v1/recommendations` | рекомендации в JSON: `user_id` (обязательный), `category` (`mystery`, `science_fiction`, `self_help`; по умолчанию `mystery`), `max_results` (1–10; по умолчанию 3) |
| `GET` | `/docs` | Swagger UI |
| `GET` | `/openapi.json` | схема OpenAPI |

## Стек

Python 3.10–3.13 · gRPC · Protobuf · FastAPI · Pydantic · `grpc.aio` · Docker Compose · pytest · GitHub Actions

## Быстрый старт: Docker Compose

```bash
git clone https://github.com/sacha45454-png/grpc-microservices.git
cd grpc-microservices
docker compose up --build -d
```

Marketplace доступен на <http://127.0.0.1:8000>, Swagger UI — <http://127.0.0.1:8000/docs>.

```bash
curl "http://127.0.0.1:8000/api/v1/recommendations?user_id=1&category=mystery&max_results=3"
```

Пример ответа (книги выбираются случайно из категории):

```json
[
  {"id": 3, "title": "The Hound of the Baskervilles"},
  {"id": 1, "title": "The Maltese Falcon"},
  {"id": 2, "title": "Murder on the Orient Express"}
]
```

Остановить сервисы: `docker compose down`.

## Локальный запуск и тесты

```bash
python -m pip install -r requirements-dev.txt
python scripts/generate_proto.py
python scripts/local_demo.py --with-pytest
```

`local_demo.py` поднимает оба сервиса, прогоняет модульные и интеграционные тесты, проверяет REST API, валидацию, HTML-страницу и сценарий деградации при недоступном Recommendations. CI запускает эти же проверки на Python 3.10, 3.11, 3.12 и 3.13.

## Структура

```text
protos/recommendations.proto   # gRPC-контракт
recommendations/               # gRPC-сервер и его тесты
marketplace/                   # FastAPI-приложение и интеграционные тесты
scripts/                       # генерация стабов и локальная демонстрация
docs/                          # отчёт, логи, скриншоты
compose.yaml                   # запуск обоих сервисов одной командой
```

## Материалы

- [Полный отчёт с логами и скриншотами](docs/REPORT.md)
- [Логи запусков](docs/logs)
- [Скриншоты](docs/screenshots)
