BEGIN;

CREATE VIEW library.available_copies AS
SELECT c.copy_id, c.edition_id, c.inventory_number, e.title
FROM library.copies AS c
JOIN library.editions AS e USING (edition_id)
WHERE NOT EXISTS (
    SELECT 1 FROM library.loans AS l
    WHERE l.copy_id = c.copy_id AND l.returned_on IS NULL
);

CREATE VIEW library.open_loans AS
SELECT l.loan_id, l.copy_id, l.reader_id, c.inventory_number,
       e.title, r.card_number, r.full_name, l.issued_on, l.due_on
FROM library.loans AS l
JOIN library.copies AS c USING (copy_id)
JOIN library.editions AS e USING (edition_id)
JOIN library.readers AS r USING (reader_id)
WHERE l.returned_on IS NULL;

CREATE FUNCTION library.days_overdue(p_due_on date, p_as_of date)
RETURNS integer
LANGUAGE sql IMMUTABLE STRICT
AS $$
    SELECT greatest(p_as_of - p_due_on, 0)
$$;

CREATE VIEW library.overdue_loans AS
SELECT o.*, library.days_overdue(o.due_on, CURRENT_DATE) AS days_overdue
FROM library.open_loans AS o
WHERE o.due_on < CURRENT_DATE;

CREATE PROCEDURE library.issue_copy(p_copy_id integer, p_reader_id integer, p_due_on date)
LANGUAGE plpgsql
AS $$
DECLARE
    failed_constraint text;
BEGIN
    IF p_due_on IS NULL OR p_due_on < CURRENT_DATE THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Укажите срок возврата не раньше даты выдачи.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM library.copies WHERE copy_id = p_copy_id) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Экземпляр не найден.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM library.readers WHERE reader_id = p_reader_id) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Читатель не найден.';
    END IF;

    INSERT INTO library.loans (copy_id, reader_id, due_on)
    VALUES (p_copy_id, p_reader_id, p_due_on);
EXCEPTION WHEN unique_violation THEN
    GET STACKED DIAGNOSTICS failed_constraint = CONSTRAINT_NAME;
    IF failed_constraint = 'loans_one_open_per_copy' THEN
        RAISE EXCEPTION USING ERRCODE = '23505', MESSAGE = 'Этот экземпляр уже выдан.';
    END IF;
    RAISE;
END
$$;

CREATE PROCEDURE library.return_copy(p_loan_id integer)
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE library.loans SET returned_on = CURRENT_DATE
    WHERE loan_id = p_loan_id AND returned_on IS NULL;

    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Открытая выдача не найдена.';
    END IF;
END
$$;

CREATE FUNCTION library.search_catalog(p_query text)
RETURNS TABLE (edition_id integer, title varchar, publication_year integer, available_count bigint)
LANGUAGE sql STABLE
AS $$
    SELECT e.edition_id, e.title, e.publication_year,
           (SELECT count(*) FROM library.available_copies AS c WHERE c.edition_id = e.edition_id)
    FROM library.editions AS e
    WHERE strpos(lower(e.title), lower(btrim(coalesce(p_query, '')))) > 0
       OR EXISTS (
           SELECT 1 FROM library.edition_authors AS ea
           JOIN library.authors AS a USING (author_id)
           WHERE ea.edition_id = e.edition_id
             AND strpos(lower(a.full_name), lower(btrim(p_query))) > 0
       )
    ORDER BY e.title, e.edition_id
$$;

CREATE FUNCTION library.loan_report(p_from date, p_to date)
RETURNS TABLE (edition_id integer, title varchar, issued_count bigint, returned_count bigint)
LANGUAGE plpgsql STABLE
AS $$
BEGIN
    IF p_from IS NULL OR p_to IS NULL OR p_from > p_to THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Укажите корректный период отчёта.';
    END IF;

    RETURN QUERY
        SELECT e.edition_id, e.title, count(*), count(l.returned_on)
        FROM library.loans AS l
        JOIN library.copies AS c USING (copy_id)
        JOIN library.editions AS e USING (edition_id)
        WHERE l.issued_on BETWEEN p_from AND p_to
        GROUP BY e.edition_id, e.title
        ORDER BY count(*) DESC, e.title, e.edition_id;
END
$$;

CREATE FUNCTION library.trim_edition_title()
RETURNS trigger LANGUAGE plpgsql
AS $$
BEGIN
    NEW.title := btrim(NEW.title);
    RETURN NEW;
END
$$;

CREATE TRIGGER editions_trim_title
BEFORE INSERT OR UPDATE ON library.editions
FOR EACH ROW EXECUTE FUNCTION library.trim_edition_title();

CREATE FUNCTION library.protect_loan_history()
RETURNS trigger LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Записи истории выдач нельзя удалять.';
END
$$;

CREATE TRIGGER loans_protect_history
BEFORE DELETE ON library.loans
FOR EACH ROW EXECUTE FUNCTION library.protect_loan_history();

CREATE TABLE library.edition_audit (
    audit_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id integer NOT NULL,
    operation text NOT NULL CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE')),
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    old_data jsonb,
    new_data jsonb
);

CREATE FUNCTION library.audit_edition()
RETURNS trigger LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO library.edition_audit (edition_id, operation, old_data, new_data)
    VALUES (coalesce(NEW.edition_id, OLD.edition_id), TG_OP, to_jsonb(OLD), to_jsonb(NEW));
    RETURN NULL;
END
$$;

CREATE TRIGGER editions_audit
AFTER INSERT OR UPDATE OR DELETE ON library.editions
FOR EACH ROW EXECUTE FUNCTION library.audit_edition();

CREATE VIEW library.edition_cards AS
SELECT e.edition_id, e.title, e.publication_year, e.description,
       (SELECT count(*) FROM library.copies AS c WHERE c.edition_id = e.edition_id) AS copy_count
FROM library.editions AS e;

CREATE FUNCTION library.write_edition_card()
RETURNS trigger LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.edition_id IS NOT NULL OR NEW.copy_count IS NOT NULL THEN
            RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Код издания и количество экземпляров вычисляются автоматически.';
        END IF;
        INSERT INTO library.editions (title, publication_year, description)
        VALUES (NEW.title, NEW.publication_year, NEW.description)
        RETURNING edition_id, title, 0::bigint INTO NEW.edition_id, NEW.title, NEW.copy_count;
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        IF NEW.edition_id IS DISTINCT FROM OLD.edition_id OR NEW.copy_count IS DISTINCT FROM OLD.copy_count THEN
            RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Код издания и количество экземпляров доступны только для чтения.';
        END IF;
        UPDATE library.editions
        SET title = NEW.title, publication_year = NEW.publication_year, description = NEW.description
        WHERE edition_id = OLD.edition_id
        RETURNING title INTO NEW.title;
        IF FOUND THEN
            RETURN NEW;
        END IF;
    ELSE
        DELETE FROM library.editions WHERE edition_id = OLD.edition_id;
        IF FOUND THEN
            RETURN OLD;
        END IF;
    END IF;
    RETURN NULL;
END
$$;

CREATE TRIGGER edition_cards_write
INSTEAD OF INSERT OR UPDATE OR DELETE ON library.edition_cards
FOR EACH ROW EXECUTE FUNCTION library.write_edition_card();

COMMIT;
