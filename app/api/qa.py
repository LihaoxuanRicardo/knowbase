"""Knowledge answers and server-sent model deltas."""

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from app.core.clients import get_chat_model, get_embeddings
from app.schemas.qa import AskRequest
from app.services import rag

router = APIRouter(prefix="/api/qa", tags=["qa"])


@router.post("/ask")
async def ask(req: AskRequest):
    return await rag.answer(req.question, req.top_k)


@router.get("/stream")
async def ask_stream(
    question: str = Query(min_length=1, max_length=8000),
    top_k: int | None = Query(default=None, ge=1, le=30),
):
    question, k = rag.validate_query(question, top_k)
    # Check configuration before HTTP headers make errors irreversible.
    get_embeddings()
    get_chat_model()
    return StreamingResponse(
        rag.stream_answer(question, k), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
