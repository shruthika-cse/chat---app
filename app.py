import os
import uuid
from datetime import datetime

from flask import Flask, render_template, redirect, url_for, request, flash, abort, jsonify
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user
)
from flask_socketio import SocketIO, join_room, leave_room, emit
from werkzeug.utils import secure_filename

from models import db, User, Room, RoomMember, Message

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'chat.db')}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please log in to continue."


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def user_room_ids(user_id):
    return [m.room_id for m in RoomMember.query.filter_by(user_id=user_id).all()]


def is_member(room_id, user_id):
    return RoomMember.query.filter_by(room_id=room_id, user_id=user_id).first() is not None


# ---------- auth ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("All fields are required.", "error")
        elif User.query.filter_by(username=username).first():
            flash("That username is taken.", "error")
        elif User.query.filter_by(email=email).first():
            flash("That email is already registered.", "error")
        else:
            user = User(username=username, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Welcome to the chat!", "success")
            return redirect(url_for("dashboard"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "error")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    current_user.is_online = False
    db.session.commit()
    logout_user()
    flash("Logged out.", "success")
    return redirect(url_for("login"))


# ---------- profile ----------

@app.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    if request.method == "POST":
        current_user.bio = request.form.get("bio", "").strip()[:200]

        photo = request.files.get("photo")
        if photo and photo.filename:
            if not allowed_file(photo.filename):
                flash("Photo must be a PNG, JPG, GIF, or WEBP file.", "error")
                return render_template("profile_edit.html", user=current_user)
            ext = secure_filename(photo.filename).rsplit(".", 1)[1].lower()
            filename = f"{uuid.uuid4().hex}.{ext}"
            photo.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            current_user.avatar_filename = filename

        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("dashboard"))

    return render_template("profile_edit.html", user=current_user)


# ---------- dashboard / rooms ----------

@app.route("/")
@login_required
def dashboard():
    my_room_ids = user_room_ids(current_user.id)
    rooms = Room.query.filter(Room.id.in_(my_room_ids)).all() if my_room_ids else []

    # sort by most recent message, newest first
    def sort_key(r):
        last = r.last_message()
        return last.created_at if last else r.created_at
    rooms.sort(key=sort_key, reverse=True)

    other_users = User.query.filter(User.id != current_user.id).order_by(User.username).all()

    return render_template("dashboard.html", rooms=rooms, other_users=other_users)


@app.route("/dm/<int:user_id>")
@login_required
def start_dm(user_id):
    if user_id == current_user.id:
        abort(400)
    other = db.session.get(User, user_id) or abort(404)

    # find existing 1:1 room between these two users
    my_rooms = set(user_room_ids(current_user.id))
    their_rooms = set(user_room_ids(user_id))
    shared = my_rooms & their_rooms
    for room_id in shared:
        room = db.session.get(Room, room_id)
        if room and not room.is_group and len(room.members) == 2:
            return redirect(url_for("view_room", room_id=room.id))

    room = Room(name=f"{current_user.username}-{other.username}", is_group=False, created_by=current_user.id)
    db.session.add(room)
    db.session.flush()
    db.session.add(RoomMember(room_id=room.id, user_id=current_user.id))
    db.session.add(RoomMember(room_id=room.id, user_id=other.id))
    db.session.commit()

    return redirect(url_for("view_room", room_id=room.id))


@app.route("/group/new", methods=["GET", "POST"])
@login_required
def new_group():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        member_ids = request.form.getlist("members")

        if not name:
            flash("Give your group a name.", "error")
            other_users = User.query.filter(User.id != current_user.id).order_by(User.username).all()
            return render_template("new_group.html", other_users=other_users)

        room = Room(name=name, is_group=True, created_by=current_user.id)
        db.session.add(room)
        db.session.flush()
        db.session.add(RoomMember(room_id=room.id, user_id=current_user.id))
        for uid in member_ids:
            if uid.isdigit() and int(uid) != current_user.id:
                db.session.add(RoomMember(room_id=room.id, user_id=int(uid)))
        db.session.commit()
        flash(f"Group '{name}' created.", "success")
        return redirect(url_for("view_room", room_id=room.id))

    other_users = User.query.filter(User.id != current_user.id).order_by(User.username).all()
    return render_template("new_group.html", other_users=other_users)


@app.route("/room/<int:room_id>")
@login_required
def view_room(room_id):
    room = db.session.get(Room, room_id) or abort(404)
    if not is_member(room_id, current_user.id):
        abort(403)
    return render_template("room.html", room=room, current_user_id=current_user.id)


@app.route("/api/messages/<int:room_id>")
@login_required
def api_messages(room_id):
    if not is_member(room_id, current_user.id):
        abort(403)
    room = db.session.get(Room, room_id) or abort(404)
    return jsonify([m.to_dict() for m in room.messages])


# ---------- socket.io events ----------

@socketio.on("connect")
def handle_connect():
    if current_user.is_authenticated:
        current_user.is_online = True
        db.session.commit()
        emit("presence", {"user_id": current_user.id, "online": True}, broadcast=True)


@socketio.on("disconnect")
def handle_disconnect():
    if current_user.is_authenticated:
        current_user.is_online = False
        current_user.last_seen = datetime.utcnow()
        db.session.commit()
        emit("presence", {"user_id": current_user.id, "online": False}, broadcast=True)


@socketio.on("join")
def handle_join(data):
    room_id = data.get("room_id")
    if not current_user.is_authenticated or not is_member(room_id, current_user.id):
        return
    join_room(str(room_id))


@socketio.on("leave")
def handle_leave(data):
    room_id = data.get("room_id")
    if room_id:
        leave_room(str(room_id))


@socketio.on("send_message")
def handle_send_message(data):
    room_id = data.get("room_id")
    content = (data.get("content") or "").strip()

    if not current_user.is_authenticated or not content or not is_member(room_id, current_user.id):
        return
    if len(content) > 2000:
        content = content[:2000]

    message = Message(room_id=room_id, sender_id=current_user.id, content=content)
    db.session.add(message)
    db.session.commit()

    emit("new_message", message.to_dict(), room=str(room_id))


@socketio.on("typing")
def handle_typing(data):
    room_id = data.get("room_id")
    if not current_user.is_authenticated or not room_id:
        return
    emit(
        "user_typing",
        {"room_id": room_id, "username": current_user.username, "user_id": current_user.id},
        room=str(room_id),
        include_self=False,
    )


# ---------- error handlers ----------

@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template("403.html"), 403


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    socketio.run(app, host="0.0.0.0", port=port, debug=True, allow_unsafe_werkzeug=True)
