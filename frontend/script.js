// Base URL of your Flask server from Phase 4
const API_BASE_URL = "http://127.0.0.1:5000";

// Application state
let currentVideoId = null;
let isAsking = false;

// DOM element references
const healthStatusBtn = document.getElementById("healthStatusBtn");
const healthDot = document.getElementById("healthDot");
const healthText = document.getElementById("healthText");

const processForm = document.getElementById("processForm");
const youtubeUrlInput = document.getElementById("youtubeUrlInput");
const processBtn = document.getElementById("processBtn");
const processBtnText = document.getElementById("processBtnText");
const processStatus = document.getElementById("processStatus");

const videoPlaceholder = document.getElementById("videoPlaceholder");
const youtubePlayer = document.getElementById("youtubePlayer");
const activeVideoBadge = document.getElementById("activeVideoBadge");
const quickPromptBtns = document.querySelectorAll(".quick-prompt-btn");

const chatMessages = document.getElementById("chatMessages");
const emptyChatState = document.getElementById("emptyChatState");
const clearChatBtn = document.getElementById("clearChatBtn");
const askForm = document.getElementById("askForm");
const questionInput = document.getElementById("questionInput");
const askBtn = document.getElementById("askBtn");

// ---------------------------------------------------------------------------
// 1. Backend Health Check (GET /health)
// ---------------------------------------------------------------------------
async function checkBackendHealth() {
  healthDot.className = "w-2 h-2 rounded-full bg-amber-400";
  healthText.textContent = "Checking Flask API...";

  try {
    const response = await fetch(`${API_BASE_URL}/health`);
    if (!response.ok) throw new Error("Non-200 response");

    healthDot.className = "w-2 h-2 rounded-full bg-emerald-500";
    healthText.textContent = "Flask API Online";
  } catch (err) {
    healthDot.className = "w-2 h-2 rounded-full bg-rose-500";
    healthText.textContent = "Flask API Offline (run python app.py)";
  }
}

healthStatusBtn.addEventListener("click", checkBackendHealth);

// ---------------------------------------------------------------------------
// 2. Utility Helpers (Safe HTML, Timestamps, Embedded Player Seeking)
// ---------------------------------------------------------------------------
function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

/**
 * Converts a timestamp string like "04:15" or "01:02:10" into total seconds.
 */
function timestampToSeconds(ts) {
  const parts = ts.split(":").map(Number);
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return 0;
}

/**
 * Jumps the embedded YouTube player straight to a specific second.
 * Exposed globally so inline timestamp buttons can call it directly.
 */
function seekVideo(seconds) {
  if (!currentVideoId) return;
  const safeSeconds = Math.max(0, Math.floor(Number(seconds) || 0));
  youtubePlayer.src = `https://www.youtube.com/embed/${currentVideoId}?start=${safeSeconds}&autoplay=1`;

  // Smoothly bring player into view on smaller screens
  if (window.innerWidth < 1024) {
    youtubePlayer.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

/**
 * Lightly formats Gemini's markdown answer into safe HTML and turns
 * inline timestamps like [04:15] into clickable jump buttons.
 */
function formatAnswerHtml(rawText) {
  let html = escapeHtml(rawText);

  // Bold text: **text**
  html = html.replace(
    /\*\*(.+?)\*\*/g,
    "<strong class='font-semibold text-slate-900'>$1</strong>"
  );

  // Inline code: `code`
  html = html.replace(
    /`([^`]+)`/g,
    "<code class='px-1.5 py-0.5 rounded bg-slate-100 text-indigo-700 font-mono text-xs'>$1</code>"
  );

  // Clickable inline timestamps like [04:15] or [01:02:10]
  html = html.replace(/\[(\d{1,2}:\d{2}(?::\d{2})?)\]/g, (match, ts) => {
    const secs = timestampToSeconds(ts);
    return `<button type="button" onclick="seekVideo(${secs})" class="inline-flex items-center gap-0.5 px-1.5 py-0.5 mx-0.5 rounded-md bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-medium text-xs transition cursor-pointer" title="Jump to ${ts} in video">▶ ${ts}</button>`;
  });

  // Convert line breaks cleanly
  html = html.replace(/\n/g, "<br />");
  return html;
}

function showProcessStatus(message, type = "info") {
  const styles = {
    info: "bg-indigo-50 text-indigo-700 border border-indigo-200",
    success: "bg-emerald-50 text-emerald-800 border border-emerald-200",
    error: "bg-rose-50 text-rose-700 border border-rose-200",
  };
  processStatus.className = `mt-3 rounded-xl px-3.5 py-2.5 text-xs font-medium ${styles[type] || styles.info}`;
  processStatus.textContent = message;
  processStatus.classList.remove("hidden");
}

function setChatEnabled(enabled) {
  questionInput.disabled = !enabled;
  askBtn.disabled = !enabled;
  quickPromptBtns.forEach((btn) => (btn.disabled = !enabled));
  questionInput.placeholder = enabled
    ? "Ask anything about this lecture (e.g., How did they fix the error?)..."
    : "Process a video first to start asking questions...";
}

// ---------------------------------------------------------------------------
// 3. Process Video Handler (POST /process-video)
// ---------------------------------------------------------------------------
processForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const url = youtubeUrlInput.value.trim();
  if (!url) return;

  // Disable button while processing
  processBtn.disabled = true;
  processBtnText.textContent = "Processing...";
  showProcessStatus("Fetching transcript & indexing in ChromaDB...", "info");

  try {
    const response = await fetch(`${API_BASE_URL}/process-video`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Failed to process video.");
    }

    // Save active video ID and load embedded YouTube player
    currentVideoId = data.video_id;
    youtubePlayer.src = `https://www.youtube.com/embed/${currentVideoId}`;
    youtubePlayer.classList.remove("hidden");
    videoPlaceholder.classList.add("hidden");

    // Update badge and enable chat
    activeVideoBadge.textContent = `${data.chunks_stored} chunks indexed`;
    activeVideoBadge.classList.remove("hidden");
    setChatEnabled(true);

    const cacheNote = data.already_indexed ? " (loaded instantly from cache)" : "";
    showProcessStatus(
      `Ready! ${data.chunks_stored} transcript chunks indexed${cacheNote}.`,
      "success"
    );

    // Reset chat for the new video and welcome the user
    resetChat(true);
    appendSystemMessage(
      `Video loaded (ID: ${currentVideoId}). Ask a question below or pick a quick prompt on the left!`
    );
    questionInput.focus();
  } catch (err) {
    showProcessStatus(
      err.message.includes("Failed to fetch")
        ? "Could not reach Flask server. Make sure `python app.py` is running in backend/."
        : err.message,
      "error"
    );
  } finally {
    processBtn.disabled = false;
    processBtnText.textContent = "Process Video";
  }
});

// ---------------------------------------------------------------------------
// 4. Chat Rendering Helpers
// ---------------------------------------------------------------------------
function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function hideEmptyState() {
  if (emptyChatState) emptyChatState.classList.add("hidden");
  clearChatBtn.classList.remove("hidden");
}

function resetChat(keepHiddenEmpty = false) {
  chatMessages.innerHTML = "";
  if (!keepHiddenEmpty) {
    chatMessages.appendChild(emptyChatState);
    emptyChatState.classList.remove("hidden");
    clearChatBtn.classList.add("hidden");
  }
}

clearChatBtn.addEventListener("click", () => {
  resetChat(false);
});

function appendSystemMessage(text) {
  hideEmptyState();
  const wrapper = document.createElement("div");
  wrapper.className = "flex justify-center";
  wrapper.innerHTML = `
    <div class="text-xs text-slate-500 bg-slate-100 px-3 py-1.5 rounded-full">
      ${escapeHtml(text)}
    </div>
  `;
  chatMessages.appendChild(wrapper);
  scrollToBottom();
}

function appendUserMessage(question) {
  hideEmptyState();
  const wrapper = document.createElement("div");
  wrapper.className = "flex justify-end";
  wrapper.innerHTML = `
    <div class="max-w-[85%] rounded-2xl rounded-tr-sm bg-indigo-600 text-white px-4 py-2.5 text-sm shadow-sm leading-relaxed">
      ${escapeHtml(question)}
    </div>
  `;
  chatMessages.appendChild(wrapper);
  scrollToBottom();
}

function appendLoadingBubble() {
  hideEmptyState();
  const wrapper = document.createElement("div");
  wrapper.id = "loadingBubble";
  wrapper.className = "flex justify-start";
  wrapper.innerHTML = `
    <div class="rounded-2xl rounded-tl-sm bg-slate-100 border border-slate-200 px-4 py-3 flex items-center gap-1.5">
      <span class="typing-dot w-2 h-2 rounded-full bg-indigo-500"></span>
      <span class="typing-dot w-2 h-2 rounded-full bg-indigo-500"></span>
      <span class="typing-dot w-2 h-2 rounded-full bg-indigo-500"></span>
      <span class="text-xs text-slate-500 ml-1.5">Searching transcript...</span>
    </div>
  `;
  chatMessages.appendChild(wrapper);
  scrollToBottom();
  return wrapper;
}

function appendAiMessage(answer, sources = []) {
  hideEmptyState();
  const wrapper = document.createElement("div");
  wrapper.className = "flex justify-start";

  // Build clickable timestamp source chips
  let sourcesHtml = "";
  if (Array.isArray(sources) && sources.length > 0) {
    const chips = sources
      .map((src) => {
        const safeTs = escapeHtml(src.timestamp || "00:00");
        const secs = Number(src.start_seconds || 0);
        const safeExcerpt = escapeHtml(src.excerpt || "");
        return `
          <button
            type="button"
            onclick="seekVideo(${secs})"
            title="${safeExcerpt}"
            class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-indigo-300 hover:bg-indigo-50 text-xs font-medium text-slate-700 hover:text-indigo-700 shadow-2xs transition cursor-pointer"
          >
            <span class="text-indigo-600">▶</span>
            <span>${safeTs}</span>
          </button>
        `;
      })
      .join("");

    sourcesHtml = `
      <div class="mt-3 pt-2.5 border-t border-slate-200/80">
        <p class="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
          Referenced Moments (Click to Jump)
        </p>
        <div class="flex flex-wrap gap-1.5">
          ${chips}
        </div>
      </div>
    `;
  }

  wrapper.innerHTML = `
    <div class="max-w-[90%] rounded-2xl rounded-tl-sm bg-slate-50 border border-slate-200 px-4 py-3 text-sm text-slate-800 shadow-xs leading-relaxed">
      <div>${formatAnswerHtml(answer)}</div>
      ${sourcesHtml}
    </div>
  `;
  chatMessages.appendChild(wrapper);
  scrollToBottom();
}

function appendErrorMessage(message) {
  hideEmptyState();
  const wrapper = document.createElement("div");
  wrapper.className = "flex justify-start";
  wrapper.innerHTML = `
    <div class="max-w-[90%] rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 px-4 py-2.5 text-xs font-medium">
      ${escapeHtml(message)}
    </div>
  `;
  chatMessages.appendChild(wrapper);
  scrollToBottom();
}

// ---------------------------------------------------------------------------
// 5. Ask Question Handler (POST /ask)
// ---------------------------------------------------------------------------
async function submitQuestion(questionText) {
  const cleaned = questionText.trim();
  if (!cleaned || !currentVideoId || isAsking) return;

  isAsking = true;
  askBtn.disabled = true;
  questionInput.value = "";
  questionInput.style.height = "auto";

  appendUserMessage(cleaned);
  const loadingEl = appendLoadingBubble();

  try {
    const response = await fetch(`${API_BASE_URL}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        video_id: currentVideoId,
        question: cleaned,
        top_k: 4,
      }),
    });

    const data = await response.json();
    loadingEl.remove();

    if (!response.ok) {
      throw new Error(data.error || "Could not get an answer from the server.");
    }

    appendAiMessage(data.answer, data.sources);
  } catch (err) {
    loadingEl.remove();
    appendErrorMessage(
      err.message.includes("Failed to fetch")
        ? "Connection lost with Flask API. Check that `python app.py` is still running."
        : err.message
    );
  } finally {
    isAsking = false;
    askBtn.disabled = false;
    questionInput.focus();
  }
}

askForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitQuestion(questionInput.value);
});

// Submit on Enter (Shift+Enter inserts a newline)
questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submitQuestion(questionInput.value);
  }
});

// Auto-grow textarea height as the user types
questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 128)}px`;
});

// Wire up quick prompt buttons
quickPromptBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const prompt = btn.getAttribute("data-prompt");
    if (prompt) submitQuestion(prompt);
  });
});

// Check Flask API status immediately on page load
checkBackendHealth();