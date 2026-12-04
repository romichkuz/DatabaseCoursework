# База данных «Библиотека»

База на PostgreSQL 18 поддерживает каталог, учёт экземпляров, выдачу, возврат и просмотр просрочек. [Концептуальная, логическая и физическая модели](../diagrams/LIBRARY_MODELS.md) показывают связи от предметной области до реализации.

## Таблицы

Идентификаторы с пометкой «PK, identity» формируются PostgreSQL через `GENERATED ALWAYS AS IDENTITY`. Все столбцы обязательны, кроме явно отмеченных как допускающие NULL.

| Таблица и назначение | Столбец | Тип и ограничения |
|---|---|---|
| `editions` — каталог изданий | `edition_id` | `integer`, PK, identity |
| | `title` | `varchar(200)`, непустое название после обрезки пробелов |
| | `publication_year` | `integer`, положительное число или NULL |
| | `description` | `text`, допускает NULL |
| `authors` — справочник авторов | `author_id` | `integer`, PK, identity |
| | `full_name` | `varchar(200)`, непустое имя |
| `edition_authors` — авторство | `edition_id` | `integer`, часть PK, FK на `editions`, каскад при удалении издания |
| | `author_id` | `integer`, часть PK, FK на `authors` |
| `copies` — физические экземпляры | `copy_id` | `integer`, PK, identity |
| | `edition_id` | `integer`, FK на `editions` |
| | `inventory_number` | `varchar(30)`, уникальный непустой номер |
| `readers` — карточки читателей | `reader_id` | `integer`, PK, identity |
| | `card_number` | `varchar(30)`, уникальный непустой номер билета |
| | `full_name` | `varchar(200)`, непустое имя |
| `users` — учётные записи приложения | `user_id` | `integer`, PK, identity |
| | `username` | `varchar(80)`, уникальный непустой логин |
| | `password_hash` | `text`, непустой хеш пароля |
| | `role` | `varchar(20)`, `admin` или `librarian` |
| `loans` — выдачи и возвраты | `loan_id` | `integer`, PK, identity |
| | `copy_id` | `integer`, FK на `copies` |
| | `reader_id` | `integer`, FK на `readers` |
| | `issued_on` | `date`, по умолчанию `CURRENT_DATE` |
| | `due_on` | `date`, не раньше даты выдачи |
| | `returned_on` | `date`, NULL для открытой выдачи, иначе не раньше даты выдачи |
| `edition_audit` — журнал изменений каталога | `audit_id` | `integer`, PK, identity |
| | `edition_id` | `integer`, код издания на момент операции |
| | `operation` | `text`, `INSERT`, `UPDATE` или `DELETE` |
| | `changed_at` | `timestamptz`, по умолчанию `clock_timestamp()` |
| | `old_data` | `jsonb`, строка до операции или NULL |
| | `new_data` | `jsonb`, строка после операции или NULL |

Частичный уникальный индекс `loans_one_open_per_copy` защищает от повторной выдачи, в том числе если две транзакции пытаются выдать один экземпляр. После возврата запись перестаёт попадать в индекс, поэтому экземпляр снова можно выдать.

## SQL-объекты

| Объект | Назначение | Вход | Выход |
|---|---|---|---|
| VIEW `available_copies` | Экземпляры без открытой выдачи | — | Код экземпляра, код издания, инвентарный номер, название |
| VIEW `open_loans` | Выдачи без отметки о возврате | — | Коды выдачи, экземпляра и читателя, инвентарный номер, название, номер билета, имя читателя, дата выдачи, срок возврата |
| VIEW `overdue_loans` | Открытые выдачи со сроком раньше текущей даты | — | Поля `open_loans` и число дней просрочки |
| VIEW `edition_cards` | Карточки для просмотра и редактирования | — | Код, название, год, описание, общее количество экземпляров |
| PROCEDURE `issue_copy` | Оформляет выдачу | `p_copy_id integer`, `p_reader_id integer`, `p_due_on date` | Без OUT. Вставляет запись о выдаче |
| PROCEDURE `return_copy` | Закрывает открытую выдачу | `p_loan_id integer` | Без OUT. Ставит текущую дату возврата |
| FUNCTION `days_overdue` | Считает дни после истечения срока | `p_due_on date`, `p_as_of date` | `integer`, минимум 0, NULL при NULL на входе |
| FUNCTION `search_catalog` | Ищет по части названия или имени автора, пустой запрос показывает каталог | `p_query text` | `edition_id integer`, `title varchar`, `publication_year integer`, `available_count bigint` |
| FUNCTION `loan_report` | Считает выдачи за период включительно и возвращённые из числа этих выдач | `p_from date`, `p_to date` | `edition_id integer`, `title varchar`, `issued_count bigint`, `returned_count bigint` |

`search_catalog` — SQL-функция с одним запросом и `RETURNS TABLE`. `loan_report` — PL/pgSQL-функция с проверкой параметров и отдельным запросом результата. Это предлагаемые соответствия Inline и Multi-statement из пособия.

## Триггеры

Триггерные функции получают контекст операции от PostgreSQL. `NEW` означает новую строку, `OLD` — прежнюю, `TG_OP` — вид события.

| Триггер и функция | Время, событие и объект | Вход | Выход и действие |
|---|---|---|---|
| `editions_trim_title` / `trim_edition_title()` | BEFORE INSERT, UPDATE на `editions` | NEW | Возвращает NEW с обрезанными пробелами по краям названия |
| `loans_protect_history` / `protect_loan_history()` | BEFORE DELETE на `loans` | Контекст удаляемой строки | Прерывает удаление ошибкой SQLSTATE `23514` |
| `editions_audit` / `audit_edition()` | AFTER INSERT, UPDATE, DELETE на `editions` | OLD, NEW, TG_OP | Добавляет запись аудита, результат AFTER игнорируется |
| `edition_cards_write` / `write_edition_card()` | INSTEAD OF INSERT, UPDATE, DELETE на `edition_cards` | OLD, NEW, TG_OP | Выполняет запись в `editions`, возвращает NEW при вставке/изменении или OLD при удалении, NULL при отсутствии затронутой строки |

Четыре определения покрывают девять сочетаний событий и времени. `FOR EACH ROW` в PostgreSQL задаёт обработку каждой строки. На согласование с преподавателем остаются допустимость `BEFORE` для формулировки пособия про `FOR`, группировка нескольких событий в одном определении и варианты табличных функций.

Код для приложения к записке — [создание таблиц и ограничений](../database/scripts/001_create_schema.sql), [код представлений, процедур, функций и триггеров](../database/scripts/002_library_operations.sql). Демонстрационные данные загружаются [отдельным скриптом](../database/scripts/003_seed_data.sql). Порядок восстановления и контрольные запросы приведены в [инструкции pgAdmin](../database/backups/RESTORE.md).
