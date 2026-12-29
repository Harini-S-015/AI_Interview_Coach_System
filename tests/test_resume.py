from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app import create_app
from config import TestingConfig
from models.job_recommender import JobRecommender
from models.resume_analyzer import ResumeAnalyzer


SAMPLE_RESUME = """
Alex Rivera
alex.rivera@example.com | +1 555-234-5678 | github.com/alexrivera | linkedin.com/in/alexrivera

Summary
Backend Engineer with 3 years of experience building scalable REST APIs and microservices.

Experience
Software Engineer, Acme Cloud (2022 - 2025)
- Built Python and Flask microservices handling 5000+ requests per minute.
- Optimized PostgreSQL queries and Redis caching, reducing p95 latency by 42%.
- Automated CI/CD pipelines with Docker and GitHub Actions.

Education
B.S. in Computer Science, State University (2018 - 2022)

Projects
- Real-Time Log Pipeline using Python, SQL, and Docker.

Skills
Python, Flask, SQL, PostgreSQL, Redis, Docker, Git, REST API, CI/CD, Linux
"""


@pytest.fixture()
def authed_client(tmp_path):
    class TempTestConfig(TestingConfig):
        DATABASE_PATH = str(tmp_path / "test_resume.db")

    app = create_app(TempTestConfig)
    with app.test_client() as client:
        client.post(
            "/register",
            data={
                "name": "Alex Rivera",
                "email": "alex@example.com",
                "target_role": "Backend Engineer",
                "password": "password123",
                "confirm_password": "password123",
            },
        )
        yield client


def test_resume_analyzer_extracts_skills_and_scores():
    analyzer = ResumeAnalyzer()
    result = analyzer.analyze(SAMPLE_RESUME, target_role="Backend Engineer")

    assert result["ats_score"] >= 70
    assert "python" in result["all_skills"]
    assert "postgresql" in result["all_skills"]
    assert "docker" in result["all_skills"]
    assert result["contact_info"]["email"] == "alex.rivera@example.com"
    assert result["contact_info"]["github"] is not None
    assert "experience" in result["sections_found"]
    assert result["quantified_metrics_count"] >= 1


def test_resume_analyzer_handles_empty_input():
    analyzer = ResumeAnalyzer()
    result = analyzer.analyze("", target_role="Data Scientist")

    assert result["ats_score"] == 0
    assert result["all_skills"] == []
    assert len(result["suggestions"]) >= 1


def test_job_recommender_ranks_backend_engineer_high():
    analyzer = ResumeAnalyzer()
    analysis = analyzer.analyze(SAMPLE_RESUME, target_role="Backend Engineer")

    recommender = JobRecommender()
    recs = recommender.recommend(SAMPLE_RESUME, analysis["all_skills"], top_k=5)

    assert len(recs) == 5
    top_titles = [r["title"] for r in recs[:2]]
    assert "Backend Engineer" in top_titles
    assert recs[0]["match_score"] >= recs[-1]["match_score"]


def test_resume_route_post_text_and_file_upload(authed_client):
    # Test pasted text submission
    resp = authed_client.post(
        "/resume",
        data={
            "target_role": "Backend Engineer",
            "resume_text": SAMPLE_RESUME,
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"ATS Readiness Score" in resp.data
    assert b"Backend Engineer" in resp.data

    # Test file upload submission
    file_data = (io.BytesIO(SAMPLE_RESUME.encode("utf-8")), "resume.txt")
    upload_resp = authed_client.post(
        "/resume",
        data={
            "target_role": "Full Stack Developer",
            "resume_file": file_data,
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert upload_resp.status_code == 200
    assert b"Resume analyzed and job matches updated!" in upload_resp.data
