# Восстановление демонстрационной базы в pgAdmin 4

1. Подключитесь к PostgreSQL 18 и создайте пустую базу `library_coursework`.
2. Нажмите правой кнопкой на новую базу и выберите **Restore**.
3. Выберите формат **Custom or tar** и файл `library_db_demo.backup`. В параметрах восстановления включите **Do not save → Owner** (ключ `--no-owner`), затем нажмите **Restore**. Если pgAdmin просит указать расположение утилит PostgreSQL, откройте **File → Preferences → Paths → Binary paths** и укажите папку `bin` PostgreSQL 18 (в типовой установке Windows это `C:\Program Files\PostgreSQL\18\bin`).
4. Откройте **Query Tool** для `library_coursework` и проверьте данные.

```sql
SELECT * FROM library.available_copies ORDER BY inventory_number;
SELECT * FROM library.open_loans ORDER BY loan_id;
SELECT * FROM library.overdue_loans ORDER BY loan_id;
SELECT * FROM library.search_catalog('Пушкин');
```

В архиве один открытый заём уже просрочен к моменту создания копии. Со временем просроченных выдач может стать больше. Даты в архиве фиксированы, а представление просрочек использует текущую дату.

## Проверка выдачи и возврата

Для проверки можно выдать экземпляр `DEMO-002` читателю `DEMO-R01`. Транзакция ниже откатит демонстрационные изменения.

```sql
BEGIN;
CALL library.issue_copy(
    (SELECT copy_id FROM library.copies WHERE inventory_number = 'DEMO-002'),
    (SELECT reader_id FROM library.readers WHERE card_number = 'DEMO-R01'),
    CURRENT_DATE + 14
);
SELECT * FROM library.open_loans WHERE inventory_number = 'DEMO-002';

CALL library.return_copy(
    (SELECT loan_id FROM library.open_loans WHERE inventory_number = 'DEMO-002')
);
SELECT * FROM library.available_copies WHERE inventory_number = 'DEMO-002';
ROLLBACK;
```

В архиве демонстрационные карточки, выдачи и пустая таблица учётных записей приложения. Для проверки базы в pgAdmin используется учётная запись PostgreSQL.
