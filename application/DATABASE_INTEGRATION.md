# Подключение Flask к базе «Библиотека»

Для разработки восстановите [демонстрационный архив](../database/backups/library_db_demo.backup) по [инструкции](../database/backups/RESTORE.md). Все объекты приложения находятся в схеме `library`. Подключение — через `psycopg` 3. Строку подключения `DATABASE_URL` берите из переменной окружения. В архиве таблица `users` пустая. Первую учётную запись администратора нужно создать при настройке приложения со сгенерированным хешем пароля.

| Экран или действие | Запрос или объект |
|---|---|
| Вход | `SELECT user_id, password_hash, role FROM library.users WHERE username = %s`. Хеш проверяет Flask через Werkzeug. |
| Каталог | `SELECT * FROM library.search_catalog(%s)`. Пустая строка показывает весь каталог. |
| Карточка издания | Чтение и запись через `library.edition_cards`. Код издания и количество экземпляров вычисляются PostgreSQL. |
| Выбор экземпляра | `SELECT * FROM library.available_copies WHERE edition_id = %s`. Значение для формы — `copy_id`. |
| Выбор читателя | `SELECT reader_id, card_number, full_name FROM library.readers ORDER BY card_number`. Значение для формы — `reader_id`. |
| Выдача | `CALL library.issue_copy(%s, %s, %s)`. Передать код экземпляра, код читателя и дату срока возврата. |
| Возврат | `CALL library.return_copy(%s)`. Передать `loan_id` из `library.open_loans`. |
| Просрочки | `SELECT * FROM library.overdue_loans ORDER BY due_on, loan_id`. |
| Отчёт по выдачам | `SELECT * FROM library.loan_report(%s, %s)`. Передать начало и конец периода включительно. |

```python
import os
from datetime import date

import psycopg


def issue_copy(copy_id: int, reader_id: int, due_on: date) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute(
            "CALL library.issue_copy(%s, %s, %s)",
            (copy_id, reader_id, due_on),
        )


def return_copy(loan_id: int) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute("CALL library.return_copy(%s)", (loan_id,))
```

Контекст подключения подтверждает успешную операцию и откатывает транзакцию при исключении. В обработчике Flask проверяйте идентификаторы и даты перед вызовом. Для ожидаемых ошибок показывайте сообщение рядом с формой. Процедуры возвращают `22023` для неправильного срока, отсутствующего экземпляра, читателя или открытой выдачи и `23505` при попытке выдать уже занятый экземпляр. Ошибка `23503` означает нарушение внешнего ключа. Например, издание с экземплярами удалить нельзя. Не показывайте пользователю строку подключения или полную трассировку.

На сервере проверяйте роль перед защищёнными операциями. `librarian` работает с каталогом, экземплярами, читателями и выдачами. `admin` управляет учётными записями. Табличные значения роли относятся к приложению. Права подключения к PostgreSQL настраиваются отдельно.
