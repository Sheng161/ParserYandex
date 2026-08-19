# LeadMap Parser

Локальный Python-парсер компаний из Яндекс Карт и 2ГИС с интерфейсом на React.

Основной сценарий — поиск компаний одной категории, у которых нет собственного сайта, но есть номер телефона. Результаты сохраняются в SQLite и выгружаются в Excel. Для будущей CRM предусмотрен API с авторизацией через `X-API-Key`.

## Что уже входит в MVP

- React + TypeScript интерфейс;
- FastAPI backend;
- локальная SQLite-база;
- очередь заданий с паузой и продолжением;
- фильтры «нет сайта», «есть телефон», рейтинг, отзывы, email и соцсети;
- нормализация и удаление дублей по телефону или названию и адресу;
- Excel с листами компаний, параметров и статистики;
- отдельные Playwright-адаптеры Яндекс Карт и 2ГИС;
- рабочий браузерный режим по умолчанию и отдельный демонстрационный режим;
- CRM API с ключом `X-API-Key`;
- конфигурация для статического интерфейса и Python Functions на Vercel.

## Быстрый запуск

Требуется Python 3.11+ и Node.js 20+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium

cd frontend
pnpm install
pnpm build
cd ..

python launcher.py
```

При первом запуске `launcher.py` создаёт `.env` и секретный ключ для CRM. Файл `.env` исключён из Git.

Приложение откроется по адресу `http://127.0.0.1:8000`.

## Браузерный и демонстрационный режимы

По умолчанию включён полноценный локальный браузерный режим:

```dotenv
PARSER_DEMO_MODE=false
PARSER_HEADLESS=false
```

Кнопка «Открыть Chromium» в верхней панели запускает отдельный профиль парсера. В нём можно заранее открыть Яндекс Карты, войти в аккаунт и пройти ручное подтверждение. Перед запуском сбора это окно нужно закрыть: Chromium и автоматический сбор используют один постоянный профиль и не могут одновременно держать его открытым.

Чтобы временно вернуть тестовые компании без обращения к источникам:

```dotenv
PARSER_DEMO_MODE=true
```

Видимый браузер рекомендуется: если источник потребует ручное подтверждение, пользователь сможет увидеть страницу. Модуль не реализует обход капч или технических ограничений сайтов. Кнопка запуска Chromium работает только в локально запущенном приложении; веб-страница на Vercel не имеет права запускать программы на вашем компьютере.

## CRM API

Создать отдельный ключ:

```powershell
python launcher.py generate-api-key
```

Пример создания задания:

```http
POST /api/v1/jobs
X-API-Key: lp_live_your_key
Content-Type: application/json

{
  "source": "both",
  "city": "Москва",
  "category": "Рестораны",
  "limit": 500,
  "filters": {
    "no_site": true,
    "require_phone": true,
    "require_email": false,
    "require_social": false,
    "open_now": false,
    "min_rating": 4.0,
    "min_reviews": 10
  }
}
```

Основные методы:

```text
POST /api/v1/jobs
GET  /api/v1/jobs/{id}
GET  /api/v1/jobs/{id}/results
GET  /api/v1/jobs/{id}/export.xlsx
```

Интерактивная документация FastAPI доступна по адресу `/docs`.

## Структура

```text
frontend/                  React + TypeScript
backend/app/main.py        маршруты FastAPI
backend/app/parsers        браузерные адаптеры
backend/app/database.py    SQLite и дедупликация
backend/app/job_runner.py  выполнение и состояния заданий
backend/app/exporter.py    Excel
api/index.py               точка входа Vercel Python
launcher.py                локальный запуск и генерация ключа
```

## Vercel

Production: https://parser-yandex.vercel.app

Vercel используется для совместимой веб-оболочки и коротких Python API-запросов. Полный Playwright-парсинг выполняется локально, потому что serverless-среда не подходит для длительного браузерного процесса и постоянного профиля.

На Vercel автоматически включается демонстрационный режим, а SQLite и временные Excel-файлы размещаются в `/tmp` и не считаются постоянным хранилищем.

Для сборки используется закреплённый `pnpm 10` через Corepack. В проекте Vercel должна быть установлена несекретная переменная `ENABLE_EXPERIMENTAL_COREPACK=1`.
