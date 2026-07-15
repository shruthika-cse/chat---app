from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    avatar_filename = db.Column(db.String(255), default="")
    bio = db.Column(db.String(200), default="")
    is_online = db.Column(db.Boolean, default=False)
    last_seen = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    memberships = db.relationship("RoomMember", backref="user", lazy=True, cascade="all, delete-orphan")
    messages = db.relationship("Message", backref="sender", lazy=True, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    is_group = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    members = db.relationship("RoomMember", backref="room", lazy=True, cascade="all, delete-orphan")
    messages = db.relationship(
        "Message", backref="room", lazy=True, cascade="all, delete-orphan",
        order_by="Message.created_at"
    )

    def other_member(self, current_user_id):
        """For 1:1 DMs: return the other participant."""
        for m in self.members:
            if m.user_id != current_user_id:
                return m.user
        return None

    def display_name(self, current_user_id):
        if self.is_group:
            return self.name
        other = self.other_member(current_user_id)
        return other.username if other else self.name

    def last_message(self):
        return self.messages[-1] if self.messages else None


class RoomMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("room.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("room_id", "user_id", name="uq_room_user"),)


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("room.id"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "room_id": self.room_id,
            "sender_id": self.sender_id,
            "sender_username": self.sender.username,
            "sender_avatar": self.sender.avatar_filename,
            "content": self.content,
            "created_at": self.created_at.strftime("%I:%M %p"),
            "created_at_full": self.created_at.strftime("%b %d, %Y %I:%M %p"),
        }
