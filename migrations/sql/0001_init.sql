-- Мини-CRM для WhatsApp-бота
-- Применяется Alembic-миграцией 0001_init

-- ========== МЕНЕДЖЕРЫ ==========
CREATE TABLE managers (
    id            SERIAL PRIMARY KEY,
    name          TEXT        NOT NULL,
    email         TEXT        NOT NULL UNIQUE,
    password_hash TEXT        NOT NULL,
    role          TEXT        NOT NULL DEFAULT 'manager'
                  CHECK (role IN ('admin', 'manager')),
    is_active     BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== КЛИЕНТЫ ==========
-- Телефон храним только в формате +77011234567 -> защита от дублей (проблема 1)
CREATE TABLE clients (
    id          BIGSERIAL PRIMARY KEY,
    phone       TEXT        NOT NULL UNIQUE
                CHECK (phone ~ '^\+[0-9]{10,15}$'),
    name        TEXT,
    source      TEXT        NOT NULL DEFAULT 'whatsapp',
    manager_id  INT         REFERENCES managers(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_clients_manager ON clients(manager_id);

-- ========== ТЕГИ (многие-ко-многим) ==========
CREATE TABLE tags (
    id    SERIAL PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE client_tags (
    client_id  BIGINT NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    tag_id     INT    NOT NULL REFERENCES tags(id)    ON DELETE CASCADE,
    PRIMARY KEY (client_id, tag_id)
);

-- ========== ДИАЛОГИ ==========
CREATE TABLE conversations (
    id               BIGSERIAL PRIMARY KEY,
    client_id        BIGINT      NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    channel          TEXT        NOT NULL DEFAULT 'whatsapp',
    status           TEXT        NOT NULL DEFAULT 'open'
                     CHECK (status IN ('open', 'closed')),
    last_message_at  TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- У клиента может быть только ОДИН открытый диалог
CREATE UNIQUE INDEX uq_one_open_conversation
    ON conversations(client_id) WHERE status = 'open';

-- ========== СООБЩЕНИЯ ==========
-- external_id = ID сообщения от WhatsApp. UNIQUE -> повтор вебхука не создаст дубль (проблема 2)
CREATE TABLE messages (
    id               BIGSERIAL PRIMARY KEY,
    conversation_id  BIGINT      NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    external_id      TEXT        UNIQUE,
    direction        TEXT        NOT NULL CHECK (direction IN ('in', 'out')),
    body             TEXT,
    sent_by_manager  INT         REFERENCES managers(id) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Главный индекс: «покажи переписку по порядку» (проблема 4)
CREATE INDEX idx_messages_conv_time ON messages(conversation_id, created_at);

-- ========== СДЕЛКИ / ЗАЯВКИ ==========
CREATE TABLE deals (
    id          BIGSERIAL PRIMARY KEY,
    client_id   BIGINT        NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    manager_id  INT           REFERENCES managers(id) ON DELETE SET NULL,
    title       TEXT          NOT NULL,
    status      TEXT          NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'in_progress', 'paid', 'closed', 'lost')),
    amount      NUMERIC(12,2) CHECK (amount >= 0),
    version     INT           NOT NULL DEFAULT 1,   -- для защиты от одновременной правки (проблема 3)
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    closed_at   TIMESTAMPTZ
);
CREATE INDEX idx_deals_status  ON deals(status);
CREATE INDEX idx_deals_client  ON deals(client_id);
CREATE INDEX idx_deals_manager ON deals(manager_id);

-- ========== ИСТОРИЯ СТАТУСОВ (аудит) ==========
CREATE TABLE deal_status_history (
    id          BIGSERIAL PRIMARY KEY,
    deal_id     BIGINT      NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    old_status  TEXT,
    new_status  TEXT        NOT NULL,
    changed_by  INT         REFERENCES managers(id) ON DELETE SET NULL,
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_history_deal ON deal_status_history(deal_id, changed_at);

-- ========== ТРИГГЕРЫ ==========
-- Автоматически обновляем updated_at
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_clients_updated BEFORE UPDATE ON clients
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_deals_updated BEFORE UPDATE ON deals
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Каждая смена статуса сделки сама пишется в историю
CREATE OR REPLACE FUNCTION log_deal_status() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO deal_status_history(deal_id, old_status, new_status, changed_by)
        VALUES (NEW.id, NULL, NEW.status, NEW.manager_id);
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO deal_status_history(deal_id, old_status, new_status, changed_by)
        VALUES (NEW.id, OLD.status, NEW.status, NEW.manager_id);
        IF NEW.status IN ('closed', 'lost') THEN
            NEW.closed_at := now();
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_deal_status_ins AFTER INSERT ON deals
    FOR EACH ROW EXECUTE FUNCTION log_deal_status();
CREATE TRIGGER trg_deal_status_upd BEFORE UPDATE ON deals
    FOR EACH ROW EXECUTE FUNCTION log_deal_status();

-- Обновляем время последнего сообщения в диалоге
CREATE OR REPLACE FUNCTION touch_conversation() RETURNS TRIGGER AS $$
BEGIN
    UPDATE conversations SET last_message_at = NEW.created_at
    WHERE id = NEW.conversation_id;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_message_touch AFTER INSERT ON messages
    FOR EACH ROW EXECUTE FUNCTION touch_conversation();

