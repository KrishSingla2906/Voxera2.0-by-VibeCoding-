"""Stage 3: FastAPI + WebSocket Streaming Server for Jarvis 3.0.

Key LangGraph concept demonstrated here:
- `graph.astream(..., stream_mode=["messages", "updates"])`:
  - `"messages"` streams LLM tokens (`AIMessageChunk`) as they are generated.
  - `"updates"` streams node state transitions (`assistant`, `tools`) so the UI
    can show a live LangGraph execution pipeline and tool-call cards.
- `graph.aget_state(config)`: Reads persisted conversation messages straight
  from the SQLite checkpointer (`data/jarvis_memory.db`).
"""

from contextlib import asynccontextmanager
import asyncio
from datetime import datetime
import json
from pathlib import Path
import uuid

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from pydantic import BaseModel

from app.brain.graph import now_str, open_async_graph
from app.brain.tools import TOOLS, _load_reminders
from app.config import BASE_DIR, CONTENT_DIR, DATA_DIR, IMAGES_DIR, REMINDERS_PATH, settings
from app.voice.stt import transcribe_audio_bytes
from app.voice.tts import synthesize_speech

FRONTEND_DIR = BASE_DIR / "frontend"
THREADS_META_PATH = DATA_DIR / "threads.json"


def _load_threads_meta() -> list[dict]:
    if not THREADS_META_PATH.exists():
        return []
    try:
        return json.loads(THREADS_META_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_threads_meta(threads: list[dict]) -> None:
    THREADS_META_PATH.write_text(json.dumps(threads, indent=2), encoding="utf-8")


def _upsert_thread_meta(thread_id: str, title: str | None = None) -> None:
    threads = _load_threads_meta()
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
    for item in threads:
        if item["id"] == thread_id:
            item["updated_at"] = now_iso
            if title and item.get("title") == "New Conversation":
                item["title"] = title[:42]
            _save_threads_meta(threads)
            return

    threads.insert(
        0,
        {
            "id": thread_id,
            "title": (title or "New Conversation")[:42],
            "updated_at": now_iso,
        },
    )
    _save_threads_meta(threads)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Keep the async LangGraph + SQLite checkpointer alive across requests."""
    async with open_async_graph() as graph:
        app.state.jarvis_graph = graph
        yield


app = FastAPI(title="Jarvis 3.0", lifespan=lifespan)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
app.mount("/media/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")
app.mount("/media/content", StaticFiles(directory=str(CONTENT_DIR)), name="content")


class TTSRequest(BaseModel):
    text: str


@app.get("/")
async def index():
    """Serve the Jarvis 3.0 HUD."""
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return {"status": "Jarvis 3.0 API running. Frontend HUD not built yet."}
    return FileResponse(index_file)


@app.get("/api/health")
async def health():
    """Return runtime metadata for the HUD header."""
    return {
        "status": "online",
        "assistant_name": settings.assistant_name,
        "username": settings.username,
        "model": settings.groq_model,
        "tools": [t.name for t in TOOLS],
    }


@app.get("/api/threads")
async def list_threads():
    """List saved conversation threads."""
    return {"threads": _load_threads_meta()}


@app.post("/api/threads")
async def create_thread():
    """Create a fresh conversation thread ID."""
    thread_id = uuid.uuid4().hex[:10]
    _upsert_thread_meta(thread_id, "New Conversation")
    return {"id": thread_id, "title": "New Conversation"}


@app.get("/api/threads/{thread_id}/history")
async def thread_history(thread_id: str):
    """Read persisted messages from LangGraph's SQLite checkpointer."""
    graph = app.state.jarvis_graph
    state = await graph.aget_state({"configurable": {"thread_id": thread_id}})
    messages = state.values.get("messages", []) if state and state.values else []

    formatted = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            formatted.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            if msg.tool_calls:
                formatted.append(
                    {
                        "role": "tool_calls",
                        "calls": [{"name": tc["name"], "args": tc["args"]} for tc in msg.tool_calls],
                    }
                )
            if msg.content:
                formatted.append({"role": "assistant", "content": msg.content})
        elif isinstance(msg, ToolMessage):
            formatted.append(
                {"role": "tool_result", "name": msg.name or "tool", "output": str(msg.content)}
            )
    return {"thread_id": thread_id, "messages": formatted}


@app.delete("/api/threads/{thread_id}")
async def delete_thread(thread_id: str):
    """Remove a thread from the sidebar list."""
    threads = [t for t in _load_threads_meta() if t["id"] != thread_id]
    _save_threads_meta(threads)
    return {"deleted": thread_id}


@app.get("/api/reminders")
async def get_reminders():
    """Return all saved reminders."""
    return {"reminders": _load_reminders()}


@app.delete("/api/reminders/{reminder_id}")
async def remove_reminder(reminder_id: str):
    """Delete a saved reminder by ID."""
    reminders = _load_reminders()
    updated = [r for r in reminders if r.get("id") != reminder_id]
    if len(updated) == len(reminders):
        raise HTTPException(status_code=404, detail="Reminder not found")
    REMINDERS_PATH.write_text(json.dumps(updated, indent=2), encoding="utf-8")
    return {"deleted": reminder_id}


@app.post("/api/tts")
async def tts_endpoint(payload: TTSRequest):
    """Synthesize assistant text to MP3 audio via edge-tts."""
    audio_bytes = await synthesize_speech(payload.text)
    if not audio_bytes:
        return Response(status_code=204)
    return Response(content=audio_bytes, media_type="audio/mpeg")


@app.post("/api/stt")
async def stt_endpoint(request: Request):
    """Transcribe recorded microphone audio via Groq Whisper."""
    audio_bytes = await request.body()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio recording")
    ctype = request.headers.get("content-type", "audio/webm").lower()
    ext = "ogg" if "ogg" in ctype else "mp4" if "mp4" in ctype else "webm"
    try:
        text = await asyncio.to_thread(
            transcribe_audio_bytes, audio_bytes, f"recording.{ext}"
        )
        return {"text": text}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}")


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """Stream LangGraph tokens, node updates, and tool calls over WebSocket."""
    await websocket.accept()
    graph = app.state.jarvis_graph

    try:
        while True:
            raw = await websocket.receive_text()
            payload = json.loads(raw)
            user_text = (payload.get("message") or "").strip()
            thread_id = payload.get("thread_id") or uuid.uuid4().hex[:10]

            if not user_text:
                continue

            _upsert_thread_meta(thread_id, title=user_text)
            await websocket.send_json({"type": "start", "thread_id": thread_id})

            config = {"configurable": {"thread_id": thread_id}}
            full_text = ""

            try:
                async for mode, chunk in graph.astream(
                    {"messages": [HumanMessage(content=user_text)], "current_time": now_str()},
                    config=config,
                    stream_mode=["messages", "updates"],
                ):
                    if mode == "messages":
                        msg_chunk, metadata = chunk
                        if (
                            isinstance(msg_chunk, AIMessageChunk)
                            and metadata.get("langgraph_node") == "assistant"
                            and msg_chunk.content
                        ):
                            token = msg_chunk.content
                            full_text += token
                            await websocket.send_json({"type": "token", "content": token})

                    elif mode == "updates":
                        for node_name, node_output in chunk.items():
                            await websocket.send_json({"type": "node", "node": node_name})
                            msgs = node_output.get("messages", []) if isinstance(node_output, dict) else []
                            for msg in msgs:
                                if isinstance(msg, AIMessage) and msg.tool_calls:
                                    for tc in msg.tool_calls:
                                        await websocket.send_json(
                                            {
                                                "type": "tool_start",
                                                "name": tc["name"],
                                                "args": tc["args"],
                                            }
                                        )
                                elif isinstance(msg, ToolMessage):
                                    await websocket.send_json(
                                        {
                                            "type": "tool_result",
                                            "name": msg.name or "tool",
                                            "output": str(msg.content),
                                        }
                                    )

                await websocket.send_json(
                    {"type": "done", "thread_id": thread_id, "full_text": full_text}
                )
            except Exception as exc:
                await websocket.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        return
