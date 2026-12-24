# gRPC-микросервисы: Recommendations и Marketplace

**Автор:** Кожевников Александр Николаевич, GitHub: [sacha45454-png](https://github.com/sacha45454-png)  
**Дисциплина:** «Программирование», 5 семестр (ПРОГ-5)  

[![CI](https://github.com/sacha45454-png/grpc-microservices/actions/workflows/ci.yml/badge.svg)](https://github.com/sacha45454-png/grpc-microservices/actions/workflows/ci.yml)

Практическая работа **«ПРОГ-5: RPC. gRPC. Protobuf»** (дисциплина «Программирование», 5 семестр):
пример из колаба воспроизведён локально, а система из двух микросервисов оформлена как
готовый к развёртыванию репозиторий.

- **Recommendations** — внутренний gRPC-сервис на Python. По категории возвращает случайные книги из каталога.
- **Marketplace** — веб-приложение на FastAPI. Снаружи предоставляет REST API, HTML-страницу и Swagger UI,
  а за рекомендациями обращается к Recommendations по gRPC через асинхронный клиент `grpc.aio`.

## Архитектура

```text
Браузер / curl ──HTTP, REST, JSON──▶ Marketplace (FastAPI, :8000) ──gRPC, Protobuf──▶ Recommendations (:50051)
        Swagger UI /docs              один gRPC-канал на всё время работы        каталог книг по категориям
```

- Контракт описан в общем файле [`protos/recommendations.proto`](protos/recommendations.proto).
- Код из `.proto` генерируется в каждом сервисе отдельно: локально — скриптом
  [`scripts/generate_proto.py`](scripts/generate_proto.py), в Docker — во время сборки образа.
- Канал gRPC создаётся один раз при старте Marketplace (`lifespan`) и закрывается при остановке.
- Каждый вызов gRPC выполняется с дедлайном 2 с. Ошибки преобразуются в HTTP-коды:
  `INVALID_ARGUMENT` → `400`, недоступность Recommendations → `503`.
- Адрес Recommendations берётся из переменной окружения `RECOMMENDATIONS_HOST`:
  локально `localhost`, в Docker Compose — имя сервиса `recommendations`.

### REST API Marketplace

| Метод и путь | Назначение |
|---|---|
| `GET /` | HTML-страница «Mystery books you may like» с тремя случайными детективами |
| `GET /api/v1/recommendations` | Рекомендации в JSON. Параметры: `user_id` (обязательный), `category` (`mystery`, `science_fiction`, `self_help`; по умолчанию `mystery`), `max_results` (1–10; по умолчанию 3) |
| `GET /docs` | Swagger UI с документацией OpenAPI |
| `GET /openapi.json` | Схема OpenAPI |

## Структура репозитория

```text
grpc-microservices/
├── compose.yaml                         # Docker Compose: оба сервиса и общая сеть
├── .dockerignore                        # не копирует в образ кэш и сгенерированный код
├── protos/
│   └── recommendations.proto            # общий контракт Protobuf
├── recommendations/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── recommendations.py               # gRPC-сервер
│   └── test_recommendations.py          # модульные тесты и тесты через настоящий сервер
├── marketplace/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── marketplace.py                   # FastAPI + асинхронный gRPC-клиент
│   └── test_marketplace_integration.py  # интеграционные тесты
├── scripts/
│   ├── generate_proto.py                # генерация кода из .proto для обоих сервисов
│   └── local_demo.py                    # локальный запуск и сквозная демонстрация без Docker
├── requirements-dev.txt                 # зависимости для локального запуска и тестов
├── docs/
│   ├── logs/                            # реальные логи запуска, тестов и проверки Compose
│   └── screenshots/                     # скриншоты работающего сервиса
└── .github/workflows/ci.yml             # CI: Python 3.10–3.13
```

## Развёртывание через Docker Compose

Требования: Docker Engine 20.10+ с плагином Docker Compose v2. Команды выполняются из корня
репозитория:

```bash
docker compose up --build -d          # собрать образы и запустить в фоне
docker compose ps                     # состояние сервисов
docker compose logs -f marketplace    # логи (Ctrl+C — выйти)

# тесты внутри контейнеров
docker compose exec recommendations pytest -q
docker compose exec marketplace pytest -q test_marketplace_integration.py

docker compose down                   # остановить и удалить контейнеры и сеть
```

Что происходит при запуске:

1. Оба образа собираются из контекста `.` (корень репозитория), чтобы в образ попал общий каталог `protos/`.
2. В `recommendations/Dockerfile` и `marketplace/Dockerfile` сначала копируется `requirements.txt` и ставятся
   зависимости, затем исходники, после чего `grpc_tools.protoc` генерирует `recommendations_pb2*.py` из контракта.
   Благодаря такому порядку слоёв изменение кода не приводит к переустановке зависимостей.
3. `.dockerignore` исключает локально сгенерированные `*_pb2*.py`, `__pycache__` и `.pytest_cache`,
   поэтому в образе код всегда генерируется заново из `.proto`.
4. Compose автоматически создаёт общую сеть: Marketplace обращается к Recommendations по DNS-имени
   `recommendations` (переменная `RECOMMENDATIONS_HOST=recommendations`).
5. Порт Recommendations наружу не публикуется — это внутренний сервис. Наружу опубликован только
   Marketplace: `127.0.0.1:8000:8000`.

Проверка после запуска:

```bash
curl "http://127.0.0.1:8000/api/v1/recommendations?user_id=1&category=science_fiction&max_results=2"
curl "http://127.0.0.1:8000/api/v1/recommendations?user_id=1&max_results=50"   # 422 — валидация FastAPI
curl "http://127.0.0.1:8000/"                                                    # HTML-страница
```

Swagger UI: <http://127.0.0.1:8000/docs>.

### Запуск контейнеров вручную (без Compose)

```bash
docker build -f recommendations/Dockerfile -t recommendations .
docker build -f marketplace/Dockerfile -t marketplace .

docker network create microservices
docker run -d --rm --network microservices --name recommendations recommendations
docker run -d --rm --network microservices --name marketplace \
    -e RECOMMENDATIONS_HOST=recommendations \
    -p 127.0.0.1:8000:8000 marketplace

curl "http://127.0.0.1:8000/api/v1/recommendations?user_id=1"

docker stop marketplace recommendations
docker network rm microservices
```

### Проверка конфигурации Compose

Полный вывод `docker compose config` сохранён в [`docs/logs/compose-config.log`](docs/logs/compose-config.log).
Команда завершилась с кодом 0; официальный Docker Compose v5.8.1 разобрал файл так:

```text
$ docker compose version
Docker Compose version v5.8.1

$ docker compose config --services
recommendations
marketplace

$ docker compose config --images
recommendations
marketplace
```

## Локальный запуск без Docker (адаптация под Windows / Linux / macOS)

В колабе ноутбук использует `%pip`, `%%writefile` и `!`-команды. Для локального запуска они заменены
обычными командами терминала и скриптами из `scripts/`; код сервисов, контракт и Docker-файлы
оставлены такими же, как в примере.

### 1. Виртуальное окружение и зависимости

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

### 2. Генерация кода из Protobuf

```bash
python scripts/generate_proto.py
```

Скрипт выполняет для каждого из каталогов `recommendations/` и `marketplace/` ту же команду, что и в ноутбуке:

```bash
python -m grpc_tools.protoc -I ../protos --python_out=. --pyi_out=. \
    --grpc_python_out=. ../protos/recommendations.proto
```

### 3. Запуск сервисов

В двух терминалах (из корня репозитория, с активированным `.venv`):

```powershell
# Терминал 1 — Recommendations (gRPC, порт 50051)
cd recommendations
python recommendations.py
# Recommendations service listening on 50051
```

```powershell
# Терминал 2 — Marketplace (FastAPI/uvicorn, порт 8000)
$env:RECOMMENDATIONS_HOST = "localhost"   # Linux/macOS: export RECOMMENDATIONS_HOST=localhost
cd marketplace
python -m uvicorn marketplace:app --host 127.0.0.1 --port 8000
```

Либо одной командой — скрипт сам запустит оба процесса, дождётся готовности, проверит API,
валидацию, HTML-страницу, отказ 503 и восстановление после перезапуска Recommendations:

```bash
python scripts/local_demo.py --with-pytest --log-dir docs/logs
```

### 4. Тесты

```bash
cd recommendations
python -m pytest -q
```

Интеграционные тесты запускаются при работающих сервисах:

```bash
cd marketplace
python -m pytest -q test_marketplace_integration.py
```

## Демонстрация развёртывания и работы сервиса

Ниже — реальные выводы, полученные при локальном запуске на Windows с Python 3.13.5
(`grpcio 1.86.1`, `protobuf 7.37.1`, `fastapi 0.168.3`, `uvicorn 0.58.0`, `pytest 9.2.0`).
Полные логи лежат в [`docs/logs/`](docs/logs).

> **Примечание о среде.** В среде, где готовился отчёт, не установлены Docker Desktop и WSL,
> поэтому контейнерный запуск не выполнялся. Конфигурация Compose проверена официальным
> Docker Compose v5.8.1 (`docker compose config`, код возврата 0, см. выше), а работа сервисов
> и все сценарии продемонстрированы локальным запуском тех же самых кода и контракта Protobuf.
> На машине с Docker достаточно выполнить команды из раздела «Развёртывание через Docker Compose».

### 1. Генерация кода из контракта

```text
$ python scripts/generate_proto.py
recommendations -> recommendations_pb2.py, recommendations_pb2.pyi, recommendations_pb2_grpc.py
marketplace -> recommendations_pb2.py, recommendations_pb2.pyi, recommendations_pb2_grpc.py
```

### 2. Запуск сервисов и логи

`docs/logs/recommendations.log`:

```text
Recommendations service listening on 50051
```

`docs/logs/marketplace.log` (реальный лог локального запуска; PID и порты клиентов зависят от запуска):

```text
INFO:     Started server process [12660]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     127.0.0.1:62156 - "GET /openapi.json HTTP/1.1" 200 OK
INFO:     127.0.0.1:62157 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:62159 - "GET /api/v1/recommendations?user_id=1&category=science_fiction&max_results=2 HTTP/1.1" 200 OK
INFO:     127.0.0.1:62160 - "GET /api/v1/recommendations?user_id=1&category=science_fiction&max_results=2 HTTP/1.1" 200 OK
INFO:     127.0.0.1:62161 - "GET /api/v1/recommendations?user_id=1&max_results=50 HTTP/1.1" 422 Unprocessable Content
INFO:     127.0.0.1:62162 - "GET / HTTP/1.1" 200 OK
INFO:     127.0.0.1:62163 - "GET /api/v1/recommendations?user_id=1 HTTP/1.1" 503 Service Unavailable
INFO:     127.0.0.1:62168 - "GET /api/v1/recommendations?user_id=1&category=mystery&max_results=2 HTTP/1.1" 200 OK
```

### 3. Модульные тесты Recommendations

```text
$ cd recommendations && python -m pytest -q
.....                                                                    [100%]
5 passed in 0.21s
```

Проверяются: возврат запрошенного числа книг, ограничение размером каталога и коды ошибок
`INVALID_ARGUMENT` / `NOT_FOUND` через настоящий gRPC-сервер на свободном порту.

### 4. Интеграционные тесты Marketplace

Выполнены при запущенных Recommendations и Marketplace (фрагмент `docs/logs/local_demo.log`):

```text
=== 3. Интеграционные тесты Marketplace ===
..                                                                       [100%]
2 passed in 0.11s
```

### 5. REST API: рекомендации (REST → gRPC)

```text
=== 4. REST API: рекомендации (REST -> gRPC) ===
GET /api/v1/recommendations?user_id=1&category=science_fiction&max_results=2 -> 200
[
  {
    "id": 7,
    "title": "Dune"
  },
  {
    "id": 6,
    "title": "Ender's Game"
  }
]
```

Состав и порядок книг случайны (`random.sample`), поэтому в другом запуске ответ может отличаться.
Например, ответ из браузера во время подготовки скриншота:

![Ответ REST API в браузере](docs/screenshots/api-recommendations.png)

Swagger UI приложения:

![Swagger UI Marketplace](docs/screenshots/swagger.png)

### 6. Валидация параметров FastAPI

`max_results=50` выходит за допустимый диапазон `1..10` — FastAPI возвращает `422`:

```text
=== 5. Валидация FastAPI: max_results вне диапазона ===
GET /api/v1/recommendations?user_id=1&max_results=50 -> 422: Input should be less than or equal to 10
```

![Ответ 422 в браузере](docs/screenshots/api-validation-422.png)

### 7. HTML-страница

```text
=== 6. HTML-страница ===
GET / -> 200, title present: True, <li> count: 3
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Online Books For You</title>
  </head>
  <body>
    <h1>Mystery books you may like</h1>
    <ul>
      <li>The Hound of the Baskervilles</li>
      <li>The Maltese Falcon</li>
      <li>The Name of the Rose</li>
    </ul>
  </body>
</html>
```

![Главная страница Marketplace](docs/screenshots/home.png)

### 8. Отказоустойчивость: Recommendations недоступен

Останавливаем Recommendations и снова обращаемся к Marketplace — приложение не падает и возвращает `503`:

```text
=== 7. Отказоустойчивость: останавливаем Recommendations ===
GET /api/v1/recommendations?user_id=1 -> 503
{"detail": "Recommendations service is unavailable"}
```

### 9. Автоматическое восстановление после перезапуска Recommendations

Запускаем Recommendations снова. Канал gRPC переподключается сам, без перезапуска Marketplace:

```text
=== 8. Восстановление: перезапускаем Recommendations ===
GET /api/v1/recommendations?user_id=1&category=mystery&max_results=2 -> 200
[
  {
    "id": 3,
    "title": "The Hound of the Baskervilles"
  },
  {
    "id": 2,
    "title": "Murder on the Orient Express"
  }
]

Демонстрация завершена успешно.
```

Полный протокол демонстрации: [`docs/logs/local_demo.log`](docs/logs/local_demo.log).
Лог Recommendations после перезапуска: [`docs/logs/recommendations-restart.log`](docs/logs/recommendations-restart.log).

## Непрерывная интеграция (CI)

Workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) запускается на каждый push и pull request.
Для Python 3.10, 3.11, 3.12 и 3.13 он:

1. устанавливает зависимости из `requirements-dev.txt`;
2. генерирует код из `protos/recommendations.proto` скриптом `scripts/generate_proto.py`;
3. запускает модульные тесты Recommendations;
4. запускает `scripts/local_demo.py --with-pytest`: поднимает оба сервиса, прогоняет интеграционные
   тесты Marketplace и проверяет сценарии API, 422, 503 и восстановления.

## Соответствие заданию

- Пример из колаба изучен и воспроизведён локально; код микросервисов, `.proto`, тесты, `Dockerfile`,
  `.dockerignore` и `compose.yaml` соответствуют шагам части 6 ноутбука.
- В репозитории есть все компоненты для развёртывания: контракт Protobuf, оба сервиса,
  `Dockerfile` для каждого, `compose.yaml` и инструкции по ручному запуску контейнеров.
- Отчёт с процессом развёртывания и демонстрацией работы сервиса оформлен в этом файле `README.md`
  (Markdown), с реальными логами и скриншотами в `docs/`.
- Команды настройки среды адаптированы под локальный запуск: добавлены `scripts/generate_proto.py`
  и `scripts/local_demo.py`, инструкции для Windows PowerShell и Linux/macOS.
