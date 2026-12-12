-- Нагрузочные данные для проблемы 4 (медленные запросы)
-- Запуск: docker exec -i crm_db psql -U crm_user -d crm < load_test.sql

-- 50 000 клиентов
INSERT INTO clients(phone, name, manager_id)
SELECT '+7700' || lpad(g::text, 7, '0'),
       'Клиент ' || g,
       1 + (g % 2)
FROM generate_series(1, 50000) g
ON CONFLICT (phone) DO NOTHING;

-- по одному диалогу на клиента
INSERT INTO conversations(client_id)
SELECT id FROM clients
WHERE id NOT IN (SELECT client_id FROM conversations);

-- 1 000 000 сообщений
INSERT INTO messages(conversation_id, external_id, direction, body, created_at)
SELECT (SELECT min(id) FROM conversations) + (g % 50000),
       'load.' || g,
       CASE WHEN g % 2 = 0 THEN 'in' ELSE 'out' END,
       'Тестовое сообщение ' || g,
       now() - (g || ' seconds')::interval
FROM generate_series(1, 1000000) g;

ANALYZE;

-- Теперь сравни скорость:
-- EXPLAIN ANALYZE SELECT * FROM messages WHERE conversation_id = 100 ORDER BY created_at;
-- DROP INDEX idx_messages_conv_time;   -- удали индекс и запусти ещё раз
