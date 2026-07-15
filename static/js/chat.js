document.addEventListener("DOMContentLoaded", () => {
  const page = document.querySelector(".room-page");
  if (!page) return;

  const roomId = page.dataset.roomId;
  const currentUserId = parseInt(page.dataset.userId, 10);
  const currentUsername = page.dataset.username;

  const thread = document.getElementById("message-thread");
  const form = document.getElementById("message-form");
  const input = document.getElementById("message-input");
  const typingIndicator = document.getElementById("typing-indicator");
  const presenceLabel = document.querySelector(".presence-label");

  const socket = io();
  let typingTimeout = null;
  let typingUsers = new Map(); // user_id -> timeout handle

  function scrollToBottom() {
    thread.scrollTop = thread.scrollHeight;
  }

  function avatarHtml(msg) {
    if (msg.sender_avatar) {
      return `<img src="/static/uploads/${msg.sender_avatar}" alt="${msg.sender_username}">`;
    }
    return msg.sender_username.charAt(0).toUpperCase();
  }

  function renderMessage(msg, animate) {
    const isMine = msg.sender_id === currentUserId;
    const el = document.createElement("div");
    el.className = "message-row" + (isMine ? " message-mine" : "") + (animate ? " message-enter" : "");

    el.innerHTML = `
      ${!isMine ? `<div class="message-avatar">${avatarHtml(msg)}</div>` : ""}
      <div class="message-bubble-wrap">
        ${!isMine ? `<span class="message-sender">${escapeHtml(msg.sender_username)}</span>` : ""}
        <div class="message-bubble">${escapeHtml(msg.content)}</div>
        <span class="message-time" title="${msg.created_at_full}">${msg.created_at}</span>
      </div>
    `;
    thread.appendChild(el);
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  // ---- load message history ----
  fetch(`/api/messages/${roomId}`)
    .then((res) => res.json())
    .then((messages) => {
      thread.innerHTML = "";
      if (messages.length === 0) {
        thread.innerHTML = '<div class="thread-empty">No messages yet. Say hello 👋</div>';
      } else {
        messages.forEach((m) => renderMessage(m, false));
      }
      scrollToBottom();
    })
    .catch(() => {
      thread.innerHTML = '<div class="thread-empty">Couldn\'t load messages. Try refreshing.</div>';
    });

  // ---- socket setup ----
  socket.on("connect", () => {
    socket.emit("join", { room_id: roomId });
  });

  socket.on("new_message", (msg) => {
    if (String(msg.room_id) !== String(roomId)) return;
    const wasNearBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 120;
    renderMessage(msg, true);
    if (wasNearBottom || msg.sender_id === currentUserId) scrollToBottom();
  });

  socket.on("user_typing", (data) => {
    if (String(data.room_id) !== String(roomId) || data.user_id === currentUserId) return;
    typingUsers.set(data.user_id, data.username);
    clearTimeout(typingUsers.get("timeout_" + data.user_id));
    const t = setTimeout(() => {
      typingUsers.delete(data.user_id);
      renderTyping();
    }, 2500);
    typingUsers.set("timeout_" + data.user_id, t);
    renderTyping();
  });

  function renderTyping() {
    const names = [...typingUsers.entries()]
      .filter(([k]) => typeof k === "number")
      .map(([, v]) => v);
    if (names.length === 0) {
      typingIndicator.textContent = "";
      typingIndicator.classList.remove("is-visible");
    } else {
      typingIndicator.textContent = `${names.join(", ")} ${names.length > 1 ? "are" : "is"} typing…`;
      typingIndicator.classList.add("is-visible");
    }
  }

  socket.on("presence", (data) => {
    if (presenceLabel && parseInt(presenceLabel.dataset.userId, 10) === data.user_id) {
      presenceLabel.textContent = data.online ? "online" : "offline";
      presenceLabel.classList.toggle("is-online", data.online);
    }
  });

  // ---- sending messages ----
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const content = input.value.trim();
    if (!content) return;
    socket.emit("send_message", { room_id: roomId, content });
    input.value = "";
  });

  input.addEventListener("input", () => {
    socket.emit("typing", { room_id: roomId });
  });

  window.addEventListener("beforeunload", () => {
    socket.emit("leave", { room_id: roomId });
  });
});
