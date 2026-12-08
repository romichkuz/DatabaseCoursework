"""Каталог: поиск, карточка издания, экземпляры."""
from fastapi import APIRouter, Form, HTTPException, Request

from .. import queries
from ..database import DbSession
from ..dependencies import CurrentUser
from ..errors import attempt
from ..validation import validate_code, validate_edition
from ..web import CSRF, flash, redirect, render

router = APIRouter(prefix="/catalog")

NOT_FOUND = "Издание не найдено."
EDITION_FK = {"23503": "Нельзя удалить издание: у него есть экземпляры. Сначала удалите экземпляры."}
COPY_FK = {"23503": "Нельзя удалить экземпляр: по нему есть история выдач."}


def _edition_or_404(db, edition_id: int) -> dict:
    edition = queries.get_edition_card(db, edition_id)
    if edition is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return edition


def _edition_page(request, db, user, edition_id, *, errors=None, inventory_number="", status=200):
    edition = _edition_or_404(db, edition_id)
    return render(
        request, "edition.html", user, status=status,
        edition=edition,
        authors=queries.edition_author_names(db, edition_id),
        copies=queries.edition_copies(db, edition_id),
        errors=errors or [], inventory_number=inventory_number,
    )


@router.get("")
def catalog_list(request: Request, db: DbSession, user: CurrentUser, q: str = ""):
    q = q.strip()[:100]
    return render(request, "catalog.html", user, rows=queries.search_catalog(db, q), q=q)


# ---- создание издания ----

@router.get("/new")
def edition_new(request: Request, user: CurrentUser):
    form = {"title": "", "publication_year": "", "authors": "", "description": ""}
    return render(request, "edition_form.html", user, edition=None, form=form, errors=[])


@router.post("/new", dependencies=[CSRF])
def edition_create(
    request: Request, db: DbSession, user: CurrentUser,
    title: str = Form(""), publication_year: str = Form(""),
    authors: str = Form(""), description: str = Form(""),
):
    form = {"title": title, "publication_year": publication_year,
            "authors": authors, "description": description}
    values, errors = validate_edition(form)
    if not errors:
        new_id = 0
        with attempt(db) as op:
            new_id = queries.create_edition_card(db, values)
            queries.set_edition_authors(db, new_id, values["authors"])
        if op.ok:
            flash(request, "Издание добавлено. Теперь добавьте экземпляры.")
            return redirect(f"/catalog/{new_id}")
        errors.append(op.error)
    return render(request, "edition_form.html", user, status=400, edition=None, form=form, errors=errors)


# ---- карточка, изменение, удаление ----

@router.get("/{edition_id:int}")
def edition_detail(request: Request, db: DbSession, user: CurrentUser, edition_id: int):
    return _edition_page(request, db, user, edition_id)


@router.get("/{edition_id:int}/edit")
def edition_edit_form(request: Request, db: DbSession, user: CurrentUser, edition_id: int):
    edition = _edition_or_404(db, edition_id)
    form = {
        "title": edition["title"],
        "publication_year": edition["publication_year"] or "",
        "authors": "; ".join(queries.edition_author_names(db, edition_id)),
        "description": edition["description"] or "",
    }
    return render(request, "edition_form.html", user, edition=edition, form=form, errors=[])


@router.post("/{edition_id:int}/edit", dependencies=[CSRF])
def edition_update(
    request: Request, db: DbSession, user: CurrentUser, edition_id: int,
    title: str = Form(""), publication_year: str = Form(""),
    authors: str = Form(""), description: str = Form(""),
):
    edition = _edition_or_404(db, edition_id)
    form = {"title": title, "publication_year": publication_year,
            "authors": authors, "description": description}
    values, errors = validate_edition(form)
    if not errors:
        found = False
        with attempt(db) as op:
            found = queries.update_edition_card(db, edition_id, values)
            if found:
                queries.set_edition_authors(db, edition_id, values["authors"])
        if op.ok and not found:
            raise HTTPException(status_code=404, detail=NOT_FOUND)
        if op.ok:
            flash(request, "Изменения сохранены.")
            return redirect(f"/catalog/{edition_id}")
        errors.append(op.error)
    return render(request, "edition_form.html", user, status=400, edition=edition, form=form, errors=errors)


@router.post("/{edition_id:int}/delete", dependencies=[CSRF])
def edition_delete(request: Request, db: DbSession, user: CurrentUser, edition_id: int):
    found = False
    with attempt(db, EDITION_FK) as op:
        found = queries.delete_edition_card(db, edition_id)
    if op.ok and not found:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    if op.ok:
        flash(request, "Издание удалено.")
        return redirect("/catalog")
    flash(request, op.error, "error")
    return redirect(f"/catalog/{edition_id}")


# ---- экземпляры ----

@router.post("/{edition_id:int}/copies", dependencies=[CSRF])
def copy_create(
    request: Request, db: DbSession, user: CurrentUser, edition_id: int,
    inventory_number: str = Form(""),
):
    _edition_or_404(db, edition_id)
    number, errors = validate_code(inventory_number, "Инвентарный номер")
    if not errors:
        with attempt(db) as op:
            queries.add_copy(db, edition_id, number)
        if op.ok:
            flash(request, f"Экземпляр {number} добавлен.")
            return redirect(f"/catalog/{edition_id}")
        errors.append(op.error)
    return _edition_page(request, db, user, edition_id, errors=errors,
                         inventory_number=inventory_number, status=400)


@router.post("/copies/{copy_id:int}/delete", dependencies=[CSRF])
def copy_delete(request: Request, db: DbSession, user: CurrentUser, copy_id: int):
    copy = queries.get_copy(db, copy_id)
    if copy is None:
        raise HTTPException(status_code=404, detail="Экземпляр не найден.")
    edition_id, number = copy.edition_id, copy.inventory_number
    with attempt(db, COPY_FK) as op:
        queries.delete_copy(db, copy_id)
    if op.ok:
        flash(request, f"Экземпляр {number} удалён.")
    else:
        flash(request, op.error, "error")
    return redirect(f"/catalog/{edition_id}")
