# Мини-CRM для WhatsApp-бота: PostgreSQL + SQLAlchemy + Alembic

## Структура

```
crm/
├── docker-compose.yml        # PostgreSQL в Docker
├── .env.example              # скопируй в .env и впиши пароль
├── requirements.txt
├── alembic.ini
├── migrations/
│   ├── env.py
│   ├── sql/0001_init.sql     # таблицы, индексы, триггеры
│   └── versions/0001_init.py # миграция №1
├── app/
│   ├── db.py                 # подключение и транзакции
│   ├── models.py             # таблицы как Python-классы
│   ├── phone.py              # телефон -> +77011234567
│   └── crm.py                # логика: клиенты, сообщения, сделки
├── example_bot.py            # как встроить в твоего бота
├── seed.sql                  # тестовые данные
└── load_test.sql             # 1 млн сообщений для проверки скорости
```

## 1. Запуск (Windows, терминал в VS Code)

```bash
copy .env.example .env          # впиши пароль в ДВУХ местах
docker compose up -d            # поднять Postgres
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head            # создать таблицы миграцией
docker exec -i crm_db psql -U crm_user -d crm < seed.sql   # тестовые данные (по желанию)
python example_bot.py           # проверка
```

`python example_bot.py` должен напечатать ответ, а потом `None`. Второй раз пришло то же сообщение, и бот не ответил повторно.

## 2. Встроить в своего бота

1. Скопируй папку `app/` в проект бота, добавь `DATABASE_URL` в его `.env`.
2. В месте, где бот получает сообщение, вызывай `handle_message(phone, text, message_id, name)` из `example_bot.py`.
3. Свой код ответа (OpenAI и т.п.) вставь в `generate_reply()`. Ему уже передаётся история диалога из базы.
4. `message_id` — это ID сообщения от WhatsApp (`wamid...` в Cloud API, `idMessage` в Green API).

## 2б. Telegram-бот (tg_bot.py)

1. В Telegram открой @BotFather → `/newbot` → получишь токен. Впиши его в `.env` как `BOT_TOKEN`.
2. Напиши @userinfobot, он пришлёт твой id. Впиши его в `ADMIN_CHAT_ID`, чтобы получать заявки.
3. Запусти:
```bash
alembic upgrade head      # применит миграцию 0002 (Telegram)
python tg_bot.py
```
4. Проверь в Telegram: `/start`, напиши сообщение, нажми «📱 Поделиться номером», затем «📝 Оставить заявку».
5. Посмотри в базе:
```sql
SELECT id, name, phone, telegram_id, source FROM clients;
SELECT * FROM messages ORDER BY id DESC LIMIT 10;
SELECT * FROM deals;
```

Если клиент уже писал в WhatsApp, а потом поделился тем же номером в Telegram, два профиля сольются в один.

## 2в. Бот в Docker (автозапуск)

Бот работает в контейнере `crm_bot` рядом с базой и поднимается сам вместе с Docker Desktop.
Перед стартом он применяет миграции (`alembic upgrade head`).

```bash
docker compose up -d --build     # первый запуск / после изменения requirements.txt
docker compose up -d --force-recreate bot   # после правок в tg_bot.py, app/, knowledge/ или .env (или restart_bot.bat)
docker logs -f crm_bot           # смотреть лог бота (Ctrl+C — выйти)
docker compose stop bot          # остановить бота
```

Не запускай `python tg_bot.py` на компьютере, пока работает контейнер: две копии одного бота конфликтуют.

## 3. Как менять базу дальше (миграции)

Никогда не правь таблицы руками на живой базе. Каждый шаг оформляется миграцией:

```bash
# 1) поменял класс в app/models.py (например, добавил колонку)
alembic revision --autogenerate -m "add city to clients"
# 2) ОБЯЗАТЕЛЬНО открой созданный файл в migrations/versions/ и проверь
alembic upgrade head            # применить
alembic downgrade -1            # откатить последнюю, если что-то не так
alembic current                 # какая версия сейчас
```

## 4. Посмотреть базу

```bash
docker exec -it crm_db psql -U crm_user -d crm
```
```sql
\dt
SELECT * FROM clients;
SELECT * FROM messages ORDER BY id DESC LIMIT 10;
SELECT * FROM deal_status_history;
\q
```

## 5. Нагрузка

```bash
docker exec -i crm_db psql -U crm_user -d crm < load_test.sql
```

## Сбросить всё с нуля

```bash
docker compose down -v          # -v удаляет данные!
docker compose up -d
alembic upgrade head
```
