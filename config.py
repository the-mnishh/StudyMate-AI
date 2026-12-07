"""
Configuration settings for StudyMate AI.
Loads environment variables from the .env file so sensitive keys
are never hardcoded in source code.
"""

import os
from dotenv import load_dotenv

# Base directory of the project
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load variables from .env into os.environ
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Application configuration class."""

    # Flask session secret key
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-me")

    # SQLite database stored inside the instance/ folder
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'database.db')}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Google Gemini API settings
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

    # Optional Demo Mode flag (used when API key is not configured)
    DEMO_MODE = os.environ.get("DEMO_MODE", "False").strip().lower() == "true"

    # Input length limits (up to 25,000 words for long research drafts & notes)
    MAX_INPUT_WORDS = 25000
