"""
Gemini AI Service Module for StudyMate AI.
Handles all communication with the Google Gemini API using the official
google-genai Python SDK and a currently supported Gemini model.
"""

import io
import os
import re
import statistics
from google import genai
from config import Config

ALLOWED_UPLOAD_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf", ".docx"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def extract_text_from_upload(file_storage) -> dict:
    """
    Extract plain text from an uploaded study file (.txt, .md, .csv, .json, .pdf, .docx).
    Returns {"success": bool, "text": str, "filename": str, "error": str | None}.
    """
    if not file_storage or not getattr(file_storage, "filename", ""):
        return {"success": True, "text": "", "filename": "", "error": None}

    filename = os.path.basename(file_storage.filename).strip()
    ext = os.path.splitext(filename)[1].lower()

    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        allowed_list = ", ".join(sorted(ALLOWED_UPLOAD_EXTENSIONS))
        return {
            "success": False,
            "text": "",
            "filename": filename,
            "error": f"Unsupported file type '{ext}'. Allowed types: {allowed_list}.",
        }

    raw_bytes = file_storage.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        return {
            "success": False,
            "text": "",
            "filename": filename,
            "error": "Attached file exceeds the 10 MB size limit.",
        }

    if not raw_bytes:
        return {
            "success": False,
            "text": "",
            "filename": filename,
            "error": f"The attached file '{filename}' is empty.",
        }

    try:
        if ext in {".txt", ".md", ".csv", ".json"}:
            try:
                text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                text = raw_bytes.decode("latin-1", errors="replace")

        elif ext == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return {
                    "success": False,
                    "text": "",
                    "filename": filename,
                    "error": "PDF support requires 'pypdf'. Run: pip install -r requirements.txt",
                }
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            text = "\n\n".join(p for p in pages if p)

        elif ext == ".docx":
            try:
                from docx import Document
            except ImportError:
                return {
                    "success": False,
                    "text": "",
                    "filename": filename,
                    "error": "Word (.docx) support requires 'python-docx'. Run: pip install -r requirements.txt",
                }
            doc = Document(io.BytesIO(raw_bytes))
            paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            text = "\n".join(paragraphs)

        else:
            text = ""

        cleaned = text.strip()
        if not cleaned:
            return {
                "success": False,
                "text": "",
                "filename": filename,
                "error": f"Could not extract readable text from '{filename}'.",
            }

        return {"success": True, "text": cleaned, "filename": filename, "error": None}
    except Exception as exc:
        return {
            "success": False,
            "text": "",
            "filename": filename,
            "error": f"Failed to read '{filename}': {exc}",
        }

# Supported AI feature modes and their display metadata
FEATURE_MODES = {
    "notes": {
        "label": "Study Notes",
        "description": "Convert raw lecture text or topics into structured, exam-ready notes.",
        "placeholder": "Paste your lecture text, textbook paragraph, or topic (e.g., Operating Systems: Deadlocks and Banker's Algorithm)...",
    },
    "summary": {
        "label": "Smart Summary",
        "description": "Distill lengthy study material into crisp bullet points and key takeaways.",
        "placeholder": "Paste a long article, chapter notes, or research abstract to summarize...",
    },
    "questions": {
        "label": "Revision Questions",
        "description": "Generate MCQs, short-answer, and long-answer practice questions with answers.",
        "placeholder": "Paste your syllabus topic or study notes to generate practice exam questions...",
    },
    "outline": {
        "label": "Assignment Outline",
        "description": "Build a structured academic assignment or project report outline.",
        "placeholder": "Enter your assignment prompt or topic (e.g., 'Impact of Cloud Computing on Healthcare Data Security')...",
    },
    "schedule": {
        "label": "Study Schedule",
        "description": "Create a personalized day-by-day study plan tailored to your subjects and hours.",
        "placeholder": "List the subjects/topics you need to cover and any weak areas (e.g., DBMS normalization, Python OOP, Computer Networks)...",
    },
    "explainer": {
        "label": "Concept Explainer",
        "description": "Break down complex concepts in simple language with examples and a key-terms glossary.",
        "placeholder": "Enter a difficult concept or topic you want explained simply (e.g., Dynamic Programming or ACID Properties)...",
    },
    "research": {
        "label": "Research & Integrity",
        "description": "Check research drafts for plagiarism risk, source overlap, citation gaps, and AI vs. Humanized %.",
        "placeholder": "Paste your research paper draft, abstract, or literature review...",
    },
}


def is_api_configured() -> bool:
    """Check whether a real Gemini API key is configured in .env."""
    key = Config.GEMINI_API_KEY
    return bool(key) and key != "your_gemini_api_key_here"


def _build_system_instruction(feature_type: str, subject: str, difficulty: str) -> str:
    """Create a tailored system instruction for the selected StudyMate AI mode."""
    base_role = (
        f"You are StudyMate AI, an expert academic productivity assistant for college students. "
        f"Subject context: {subject}. Target depth/level: {difficulty}. "
        f"Always format your output cleanly using Markdown headings, bullet points, and numbered lists "
        f"so it is easy to read and revise."
    )

    mode_instructions = {
        "notes": (
            "Generate comprehensive, well-structured study notes from the student's input. "
            "Include: 1) Overview, 2) Core Concepts & Definitions, 3) Detailed Breakdown, "
            "4) Real-World or Exam Examples, and 5) Quick Revision Cheat-Sheet."
        ),
        "summary": (
            "Create a clear, concise summary of the provided study material. "
            "Include: 1) One-Paragraph Executive Summary, 2) Key Takeaways (bullet points), "
            "3) Important Terms/Formulas Mentioned, and 4) What to Remember for Exams."
        ),
        "questions": (
            "Generate a balanced set of revision questions based on the input. "
            "Include: 1) 4 Multiple-Choice Questions (MCQs) with options A-D, "
            "2) 3 Short-Answer Questions (2-3 marks style), "
            "3) 2 Long-Answer / Analytical Questions (5-10 marks style), and "
            "4) A clearly separated Answer Key & Brief Explanations at the bottom."
        ),
        "outline": (
            "Prepare a structured academic assignment outline. "
            "Include: 1) Suggested Title, 2) Objective / Thesis Statement, "
            "3) Section-by-Section Outline with key talking points, "
            "4) Suggested Diagrams/Tables or Code Examples to include, and "
            "5) Conclusion & Reference Checklist."
        ),
        "schedule": (
            "Create a realistic, actionable personalized study schedule. "
            "Organize it day-by-day or by time blocks, balance difficult topics with revision breaks, "
            "and include active recall / practice slots and a final review buffer."
        ),
        "explainer": (
            "Explain the concept in clear, beginner-friendly language without losing academic accuracy. "
            "Include: 1) Simple Analogy, 2) Step-by-Step Explanation, 3) Practical Example, "
            "4) Common Mistakes to Avoid, and 5) Key Terms Glossary."
        ),
    }

    return f"{base_role}\n\nTask Instructions:\n{mode_instructions.get(feature_type, mode_instructions['notes'])}"


def _build_user_prompt(
    feature_type: str,
    content: str,
    subject: str,
    difficulty: str,
    days_available: str = "",
    hours_per_day: str = "",
) -> str:
    """Format the user's input and optional schedule parameters into a clear prompt."""
    if feature_type == "schedule":
        days_text = days_available.strip() or "7"
        hours_text = hours_per_day.strip() or "3"
        return (
            f"Subject/Course: {subject}\n"
            f"Level: {difficulty}\n"
            f"Days Available: {days_text} days\n"
            f"Daily Study Time: {hours_text} hours/day\n\n"
            f"Topics & Goals:\n{content}"
        )

    return (
        f"Subject/Course: {subject}\n"
        f"Level: {difficulty}\n\n"
        f"Study Material / Topic:\n{content}"
    )


def _generate_demo_response(
    feature_type: str,
    content: str,
    subject: str,
    difficulty: str,
    days_available: str = "",
    hours_per_day: str = "",
) -> str:
    """
    Return a clearly labeled Demo Mode preview when DEMO_MODE=True and no API key is set.
    Never pretends that real AI processing occurred.
    """
    preview_topic = content.strip().splitlines()[0][:90]
    header = (
        "> **DEMO MODE ACTIVE** — No real Gemini API call was made because `GEMINI_API_KEY` is not "
        "configured in `.env`. Add your key to `.env` and set `DEMO_MODE=False` for live AI output.\n\n"
    )

    if feature_type == "summary":
        return header + (
            f"### Smart Summary ({subject} — {difficulty})\n\n"
            f"**Topic Analyzed:** {preview_topic}\n\n"
            "#### Key Takeaways\n"
            "- **Core Idea:** Summarizes the primary concept into digestible revision points.\n"
            "- **Key Mechanism:** Highlights cause-and-effect relationships and workflow steps.\n"
            "- **Exam Focus:** Emphasizes definitions and trade-offs commonly asked in viva/exams.\n"
        )
    if feature_type == "questions":
        return header + (
            f"### Revision Questions ({subject} — {difficulty})\n\n"
            f"**Based on:** {preview_topic}\n\n"
            "#### Multiple Choice\n"
            "1. Which statement best describes the core principle of this topic?\n"
            "   - A) Option 1\n   - B) Option 2 (Sample Correct Answer)\n   - C) Option 3\n   - D) Option 4\n\n"
            "#### Short Answer\n"
            "1. Define the main concept in 2–3 sentences with one practical example.\n\n"
            "#### Answer Key\n"
            "- **MCQ 1:** B — Configure your Gemini API key for real topic-specific questions."
        )
    if feature_type == "outline":
        return header + (
            f"### Assignment Outline ({subject} — {difficulty})\n\n"
            f"**Working Title:** Study & Analysis of {preview_topic}\n\n"
            "1. **Introduction** — Background, problem statement, and scope.\n"
            "2. **Literature / Concept Review** — Core definitions and existing approaches.\n"
            "3. **Methodology / Architecture** — Detailed breakdown with diagram suggestions.\n"
            "4. **Conclusion & References** — Summary of findings and academic citations.\n"
        )
    if feature_type == "schedule":
        days = days_available.strip() or "7"
        hours = hours_per_day.strip() or "3"
        return header + (
            f"### Personalized {days}-Day Study Schedule ({hours} hrs/day)\n\n"
            f"**Focus Area:** {preview_topic}\n\n"
            "- **Day 1–2:** Concept foundation & structured note-taking.\n"
            "- **Day 3–4:** Deep dive into core problems and worked examples.\n"
            "- **Day 5–6:** Practice revision questions & timed mock tests.\n"
            "- **Day 7:** Light review, weak-area recap, and formula/definition check.\n"
        )
    if feature_type == "explainer":
        return header + (
            f"### Concept Explainer ({subject} — {difficulty})\n\n"
            f"**Concept:** {preview_topic}\n\n"
            "1. **Simple Analogy:** Think of it like organizing books on a shelf for fast lookup.\n"
            "2. **Step-by-Step Breakdown:** Breaks the concept into clear, sequential building blocks.\n"
            "3. **Key Terms Glossary:** Lists essential terms for quick memorization.\n"
        )

    return header + (
        f"### Structured Study Notes ({subject} — {difficulty})\n\n"
        f"**Topic:** {preview_topic}\n\n"
        "#### 1. Overview\n"
        "This is a structured sample note generated in Demo Mode.\n\n"
        "#### 2. Key Points\n"
        "- Clear hierarchical headings for rapid revision.\n"
        "- Bullet points for definitions, advantages, and limitations.\n"
        "- Quick exam-ready summary at the end.\n"
    )


def generate_study_content(
    feature_type: str,
    content: str,
    subject: str = "General",
    difficulty: str = "Intermediate",
    days_available: str = "",
    hours_per_day: str = "",
) -> dict:
    """
    Generate academic productivity content using Google Gemini API.

    Returns a dictionary:
        {
            "success": bool,
            "output": str,
            "is_demo": bool,
            "error": str | None,
            "model": str,
        }
    """
    if feature_type not in FEATURE_MODES:
        return {
            "success": False,
            "output": "",
            "is_demo": False,
            "error": "Invalid AI feature mode selected.",
            "model": Config.GEMINI_MODEL,
        }

    cleaned_content = (content or "").strip()
    word_count = len(_tokenize_words(cleaned_content))
    if len(cleaned_content) < 5:
        return {
            "success": False,
            "output": "",
            "is_demo": False,
            "error": "Please enter at least 5 characters of study material or topic details.",
            "model": Config.GEMINI_MODEL,
        }

    if word_count > Config.MAX_INPUT_WORDS:
        return {
            "success": False,
            "output": "",
            "is_demo": False,
            "error": f"Input is too long ({word_count} words). Please keep it under {Config.MAX_INPUT_WORDS:,} words.",
            "model": Config.GEMINI_MODEL,
        }

    cleaned_subject = (subject or "General").strip() or "General"
    cleaned_difficulty = (difficulty or "Intermediate").strip() or "Intermediate"

    # Check API key availability
    if not is_api_configured():
        if Config.DEMO_MODE:
            demo_text = _generate_demo_response(
                feature_type=feature_type,
                content=cleaned_content,
                subject=cleaned_subject,
                difficulty=cleaned_difficulty,
                days_available=days_available,
                hours_per_day=hours_per_day,
            )
            return {
                "success": True,
                "output": demo_text,
                "is_demo": True,
                "error": None,
                "model": "demo-mode",
            }

        return {
            "success": False,
            "output": "",
            "is_demo": False,
            "error": (
                "Gemini API key is not configured. Open the .env file in your project root, "
                "set GEMINI_API_KEY=your_actual_key (get one from https://aistudio.google.com/), "
                "and restart the Flask server. (Or set DEMO_MODE=True in .env to preview the UI.)"
            ),
            "model": Config.GEMINI_MODEL,
        }

    # Call the official Google GenAI SDK
    try:
        client = genai.Client(api_key=Config.GEMINI_API_KEY)
        system_instruction = _build_system_instruction(
            feature_type=feature_type,
            subject=cleaned_subject,
            difficulty=cleaned_difficulty,
        )
        user_prompt = _build_user_prompt(
            feature_type=feature_type,
            content=cleaned_content,
            subject=cleaned_subject,
            difficulty=cleaned_difficulty,
            days_available=days_available,
            hours_per_day=hours_per_day,
        )

        interaction = client.interactions.create(
            model=Config.GEMINI_MODEL,
            system_instruction=system_instruction,
            input=user_prompt,
            generation_config={"max_output_tokens": 2048},
        )

        output_text = (interaction.output_text or "").strip()
        if not output_text:
            return {
                "success": False,
                "output": "",
                "is_demo": False,
                "error": "Gemini returned an empty response. Please try refining your input.",
                "model": Config.GEMINI_MODEL,
            }

        return {
            "success": True,
            "output": output_text,
            "is_demo": False,
            "error": None,
            "model": Config.GEMINI_MODEL,
        }

    except Exception as exc:
        error_msg = str(exc)
        if "API_KEY_INVALID" in error_msg or "401" in error_msg or "403" in error_msg:
            friendly = "Invalid or unauthorized Gemini API key. Please check GEMINI_API_KEY in your .env file."
        elif "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
            friendly = "Gemini API rate limit or quota reached. Please wait a moment and try again."
        else:
            friendly = f"Failed to connect to Gemini AI: {error_msg}"

        return {
            "success": False,
            "output": "",
            "is_demo": False,
            "error": friendly,
            "model": Config.GEMINI_MODEL,
        }


# ---------------------------------------------------------------------------
# Research Integrity: Plagiarism Overlap & AI-Humanized Percentage Checker
# ---------------------------------------------------------------------------


def _tokenize_words(text: str) -> list[str]:
    """Extract lowercase alphanumeric words from text."""
    return re.findall(r"[a-zA-Z0-9']+", text.lower())


def _compute_ngram_overlap(draft_text: str, reference_text: str, n: int = 4) -> float:
    """
    Compute real n-gram overlap percentage between a draft and a provided reference text.
    Returns a float from 0.0 to 100.0.
    """
    draft_words = _tokenize_words(draft_text)
    ref_words = _tokenize_words(reference_text)

    if len(draft_words) < n or len(ref_words) < n:
        draft_set = set(draft_words)
        ref_set = set(ref_words)
        if not draft_set:
            return 0.0
        return round((len(draft_set & ref_set) / len(draft_set)) * 100, 1)

    draft_ngrams = {tuple(draft_words[i : i + n]) for i in range(len(draft_words) - n + 1)}
    ref_ngrams = {tuple(ref_words[i : i + n]) for i in range(len(ref_words) - n + 1)}

    if not draft_ngrams:
        return 0.0
    matched = len(draft_ngrams & ref_ngrams)
    return round((matched / len(draft_ngrams)) * 100, 1)


def _compute_stylometric_metrics(text: str) -> dict:
    """
    Compute real stylometric indicators (word count, lexical diversity,
    sentence length variance/burstiness, and common AI-cliché hits) to
    estimate AI-pattern vs. Humanized writing percentage.
    """
    words = _tokenize_words(text)
    word_count = len(words)
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip()) > 3]
    sentence_lengths = [len(_tokenize_words(s)) for s in sentences] or [word_count]

    lexical_diversity = round(len(set(words)) / max(word_count, 1), 3)
    stdev_len = round(statistics.pstdev(sentence_lengths), 2) if len(sentence_lengths) > 1 else 0.0

    # Common phrases over-represented in unedited LLM prose
    ai_markers = [
        "delve into", "tapestry", "in conclusion", "moreover", "furthermore",
        "it is important to note", "in today's fast-paced", "multifaceted",
        "underscore the importance", "pivotal role", "comprehensive overview",
        "testament to", "landscape of", "leverage", "holistic approach",
    ]
    lower_text = text.lower()
    marker_hits = sum(1 for phrase in ai_markers if phrase in lower_text)

    # Heuristic AI-pattern score (0-100): higher marker density & very uniform sentence lengths increase AI score
    ai_score = 35
    ai_score += min(marker_hits * 10, 35)
    if stdev_len < 4.5 and len(sentence_lengths) >= 3:
        ai_score += 18
    elif stdev_len > 8.0:
        ai_score -= 15
    if lexical_diversity > 0.62:
        ai_score -= 10
    elif lexical_diversity < 0.42 and word_count > 60:
        ai_score += 10

    ai_pct = max(5, min(95, round(ai_score)))
    humanized_pct = 100 - ai_pct

    return {
        "word_count": word_count,
        "sentence_count": len(sentences),
        "lexical_diversity": lexical_diversity,
        "sentence_variance": stdev_len,
        "marker_hits": marker_hits,
        "ai_pct": ai_pct,
        "humanized_pct": humanized_pct,
    }


def analyze_research_integrity(
    draft_text: str,
    reference_text: str = "",
    subject: str = "Academic Research",
) -> dict:
    """
    Analyze a research draft for:
    1) Plagiarism / source overlap risk (exact n-gram overlap if reference text is given + Gemini citation/originality review).
    2) AI-generated vs. Humanized percentage (stylometric burstiness + Gemini style critique).
    """
    cleaned_draft = (draft_text or "").strip()
    cleaned_ref = (reference_text or "").strip()
    cleaned_subject = (subject or "Academic Research").strip() or "Academic Research"

    if len(cleaned_draft) < 30:
        return {
            "success": False,
            "error": "Please enter at least 30 characters of research text to analyze.",
        }

    draft_word_count = len(_tokenize_words(cleaned_draft))
    if draft_word_count > Config.MAX_INPUT_WORDS:
        return {
            "success": False,
            "error": f"Draft is too long ({draft_word_count} words). Please keep it under {Config.MAX_INPUT_WORDS:,} words.",
        }

    metrics = _compute_stylometric_metrics(cleaned_draft)
    has_reference = len(cleaned_ref) >= 15
    overlap_pct = _compute_ngram_overlap(cleaned_draft, cleaned_ref) if has_reference else None

    if not is_api_configured():
        if Config.DEMO_MODE:
            sim_display = f"{overlap_pct}%" if overlap_pct is not None else "N/A (No reference text provided)"
            demo_report = (
                "> **DEMO MODE ACTIVE** — Stylometric & n-gram metrics below are real local calculations, "
                "while the qualitative AI review is a Demo Mode preview because `GEMINI_API_KEY` is not set.\n\n"
                f"### Research Integrity Summary ({cleaned_subject})\n\n"
                f"- **Estimated Humanized Score:** {metrics['humanized_pct']}%\n"
                f"- **Estimated AI-Pattern Score:** {metrics['ai_pct']}%\n"
                f"- **Direct Source Overlap:** {sim_display}\n"
                f"- **Word Count:** {metrics['word_count']} words across {metrics['sentence_count']} sentences\n\n"
                "#### Recommendations\n"
                "- Vary sentence lengths and add specific empirical examples or citations to improve humanization.\n"
                "- Verify all claims with primary academic references (IEEE/APA).\n"
            )
            return {
                "success": True,
                "is_demo": True,
                "model": "demo-mode",
                "humanized_pct": metrics["humanized_pct"],
                "ai_pct": metrics["ai_pct"],
                "overlap_pct": overlap_pct,
                "metrics": metrics,
                "output": demo_report,
            }

        return {
            "success": False,
            "error": (
                "Gemini API key is not configured. Add GEMINI_API_KEY in .env "
                "(or set DEMO_MODE=True to test with local stylometric metrics)."
            ),
        }

    try:
        client = genai.Client(api_key=Config.GEMINI_API_KEY)
        system_instruction = (
            "You are StudyMate AI's Research Integrity & Academic Writing Reviewer. "
            "Analyze the student's research draft for: "
            "1) Plagiarism & Originality Risk (abrupt tone/style shifts, uncited factual claims, patchwriting risk, and exact overlap if a reference text is provided), "
            "2) AI-Generated vs. Humanized Writing Signals (repetitive phrasing, uniform sentence cadence, generic transitions), and "
            "3) Concrete Sentence-Level Improvements to make the draft more original, properly cited, and naturally human-written. "
            "Be transparent that web-wide database matching requires tools like Turnitin/Crossref; focus on textual & citation integrity."
        )

        ref_section = (
            f"\n\nProvided Reference/Source Text (Measured 4-gram overlap: {overlap_pct}%):\n{cleaned_ref[:20000]}"
            if has_reference
            else "\n\nNo reference source text was provided for direct comparison."
        )

        user_prompt = (
            f"Research Field/Subject: {cleaned_subject}\n"
            f"Local Stylometric Metrics:\n"
            f"- Word Count: {metrics['word_count']}\n"
            f"- Sentence Length Variance (Burstiness): {metrics['sentence_variance']}\n"
            f"- Lexical Diversity: {metrics['lexical_diversity']}\n"
            f"- Heuristic Humanized %: {metrics['humanized_pct']}% | AI-Pattern %: {metrics['ai_pct']}%\n"
            f"{ref_section}\n\n"
            f"Research Draft to Verify:\n{cleaned_draft}"
        )

        interaction = client.interactions.create(
            model=Config.GEMINI_MODEL,
            system_instruction=system_instruction,
            input=user_prompt,
            generation_config={"max_output_tokens": 2048},
        )

        output_text = (interaction.output_text or "").strip()
        if not output_text:
            return {"success": False, "error": "Gemini returned an empty analysis. Please try again."}

        return {
            "success": True,
            "is_demo": False,
            "model": Config.GEMINI_MODEL,
            "humanized_pct": metrics["humanized_pct"],
            "ai_pct": metrics["ai_pct"],
            "overlap_pct": overlap_pct,
            "metrics": metrics,
            "output": output_text,
        }
    except Exception as exc:
        return {"success": False, "error": f"Failed to run research check: {exc}"}
