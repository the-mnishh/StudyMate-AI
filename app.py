"""
StudyMate AI – Academic Productivity Assistant
Main Flask Application Entry Point.
"""

import os
import re
from functools import wraps
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify,
)

from config import Config
from models import db, User, StudyRecord, LearningTask
from ai_service import (
    FEATURE_MODES,
    generate_study_content,
    analyze_research_integrity,
    extract_text_from_upload,
    is_api_configured,
)


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    # Ensure the instance/ folder exists for SQLite database.db
    os.makedirs(app.instance_path, exist_ok=True)

    # Initialize SQLAlchemy with the app
    db.init_app(app)

    # Create database tables if they do not exist yet
    with app.app_context():
        db.create_all()

    return app


app = create_app()


# ---------------------------------------------------------------------------
# Helpers & Authentication Decorator
# ---------------------------------------------------------------------------

def get_current_user():
    """Return the currently logged-in User object, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(view_func):
    """Protect routes so only authenticated users can access them."""
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        user = get_current_user()
        if user is None:
            session.clear()
            flash("Please log in to access StudyMate AI.", "warning")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


@app.context_processor
def inject_global_context():
    """Make current_user, feature_modes, and API status available in all templates."""
    return {
        "current_user": get_current_user(),
        "feature_modes": FEATURE_MODES,
        "api_configured": is_api_configured(),
        "demo_mode": Config.DEMO_MODE,
        "gemini_model": Config.GEMINI_MODEL,
    }


def is_valid_email(email: str) -> bool:
    """Basic email format validation."""
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))


def build_record_title(feature_type: str, subject: str, content: str) -> str:
    """Create a short, readable title for a saved StudyRecord."""
    first_line = content.strip().splitlines()[0]
    snippet = first_line[:60] + ("..." if len(first_line) > 60 else "")
    mode_label = FEATURE_MODES.get(feature_type, {}).get("label", "Study")
    return f"{mode_label}: {subject} — {snippet}"[:195]


def merge_prompt_and_attachment(typed_text: str, file_storage) -> tuple[str, str | None]:
    """
    Combine optional typed prompt/notes with extracted text from an attached file.
    Returns (combined_text, error_message).
    """
    upload = extract_text_from_upload(file_storage)
    if not upload["success"]:
        return "", upload["error"]

    typed = (typed_text or "").strip()
    extracted = upload["text"]

    if typed and extracted:
        return f"User Prompt / Notes:\n{typed}\n\nAttached File ({upload['filename']}):\n{extracted}", None
    if extracted:
        return f"Attached File ({upload['filename']}):\n{extracted}", None
    return typed, None


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Redirect root URL to dashboard if logged in, otherwise login page."""
    if get_current_user():
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """Handle user login using email or username + password."""
    if get_current_user():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter both your email/username and password.", "danger")
            return render_template("login.html", identifier=identifier)

        # Allow login by either email or username
        user = User.query.filter(
            (User.email == identifier.lower()) | (User.username == identifier)
        ).first()

        if user is None or not user.check_password(password):
            flash("Invalid email/username or password. Please try again.", "danger")
            return render_template("login.html", identifier=identifier)

        session.clear()
        session["user_id"] = user.id
        flash(f"Welcome back, {user.full_name}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    """Handle new student registration."""
    if get_current_user():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        course = request.form.get("course", "MCA / Computer Science").strip() or "MCA / Computer Science"
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Backend validation
        if not all([full_name, username, email, password, confirm_password]):
            flash("All required fields must be filled out.", "danger")
            return render_template("signup.html", form_data=request.form)

        if len(username) < 3 or " " in username:
            flash("Username must be at least 3 characters with no spaces.", "danger")
            return render_template("signup.html", form_data=request.form)

        if not is_valid_email(email):
            flash("Please enter a valid email address.", "danger")
            return render_template("signup.html", form_data=request.form)

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("signup.html", form_data=request.form)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("signup.html", form_data=request.form)

        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "danger")
            return render_template("signup.html", form_data=request.form)

        if User.query.filter_by(username=username).first():
            flash("This username is already taken. Please choose another.", "danger")
            return render_template("signup.html", form_data=request.form)

        try:
            new_user = User(
                full_name=full_name,
                username=username,
                email=email,
                course=course,
            )
            new_user.set_password(password)
            db.session.add(new_user)
            db.session.commit()

            session.clear()
            session["user_id"] = new_user.id
            flash("Account created successfully! Welcome to StudyMate AI.", "success")
            return redirect(url_for("dashboard"))
        except Exception as exc:
            db.session.rollback()
            flash(f"Could not create account: {exc}", "danger")
            return render_template("signup.html", form_data=request.form)

    return render_template("signup.html", form_data={})


@app.route("/logout")
def logout():
    """Clear the user session and redirect to login."""
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Main Application Pages
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    """Display student overview, productivity stats, recent AI activity, and pending tasks."""
    user = get_current_user()

    total_records = StudyRecord.query.filter_by(user_id=user.id).count()
    bookmarked_count = StudyRecord.query.filter_by(user_id=user.id, is_bookmarked=True).count()
    pending_tasks_count = LearningTask.query.filter_by(user_id=user.id, is_completed=False).count()
    completed_tasks_count = LearningTask.query.filter_by(user_id=user.id, is_completed=True).count()

    total_tasks = pending_tasks_count + completed_tasks_count
    completion_rate = round((completed_tasks_count / total_tasks) * 100) if total_tasks > 0 else 0

    recent_records = (
        StudyRecord.query.filter_by(user_id=user.id)
        .order_by(StudyRecord.created_at.desc())
        .limit(5)
        .all()
    )
    upcoming_tasks = (
        LearningTask.query.filter_by(user_id=user.id, is_completed=False)
        .order_by(LearningTask.created_at.desc())
        .limit(5)
        .all()
    )

    stats = {
        "total_records": total_records,
        "bookmarked_count": bookmarked_count,
        "pending_tasks": pending_tasks_count,
        "completed_tasks": completed_tasks_count,
        "completion_rate": completion_rate,
    }

    return render_template(
        "dashboard.html",
        stats=stats,
        recent_records=recent_records,
        upcoming_tasks=upcoming_tasks,
    )


@app.route("/studio", methods=["GET", "POST"])
@login_required
def studio():
    """
    Main AI Feature Page (StudyMate AI Studio).
    Supports both standard form POST and AJAX JSON requests via /api/generate.
    """
    user = get_current_user()
    selected_mode = request.args.get("mode", "notes")
    if selected_mode not in FEATURE_MODES:
        selected_mode = "notes"

    ai_result = None
    saved_record = None
    form_values = {
        "feature_type": selected_mode,
        "subject": "",
        "difficulty_level": "Intermediate",
        "content": "",
        "days_available": "7",
        "hours_per_day": "3",
    }

    if request.method == "POST":
        feature_type = request.form.get("feature_type", "notes").strip()
        subject = request.form.get("subject", "General").strip() or "General"
        difficulty = request.form.get("difficulty_level", "Intermediate").strip()
        raw_content = request.form.get("content", "").strip()
        days_available = request.form.get("days_available", "7").strip()
        hours_per_day = request.form.get("hours_per_day", "3").strip()

        form_values = {
            "feature_type": feature_type,
            "subject": subject,
            "difficulty_level": difficulty,
            "content": raw_content,
            "days_available": days_available,
            "hours_per_day": hours_per_day,
        }

        content, upload_err = merge_prompt_and_attachment(
            raw_content, request.files.get("attachment")
        )
        if upload_err:
            flash(upload_err, "danger")
            return render_template(
                "main_feature.html",
                form_values=form_values,
                ai_result=None,
                saved_record=None,
            )

        ai_result = generate_study_content(
            feature_type=feature_type,
            content=content,
            subject=subject,
            difficulty=difficulty,
            days_available=days_available,
            hours_per_day=hours_per_day,
        )

        if ai_result["success"]:
            try:
                saved_record = StudyRecord(
                    user_id=user.id,
                    feature_type=feature_type,
                    subject=subject,
                    difficulty_level=difficulty,
                    title=build_record_title(feature_type, subject, content),
                    input_text=content,
                    ai_output=ai_result["output"],
                    is_bookmarked=False,
                    is_demo=ai_result["is_demo"],
                )
                db.session.add(saved_record)
                db.session.commit()
            except Exception as exc:
                db.session.rollback()
                flash(f"Generated output, but failed to save to history: {exc}", "warning")
        else:
            flash(ai_result["error"], "danger")

    return render_template(
        "main_feature.html",
        form_values=form_values,
        ai_result=ai_result,
        saved_record=saved_record,
    )


@app.route("/api/generate", methods=["POST"])
@login_required
def api_generate():
    """AJAX endpoint for generating AI study content with optional file attachment."""
    user = get_current_user()
    data = request.form if request.files or request.form else (request.get_json(silent=True) or {})

    feature_type = str(data.get("feature_type", "notes")).strip()
    subject = str(data.get("subject", "General")).strip() or "General"
    difficulty = str(data.get("difficulty_level", "Intermediate")).strip()
    raw_content = str(data.get("content", "")).strip()
    days_available = str(data.get("days_available", "7")).strip()
    hours_per_day = str(data.get("hours_per_day", "3")).strip()

    content, upload_err = merge_prompt_and_attachment(
        raw_content, request.files.get("attachment")
    )
    if upload_err:
        return jsonify({"success": False, "error": upload_err}), 400

    ai_result = generate_study_content(
        feature_type=feature_type,
        content=content,
        subject=subject,
        difficulty=difficulty,
        days_available=days_available,
        hours_per_day=hours_per_day,
    )

    if not ai_result["success"]:
        return jsonify({"success": False, "error": ai_result["error"]}), 400

    try:
        record = StudyRecord(
            user_id=user.id,
            feature_type=feature_type,
            subject=subject,
            difficulty_level=difficulty,
            title=build_record_title(feature_type, subject, content),
            input_text=content,
            ai_output=ai_result["output"],
            is_bookmarked=False,
            is_demo=ai_result["is_demo"],
        )
        db.session.add(record)
        db.session.commit()

        return jsonify(
            {
                "success": True,
                "record_id": record.id,
                "title": record.title,
                "output": ai_result["output"],
                "is_demo": ai_result["is_demo"],
                "model": ai_result["model"],
            }
        )
    except Exception as exc:
        db.session.rollback()
        return jsonify({"success": False, "error": f"Database save error: {exc}"}), 500


@app.route("/api/record/<int:record_id>/bookmark", methods=["POST"])
@login_required
def toggle_bookmark(record_id):
    """Toggle saved/bookmarked status of a StudyRecord owned by the current user."""
    user = get_current_user()
    record = StudyRecord.query.filter_by(id=record_id, user_id=user.id).first()
    if record is None:
        return jsonify({"success": False, "error": "Record not found."}), 404

    record.is_bookmarked = not record.is_bookmarked
    db.session.commit()
    return jsonify({"success": True, "is_bookmarked": record.is_bookmarked})


# ---------------------------------------------------------------------------
# Research Integrity & Plagiarism / AI-Humanized Check Routes
# ---------------------------------------------------------------------------

@app.route("/research")
@login_required
def research():
    """Dedicated Research Verification page for plagiarism overlap & AI-humanized %."""
    return render_template("research.html")


@app.route("/api/research-check", methods=["POST"])
@login_required
def api_research_check():
    """AJAX endpoint for running plagiarism overlap & AI-humanized % analysis."""
    user = get_current_user()
    data = request.form if request.files or request.form else (request.get_json(silent=True) or {})

    subject = str(data.get("subject", "Academic Research")).strip() or "Academic Research"
    raw_draft = str(data.get("draft_text", "")).strip()
    reference_text = str(data.get("reference_text", "")).strip()

    draft_text, upload_err = merge_prompt_and_attachment(
        raw_draft, request.files.get("attachment")
    )
    if upload_err:
        return jsonify({"success": False, "error": upload_err}), 400

    result = analyze_research_integrity(
        draft_text=draft_text,
        reference_text=reference_text,
        subject=subject,
    )

    if not result["success"]:
        return jsonify({"success": False, "error": result["error"]}), 400

    try:
        record = StudyRecord(
            user_id=user.id,
            feature_type="research",
            subject=subject[:95],
            difficulty_level="Research Review",
            title=build_record_title("research", subject, draft_text),
            input_text=draft_text,
            ai_output=result["output"],
            is_bookmarked=False,
            is_demo=result["is_demo"],
        )
        db.session.add(record)
        db.session.commit()
        result["record_id"] = record.id
        return jsonify(result)
    except Exception as exc:
        db.session.rollback()
        return jsonify({"success": False, "error": f"Database save error: {exc}"}), 500


# ---------------------------------------------------------------------------
# History & Saved Library Routes
# ---------------------------------------------------------------------------

@app.route("/history")
@login_required
def history():
    """Display the user's previous AI activities and bookmarked study materials."""
    user = get_current_user()
    mode_filter = request.args.get("mode", "all").strip()
    saved_only = request.args.get("saved", "0") == "1"
    search_query = request.args.get("q", "").strip()

    query = StudyRecord.query.filter_by(user_id=user.id)

    if mode_filter != "all" and mode_filter in FEATURE_MODES:
        query = query.filter_by(feature_type=mode_filter)

    if saved_only:
        query = query.filter_by(is_bookmarked=True)

    if search_query:
        like_pattern = f"%{search_query}%"
        query = query.filter(
            (StudyRecord.title.ilike(like_pattern))
            | (StudyRecord.subject.ilike(like_pattern))
            | (StudyRecord.ai_output.ilike(like_pattern))
        )

    records = query.order_by(StudyRecord.created_at.desc()).all()

    return render_template(
        "history.html",
        records=records,
        mode_filter=mode_filter,
        saved_only=saved_only,
        search_query=search_query,
    )


@app.route("/history/delete/<int:record_id>", methods=["POST"])
@login_required
def delete_record(record_id):
    """Delete a StudyRecord only if it belongs to the logged-in user."""
    user = get_current_user()
    record = StudyRecord.query.filter_by(id=record_id, user_id=user.id).first()

    if record is None:
        flash("Record not found or you do not have permission to delete it.", "danger")
        return redirect(url_for("history"))

    db.session.delete(record)
    db.session.commit()
    flash("Study record deleted.", "success")
    return redirect(url_for("history"))


# ---------------------------------------------------------------------------
# Learning Tasks Organizer Routes
# ---------------------------------------------------------------------------

@app.route("/tasks", methods=["GET", "POST"])
@login_required
def tasks():
    """Manage student learning tasks (create, list, filter)."""
    user = get_current_user()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        subject = request.form.get("subject", "General").strip() or "General"
        priority = request.form.get("priority", "Medium").strip()
        due_date = request.form.get("due_date", "").strip()

        if not title:
            flash("Task title cannot be empty.", "danger")
            return redirect(url_for("tasks"))

        if priority not in {"High", "Medium", "Low"}:
            priority = "Medium"

        new_task = LearningTask(
            user_id=user.id,
            title=title[:195],
            subject=subject[:95],
            priority=priority,
            due_date=due_date[:20],
        )
        db.session.add(new_task)
        db.session.commit()
        flash("Learning task added!", "success")
        return redirect(url_for("tasks"))

    status_filter = request.args.get("status", "all")
    query = LearningTask.query.filter_by(user_id=user.id)
    if status_filter == "pending":
        query = query.filter_by(is_completed=False)
    elif status_filter == "completed":
        query = query.filter_by(is_completed=True)

    task_list = query.order_by(LearningTask.is_completed.asc(), LearningTask.created_at.desc()).all()
    return render_template("tasks.html", tasks=task_list, status_filter=status_filter)


@app.route("/tasks/toggle/<int:task_id>", methods=["POST"])
@login_required
def toggle_task(task_id):
    """Mark a learning task as completed or pending (ownership enforced)."""
    user = get_current_user()
    task = LearningTask.query.filter_by(id=task_id, user_id=user.id).first()
    if task is None:
        flash("Task not found or unauthorized.", "danger")
        return redirect(url_for("tasks"))

    task.is_completed = not task.is_completed
    db.session.commit()
    return redirect(request.referrer or url_for("tasks"))


@app.route("/tasks/delete/<int:task_id>", methods=["POST"])
@login_required
def delete_task(task_id):
    """Delete a learning task (ownership enforced)."""
    user = get_current_user()
    task = LearningTask.query.filter_by(id=task_id, user_id=user.id).first()
    if task is None:
        flash("Task not found or unauthorized.", "danger")
        return redirect(url_for("tasks"))

    db.session.delete(task)
    db.session.commit()
    flash("Task deleted.", "info")
    return redirect(url_for("tasks"))


# ---------------------------------------------------------------------------
# Profile & Settings Routes
# ---------------------------------------------------------------------------

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """Allow the user to update profile details or change password."""
    user = get_current_user()

    if request.method == "POST":
        action = request.form.get("action", "update_profile")

        if action == "update_profile":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            course = request.form.get("course", "").strip()
            study_goal = request.form.get("study_goal", "").strip()

            if not full_name or not email:
                flash("Full name and email are required.", "danger")
                return redirect(url_for("profile"))

            if not is_valid_email(email):
                flash("Please enter a valid email address.", "danger")
                return redirect(url_for("profile"))

            existing = User.query.filter(User.email == email, User.id != user.id).first()
            if existing:
                flash("That email is already in use by another account.", "danger")
                return redirect(url_for("profile"))

            user.full_name = full_name
            user.email = email
            user.course = course or "MCA / Computer Science"
            user.study_goal = study_goal
            db.session.commit()
            flash("Profile updated successfully!", "success")
            return redirect(url_for("profile"))

        elif action == "change_password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")

            if not user.check_password(current_pw):
                flash("Current password is incorrect.", "danger")
                return redirect(url_for("profile"))

            if len(new_pw) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return redirect(url_for("profile"))

            if new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
                return redirect(url_for("profile"))

            user.set_password(new_pw)
            db.session.commit()
            flash("Password updated successfully!", "success")
            return redirect(url_for("profile"))

    return render_template("profile.html")


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def page_not_found(error):
    """Handle 404 errors cleanly."""
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", True), host="127.0.0.1", port=5000)
