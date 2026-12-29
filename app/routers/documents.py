from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Form, Query, UploadFile

from app.config.settings import settings
from app.dependencies import DB, Admin, CurrentUser
from app.schemas.documents import Category, DocumentStatus, DocumentUpdate
from app.services import documents

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])


@router.post("", status_code=201, max_body_size=settings.max_upload_size_bytes)
def upload(db: DB, admin: Admin, files: list[UploadFile], category: Annotated[Category, Form()]):
    return documents.upload_files(db, admin["id"], files, category)


@router.get("")
def list_documents(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    search: str | None = Query(None, max_length=255),
    category: Category | None = None,
    status: DocumentStatus | None = None,
    sort_by: Literal["created_at", "title"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
):
    return documents.list_documents(db, page, page_size, search, category, status, sort_by, order)


@router.get("/{id}")
def get_document(id: UUID, db: DB, user: CurrentUser):
    return documents.get_document(db, id)


@router.patch("/{id}")
def update_document(id: UUID, payload: DocumentUpdate, db: DB, admin: Admin):
    return documents.update_document(db, id, payload)


@router.delete("/{id}", status_code=204)
def delete_document(id: UUID, db: DB, admin: Admin):
    documents.delete_document(db, id)


@router.get("/{id}/download")
def download_document(id: UUID, db: DB, user: CurrentUser):
    return documents.download(db, id)


@router.post("/{id}/reprocess")
def reprocess_document(id: UUID, db: DB, admin: Admin):
    return documents.reprocess(db, id)
