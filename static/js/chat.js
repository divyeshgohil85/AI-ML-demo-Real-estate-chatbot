let activeSite = "";
let activeSession = "";

// ============================================================
// 🧠 Ensure session exists
// ============================================================
function ensureSession() {
  // Always sync latest
  let stored = localStorage.getItem("session_id");

  if (!activeSession && stored) activeSession = stored;

  if (!activeSession) {
    activeSession = crypto.randomUUID();
    localStorage.setItem("session_id", activeSession);
  }

  return activeSession;
}

// ============================================================
// 🕷️ Crawl button click
// ============================================================
document.getElementById("crawlBtn").onclick = async () => {
  const url = document.getElementById("urlInput").value.trim();
  const limit = document.getElementById("pageLimit").value.trim();
  const statusDiv = document.getElementById("crawlStatus");

  if (!url) return alert("Enter a valid URL.");
  const session_id = ensureSession();

  try {
    const newDomain = new URL(url).hostname;

    // domain lock check
    if (activeSite && newDomain !== activeSite) {
      statusDiv.innerHTML =
        `⚠️ Yu can only URL for <b>${activeSite}</b>.<br>
         👉 Click <b>New Chat</b> for another website.`;
      return;
    }
  } catch (_) {
    return alert("Invalid URL format.");
  }

  statusDiv.innerHTML = "🔄 Processing... please wait.";

  try {
    const res = await fetch("/crawl", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url,
        max_pages: limit || 20,
        session_id: session_id,
      }),
    });

    const text = await res.text();
    let data = {};

    try {
      data = JSON.parse(text);
    } catch {
      statusDiv.innerHTML = "⚠️ Server returned invalid JSON.";
      console.error("Bad JSON:", text);
      return;
    }

    console.log("Crawl Response:", data);

    if (data.status === "success") {
      activeSite = data.domain;

      // server may return updated session_id
      if (data.session_id) {
        activeSession = data.session_id;
        localStorage.setItem("session_id", activeSession);
      }
      statusDiv.innerHTML = `✅ Chatbot is ready.`;
    } else {
      statusDiv.innerHTML = `❌ ${data.error || "Crawl failed"}`;
    }
  } catch (err) {
    statusDiv.innerHTML = `⚠️ ${err.message}`;
    console.error(err);
  }
};

// ============================================================
// 💬 Send chat query to bot
// ============================================================
document.getElementById("sendBtn").onclick = async () => {
  const input = document.getElementById("userInput");
  const msg = input.value.trim();
  const chatBox = document.getElementById("chatMessages");

  if (!msg) return;

  ensureSession();

  chatBox.innerHTML += `<div class="chat-message user">${msg}</div>`;
  input.value = "";

  const loader = document.createElement("div");
  loader.className = "chat-message bot";
  loader.textContent = "🤔 Thinking...";
  chatBox.appendChild(loader);
  chatBox.scrollTop = chatBox.scrollHeight;

  try {
    const res = await fetch("/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: msg,
        session_id: activeSession,
      }),
    });

    const text = await res.text();
    let data = {};

    try {
      data = JSON.parse(text);
    } catch {
      loader.remove();
      chatBox.innerHTML += `<div class="chat-message bot">⚠️ Invalid server response.</div>`;
      console.error("Invalid JSON:", text);
      return;
    }

    loader.remove();

    const ans = data.answer || data.error || "⚠️ No response.";
    const formatted = typeof marked !== "undefined" ? marked.parse(ans) : ans;

    const botMsg = document.createElement("div");
    botMsg.className = "chat-message bot";
    botMsg.innerHTML = formatted;
    chatBox.appendChild(botMsg);
    chatBox.scrollTop = chatBox.scrollHeight;

    // Update session if changed
    if (data.session_id) {
      activeSession = data.session_id;
      localStorage.setItem("session_id", activeSession);
    }
  } catch (err) {
    loader.remove();
    chatBox.innerHTML += `<div class="chat-message bot">⚠️ ${err.message}</div>`;
    console.error(err);
  }
};

// ============================================================
// ⏎ Press Enter to send
// ============================================================
document.getElementById("userInput").addEventListener("keypress", (e) => {
  if (e.key === "Enter") document.getElementById("sendBtn").click();
});

// ============================================================
// 🔄 Load all chat sessions
// ============================================================
async function loadChatList() {
  try {
    const res = await fetch("/get_chats");
    const chats = await res.json();
    const list = document.getElementById("chatList");

    list.innerHTML = "";

    chats.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));

    chats.forEach((c, idx) => {
      const li = document.createElement("li");
      if (c.id === activeSession) li.classList.add("active");

      const span = document.createElement("span");
      span.textContent = c.site && c.site.trim() !== "" ? c.site : `Chat ${idx + 1}`;

      span.style.flex = "1";
      span.onclick = () => loadChat(c.id);
      
      const del = document.createElement("button");
      del.className = "delete-btn";
      del.innerHTML = "🗑️";
      del.onclick = async (e) => {
        e.stopPropagation();
        if (!confirm("Delete this chat?")) return;
        await fetch(`/delete_chat/${c.id}`, { method: "DELETE" });
        if (activeSession === c.id) {
          document.getElementById("chatMessages").innerHTML = "";
        }
        loadChatList();
      };

      li.appendChild(span);
      li.appendChild(del);
      list.appendChild(li);
    });
  } catch (err) {
    console.error(err);
  }
}

// ============================================================
// ➕ Create a new chat session
// ============================================================
document.getElementById("newChatBtn").onclick = async () => {
  try {
    const res = await fetch("/new_chat", { method: "POST" });
    const data = await res.json();

    activeSession = data.session_id;
    localStorage.setItem("session_id", activeSession);

    activeSite = "";

    document.getElementById("chatMessages").innerHTML = "";
    document.getElementById("userInput").value = "";
    document.getElementById("urlInput").value = "";

    await loadChatList();
  } catch (err) {
    console.error(err);
  }
};

// ============================================================
// 📜 Load chat history
// ============================================================
async function loadChat(id) {
  try {
    const res = await fetch(`/get_chat/${id}`);
    const chat = await res.json();
    if (chat.error) return alert(chat.error);

    activeSession = id;
    localStorage.setItem("session_id", id);
    activeSite = chat.site || "";

    const box = document.getElementById("chatMessages");
    box.innerHTML = "";

    chat.messages.forEach((m) => {
      box.innerHTML += `
        <div class="chat-message user">${m.user}</div>
        <div class="chat-message bot">${
          typeof marked !== "undefined" ? marked.parse(m.bot) : m.bot
        }</div>
      `;
    });

    box.scrollTop = box.scrollHeight;

    await loadChatList();
  } catch (err) {
    console.error(err);
  }
}

// ============================================================
// 🚀 Load chat list on startup
// ============================================================
window.onload = () => {
  ensureSession();
  loadChatList();
};
