-- Тестовые данные. Запуск: docker exec -i crm_db psql -U crm_user -d crm < seed.sql

INSERT INTO managers(name, email, password_hash, role) VALUES
    ('Арман',  'admin@crm.local', 'change_me', 'admin'),
    ('Айгерим','aigerim@crm.local','change_me', 'manager');

INSERT INTO tags(name) VALUES ('VIP'), ('шторы'), ('кухня'), ('повторный');

INSERT INTO clients(phone, name, manager_id) VALUES
    ('+77011234567', 'Дана',   2),
    ('+77779876543', 'Ержан',  2);

INSERT INTO client_tags VALUES (1, 2), (2, 3), (2, 1);

INSERT INTO conversations(client_id) VALUES (1), (2);

INSERT INTO messages(conversation_id, external_id, direction, body) VALUES
    (1, 'wamid.test1', 'in',  'Здравствуйте, сколько стоят шторы блэкаут?'),
    (1, 'wamid.test2', 'out', 'Добрый день! Подскажите ширину окна.'),
    (2, 'wamid.test3', 'in',  'Нужна кухня 2,4 м');

INSERT INTO deals(client_id, manager_id, title, amount) VALUES
    (1, 2, 'Шторы блэкаут, зал', 85000),
    (2, 2, 'Кухня прямая 2400',  950000);
