# Образ для Telegram-бота: только Python и библиотеки.
# Сам код и папка knowledge/ подключаются из папки проекта (см. docker-compose.yml),
# поэтому после правок достаточно перезапуска: restart_bot.bat
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Перед стартом применяем миграции — база всегда в актуальной версии
CMD ["sh", "-c", "alembic upgrade head && python tg_bot.py"]
