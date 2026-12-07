"""
Database models for StudyMate AI using Flask-SQLAlchemy (SQLite).
Defines User, StudyRecord (AI history & saved notes), and LearningTask.
"""

from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def utc_now():
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class User(db.Model):
    """Registered student user account."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    username = db.Column(db.String(60), unique=True, nullable=False, index=True)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    course = db.Column(db.String(100), default="MCA / Computer Science")
    study_goal = db.Column(db.String(255), default="Master core concepts and prepare effectively for exams.")
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    # Relationships (cascade delete cleans up user data if account is deleted)
    study_records = db.relationship(
        "StudyRecord", backref="user", lazy=True, cascade="all, delete-orphan"
    )
    learning_tasks = db.relationship(
        "LearningTask", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    def set_password(self, raw_password: str) -> None:
        """Hash and store the user's password securely."""
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        """Verify a plaintext password against the stored hash."""
        return check_password_hash(self.password_hash, raw_password)

    def __repr__(self) -> str:
        return f"<User {self.username}>"


class StudyRecord(db.Model):
    """Stores AI-generated study materials and user history."""

    __tablename__ = "study_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    feature_type = db.Column(db.String(40), nullable=False)  # notes, summary, questions, outline, schedule, explainer
    subject = db.Column(db.String(100), default="General")
    difficulty_level = db.Column(db.String(40), default="Intermediate")
    title = db.Column(db.String(200), nullable=False)
    input_text = db.Column(db.Text, nullable=False)
    ai_output = db.Column(db.Text, nullable=False)
    is_bookmarked = db.Column(db.Boolean, default=False, nullable=False)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def __repr__(self) -> str:
        return f"<StudyRecord {self.id} ({self.feature_type})>"


class LearningTask(db.Model):
    """Stores student learning tasks, deadlines, and completion status."""

    __tablename__ = "learning_tasks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), default="General")
    priority = db.Column(db.String(20), default="Medium", nullable=False)  # High, Medium, Low
    due_date = db.Column(db.String(20), default="")  # YYYY-MM-DD format
    is_completed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def __repr__(self) -> str:
        return f"<LearningTask {self.id} ({self.title})>"
