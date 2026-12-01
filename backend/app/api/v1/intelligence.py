"""Codebase intelligence, semantic search, repository summary, and developer chat endpoints."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, status

logger = logging.getLogger(__name__)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_owned_repository, rate_limit_dependency
from app.database.session import get_db
from app.intelligence import rag
from app.models.agents import Conversation
from app.models.repository import Repository
from app.models.user import User, UserSettings
from app.schemas.intelligence import (
    ChatRequest,
    ChatResponse,
    ConversationCreateRequest,
    ConversationResponse,
    MessageResponse,
    SearchHitResponse,
    SemanticSearchRequest,
)

router = APIRouter(prefix="/intelligence", tags=["Code Intelligence"])


async def _get_preferred_provider(db: AsyncSession, user: User) -> str | None:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    cfg = res.scalar_one_or_none()
    return cfg.preferred_ai_provider if cfg else None


@router.post("/search", response_model=list[SearchHitResponse])
async def search_codebase(
    payload: SemanticSearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SearchHitResponse]:
    repo = await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    hits = await rag.semantic_search(
        db,
        repo.id,
        payload.query,
        top_k=payload.top_k,
        language=payload.language,
        file_path_prefix=payload.file_path_prefix,
    )
    return [SearchHitResponse(**h) for h in hits]


@router.get("/{repository_id}/summary")
async def get_repository_summary(
    repo: Repository = Depends(get_owned_repository),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    pref = await _get_preferred_provider(db, current_user)
    return await rag.generate_repository_summary(db, repo, preferred_provider=pref)


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationResponse]:
    res = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    return [
        ConversationResponse(
            id=c.id,
            repository_id=c.repository_id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
            messages=[],
        )
        for c in res.scalars().all()
    ]


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    if payload.repository_id:
        await get_owned_repository(payload.repository_id, current_user=current_user, db=db)
    conv = Conversation(
        user_id=current_user.id,
        repository_id=payload.repository_id,
        title=payload.title or "New Conversation",
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        repository_id=conv.repository_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[],
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationResponse:
    res = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
    )
    conv = res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return ConversationResponse.model_validate(conv)


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    res = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == current_user.id
        )
    )
    conv = res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    await db.delete(conv)
    await db.commit()
    return {"message": "Conversation deleted."}


@router.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(rate_limit_dependency("ai"))],
)
async def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatResponse:
    conv, repo = await _resolve_chat_context(db, current_user, payload)
    pref = await _get_preferred_provider(db, current_user)
    user_msg, assistant_msg = await rag.chat_with_repository(
        db, conv, payload.message, repo=repo, preferred_provider=pref
    )
    return ChatResponse(
        conversation_id=conv.id,
        user_message=MessageResponse.model_validate(user_msg),
        assistant_message=MessageResponse.model_validate(assistant_msg),
    )


@router.post(
    "/chat/stream",
    dependencies=[Depends(rate_limit_dependency("ai"))],
)
async def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    conv, repo = await _resolve_chat_context(db, current_user, payload)
    pref = await _get_preferred_provider(db, current_user)

    async def event_generator():
        try:
            async for evt in rag.stream_chat_with_repository(
                db, conv, payload.message, repo=repo, preferred_provider=pref
            ):
                event_name = evt["event"]
                data = evt["data"]
                # Normalise: always wrap primitives so the client parses a JSON object
                if isinstance(data, str):
                    payload_json = json.dumps({"content": data})
                else:
                    payload_json = json.dumps(data)
                yield f"event: {event_name}\ndata: {payload_json}\n\n"
        except Exception as exc:
            logger.exception("SSE stream error: %s", exc)
            yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _resolve_chat_context(
    db: AsyncSession, current_user: User, payload: ChatRequest
) -> tuple[Conversation, Repository | None]:
    conv: Conversation | None = None
    if payload.conversation_id:
        res = await db.execute(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == current_user.id,
            )
        )
        conv = res.scalar_one_or_none()
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    repo_id = payload.repository_id or (conv.repository_id if conv else None)
    repo: Repository | None = None
    if repo_id:
        repo = await get_owned_repository(repo_id, current_user=current_user, db=db)

    if not conv:
        conv = Conversation(
            user_id=current_user.id,
            repository_id=repo.id if repo else None,
            title=payload.message[:80],
        )
        db.add(conv)
        await db.commit()
        await db.refresh(conv)

    return conv, repo
