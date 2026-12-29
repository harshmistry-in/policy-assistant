import logging

from fastapi import HTTPException
from supabase import Client

from app.config.settings import settings
from app.schemas.chat import ChatRequest, SearchRequest
from app.services import gemini

logger = logging.getLogger(__name__)


def search(db: Client, payload: SearchRequest):
    # Avoid a paid embedding request when nothing is available to search.
    documents = db.table("documents").select("id").eq("status", "ready")
    if payload.category:
        documents = documents.eq("category", payload.category)
    if payload.document_id:
        documents = documents.eq("id", str(payload.document_id))
    if not documents.limit(1).execute().data:
        logger.info("Search skipped: no matching ready documents")
        return []

    vector = gemini.embed([f"task: search result | query: {payload.query}"])[0]
    hits = (
        db.rpc(
            "match_chunks",
            {
                "query_vector": vector,
                "min_score": settings.similarity_threshold,
                "top_k": payload.top_k,
                "category_filter": payload.category,
                "document_filter": str(payload.document_id) if payload.document_id else None,
            },
        )
        .execute()
        .data
    )
    logger.info("Search completed matches=%d", len(hits))
    return hits


def list_conversations(db, user_id):
    return (
        db.table("conversations")
        .select("id,title,created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


def get_conversation(db, user_id, conversation_id):
    rows = (
        db.table("conversations")
        .select("id,title,created_at")
        .eq("user_id", user_id)
        .eq("id", str(conversation_id))
        .execute()
        .data
    )
    if not rows:
        # Don't reveal whether an ID belongs to another user.
        raise HTTPException(404, "Conversation not found.")
    conversation = rows[0]
    conversation["messages"] = (
        db.table("messages")
        .select("id,role,content,sources,created_at")
        .eq("conversation_id", str(conversation_id))
        .order("position")
        .execute()
        .data
    )
    return conversation


def chat(db: Client, user_id: str, payload: ChatRequest):
    question = payload.question
    history = []
    query = question
    if payload.conversation_id:
        conversation = get_conversation(db, user_id, payload.conversation_id)
        # The last two turns give short follow-ups a topic.
        history = [
            {"role": m["role"], "text": m["content"][:800]} for m in conversation["messages"][-4:]
        ]
        previous = [m["text"] for m in history if m["role"] == "user"]
        query = " ".join(previous + [question])[-2000:]

    hits = search(db, SearchRequest(query=query))
    answer, sources = gemini.answer(question, history, hits)
    logger.info(
        "Chat follow_up=%s sources=%d fallback=%s",
        bool(payload.conversation_id),
        len(sources),
        answer == gemini.FALLBACK,
    )

    if not payload.conversation_id:
        conversation = (
            db.table("conversations")
            .insert({"user_id": user_id, "title": question[:100]})
            .execute()
            .data[0]
        )

    # Save both messages together so a failed insert never leaves half a turn.
    cid = conversation["id"]
    rows = (
        db.table("messages")
        .insert(
            [
                {"conversation_id": cid, "role": "user", "content": question, "sources": []},
                {
                    "conversation_id": cid,
                    "role": "assistant",
                    "content": answer,
                    "sources": sources,
                },
            ]
        )
        .execute()
        .data
    )
    reply = next(row for row in rows if row["role"] == "assistant")
    return {"conversation_id": cid, "message_id": reply["id"], "answer": answer, "sources": sources}
