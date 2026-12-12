"""
Веб-админка CRM: клиенты, переписка, заявки, смена статусов, ответ клиенту в Telegram.
Запуск: start_admin.bat  ->  http://localhost:8000  (логин и пароль — ADMIN_USER / ADMIN_PASSWORD в .env)
"""
import json
import os
import secrets
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select

from app import crm
from app.db import session_scope
from app.models import Client, Conversation, Deal, DealStatusHistory, Message

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
TZ = timezone(timedelta(hours=5))   # Казахстан, UTC+5

STATUSES = {
    "new": ("Новая", "bg-sky-100 text-sky-800"),
    "in_progress": ("В работе", "bg-amber-100 text-amber-800"),
    "paid": ("Оплачена", "bg-emerald-100 text-emerald-800"),
    "closed": ("Закрыта", "bg-stone-200 text-stone-700"),
    "lost": ("Отказ", "bg-rose-100 text-rose-800"),
}

app = FastAPI(title="JIHAZ CRM", docs_url=None, redoc_url=None)
security = HTTPBasic()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def fmt_dt(value: datetime | None) -> str:
    if not value:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(TZ).strftime("%d.%m.%Y %H:%M")


def fmt_money(value) -> str:
    return "—" if value is None else f"{int(value):,} ₸".replace(",", " ")


templates.env.filters["dt"] = fmt_dt
templates.env.filters["money"] = fmt_money
templates.env.globals["STATUSES"] = STATUSES


def auth(creds: HTTPBasicCredentials = Depends(security)) -> str:
    if not ADMIN_PASSWORD:
        raise HTTPException(500, "Задайте ADMIN_PASSWORD в .env")
    ok = secrets.compare_digest(creds.username, ADMIN_USER) and secrets.compare_digest(
        creds.password, ADMIN_PASSWORD
    )
    if not ok:
        raise HTTPException(401, "Неверный логин или пароль", headers={"WWW-Authenticate": "Basic"})
    return creds.username


def client_label(c: Client) -> str:
    return c.name or (f"@{c.username}" if c.username else c.phone) or f"Клиент #{c.id}"


templates.env.filters["client"] = client_label


# ---------------- Главная ----------------

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, user: str = Depends(auth)):
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    with session_scope() as s:
        stats = {
            "clients": s.scalar(select(func.count()).select_from(Client)),
            "clients_week": s.scalar(select(func.count()).select_from(Client).where(Client.created_at >= week_ago)),
            "deals_new": s.scalar(select(func.count()).select_from(Deal).where(Deal.status == "new")),
            "deals_work": s.scalar(select(func.count()).select_from(Deal).where(Deal.status == "in_progress")),
            "messages_week": s.scalar(
                select(func.count()).select_from(Message).where(Message.created_at >= week_ago, Message.direction == "in")
            ),
            "sum_open": s.scalar(
                select(func.coalesce(func.sum(Deal.amount), 0)).where(Deal.status.in_(["new", "in_progress"]))
            ),
        }
        deals = s.execute(
            select(Deal, Client).join(Client, Deal.client_id == Client.id).order_by(Deal.created_at.desc()).limit(8)
        ).all()
        messages = s.execute(
            select(Message, Client)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .join(Client, Conversation.client_id == Client.id)
            .where(Message.direction == "in")
            .order_by(Message.created_at.desc())
            .limit(8)
        ).all()
        return templates.TemplateResponse(
            request, "dashboard.html", {"stats": stats, "deals": deals, "messages": messages, "page": "home"}
        )


# ---------------- Клиенты ----------------

@app.get("/clients", response_class=HTMLResponse)
def clients(request: Request, q: str = "", user: str = Depends(auth)):
    with session_scope() as s:
        last_msg = (
            select(Conversation.client_id, func.max(Message.created_at).label("last_at"))
            .join(Message, Message.conversation_id == Conversation.id)
            .group_by(Conversation.client_id)
            .subquery()
        )
        deals_cnt = select(Deal.client_id, func.count().label("n")).group_by(Deal.client_id).subquery()
        stmt = (
            select(Client, last_msg.c.last_at, func.coalesce(deals_cnt.c.n, 0))
            .outerjoin(last_msg, last_msg.c.client_id == Client.id)
            .outerjoin(deals_cnt, deals_cnt.c.client_id == Client.id)
        )
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(Client.name.ilike(like), Client.phone.ilike(like), Client.username.ilike(like)))
        rows = s.execute(stmt.order_by(func.coalesce(last_msg.c.last_at, Client.created_at).desc()).limit(200)).all()
        return templates.TemplateResponse(request, "clients.html", {"rows": rows, "q": q, "page": "clients"})


@app.get("/clients/{client_id}", response_class=HTMLResponse)
def client_detail(request: Request, client_id: int, sent: str = "", user: str = Depends(auth)):
    with session_scope() as s:
        client = s.get(Client, client_id)
        if not client:
            raise HTTPException(404, "Клиент не найден")
        messages = s.execute(
            select(Message, Conversation.channel)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.client_id == client_id)
            .order_by(Message.created_at, Message.id)
        ).all()
        deals = s.scalars(select(Deal).where(Deal.client_id == client_id).order_by(Deal.created_at.desc())).all()
        return templates.TemplateResponse(
            request,
            "client.html",
            {"c": client, "messages": messages, "deals": deals, "sent": sent, "page": "clients"},
        )


def telegram_send(chat_id: int, text: str) -> int:
    """Отправить сообщение через Bot API. Возвращает message_id."""
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read())
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description", "Telegram error"))
    return payload["result"]["message_id"]


@app.post("/clients/{client_id}/send")
def client_send(client_id: int, text: str = Form(...), user: str = Depends(auth)):
    text = text.strip()
    if not text:
        return RedirectResponse(f"/clients/{client_id}", status_code=303)
    with session_scope() as s:
        client = s.get(Client, client_id)
        if not client or not client.telegram_id:
            raise HTTPException(400, "У клиента нет Telegram")
        tg_id = client.telegram_id
    try:
        msg_id = telegram_send(tg_id, text)
    except Exception as e:  # noqa: BLE001
        return RedirectResponse(f"/clients/{client_id}?sent=error:{urllib.parse.quote(str(e)[:100])}", status_code=303)
    with session_scope() as s:
        conv = crm.get_open_conversation(s, client_id, "telegram")
        crm.save_outgoing(s, conv.id, f"[менеджер] {text}", external_id=f"tg:{tg_id}:{msg_id}")
    return RedirectResponse(f"/clients/{client_id}?sent=ok#bottom", status_code=303)


# ---------------- Заявки ----------------

@app.get("/deals", response_class=HTMLResponse)
def deals(request: Request, status: str = "", user: str = Depends(auth)):
    with session_scope() as s:
        stmt = select(Deal, Client).join(Client, Deal.client_id == Client.id)
        if status in STATUSES:
            stmt = stmt.where(Deal.status == status)
        rows = s.execute(stmt.order_by(Deal.created_at.desc()).limit(300)).all()
        counts = dict(s.execute(select(Deal.status, func.count()).group_by(Deal.status)).all())
        return templates.TemplateResponse(
            request, "deals.html", {"rows": rows, "status": status, "counts": counts, "page": "deals"}
        )


@app.get("/deals/{deal_id}", response_class=HTMLResponse)
def deal_detail(request: Request, deal_id: int, conflict: int = 0, user: str = Depends(auth)):
    with session_scope() as s:
        deal = s.get(Deal, deal_id)
        if not deal:
            raise HTTPException(404, "Заявка не найдена")
        client = s.get(Client, deal.client_id)
        history = s.scalars(
            select(DealStatusHistory).where(DealStatusHistory.deal_id == deal_id).order_by(DealStatusHistory.changed_at)
        ).all()
        return templates.TemplateResponse(
            request,
            "deal.html",
            {"d": deal, "c": client, "history": history, "conflict": conflict, "page": "deals"},
        )


@app.post("/deals/{deal_id}/status")
def deal_status(
    deal_id: int,
    status: str = Form(...),
    version: int = Form(...),
    back: str = Form("/deals"),
    user: str = Depends(auth),
):
    if status not in STATUSES:
        raise HTTPException(400, "Неизвестный статус")
    with session_scope() as s:
        ok = crm.change_deal_status(s, deal_id, status, expected_version=version)
    if not ok:
        # кто-то уже изменил заявку — показываем актуальную версию
        return RedirectResponse(f"/deals/{deal_id}?conflict=1", status_code=303)
    if not back.startswith("/"):
        back = "/deals"
    return RedirectResponse(back, status_code=303)


@app.post("/deals/{deal_id}/amount")
def deal_amount(deal_id: int, amount: str = Form(""), user: str = Depends(auth)):
    digits = "".join(ch for ch in amount if ch.isdigit())
    with session_scope() as s:
        deal = s.get(Deal, deal_id)
        if not deal:
            raise HTTPException(404)
        deal.amount = int(digits) if digits else None
    return RedirectResponse(f"/deals/{deal_id}", status_code=303)
