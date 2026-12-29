from uuid import UUID

from fastapi import APIRouter

from app.dependencies import DB, CurrentUser
from app.schemas.chat import ChatRequest, SearchRequest
from app.services import chat

router = APIRouter(prefix="/api/v1", tags=["Search and chat"])


@router.post("/search")
def search(payload: SearchRequest, db: DB, user: CurrentUser):
    return chat.search(db, payload)


@router.post("/chat")
def ask(payload: ChatRequest, db: DB, user: CurrentUser):
    return chat.chat(db, user["id"], payload)


@router.get("/conversations")
def conversations(db: DB, user: CurrentUser):
    return chat.list_conversations(db, user["id"])


@router.get("/conversations/{id}")
def conversation(id: UUID, db: DB, user: CurrentUser):
    return chat.get_conversation(db, user["id"], id)
