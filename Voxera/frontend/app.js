const chatFeed = document.getElementById("chatFeed");
const welcomeCard = document.getElementById("welcomeCard");
const promptInput = document.getElementById("promptInput");
const sendBtn = document.getElementById("sendBtn");
const micBtn = document.getElementById("micBtn");
const ttsToggle = document.getElementById("ttsToggle");
const stopAudioBtn = document.getElementById("stopAudioBtn");
const threadsList = document.getElementById("threadsList");
const remindersList = document.getElementById("remindersList");
const newThreadBtn = document.getElementById("newThreadBtn");
const connectionPill = document.getElementById("connectionPill");
const modelPill = document.getElementById("modelPill");
const toolsBadges = document.getElementById("toolsBadges");
const jarvisOrb = document.getElementById("jarvisOrb");
const orbStatusLabel = document.getElementById("orbStatusLabel");

let currentThreadId = null;
let socket = null;
let activeAssistantBubble = null;
let activeRawText = "";
let activeAudio = null;
let mediaRecorder = null;
let audioChunks = [];
let activeMicStream = null;
let isListening = false;

function stopMicStream() {
  if (activeMicStream) {
    activeMicStream.getTracks().forEach((t) => t.stop());
    activeMicStream = null;
  }
}

function setupVoiceInput() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
    micBtn.title = "Microphone recording unavailable in this browser";
    micBtn.style.opacity = "0.5";
    micBtn.addEventListener("click", () => {
      appendAssistantBubble(
        "**Voice input unavailable here:** This browser view does not expose microphone recording (`MediaRecorder`). Open **http://127.0.0.1:8000** in Chrome or Edge to use voice input."
      );
    });
    return;
  }

  micBtn.title = "Click to record voice (Groq Whisper STT) — click again to send";
  micBtn.addEventListener("click", async () => {
    if (isListening && mediaRecorder) {
      isListening = false;
      micBtn.classList.remove("listening");
      setOrbState("thinking", "TRANSCRIBING");
      mediaRecorder.stop();
      return;
    }

    try {
      activeMicStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";

      audioChunks = [];
      mediaRecorder = mimeType
        ? new MediaRecorder(activeMicStream, { mimeType })
        : new MediaRecorder(activeMicStream);

      mediaRecorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) audioChunks.push(e.data);
      };

      mediaRecorder.onstop = async () => {
        stopMicStream();
        const blobType = mediaRecorder.mimeType || "audio/webm";
        const blob = new Blob(audioChunks, { type: blobType });
        audioChunks = [];

        if (blob.size < 400) {
          setOrbState("idle", "AVAILABLE");
          return;
        }

        try {
          const resp = await fetch("/api/stt", {
            method: "POST",
            headers: { "Content-Type": blobType },
            body: blob,
          });
          if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${resp.status}`);
          }
          const data = await resp.json();
          if (data.text && data.text.trim()) {
            sendMessage(data.text.trim());
          } else {
            setOrbState("idle", "AVAILABLE");
          }
        } catch (err) {
          setOrbState("idle", "AVAILABLE");
          appendAssistantBubble(`**Speech-to-text error:** ${err.message}`);
        }
      };

      mediaRecorder.start();
      isListening = true;
      micBtn.classList.add("listening");
      setOrbState("listening", "LISTENING (CLICK MIC TO SEND)");
    } catch (err) {
      stopMicStream();
      isListening = false;
      micBtn.classList.remove("listening");
      setOrbState("idle", "AVAILABLE");
      appendAssistantBubble(
        `**Microphone blocked (${err.name || "Error"}):** ${err.message || "Permission denied"}. If you're inside an embedded browser tab, open **http://127.0.0.1:8000** directly in Chrome or Edge and allow microphone access.`
      );
    }
  });
}

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatMarkdown(text) {
  let html = escapeHtml(text);

  // Fenced code blocks
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, _lang, code) => {
    return `<pre><code>${code}</code></pre>`;
  });

  // Inline code
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  // Bold
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  // Links
  html = html.replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
  // Line breaks
  html = html.replace(/\n/g, "<br>");

  // Render generated images inline if `/media/images/...` appears
  const imgMatches = text.match(/\/media\/images\/[a-zA-Z0-9_.-]+/g);
  if (imgMatches) {
    for (const imgPath of [...new Set(imgMatches)]) {
      html += `<img class="generated-img" src="${imgPath}" alt="Generated by Jarvis" />`;
    }
  }
  return html;
}

function setOrbState(state, label) {
  jarvisOrb.className = `orb state-${state}`;
  orbStatusLabel.textContent = label;
}

function highlightNode(nodeName) {
  for (const id of ["node-start", "node-assistant", "node-tools", "node-end"]) {
    const el = document.getElementById(id);
    if (el) el.classList.remove("active", "active-tools");
  }
  if (!nodeName) return;
  const target = document.getElementById(`node-${nodeName}`);
  if (target) {
    target.classList.add(nodeName === "tools" ? "active-tools" : "active");
  }
}

function appendUserMessage(text) {
  welcomeCard?.classList.add("hidden");
  const div = document.createElement("div");
  div.className = "msg msg-user";
  div.textContent = text;
  chatFeed.appendChild(div);
  chatFeed.scrollTop = chatFeed.scrollHeight;
}

function appendAssistantBubble(initialText = "") {
  welcomeCard?.classList.add("hidden");
  const div = document.createElement("div");
  div.className = "msg msg-assistant";
  div.innerHTML = formatMarkdown(initialText);
  chatFeed.appendChild(div);
  chatFeed.scrollTop = chatFeed.scrollHeight;
  return div;
}

function appendToolCard(name, args, output = null) {
  welcomeCard?.classList.add("hidden");
  const card = document.createElement("div");
  card.className = "tool-card";
  card.innerHTML = `
    <div class="tool-card-head">
      <span>⚙ ${escapeHtml(name)}</span>
      <span class="tool-state">${output ? "Done" : "Running..."}</span>
    </div>
    <pre>${escapeHtml(JSON.stringify(args))}${output ? `\n→ ${escapeHtml(output)}` : ""}</pre>
  `;
  chatFeed.appendChild(card);
  chatFeed.scrollTop = chatFeed.scrollHeight;
  return card;
}

async function speakText(text) {
  if (!ttsToggle.checked || !text.trim()) return;
  stopAudio();
  try {
    setOrbState("speaking", "SPEAKING");
    const resp = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!resp.ok || resp.status === 204) {
      setOrbState("idle", "AVAILABLE");
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    activeAudio = new Audio(url);
    stopAudioBtn.classList.remove("hidden");
    activeAudio.onended = () => {
      URL.revokeObjectURL(url);
      stopAudioBtn.classList.add("hidden");
      setOrbState("idle", "AVAILABLE");
    };
    await activeAudio.play();
  } catch {
    setOrbState("idle", "AVAILABLE");
  }
}

function stopAudio() {
  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
  }
  stopAudioBtn.classList.add("hidden");
}

function connectWebSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${proto}://${location.host}/ws/chat`);

  socket.onopen = () => {
    connectionPill.textContent = "● Online";
    connectionPill.className = "pill pill-online";
  };

  socket.onclose = () => {
    connectionPill.textContent = "● Reconnecting...";
    connectionPill.className = "pill pill-offline";
    setTimeout(connectWebSocket, 1800);
  };

  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);

    if (data.type === "start") {
      currentThreadId = data.thread_id;
      activeRawText = "";
      activeAssistantBubble = null;
      setOrbState("thinking", "THINKING");
      highlightNode("assistant");
    } else if (data.type === "token") {
      if (!activeAssistantBubble) {
        activeAssistantBubble = appendAssistantBubble("");
      }
      activeRawText += data.content;
      activeAssistantBubble.innerHTML = formatMarkdown(activeRawText);
      chatFeed.scrollTop = chatFeed.scrollHeight;
    } else if (data.type === "tool_start") {
      setOrbState("tools", `TOOL: ${data.name.toUpperCase()}`);
      highlightNode("tools");
      appendToolCard(data.name, data.args);
    } else if (data.type === "tool_result") {
      setOrbState("thinking", "SYNTHESIZING");
      highlightNode("assistant");
      const cards = chatFeed.querySelectorAll(".tool-card");
      const lastCard = cards[cards.length - 1];
      if (lastCard) {
        lastCard.querySelector(".tool-state").textContent = "Done";
        const pre = lastCard.querySelector("pre");
        pre.textContent += `\n→ ${data.output}`;
      }
      loadReminders();
    } else if (data.type === "done") {
      highlightNode("end");
      setTimeout(() => highlightNode(null), 1400);
      loadThreads();
      loadReminders();
      if (ttsToggle.checked && data.full_text) {
        speakText(data.full_text);
      } else {
        setOrbState("idle", "AVAILABLE");
      }
      activeAssistantBubble = null;
    } else if (data.type === "error") {
      appendAssistantBubble(`**Error:** ${data.message}`);
      setOrbState("idle", "AVAILABLE");
      highlightNode(null);
    }
  };
}

function sendMessage(textOverride = null) {
  const text = (textOverride ?? promptInput.value).trim();
  if (!text || !socket || socket.readyState !== WebSocket.OPEN) return;

  stopAudio();
  appendUserMessage(text);
  socket.send(JSON.stringify({ thread_id: currentThreadId, message: text }));

  if (!textOverride) {
    promptInput.value = "";
    promptInput.style.height = "auto";
  }
}

async function loadHealth() {
  const resp = await fetch("/api/health");
  const info = await resp.json();
  document.getElementById("brandName").textContent = `${info.assistant_name.toUpperCase()} 3.0`;
  document.getElementById("welcomeUser").textContent = info.username;
  modelPill.textContent = info.model;
  toolsBadges.innerHTML = info.tools
    .map((t) => `<span class="tool-badge">${escapeHtml(t)}</span>`)
    .join("");
}

async function loadThreads() {
  const resp = await fetch("/api/threads");
  const { threads } = await resp.json();
  threadsList.innerHTML = "";
  if (!threads.length) {
    threadsList.innerHTML = '<div class="empty-hint">No saved conversations yet.</div>';
    return;
  }
  for (const t of threads) {
    const item = document.createElement("div");
    item.className = `thread-item ${t.id === currentThreadId ? "active" : ""}`;
    item.innerHTML = `
      <span class="thread-title">${escapeHtml(t.title)}</span>
      <button class="mini-del" title="Remove">&times;</button>
    `;
    item.addEventListener("click", (e) => {
      if (e.target.classList.contains("mini-del")) return;
      loadThreadHistory(t.id);
    });
    item.querySelector(".mini-del").addEventListener("click", async () => {
      await fetch(`/api/threads/${t.id}`, { method: "DELETE" });
      if (currentThreadId === t.id) startNewThread();
      else loadThreads();
    });
    threadsList.appendChild(item);
  }
}

async function loadThreadHistory(threadId) {
  currentThreadId = threadId;
  const resp = await fetch(`/api/threads/${threadId}/history`);
  const data = await resp.json();

  chatFeed.innerHTML = "";
  if (!data.messages.length) {
    chatFeed.appendChild(welcomeCard);
    welcomeCard.classList.remove("hidden");
  } else {
    for (const msg of data.messages) {
      if (msg.role === "user") {
        appendUserMessage(msg.content);
      } else if (msg.role === "tool_calls") {
        for (const c of msg.calls) {
          appendToolCard(c.name, c.args, "Executed");
        }
      } else if (msg.role === "assistant") {
        appendAssistantBubble(msg.content);
      }
    }
  }
  loadThreads();
}

async function startNewThread() {
  const resp = await fetch("/api/threads", { method: "POST" });
  const data = await resp.json();
  currentThreadId = data.id;
  chatFeed.innerHTML = "";
  chatFeed.appendChild(welcomeCard);
  welcomeCard.classList.remove("hidden");
  loadThreads();
}

async function loadReminders() {
  const resp = await fetch("/api/reminders");
  const { reminders } = await resp.json();
  remindersList.innerHTML = "";
  if (!reminders.length) {
    remindersList.innerHTML = '<div class="empty-hint">No reminders yet.</div>';
    return;
  }
  for (const r of reminders) {
    const el = document.createElement("div");
    el.className = "reminder-item";
    el.innerHTML = `
      <div class="reminder-top">
        <span>${escapeHtml(r.message)}</span>
        <button class="mini-del" title="Delete">&times;</button>
      </div>
      <div class="reminder-time">${escapeHtml(r.remind_at)}</div>
    `;
    el.querySelector(".mini-del").addEventListener("click", async () => {
      await fetch(`/api/reminders/${r.id}`, { method: "DELETE" });
      loadReminders();
    });
    remindersList.appendChild(el);
  }
}

sendBtn.addEventListener("click", () => sendMessage());
promptInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});
promptInput.addEventListener("input", () => {
  promptInput.style.height = "auto";
  promptInput.style.height = `${Math.min(promptInput.scrollHeight, 140)}px`;
});

newThreadBtn.addEventListener("click", startNewThread);
stopAudioBtn.addEventListener("click", () => {
  stopAudio();
  setOrbState("idle", "AVAILABLE");
});

document.querySelectorAll(".chip[data-prompt]").forEach((btn) => {
  btn.addEventListener("click", () => sendMessage(btn.dataset.prompt));
});

(async function init() {
  await loadHealth();
  await loadThreads();
  await loadReminders();
  setupVoiceInput();
  connectWebSocket();
})();
