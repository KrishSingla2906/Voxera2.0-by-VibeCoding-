"""Stage 2: LangChain @tool suite for Jarvis 3.0.

Key LangChain concept — `@tool`:
- Each `@tool` function exposes its name, docstring, and type-annotated arguments
  as a JSON schema to the LLM (`llm.bind_tools(TOOLS)`).
- The LLM decides *when* to call a tool and with *what* arguments; LangGraph's
  `ToolNode` executes the Python function and returns a `ToolMessage`.
"""

from datetime import datetime
import json
import os
import re
import shutil
import subprocess
from typing import Literal
from urllib.parse import quote_plus
import uuid

from ddgs import DDGS
import httpx
from langchain_core.tools import tool

from app.config import CONTENT_DIR, IMAGES_DIR, REMINDERS_PATH, settings

KNOWN_WEBSITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "reddit": "https://www.reddit.com",
    "linkedin": "https://www.linkedin.com",
    "spotify": "https://open.spotify.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
}


def _slugify(text: str, fallback: str = "file") -> str:
    """Turn arbitrary text into a safe filename slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip().lower()).strip("_")
    return cleaned[:48] or fallback


BROWSER_CANDIDATES: dict[str, tuple[str, list[str]]] = {
    "brave": (
        "brave",
        [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        ],
    ),
    "chrome": (
        "chrome",
        [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ],
    ),
    "edge": (
        "msedge",
        [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
    ),
    "firefox": (
        "firefox",
        [
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
        ],
    ),
}

BROWSER_ALIASES: dict[str, str] = {
    "brave": "brave",
    "brave browser": "brave",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "edge",
    "microsoft edge": "edge",
    "msedge": "edge",
    "firefox": "firefox",
    "mozilla firefox": "firefox",
}

PROCESS_MAP: dict[str, list[str]] = {
    "brave": ["brave.exe"],
    "brave browser": ["brave.exe"],
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "microsoft edge": ["msedge.exe"],
    "msedge": ["msedge.exe"],
    "firefox": ["firefox.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["CalculatorApp.exe", "calc.exe"],
    "calc": ["CalculatorApp.exe", "calc.exe"],
    "paint": ["mspaint.exe"],
    "mspaint": ["mspaint.exe"],
    "spotify": ["Spotify.exe"],
    "discord": ["Discord.exe"],
    "vscode": ["Code.exe"],
    "vs code": ["Code.exe"],
    "cmd": ["cmd.exe"],
}


def _resolve_browser(browser: str | None) -> tuple[str | None, str | None]:
    """Resolve a requested browser name to `(canonical_name, executable_path)`."""
    if not browser:
        return None, None
    key = BROWSER_ALIASES.get(browser.strip().lower(), browser.strip().lower())
    if key not in BROWSER_CANDIDATES:
        return key, None
    exe_name, paths = BROWSER_CANDIDATES[key]
    found = shutil.which(exe_name) or next((p for p in paths if os.path.exists(p)), None)
    return key, found


def _open_url(url: str, browser: str | None = None) -> str | None:
    """Launch a URL via the specified browser or Windows default browser. Returns error string on failure."""
    if browser:
        canonical, exe = _resolve_browser(browser)
        if not exe:
            return f"Browser '{browser}' was not found on this Windows machine."
        subprocess.Popen(
            [exe, url],
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
        return None

    try:
        os.startfile(url)
    except Exception:
        subprocess.Popen(
            ["cmd", "/c", "start", "", url],
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
    return None


WINDOWS_BUILTIN_APPS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "mspaint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "cmd": ["cmd.exe"],
    "command prompt": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "task manager": ["taskmgr.exe"],
}


@tool
def web_search(query: str) -> str:
    """Search the web in real time for news, facts, weather, prices, or current events."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
        if not results:
            return f"No live search results found for '{query}'."

        lines = [f"Search results for '{query}':"]
        for i, item in enumerate(results, 1):
            title = item.get("title", "Untitled")
            href = item.get("href", "")
            body = item.get("body", "")
            lines.append(f"{i}. {title}\n   URL: {href}\n   Snippet: {body}")
        return "\n".join(lines)
    except Exception as exc:
        return f"Web search failed: {exc}"


@tool
def open_app(app_or_site: str, browser: str | None = None) -> str:
    """Open a Windows app (e.g. 'brave', 'chrome', 'notepad', 'calculator') or website, optionally in a specific browser ('brave', 'chrome', 'edge', 'firefox')."""
    target = app_or_site.strip()
    lower = target.lower()

    if lower in BROWSER_ALIASES:
        canonical, exe = _resolve_browser(lower)
        if not exe:
            return f"Could not find {target} installed on this machine."
        subprocess.Popen(
            [exe],
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
        return f"Opened {canonical} browser."

    if lower.startswith(("http://", "https://")) or ("." in lower and " " not in lower):
        url = target if lower.startswith(("http://", "https://")) else f"https://{target}"
        err = _open_url(url, browser=browser)
        if err:
            return err
        via = f" in {browser}" if browser else ""
        return f"Opened website{via}: {url}"

    if lower in KNOWN_WEBSITES:
        url = KNOWN_WEBSITES[lower]
        err = _open_url(url, browser=browser)
        if err:
            return err
        via = f" in {browser}" if browser else ""
        return f"Opened {target}{via}: {url}"

    if lower in WINDOWS_BUILTIN_APPS:
        subprocess.Popen(
            WINDOWS_BUILTIN_APPS[lower],
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
        return f"Opened application '{target}'."

    try:
        from AppOpener import open as app_open

        app_open(target, match_closest=True, output=False, throw_error=True)
        return f"Opened application '{target}'."
    except Exception:
        search_url = f"https://www.google.com/search?q={quote_plus(target)}"
        err = _open_url(search_url, browser=browser)
        if err:
            return err
        return f"Could not find desktop app '{target}', opened web search: {search_url}"


@tool
def close_app(app_name: str) -> str:
    """Close a running Windows application or browser by name (e.g. 'chrome', 'brave', 'edge', 'notepad', 'calculator')."""
    target = app_name.strip()
    lower = target.lower()

    if lower in ("youtube", "youtube tab", "tab", "video"):
        return (
            "Individual browser tabs cannot be closed directly by process name. "
            "Specify the browser (e.g. 'chrome' or 'brave') if you want me to close the browser."
        )

    if lower in PROCESS_MAP:
        closed_any = False
        for proc in PROCESS_MAP[lower]:
            res = subprocess.run(
                ["taskkill", "/IM", proc, "/F"],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                closed_any = True
        if closed_any:
            return f"Closed '{target}'."
        return f"'{target}' does not appear to be running right now."

    try:
        from AppOpener import close as app_close

        app_close(target, match_closest=True, output=False, throw_error=True)
        return f"Closed application '{target}'."
    except Exception as exc:
        return f"Could not close '{target}': {exc}"


@tool
def play_youtube(song_or_video: str, browser: str | None = None) -> str:
    """Play a song or video directly on YouTube, optionally in a specific browser ('brave', 'chrome', 'edge', 'firefox')."""
    search_url = f"https://www.youtube.com/results?search_query={quote_plus(song_or_video)}"
    via = f" in {browser}" if browser else ""
    try:
        resp = httpx.get(
            search_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=12.0,
            follow_redirects=True,
        )
        match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', resp.text)
        if match:
            video_url = f"https://www.youtube.com/watch?v={match.group(1)}"
            err = _open_url(video_url, browser=browser)
            if err:
                return err
            return f"Playing '{song_or_video}' on YouTube{via}: {video_url}"
    except Exception:
        pass

    err = _open_url(search_url, browser=browser)
    if err:
        return err
    return f"Opened YouTube search for '{song_or_video}'{via}: {search_url}"


@tool
def youtube_search(query: str, browser: str | None = None) -> str:
    """Search YouTube for a topic and open the results page, optionally in a specific browser ('brave', 'chrome', 'edge', 'firefox')."""
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    err = _open_url(url, browser=browser)
    if err:
        return err
    via = f" in {browser}" if browser else ""
    return f"Opened YouTube search results for '{query}'{via}: {url}"


@tool
def system_control(action: Literal["mute", "unmute", "volume_up", "volume_down"]) -> str:
    """Control Windows system audio: mute, unmute, volume_up, or volume_down."""
    import keyboard

    key_map = {
        "mute": "volume mute",
        "unmute": "volume mute",
        "volume_up": "volume up",
        "volume_down": "volume down",
    }
    keyboard.press_and_release(key_map[action])
    return f"Executed system audio action: {action}."


@tool
def write_content(title: str, content: str, open_in_notepad: bool = False) -> str:
    """Save written content (email, essay, notes, code, script) to a file in data/content/."""
    filename = f"{_slugify(title, 'note')}.txt"
    file_path = CONTENT_DIR / filename
    file_path.write_text(content, encoding="utf-8")

    if open_in_notepad:
        try:
            subprocess.Popen(["notepad.exe", str(file_path)])
        except Exception as exc:
            return f"Saved to {file_path}, but could not open Notepad: {exc}"

    return f"Saved content to {file_path}"


@tool
def set_reminder(message: str, remind_at: str) -> str:
    """Save a persistent reminder with a description and time/date string (e.g. '2026-12-10 09:00' or '9:00 PM today')."""
    reminders = _load_reminders()
    entry = {
        "id": uuid.uuid4().hex[:8],
        "message": message.strip(),
        "remind_at": remind_at.strip(),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "status": "pending",
    }
    reminders.append(entry)
    REMINDERS_PATH.write_text(json.dumps(reminders, indent=2), encoding="utf-8")
    return f"Reminder saved (#{entry['id']}): '{entry['message']}' at {entry['remind_at']}."


@tool
def list_reminders() -> str:
    """List all saved reminders."""
    reminders = _load_reminders()
    if not reminders:
        return "You have no saved reminders."
    lines = ["Your saved reminders:"]
    for r in reminders:
        lines.append(f"- [{r['id']}] {r['message']} (at {r['remind_at']}, {r['status']})")
    return "\n".join(lines)


@tool
def generate_image(prompt: str) -> str:
    """Generate an AI image from a descriptive text prompt and save it to data/images/."""
    slug = _slugify(prompt, "image")
    uid = uuid.uuid4().hex[:6]

    def _save_response(resp: httpx.Response) -> str:
        ctype = resp.headers.get("content-type", "").lower()
        ext = "jpg" if "jpeg" in ctype or "jpg" in ctype else "png"
        filename = f"{slug}_{uid}.{ext}"
        (IMAGES_DIR / filename).write_bytes(resp.content)
        return f"Generated image saved at /media/images/{filename}"

    try:
        if settings.huggingface_api_key:
            hf_url = (
                "https://router.huggingface.co/hf-inference/models/"
                "stabilityai/stable-diffusion-3-medium-diffusers"
            )
            headers = {"Authorization": f"Bearer {settings.huggingface_api_key}"}
            hf_resp = httpx.post(hf_url, headers=headers, json={"inputs": prompt}, timeout=60.0)
            if hf_resp.status_code == 200 and hf_resp.headers.get("content-type", "").startswith("image/"):
                return _save_response(hf_resp)

        fallback_url = f"https://image.pollinations.ai/prompt/{quote_plus(prompt)}?nologo=true"
        resp = httpx.get(fallback_url, timeout=60.0, follow_redirects=True)
        if resp.status_code == 402:
            return (
                "Image generation is temporarily rate-limited on the free fallback (1 image per 45s) "
                "and your Hugging Face account has no remaining Inference Provider credits. "
                "Wait ~45 seconds and try again, or add Hugging Face credits."
            )
        resp.raise_for_status()
        return _save_response(resp)
    except Exception as exc:
        return f"Image generation failed: {exc}"


def _load_reminders() -> list[dict]:
    if not REMINDERS_PATH.exists():
        return []
    try:
        return json.loads(REMINDERS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


TOOLS = [
    web_search,
    open_app,
    close_app,
    play_youtube,
    youtube_search,
    system_control,
    write_content,
    set_reminder,
    list_reminders,
    generate_image,
]
