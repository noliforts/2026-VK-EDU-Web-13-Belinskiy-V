# Qurilka — форум вопросов и ответов

Учебный проект VK Education (Web): форум вопросов и ответов на Django с PostgreSQL, Redis/Celery, Centrifugo, MailDev и полнотекстовым поиском.

## Как запустить

### Через Docker Compose (рекомендуется)

Вся инфраструктура (`nginx`, `web` на Gunicorn, `wsgi_test`, `db`, `redis`, `centrifugo`, `maildev`, `celery`, `celerybeat`) поднимается одной командой:

```bash
cp .env.docker.example .env.docker
docker compose up --build
```

После запуска:
- сайт (через Nginx, со статикой, медиа и `proxy_cache`): `http://localhost/` (админка — `http://localhost/admin/`, тестовый статический файл — `http://localhost/sample.html`)
- голый Gunicorn (`web`, без раздачи статики): `http://127.0.0.1:8000/` (используется Nginx'ом как `upstream`)
- учебный WSGI-скрипт (`wsgi_app.py`, GET/POST без Django): `http://localhost:8081/`
- веб-почта MailDev (входящие уведомления): `http://127.0.0.1:1080/`
- Centrifugo WebSocket: `ws://localhost:8010/connection/websocket`
- результаты замеров `ab` (Nginx vs Gunicorn и `proxy_cache`): `BENCHMARK.md`

Наполнение базы тестовыми данными и создание суперпользователя внутри контейнера:

```bash
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py fill_db 100
```

### Локально (venv + инфраструктура в Docker)

Нужен Python 3.12+. Для локальной отладки удобно поднять БД и сервисы в Docker, а Django/Celery запускать из `venv`:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env.local
docker compose up -d db redis centrifugo maildev
python manage.py migrate
python manage.py runserver
```

В соседних терминалах (при необходимости):

```bash
celery -A application worker -l info
celery -A application beat -l info
```

## Структура

```
application/     настройки проекта (settings.py, urls.py, celery.py)
core/            авторизация, профиль, модели пользователей, кеш сайдбара
questions/       вопросы, ответы, теги, лайки, формы, AJAX, Celery-таски, поиск
templates/       общий base.html и подшаблоны (includes/)
static/          сюда collectstatic собирает статику (в git не хранится)
media/           загруженные пользователями файлы (в git не хранится)
```

## Основные маршруты

| URL | Имя маршрута | Назначение |
|---|---|---|
| `/` | `index` | новые вопросы |
| `/hot/` | `hot` | лучшие вопросы по рейтингу |
| `/tag/<тег>/` | `tag` | вопросы по тегу |
| `/search/?q=...` | `search` | полнотекстовый поиск |
| `/api/search/?q=...` | `search_suggestions` | подсказки поиска (JSON) |
| `/question/<id>/` | `question` | страница вопроса с ответами и real-time (Centrifugo) |
| `/ask/` | `ask` | создание вопроса |
| `/login/` | `login` | вход (`?next=`) |
| `/logout/` | `logout` | выход |
| `/signup/` | `signup` | регистрация |
| `/profile/` | `profile` | настройки профиля и загрузка аватара |
| `/rules/` | `rules` | правила |
| `/help/` | `help` | помощь |
