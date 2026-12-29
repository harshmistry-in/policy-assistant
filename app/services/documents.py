import logging
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from httpx import HTTPError
from postgrest import APIError
from storage3.utils import StorageException
from supabase import Client

from app.config.settings import settings
from app.errors import error_body, translate
from app.services import gemini
from app.services.pdf import extract_pages, make_chunks

logger = logging.getLogger(__name__)


def bucket(db: Client):
    return db.storage.from_(settings.supabase_storage_bucket)


def get_document(db: Client, document_id) -> dict:
    rows = db.table("documents").select("*").eq("id", str(document_id)).execute().data
    if not rows:
        raise HTTPException(404, "Document not found.")
    return rows[0]


def list_documents(db, page, page_size, search, category, status, sort_by, order):
    query = db.table("documents").select("*")
    if search:
        query = query.ilike("title", f"%{search}%")
    if category:
        query = query.eq("category", category)
    if status:
        query = query.eq("status", status)

    start = (page - 1) * page_size
    return (
        query.order(sort_by, desc=order == "desc")
        .order("id")
        .range(start, start + page_size - 1)
        .execute()
        .data
    )


def document_update(db, changes):
    # Add a UTC timestamp to every document edit made by the API.
    changes["updated_at"] = datetime.now(UTC).isoformat()
    return db.table("documents").update(changes)


def update_document(db, document_id, payload):
    changes = payload.model_dump(exclude_none=True)
    rows = document_update(db, changes).eq("id", str(document_id)).execute().data
    if not rows:
        raise HTTPException(404, "Document not found.")
    return rows[0]


def process_document(db, doc, pages=None):
    logger.info("Processing document_id=%s retry=%s", doc["id"], pages is None)
    try:
        if pages is None:  # A retry reads the existing private PDF.
            db.table("chunks").delete().eq("document_id", doc["id"]).execute()
            pages = extract_pages(bucket(db).download(doc["storage_path"]))
        chunks = make_chunks(pages)
        texts = [f"title: {doc['title']} | text: {row['content']}" for row in chunks]
        logger.info("Embedding pages=%d chunks=%d", len(pages), len(chunks))
        vectors = gemini.embed(texts)
        for row, vector in zip(chunks, vectors, strict=True):
            row["embedding"] = vector

        # SQL saves the chunks, ready status and timestamp together.
        db.rpc("save_chunks", {"doc_id": doc["id"], "items": chunks}).execute()
    except (HTTPException, APIError, HTTPError, StorageException) as exc:
        status, message = translate(exc)
        logger.error(
            "Processing failed document_id=%s status=%d error=%s",
            doc["id"],
            status,
            type(exc).__name__,
        )
        document_update(db, {"status": "failed", "error_message": message}).eq(
            "id", doc["id"]
        ).execute()
        raise HTTPException(status, message) from exc
    logger.info("Document ready document_id=%s chunks=%d", doc["id"], len(chunks))
    return get_document(db, doc["id"])


def upload_one(db, user_id, file, category):
    data = file.file.read()
    pages = extract_pages(data)
    checksum = sha256(data).hexdigest()
    if db.table("documents").select("id").eq("checksum", checksum).execute().data:
        raise HTTPException(409, "PDF already uploaded.")

    name = Path(file.filename or "document.pdf").name
    # A random path avoids collisions and keeps user filenames out of storage URLs.
    path = f"{uuid4()}.pdf"
    metadata = {
        "title": Path(name).stem.strip() or "Document",
        "file_name": name,
        "storage_path": path,
        "category": category,
        "size_bytes": len(data),
        "page_count": len(pages),
        "checksum": checksum,
        "uploaded_by": user_id,
    }
    bucket(db).upload(path, data, {"content-type": "application/pdf"})
    try:
        doc = db.table("documents").insert(metadata).execute().data[0]
    except APIError:
        # The unique checksum also catches two simultaneous uploads.
        bucket(db).remove([path])
        raise
    return process_document(db, doc, pages)


def upload_files(db, user_id, files, category):
    results = []
    for number, file in enumerate(files, 1):
        logger.info("Upload file=%d/%d", number, len(files))
        try:
            doc = upload_one(db, user_id, file, category)
            results.append({"file_name": file.filename, "document": doc})
        except (HTTPException, APIError, HTTPError, StorageException) as exc:
            status, message = translate(exc)
            logger.log(
                logging.ERROR if status >= 500 else logging.WARNING,
                "Upload failed file=%d/%d status=%d error=%s",
                number,
                len(files),
                status,
                type(exc).__name__,
            )
            if len(files) == 1:
                raise HTTPException(status, message) from exc
            # A bad file should not discard the other files in this request.
            results.append(
                {"file_name": file.filename, "status_code": status, **error_body(status, message)}
            )
    return results


def reprocess(db, document_id):
    doc = get_document(db, document_id)
    if doc["status"] == "processing":
        raise HTTPException(409, "Document is already processing.")
    rows = (
        document_update(db, {"status": "processing", "error_message": None})
        .eq("id", doc["id"])
        .neq("status", "processing")
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(409, "Document is already processing.")
    return process_document(db, rows[0])


def download(db, document_id):
    doc = get_document(db, document_id)
    seconds = settings.signed_url_expiry_seconds
    result = bucket(db).create_signed_url(doc["storage_path"], seconds)
    if not result["signedURL"]:
        raise HTTPException(503, "Download link unavailable.")
    return {"url": result["signedURL"], "expires_in": seconds}


def delete_document(db, document_id):
    doc = get_document(db, document_id)
    bucket(db).remove([doc["storage_path"]])
    # The foreign key deletes this document's chunks and embeddings.
    db.table("documents").delete().eq("id", doc["id"]).execute()
