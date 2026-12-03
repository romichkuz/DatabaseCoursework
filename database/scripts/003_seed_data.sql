BEGIN;

-- Все карточки читателей и сценарии выдачи ниже демонстрационные.
INSERT INTO library.authors (full_name)
VALUES ('Александр Пушкин'), ('Николай Гоголь'), ('Антон Чехов');

WITH editions_added AS (
    INSERT INTO library.editions (title, publication_year)
    VALUES ('Капитанская дочка', 1836), ('Мёртвые души', 1842), ('Вишнёвый сад', 1904)
    RETURNING edition_id, title
)
INSERT INTO library.edition_authors (edition_id, author_id)
SELECT e.edition_id, a.author_id
FROM editions_added AS e
JOIN (VALUES ('Капитанская дочка', 'Александр Пушкин'),
             ('Мёртвые души', 'Николай Гоголь'),
             ('Вишнёвый сад', 'Антон Чехов')) AS mapping(title, full_name) USING (title)
JOIN library.authors AS a USING (full_name);

INSERT INTO library.copies (edition_id, inventory_number)
SELECT e.edition_id, demo.inventory_number
FROM (VALUES ('Капитанская дочка', 'DEMO-001'), ('Капитанская дочка', 'DEMO-002'),
             ('Мёртвые души', 'DEMO-003'), ('Вишнёвый сад', 'DEMO-004')) AS demo(title, inventory_number)
JOIN library.editions AS e USING (title);

INSERT INTO library.readers (card_number, full_name)
VALUES ('DEMO-R01', 'Демонстрационный читатель 1'), ('DEMO-R02', 'Демонстрационный читатель 2');

INSERT INTO library.loans (copy_id, reader_id, issued_on, due_on, returned_on)
SELECT c.copy_id, r.reader_id,
       CURRENT_DATE + demo.issue_offset, CURRENT_DATE + demo.due_offset,
       CURRENT_DATE + demo.return_offset
FROM (VALUES ('DEMO-001', 'DEMO-R01', -20, -6, NULL::integer),
             ('DEMO-003', 'DEMO-R02', -2, 12, NULL::integer),
             ('DEMO-004', 'DEMO-R02', -30, -16, -18)) AS demo(inventory_number, card_number, issue_offset, due_offset, return_offset)
JOIN library.copies AS c USING (inventory_number)
JOIN library.readers AS r USING (card_number);

COMMIT;
