"""Stage 1: LangChain ChatGroq setup, LCEL chains, and Structured Outputs.

Key LangChain concepts demonstrated here:
1. ChatModel (`ChatGroq`): Unified interface — swap providers without rewriting logic.
2. PromptTemplate (`ChatPromptTemplate`): Reusable structured prompts with placeholders.
3. LCEL (`prompt | llm`): Pipe operator composes runnable steps that support `.invoke()`,
   `.ainvoke()`, and `.stream()` automatically.
4. Structured Output (`.with_structured_output(PydanticModel)`): Replaces brittle
   `response.split(",")` parsing from Jarvis 2.0 with guaranteed typed JSON.
"""

from typing import Literal
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from app.config import settings


class PlannedTask(BaseModel):
    """A single structured action extracted from a user's request."""

    category: Literal[
        "general",
        "realtime",
        "open_app",
        "close_app",
        "play_youtube",
        "youtube_search",
        "generate_image",
        "system",
        "content",
        "reminder",
        "exit",
    ] = Field(description="The capability category needed for this sub-task.")
    target: str = Field(
        description="The concise query, app name, topic, song, or command parameter."
    )


class IntentPlan(BaseModel):
    """Structured decision plan (the LangChain upgrade to Jarvis 2.0's FirstLayerDMM)."""

    tasks: list[PlannedTask] = Field(
        description="Ordered list of one or more tasks implied by the user prompt."
    )
    reasoning: str = Field(
        description="One-sentence explanation of why these categories were chosen."
    )


def get_llm(model: str | None = None, temperature: float = 0.4) -> ChatGroq:
    """Create a ChatGroq model instance using the configured API key."""
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is missing in .env")
    return ChatGroq(
        api_key=settings.groq_api_key,
        model=model or settings.groq_model,
        temperature=temperature,
    )


def get_fast_llm(temperature: float = 0.0) -> ChatGroq:
    """Create a fast, deterministic Groq model ideal for classification/routing."""
    return get_llm(model=settings.groq_fast_model, temperature=temperature)


def build_intent_chain():
    """Return an LCEL chain that converts free-form text into a typed `IntentPlan`."""
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are Jarvis's intent planner. Break the user's message into one or more "
                "discrete tasks. Rules:\n"
                "- Use 'realtime' for any current/live info, news, prices, weather, or web lookup.\n"
                "- Use 'general' for normal conversation, Q&A, or explaining concepts.\n"
                "- Use 'content' ONLY when asked to write/draft an essay, email, letter, or code file.\n"
                "- Use 'open_app', 'close_app', 'play_youtube', 'youtube_search', 'system', "
                "'reminder', 'generate_image', or 'exit' for those specific actions.",
            ),
            ("human", "{query}"),
        ]
    )
    structured_llm = get_fast_llm(temperature=0.0).with_structured_output(
        IntentPlan, method="json_schema"
    )
    return prompt | structured_llm


def build_chat_chain():
    """Return a basic streaming LCEL chat chain for Stage 1 testing."""
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                f"You are {settings.assistant_name}, a sharp, concise AI assistant helping "
                f"{settings.username}. Be accurate, helpful, and natural.",
            ),
            ("human", "{query}"),
        ]
    )
    return prompt | get_llm(temperature=0.6)
