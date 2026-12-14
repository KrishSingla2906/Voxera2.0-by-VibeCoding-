"""Stage 2: LangGraph StateGraph Agent with Tools and SQLite Checkpointing.

Key LangGraph concepts demonstrated here:
1. StateGraph(JarvisState): Defines the nodes and edges of Jarvis's reasoning loop.
2. Node `assistant`: Calls ChatGroq bound with `TOOLS` (`llm.bind_tools(TOOLS)`).
3. Conditional Edge `tools_condition`: Inspects the last AIMessage — if it contains
   `tool_calls`, routes to `tools`; otherwise finishes (`END`).
4. Cycle `tools -> assistant`: After tools run, Jarvis inspects the `ToolMessage`
   results and synthesizes a clear, natural final response (or chains another tool).
5. Checkpointer (`SqliteSaver` / `AsyncSqliteSaver`): Persists full conversation
   history per `thread_id` in `data/jarvis_memory.db`.
"""

from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
import sqlite3

from langchain_core.messages import SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.brain.llm import get_llm
from app.brain.state import JarvisState
from app.brain.tools import TOOLS
from app.config import DB_PATH, settings


def _build_system_prompt(current_time: str) -> SystemMessage:
    """Create the dynamic system instruction for Jarvis."""
    return SystemMessage(
        content=(
            f"You are {settings.assistant_name}, a sharp, helpful, and personable AI assistant "
            f"built for {settings.username}.\n"
            f"Current local date and time: {current_time}\n\n"
            "Guidelines:\n"
            "- Use your tools whenever the user asks for live/current info, web search, opening or "
            "closing apps, YouTube, volume control, writing saved content, reminders, or images.\n"
            "- If the user asks you to write content (like an email, essay, or code) AND save or "
            "open it, write the full content first and pass it to `write_content`.\n"
            "- Keep answers clear, well-structured, and concise unless asked for deep detail.\n"
            "- If the user asks to open or play something in a specific browser (like Brave, Chrome, "
            "or Edge), pass `browser='brave'` / `'chrome'` / `'edge'` to `open_app`, `youtube_search`, "
            "or `play_youtube`.\n"
            "- Never claim an app was opened or closed unless the tool output actually confirms it. "
            "If a tool says it failed or cannot close a single tab, report that honestly.\n"
            "- If a tool returns a `/media/images/...` path, include that exact path in your reply "
            "so the UI can render the generated image.\n"
            "- If a tool returns a `https://...` URL (such as YouTube or a website), include that "
            "clickable URL in your reply as well."
        )
    )


def _build_graph(assistant_fn) -> StateGraph:
    """Assemble the shared LangGraph topology around the given assistant node."""
    builder = StateGraph(JarvisState)
    builder.add_node("assistant", assistant_fn)
    builder.add_node("tools", ToolNode(TOOLS))

    builder.add_edge(START, "assistant")
    builder.add_conditional_edges("assistant", tools_condition)
    builder.add_edge("tools", "assistant")
    return builder


def _create_workflow() -> StateGraph:
    """Build the async LangGraph StateGraph for FastAPI streaming."""
    llm_with_tools = get_llm(temperature=0.4).bind_tools(TOOLS)

    async def async_assistant_node(state: JarvisState) -> dict:
        current_time = state.get("current_time") or datetime.now().strftime(
            "%A, %d %B %Y %H:%M:%S"
        )
        system_msg = _build_system_prompt(current_time)
        response = await llm_with_tools.ainvoke([system_msg, *state["messages"]])
        return {"messages": [response]}

    return _build_graph(async_assistant_node)


def _create_sync_workflow() -> StateGraph:
    """Build a synchronous variant of the graph for CLI scripts."""
    llm_with_tools = get_llm(temperature=0.4).bind_tools(TOOLS)

    def assistant_node(state: JarvisState) -> dict:
        current_time = state.get("current_time") or datetime.now().strftime(
            "%A, %d %B %Y %H:%M:%S"
        )
        system_msg = _build_system_prompt(current_time)
        response = llm_with_tools.invoke([system_msg, *state["messages"]])
        return {"messages": [response]}

    return _build_graph(assistant_node)


@contextmanager
def open_sync_graph():
    """Open the compiled Jarvis LangGraph backed by SQLite for synchronous scripts."""
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    try:
        checkpointer = SqliteSaver(conn)
        graph = _create_sync_workflow().compile(checkpointer=checkpointer)
        yield graph
    finally:
        conn.close()


@asynccontextmanager
async def open_async_graph():
    """Open the compiled async Jarvis LangGraph backed by AsyncSqliteSaver."""
    async with AsyncSqliteSaver.from_conn_string(str(DB_PATH)) as checkpointer:
        graph = _create_workflow().compile(checkpointer=checkpointer)
        yield graph


def now_str() -> str:
    """Return formatted local timestamp for graph state."""
    return datetime.now().strftime("%A, %d %B %Y %I:%M %p")
