# Nightline — Real-Time Chat Application

A Python-based real-time chat app built with Flask and Socket.IO. Message
people instantly, create group chats, see who's online, and watch typing
indicators live — all built with a WebSocket connection under the hood.

## Features

- User accounts (register / log in / log out) with profile photo and status
- Real-time 1:1 direct messages and group chats
- Instant message delivery over WebSockets (Flask-SocketIO)
- Live "user is typing…" indicator
- Online/offline presence, shown live without refreshing
- Chat list sorted by most recent activity, with message previews
- Distinct dark "lounge" visual design with subtle animations

## Tech stack

- **Backend:** Flask, Flask-SocketIO, Flask-SQLAlchemy, Flask-Login
- **Real-time layer:** Socket.IO (WebSocket with polling fallback)
- **Database:** SQLite (file-based, zero setup)
- **Templating:** Jinja2
- **Frontend:** hand-written CSS (no framework), vanilla JS Socket.IO client, Google Fonts

## Project structure

```
chat-app/
├── app.py                 # routes + Socket.IO event handlers
├── models.py               # User, Room, RoomMember, Message
├── requirements.txt
├── Procfile                  # eventlet worker, required for WebSockets on Render
├── templates/                  # Jinja2 HTML templates
└── static/
    ├── css/style.css            # design system
    ├── js/chat.js                # room page: socket connection, message rendering
    ├── js/presence.js             # dashboard: live online/offline dots
    └── uploads/                    # profile photos
```

## Run it locally

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Visit `http://localhost:5001`. The SQLite database (`chat.db`) is created
automatically on first run.

**To try real-time messaging locally:** open the site in two different
browsers (or one normal + one incognito window), register two different
accounts, and message between them. You'll see messages, typing indicators,
and online status update instantly in both windows.

## Deploy to Render

Real-time apps need a slightly different setup than a normal Flask app,
because WebSockets need a worker that can handle long-lived connections.

1. Push this folder to a new GitHub repo.
2. On [Render.com](https://render.com), create a **New Web Service** from that repo.
3. Settings:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `gunicorn --worker-class eventlet -w 1 app:app`
     (this is already set in the `Procfile`, so Render should detect it automatically)
4. Add an environment variable `SECRET_KEY` set to any random string.
5. Deploy — Render gives you a live public URL.

**Important:** keep `-w 1` (a single worker). Because chat rooms are held in
memory per-process by Socket.IO, running multiple workers would split users
across different processes and messages wouldn't reach everyone. For a bigger
production app you'd add Redis as a message queue to support multiple
workers — out of scope for this project, but good to know.

Note: Render's free tier has an ephemeral filesystem, so the SQLite file (and
any uploaded profile photos) reset on redeploy — fine for a demo/capstone.

## Possible extensions

- Message read receipts
- File/image sharing in chat
- Push notifications for new messages
- Message search
- Edit/delete sent messages
