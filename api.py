"""HTTP API for the manufacturing agent.

Run locally:  uvicorn api:app --reload
Try it:       http://127.0.0.1:8000/docs
"""
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agent import SYSTEM_PROMPT, chat

app = FastAPI(title="mfg-agent")

# session_id -> message history. Kept in memory, so it is lost on restart.
sessions = {}


class ChatRequest(BaseModel):
    question: str
    session_id: str | None = None  # leave empty to start a new conversation


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    tool_calls: list
    seconds: float


@app.get("/health")
def health():
    return {"status": "ok"}


# Plain `def`, not `async def`: chat() is a slow blocking call, and FastAPI runs
# plain-def endpoints in a thread pool so one request doesn't block the others.
@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    # 1. Find the conversation, or start a new one
    session_id = req.session_id or str(uuid.uuid4())
    messages = sessions.setdefault(session_id, [{"role": "system", "content": SYSTEM_PROMPT}])

    # 2. Add the question and run one agent turn (same rollback as main() in agent.py)
    n_before = len(messages)
    messages.append({"role": "user", "content": req.question})
    try:
        answer, log = chat(messages, verbose=False)
    except Exception as e:
        del messages[n_before:]
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}")

    # 3. Send the result back
    return ChatResponse(
        session_id=session_id,
        answer=answer,
        tool_calls=log["tool_calls"],
        seconds=log["seconds"],
    )
