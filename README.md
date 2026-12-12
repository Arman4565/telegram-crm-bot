# Telegram CRM Bot for small business

![tests](https://github.com/Arman4565/telegram-crm-bot/actions/workflows/tests.yml/badge.svg)

A production-style Telegram bot + mini-CRM for a custom furniture and curtain business in Almaty.
Clients get an instant price estimate with buttons, book an on-site measurement in three taps,
and every lead lands in a PostgreSQL CRM with a web admin panel for the manager.

> Built as a real product for my own furniture business (JIHAZ ARMAN) and used as a template for other service businesses.

## Features

**Telegram bot (aiogram 3)**
- Button menu: kitchen and curtain price calculators — no AI needed, instant and free
- Kitchen: shape → material → length (or custom size like `2.5 and 1.8 m`, `1850 mm`)
- Curtains: drapes / tulle by cornice width (fabric × 2 + installation), roller / Roman blinds by window area
- Measurement booking: address → day → time slot (09:00–18:00) → lead in CRM + instant notification to the owner
- Free-text questions: prices are parsed by code; everything else is answered by an LLM
  (Gemini free tier or Claude, switchable in `.env`) using a Markdown knowledge base
- Phone sharing with automatic merge of duplicate client profiles across channels

**CRM (PostgreSQL)**
- Clients, conversations, messages, deals, deal status history (audit trail via triggers)
- Idempotent webhook handling (a repeated update never creates a duplicate message)
- Optimistic locking on deals (two managers can't overwrite each other)
- Phone normalisation (`8 701…`, `+7 (701)…`, `7701…` → one client)
- Bot FSM state stored in Postgres — survives restarts

**Web admin (FastAPI + Jinja2 + Tailwind)**
- Dashboard: clients, new deals, open pipeline value, latest leads and messages
- Client card: full chat history + reply to the client in Telegram from the browser
- Deals: filter by status, change status inline, edit amount, status history
- HTTP Basic auth, bound to localhost by default

**Engineering**
- Docker Compose: `db` + `bot` + `admin`, one command to run
- Alembic migrations (schema changes without data loss)
- 29 pytest tests (pricing, size parsing, phone normalisation) + GitHub Actions CI
- One-click Windows scripts: start, restart, database backup

## Tech stack

Python 3.13 · aiogram 3 · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 · Docker Compose · pytest · GitHub Actions · Gemini / Claude API

## Architecture

```
Telegram ──► bot (aiogram) ──► app/pricing.py   (price calculators, pure Python, tested)
                 │         └─► LLM (Gemini/Claude) + knowledge/*.md   (free-text answers)
                 ▼
            PostgreSQL ◄── admin (FastAPI)  ◄── manager in the browser
                 ▲                │
                 └── Alembic      └──► Telegram Bot API (manager replies)
```

## Screenshots

| Bot: kitchen estimate | Bot: measurement booking |
| --- | --- |
| ![kitchen](docs/screenshots/bot-kitchen.png) | ![booking](docs/screenshots/bot-booking.png) |

| Admin: dashboard | Admin: client card |
| --- | --- |
| ![dashboard](docs/screenshots/admin-dashboard.png) | ![client](docs/screenshots/admin-client.png) |

## Quick start

```bash
cp .env.example .env          # set passwords, BOT_TOKEN, optional GEMINI_API_KEY
docker compose up -d --build  # db + bot + admin; migrations run automatically
# admin panel: http://localhost:8000
pip install -r requirements-dev.txt && pytest   # run tests
```

Prices and business info live in `app/pricing.py` and `knowledge/*.md` — change them to adapt the bot to another business.

Detailed setup guide (in Russian): [docs/SETUP.ru.md](docs/SETUP.ru.md)

## Roadmap

- [x] Telegram bot with button calculators and booking
- [x] PostgreSQL CRM + web admin
- [x] Tests + CI
- [ ] Deploy to VPS with HTTPS
- [ ] WhatsApp Cloud API channel
- [ ] Multi-tenant SaaS (ChatPult)

## Contact

Arman — Python backend & Telegram bots · GitHub [@Arman4565](https://github.com/Arman4565)
