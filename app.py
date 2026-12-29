from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config
from models.job_recommender import JobRecommender
from models.resume_analyzer import ROLE_TARGET_KEYWORDS, ResumeAnalyzer
from services.aptitude_service import AptitudeService
from services.coding_service import CodingService
from services.interview_service import InterviewService


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    target_role TEXT DEFAULT 'Software Engineer',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    filename TEXT,
    target_role TEXT,
    ats_score INTEGER NOT NULL,
    skills_json TEXT NOT NULL,
    recommendations_json TEXT NOT NULL,
    analysis_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS interview_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    role TEXT NOT NULL,
    average_score REAL NOT NULL DEFAULT 0,
    question_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS interview_answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    category TEXT NOT NULL,
    candidate_answer TEXT NOT NULL,
    score INTEGER NOT NULL,
    feedback_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES interview_sessions (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS aptitude_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    score INTEGER NOT NULL,
    correct_count INTEGER NOT NULL,
    total_count INTEGER NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS coding_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    challenge_id TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    score INTEGER NOT NULL,
    passed_count INTEGER NOT NULL,
    total_count INTEGER NOT NULL,
    execution_ms INTEGER NOT NULL,
    code TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def init_db(db_path: str | Path) -> None:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def create_app(config_object: Any = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object or Config)

    init_db(app.config["DATABASE_PATH"])

    resume_analyzer = ResumeAnalyzer()
    job_recommender = JobRecommender()
    interview_service = InterviewService(app.config["DATASET_PATH"])
    aptitude_service = AptitudeService(app.config["DATASET_PATH"])
    coding_service = CodingService(
        app.config["DATASET_PATH"],
        timeout_seconds=app.config.get("CODING_TIMEOUT_SECONDS", 3),
    )

    def get_db() -> sqlite3.Connection:
        if "db" not in g:
            conn = sqlite3.connect(app.config["DATABASE_PATH"])
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
        return g.db

    @app.teardown_appcontext
    def close_db(_exc: BaseException | None) -> None:
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.before_request
    def load_logged_in_user() -> None:
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
        else:
            db = get_db()
            g.user = db.execute(
                "SELECT id, name, email, target_role, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if g.user is None:
                session.clear()

    def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view)
        def wrapped_view(**kwargs: Any) -> Any:
            if g.user is None:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required."}), 401
                flash("Please sign in to access your AI Interview Coach workspace.", "warning")
                return redirect(url_for("login"))
            return view(**kwargs)

        return wrapped_view

    def _allowed_resume_file(filename: str) -> bool:
        if "." not in filename:
            return False
        ext = filename.rsplit(".", 1)[1].lower()
        return ext in app.config["ALLOWED_RESUME_EXTENSIONS"]

    # ------------------------------------------------------------------
    # Public & Authentication Routes
    # ------------------------------------------------------------------

    @app.route("/")
    def index() -> Any:
        return render_template("index.html")

    @app.route("/api/health")
    def health() -> Any:
        return jsonify({"status": "ok"})

    @app.route("/register", methods=["GET", "POST"])
    def register() -> Any:
        if g.user is not None:
            return redirect(url_for("dashboard"))

        roles = list(ROLE_TARGET_KEYWORDS.keys())

        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            confirm_password = request.form.get("confirm_password") or ""
            target_role = (request.form.get("target_role") or "Software Engineer").strip()

            error = None
            if not name or len(name) < 2:
                error = "Please enter your full name (at least 2 characters)."
            elif not email or "@" not in email or "." not in email:
                error = "Please enter a valid email address."
            elif len(password) < 6:
                error = "Password must be at least 6 characters long."
            elif password != confirm_password:
                error = "Passwords do not match."

            db = get_db()
            if error is None:
                existing = db.execute(
                    "SELECT id FROM users WHERE email = ?", (email,)
                ).fetchone()
                if existing is not None:
                    error = "An account with this email already exists."

            if error is None:
                cursor = db.execute(
                    "INSERT INTO users (name, email, password_hash, target_role, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        name,
                        email,
                        generate_password_hash(password),
                        target_role,
                        _utc_now(),
                    ),
                )
                db.commit()
                session.clear()
                session["user_id"] = cursor.lastrowid
                flash("Account created! Welcome to AI Interview Coach.", "success")
                return redirect(url_for("dashboard"))

            flash(error, "danger")

        return render_template("register.html", roles=roles)

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Any:
        if g.user is not None:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""

            db = get_db()
            user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Invalid email or password. Please try again.", "danger")
            else:
                session.clear()
                session["user_id"] = user["id"]
                flash(f"Welcome back, {user['name']}!", "success")
                return redirect(url_for("dashboard"))

        return render_template("login.html")

    @app.route("/logout")
    def logout() -> Any:
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("index"))

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------

    @app.route("/dashboard")
    @login_required
    def dashboard() -> Any:
        db = get_db()
        uid = g.user["id"]

        latest_resume = db.execute(
            "SELECT * FROM resumes WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()

        interview_sessions = db.execute(
            "SELECT * FROM interview_sessions WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (uid,),
        ).fetchall()

        aptitude_attempts = db.execute(
            "SELECT * FROM aptitude_attempts WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (uid,),
        ).fetchall()

        coding_submissions = db.execute(
            "SELECT * FROM coding_submissions WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (uid,),
        ).fetchall()

        avg_interview_row = db.execute(
            "SELECT AVG(average_score) AS avg_score, COUNT(*) AS total FROM interview_sessions WHERE user_id = ? AND question_count > 0",
            (uid,),
        ).fetchone()
        avg_aptitude_row = db.execute(
            "SELECT AVG(score) AS avg_score, COUNT(*) AS total FROM aptitude_attempts WHERE user_id = ?",
            (uid,),
        ).fetchone()
        avg_coding_row = db.execute(
            "SELECT AVG(score) AS avg_score, COUNT(*) AS total FROM coding_submissions WHERE user_id = ?",
            (uid,),
        ).fetchone()

        resume_score = latest_resume["ats_score"] if latest_resume else None
        interview_avg = (
            round(avg_interview_row["avg_score"])
            if avg_interview_row and avg_interview_row["avg_score"] is not None
            else None
        )
        aptitude_avg = (
            round(avg_aptitude_row["avg_score"])
            if avg_aptitude_row and avg_aptitude_row["avg_score"] is not None
            else None
        )
        coding_avg = (
            round(avg_coding_row["avg_score"])
            if avg_coding_row and avg_coding_row["avg_score"] is not None
            else None
        )

        available_metrics = [
            m for m in (resume_score, interview_avg, aptitude_avg, coding_avg) if m is not None
        ]
        readiness_score = (
            round(sum(available_metrics) / len(available_metrics))
            if available_metrics
            else 0
        )

        recommendations = (
            json.loads(latest_resume["recommendations_json"])
            if latest_resume
            else []
        )
        resume_skills = json.loads(latest_resume["skills_json"]) if latest_resume else []

        stats = {
            "readiness_score": readiness_score,
            "resume_score": resume_score,
            "interview_avg": interview_avg,
            "interview_count": avg_interview_row["total"] if avg_interview_row else 0,
            "aptitude_avg": aptitude_avg,
            "aptitude_count": avg_aptitude_row["total"] if avg_aptitude_row else 0,
            "coding_avg": coding_avg,
            "coding_count": avg_coding_row["total"] if avg_coding_row else 0,
        }

        return render_template(
            "dashboard.html",
            stats=stats,
            latest_resume=latest_resume,
            resume_skills=resume_skills,
            recommendations=recommendations[:3],
            interview_sessions=interview_sessions,
            aptitude_attempts=aptitude_attempts,
            coding_submissions=coding_submissions,
        )

    # ------------------------------------------------------------------
    # Resume Analyzer & Job Recommender
    # ------------------------------------------------------------------

    @app.route("/resume", methods=["GET", "POST"])
    @login_required
    def resume() -> Any:
        db = get_db()
        uid = g.user["id"]
        roles = list(ROLE_TARGET_KEYWORDS.keys())

        analysis = None
        recommendations = []
        selected_role = g.user["target_role"] or "Software Engineer"
        pasted_text = ""

        if request.method == "POST":
            selected_role = (request.form.get("target_role") or selected_role).strip()
            pasted_text = (request.form.get("resume_text") or "").strip()
            uploaded_file = request.files.get("resume_file")

            filename = "Pasted Resume"
            extracted_text = pasted_text

            if uploaded_file and uploaded_file.filename:
                safe_name = secure_filename(uploaded_file.filename)
                if not _allowed_resume_file(safe_name):
                    flash(
                        "Unsupported file format. Please upload a .txt, .md, .json, or .pdf file.",
                        "danger",
                    )
                    return render_template(
                        "resume.html",
                        roles=roles,
                        selected_role=selected_role,
                        pasted_text=pasted_text,
                        analysis=None,
                        recommendations=[],
                    )
                filename = safe_name
                extracted_text = resume_analyzer.extract_text_from_file(
                    uploaded_file.stream, safe_name
                )
                pasted_text = extracted_text

            if not extracted_text.strip():
                flash("Please upload a resume file or paste your resume text.", "warning")
            else:
                analysis = resume_analyzer.analyze(extracted_text, target_role=selected_role)
                recommendations = job_recommender.recommend(
                    extracted_text, analysis["all_skills"], top_k=5
                )

                db.execute(
                    """
                    INSERT INTO resumes (
                        user_id, filename, target_role, ats_score,
                        skills_json, recommendations_json, analysis_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uid,
                        filename,
                        selected_role,
                        analysis["ats_score"],
                        json.dumps(analysis["all_skills"]),
                        json.dumps(recommendations),
                        json.dumps(analysis),
                        _utc_now(),
                    ),
                )
                db.execute(
                    "UPDATE users SET target_role = ? WHERE id = ?",
                    (selected_role, uid),
                )
                db.commit()
                flash("Resume analyzed and job matches updated!", "success")
        else:
            latest = db.execute(
                "SELECT * FROM resumes WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                (uid,),
            ).fetchone()
            if latest:
                analysis = json.loads(latest["analysis_json"])
                recommendations = json.loads(latest["recommendations_json"])
                selected_role = latest["target_role"] or selected_role
                pasted_text = analysis.get("extracted_text", "")

        return render_template(
            "resume.html",
            roles=roles,
            selected_role=selected_role,
            pasted_text=pasted_text,
            analysis=analysis,
            recommendations=recommendations,
        )

    # ------------------------------------------------------------------
    # Interview, Aptitude, and Coding Arena
    # ------------------------------------------------------------------

    @app.route("/interview")
    @login_required
    def interview() -> Any:
        initial_questions = interview_service.get_questions(limit=5)
        aptitude_questions = aptitude_service.get_questions()
        coding_challenges = coding_service.get_challenges()
        roles = ["all", *list(ROLE_TARGET_KEYWORDS.keys())]

        return render_template(
            "interview.html",
            initial_questions=initial_questions,
            aptitude_questions=aptitude_questions,
            coding_challenges=coding_challenges,
            roles=roles,
            target_role=g.user["target_role"] or "Software Engineer",
        )

    @app.route("/api/interview/questions")
    @login_required
    def api_interview_questions() -> Any:
        category = request.args.get("category", "all")
        role = request.args.get("role", "all")
        difficulty = request.args.get("difficulty", "all")
        try:
            limit = int(request.args.get("limit", "5"))
        except ValueError:
            limit = 5
        shuffle = request.args.get("shuffle", "false").lower() == "true"

        questions = interview_service.get_questions(
            category=category,
            role=role,
            difficulty=difficulty,
            limit=limit,
            shuffle=shuffle,
        )
        return jsonify({"questions": questions})

    @app.route("/api/interview/evaluate", methods=["POST"])
    @login_required
    def api_interview_evaluate() -> Any:
        payload = request.get_json(silent=True) or {}
        question_id = (payload.get("question_id") or "").strip()
        candidate_answer = payload.get("answer") or ""
        session_id = payload.get("session_id")
        session_category = payload.get("session_category") or "mixed"
        session_role = payload.get("session_role") or g.user["target_role"] or "General"

        if not question_id:
            return jsonify({"error": "question_id is required."}), 400

        try:
            evaluation = interview_service.evaluate_answer(question_id, candidate_answer)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 404

        db = get_db()
        uid = g.user["id"]

        if session_id:
            sess_row = db.execute(
                "SELECT id FROM interview_sessions WHERE id = ? AND user_id = ?",
                (session_id, uid),
            ).fetchone()
            if sess_row is None:
                session_id = None

        if not session_id:
            cur = db.execute(
                "INSERT INTO interview_sessions (user_id, category, role, average_score, question_count, created_at) VALUES (?, ?, ?, 0, 0, ?)",
                (uid, session_category, session_role, _utc_now()),
            )
            session_id = cur.lastrowid

        db.execute(
            """
            INSERT INTO interview_answers (
                session_id, user_id, question_id, question_text,
                category, candidate_answer, score, feedback_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                uid,
                evaluation["question_id"],
                evaluation["question_text"],
                evaluation["category"],
                candidate_answer,
                evaluation["overall_score"],
                json.dumps(evaluation),
                _utc_now(),
            ),
        )

        stats = db.execute(
            "SELECT AVG(score) AS avg_score, COUNT(*) AS cnt FROM interview_answers WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        avg_score = round(stats["avg_score"], 1) if stats and stats["avg_score"] is not None else 0.0
        q_count = stats["cnt"] if stats else 0

        db.execute(
            "UPDATE interview_sessions SET average_score = ?, question_count = ? WHERE id = ?",
            (avg_score, q_count, session_id),
        )
        db.commit()

        return jsonify(
            {
                "session_id": session_id,
                "session_average": avg_score,
                "session_question_count": q_count,
                "evaluation": evaluation,
            }
        )

    @app.route("/api/aptitude/questions")
    @login_required
    def api_aptitude_questions() -> Any:
        category = request.args.get("category", "all")
        questions = aptitude_service.get_questions(category=category)
        return jsonify({"questions": questions})

    @app.route("/api/aptitude/submit", methods=["POST"])
    @login_required
    def api_aptitude_submit() -> Any:
        payload = request.get_json(silent=True) or {}
        answers = payload.get("answers") or {}
        category = payload.get("category") or "all"

        if not isinstance(answers, dict) or not answers:
            return jsonify({"error": "Please select answers before submitting."}), 400

        graded = aptitude_service.grade_submission(answers)
        if graded["total_count"] == 0:
            return jsonify({"error": "No valid aptitude questions were answered."}), 400

        db = get_db()
        db.execute(
            """
            INSERT INTO aptitude_attempts (
                user_id, category, score, correct_count, total_count, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.user["id"],
                category,
                graded["score"],
                graded["correct_count"],
                graded["total_count"],
                json.dumps(graded),
                _utc_now(),
            ),
        )
        db.commit()

        return jsonify(graded)

    @app.route("/api/coding/run", methods=["POST"])
    @login_required
    def api_coding_run() -> Any:
        payload = request.get_json(silent=True) or {}
        challenge_id = (payload.get("challenge_id") or "").strip()
        code = payload.get("code") or ""

        if not challenge_id:
            return jsonify({"error": "challenge_id is required."}), 400

        try:
            result = coding_service.evaluate_submission(challenge_id, code)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 404

        db = get_db()
        db.execute(
            """
            INSERT INTO coding_submissions (
                user_id, challenge_id, title, status, score,
                passed_count, total_count, execution_ms, code, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.user["id"],
                result["challenge_id"],
                result["title"],
                result["status"],
                result["score"],
                result["passed_count"],
                result["total_count"],
                result["execution_ms"],
                code,
                json.dumps(result),
                _utc_now(),
            ),
        )
        db.commit()

        return jsonify(result)

    # ------------------------------------------------------------------
    # Results & Analytics
    # ------------------------------------------------------------------

    @app.route("/results")
    @login_required
    def results() -> Any:
        db = get_db()
        uid = g.user["id"]

        sessions_raw = db.execute(
            "SELECT * FROM interview_sessions WHERE user_id = ? ORDER BY id DESC",
            (uid,),
        ).fetchall()

        sessions_with_answers: list[dict[str, Any]] = []
        for s in sessions_raw:
            answers_raw = db.execute(
                "SELECT * FROM interview_answers WHERE session_id = ? ORDER BY id ASC",
                (s["id"],),
            ).fetchall()
            answers = []
            for a in answers_raw:
                answers.append(
                    {
                        "id": a["id"],
                        "question_text": a["question_text"],
                        "category": a["category"],
                        "candidate_answer": a["candidate_answer"],
                        "score": a["score"],
                        "feedback": json.loads(a["feedback_json"]),
                    }
                )
            sessions_with_answers.append(
                {
                    "id": s["id"],
                    "category": s["category"],
                    "role": s["role"],
                    "average_score": round(s["average_score"], 1),
                    "question_count": s["question_count"],
                    "created_at": s["created_at"],
                    "answers": answers,
                }
            )

        aptitude_rows = db.execute(
            "SELECT * FROM aptitude_attempts WHERE user_id = ? ORDER BY id DESC",
            (uid,),
        ).fetchall()
        aptitude_history = [
            {
                "id": r["id"],
                "category": r["category"],
                "score": r["score"],
                "correct_count": r["correct_count"],
                "total_count": r["total_count"],
                "created_at": r["created_at"],
                "details": json.loads(r["details_json"]),
            }
            for r in aptitude_rows
        ]

        coding_rows = db.execute(
            "SELECT * FROM coding_submissions WHERE user_id = ? ORDER BY id DESC",
            (uid,),
        ).fetchall()
        coding_history = [
            {
                "id": r["id"],
                "title": r["title"],
                "status": r["status"],
                "score": r["score"],
                "passed_count": r["passed_count"],
                "total_count": r["total_count"],
                "execution_ms": r["execution_ms"],
                "created_at": r["created_at"],
                "details": json.loads(r["details_json"]),
            }
            for r in coding_rows
        ]

        latest_resume = db.execute(
            "SELECT ats_score, target_role, created_at FROM resumes WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()

        return render_template(
            "results.html",
            sessions=sessions_with_answers,
            aptitude_history=aptitude_history,
            coding_history=coding_history,
            latest_resume=latest_resume,
        )

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
