BEGIN;

CREATE SCHEMA library;

CREATE TABLE library.editions (
    edition_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title varchar(200) NOT NULL CHECK (btrim(title) <> ''),
    publication_year integer CHECK (publication_year > 0),
    description text
);

CREATE TABLE library.authors (
    author_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name varchar(200) NOT NULL CHECK (btrim(full_name) <> '')
);

CREATE TABLE library.edition_authors (
    edition_id integer REFERENCES library.editions ON DELETE CASCADE,
    author_id integer REFERENCES library.authors,
    PRIMARY KEY (edition_id, author_id)
);

CREATE TABLE library.copies (
    copy_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id integer NOT NULL REFERENCES library.editions,
    inventory_number varchar(30) NOT NULL UNIQUE CHECK (btrim(inventory_number) <> '')
);

CREATE TABLE library.readers (
    reader_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    card_number varchar(30) NOT NULL UNIQUE CHECK (btrim(card_number) <> ''),
    full_name varchar(200) NOT NULL CHECK (btrim(full_name) <> '')
);

CREATE TABLE library.users (
    user_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username varchar(80) NOT NULL UNIQUE CHECK (btrim(username) <> ''),
    password_hash text NOT NULL CHECK (btrim(password_hash) <> ''),
    role varchar(20) NOT NULL CHECK (role IN ('admin', 'librarian'))
);

CREATE TABLE library.loans (
    loan_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    copy_id integer NOT NULL REFERENCES library.copies,
    reader_id integer NOT NULL REFERENCES library.readers,
    issued_on date NOT NULL DEFAULT CURRENT_DATE,
    due_on date NOT NULL,
    returned_on date,
    CONSTRAINT loans_due_on_check CHECK (due_on >= issued_on),
    CONSTRAINT loans_returned_on_check CHECK (returned_on >= issued_on)
);

CREATE UNIQUE INDEX loans_one_open_per_copy
    ON library.loans (copy_id)
    WHERE returned_on IS NULL;

COMMIT;
