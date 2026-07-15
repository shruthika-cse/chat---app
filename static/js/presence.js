document.addEventListener("DOMContentLoaded", () => {
  if (typeof io === "undefined") return;
  const socket = io();

  socket.on("presence", (data) => {
    const dot = document.querySelector(`.presence-dot[data-user-id="${data.user_id}"]`);
    if (dot) {
      dot.classList.toggle("presence-online", data.online);
      dot.classList.toggle("presence-offline", !data.online);
    }
  });
});
