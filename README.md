# AI Interview Coach

An end-to-end interview preparation web application built with **Flask**, **scikit-learn**, and **SQLite**. It provides ATS resume analysis, ML-based job role recommendations, mock interview evaluation (Technical, System Design, Behavioral STAR, and HR), aptitude assessments, and a sandboxed Python coding challenge runner.

## Features

- **User Authentication & Dashboard**: Registration, password hashing (`werkzeug.security`), session management, and a readiness dashboard aggregating scores across modules.
- **Resume ATS Analyzer (`models/resume_analyzer.py`)**: Extracts contact info, sections, quantified impact metrics, action verbs, and categorized skills from pasted text or uploaded `.txt`, `.md`, `.json`, and `.pdf` files, producing a 0–100 ATS score and actionable suggestions.
- **Job Recommender (`models/job_recommender.py`)**: Ranks candidate fit across tech roles using `TfidfVectorizer` cosine similarity blended with required/preferred skill overlap and highlights skill gaps.
- **Mock Interview Coach (`models/answer_evaluator.py`, `services/interview_service.py`)**: Evaluates answers for relevance, keyword coverage, clarity, and STAR structure (for behavioral/HR questions), with optional browser Web Speech API voice input.
- **Aptitude Arena (`services/aptitude_service.py`)**: Quantitative, logical reasoning, and verbal quizzes with instant explanations and score tracking.
- **Coding Sandbox (`services/coding_service.py`)**: Evaluates Python solutions against visible and hidden test cases in an isolated subprocess with AST safety checks and execution timeout enforcement.

## Project Structure

```text
AI_Interview_Coach/
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
├── database/
│   └── database.db
├── models/
│   ├── resume_analyzer.py
│   ├── job_recommender.py
│   └── answer_evaluator.py
├── services/
│   ├── interview_service.py
│   ├── aptitude_service.py
│   └── coding_service.py
├── templates/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── resume.html
│   ├── interview.html
│   └── results.html
├── static/
│   ├── css/style.css
│   ├── js/main.js
│   └── images/logo.svg
├── datasets/
│   └── interview_questions.json
└── tests/
    ├── test_auth.py
    ├── test_resume.py
    └── test_interview.py
```

## Quick Start

1. **Create and activate a virtual environment** (optional if dependencies are already installed):
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment** (optional):
   ```bash
   copy .env.example .env
   ```

4. **Run the application**:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

## Running Tests

```bash
pytest -v
```
