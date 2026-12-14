# Jarvis 3.0 — LangChain & LangGraph Edition

A ground-up rebuild of **Jarvis 2.0** using **LangChain**, **LangGraph**, **Groq (`langchain-groq`)**, **FastAPI**, **edge-tts**, and a reactive **Jarvis Web HUD**.

## Project Map (Your LangChain & LangGraph Learning Guide)

1. **`app/brain/llm.py`** — **LangChain Core**
   - `ChatGroq` model setup
   - LCEL pipe composition (`prompt | llm`)
   - Pydantic `.with_structured_output(..., method="json_schema")`
2. **`app/brain/state.py`** — **LangGraph State**
   - `JarvisState(TypedDict)` with `Annotated[list[AnyMessage], add_messages]`
3. **`app/brain/tools.py`** — **LangChain `@tool` Suite**
   - `web_search`, `open_app`, `close_app`, `play_youtube`, `youtube_search`, `system_control`, `write_content`, `set_reminder`, `list_reminders`, `generate_image`
4. **`app/brain/graph.py`** — **LangGraph Agent Loop & Memory**
   - `StateGraph` with `assistant` <-> `tools` cycle (`ToolNode` + `tools_condition`)
   - Persistent conversation memory via `SqliteSaver` / `AsyncSqliteSaver` (`data/jarvis_memory.db`)
5. **`app/server.py` & `app/voice/tts.py`** — **Streaming & Voice**
   - `graph.astream(..., stream_mode=["messages", "updates"])` over WebSockets
   - Async `edge-tts` MP3 synthesis (`/api/tts`)
6. **`frontend/`** — **Jarvis 3.0 HUD**
   - Reactive Jarvis Core Orb, Live LangGraph Execution Visualizer, text + browser mic input, saved threads, and reminders panel.

## Quick Start

```powershell
# 1. Run Stage 1 (LangChain Core) demo
.\.venv\Scripts\python.exe -m scripts.stage1_demo

# 2. Run Stage 2 (LangGraph Tools & SQLite Memory) demo
.\.venv\Scripts\python.exe -m scripts.stage2_demo

# 3. Start Jarvis 3.0 HUD (double-click start_jarvis.bat, or run:)
.\.venv\Scripts\uvicorn.exe app.server:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000** in Chrome or Edge.
