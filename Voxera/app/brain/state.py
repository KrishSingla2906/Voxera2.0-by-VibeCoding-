"""Stage 2: LangGraph State definition.

Key LangGraph concept — State & Reducers:
- Every node in a LangGraph `StateGraph` receives the current `JarvisState` dict
  and returns a partial dict of updates.
- `Annotated[list[AnyMessage], add_messages]` tells LangGraph *how* to merge
  `messages`: instead of replacing the list, it appends new messages (and
  updates existing ones if they share an ID).
"""

from typing import Annotated, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class JarvisState(TypedDict):
    """Shared state flowing through every node of the Jarvis LangGraph."""

    messages: Annotated[list[AnyMessage], add_messages]
    current_time: str
