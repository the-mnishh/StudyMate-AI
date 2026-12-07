# StudyMate AI — Academic Productivity Assistant

StudyMate AI is a lightweight, full-stack Flask web application powered by **Google Gemini (`gemini-2.5 flash`)** via the official `google-genai` Python SDK. Built for college & MCA students, it helps organize learning tasks, generate structured study materials, and verify research drafts.

## Key Features

- **User Authentication:** Secure signup, login (email or username), password hashing (`werkzeug.security`), and session management.
- **Dashboard:** Productivity stats (AI materials generated, bookmarked items, pending/completed tasks, completion rate) and quick-launch tiles.
- **AI Study Studio:**
  - **Study Notes** — Structured, exam-ready notes from raw text or topics.
  - **Smart Summary** — Concise executive summaries and key takeaways.
  - **Revision Questions** — MCQs, short-answer, and long-answer questions with an answer key.
  - **Assignment Outline** — Section-by-section academic outlines.
  - **Study Schedule** — Personalized day-by-day study plans.
  - **Concept Explainer** — Beginner-friendly explanations with analogies and a key-terms glossary.
- **Research & Integrity Checker:**
  - **Plagiarism / Source Overlap %:** Computes exact 4-gram overlap against an optional pasted reference text, plus Gemini citation and originality review.
  - **AI vs. Humanized %:** Combines local stylometric metrics (burstiness, lexical diversity, AI-cliché detection) with Gemini writing-style feedback. Supports up to **25,000 words**.
- **Learning Tasks Organizer:** Create, filter, complete, and delete study tasks with priority levels and due dates.
- **History & Saved Library:** Search, filter, bookmark, view, and delete past AI generations stored in SQLite.

## Tech Stack

- **Backend:** Python, Flask, Flask-SQLAlchemy
- **Database:** SQLite (`instance/database.db`)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Jinja2
- **AI SDK:** Official `google-genai` Python SDK (`gemini-4-hydrogen`)

## Setup & Installation (Windows)

```powershell
# 1. Create and activate virtual environment
python -m venv venv
venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
copy .env.example .env
# Edit .env and add your GEMINI_API_KEY from https://aistudio.google.com/

# 4. Run the application
python app.py
```

Open `http://127.0.0.1:5000` in your browser.
