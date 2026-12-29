from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app import create_app
from config import Config, TestingConfig
from models.answer_evaluator import AnswerEvaluator
from services.aptitude_service import AptitudeService
from services.coding_service import CodingService
from services.interview_service import InterviewService


@pytest.fixture()
def authed_client(tmp_path):
    class TempTestConfig(TestingConfig):
        DATABASE_PATH = str(tmp_path / "test_interview.db")

    app = create_app(TempTestConfig)
    with app.test_client() as client:
        client.post(
            "/register",
            data={
                "name": "Jordan Lee",
                "email": "jordan@example.com",
                "target_role": "Software Engineer",
                "password": "password123",
                "confirm_password": "password123",
            },
        )
        yield client


def test_answer_evaluator_scores_strong_vs_weak():
    service = InterviewService(Config.DATASET_PATH)
    question = service.get_question_by_id("tech_py_01")
    assert question is not None

    evaluator = AnswerEvaluator()
    strong_answer = (
        "A process has its own isolated memory space, whereas threads share the same memory space. "
        "In CPython, the GIL allows only one thread to execute Python bytecode at a time. "
        "Therefore, threads work well for I/O-bound workloads, while multiprocessing achieves true parallelism for CPU-bound tasks."
    )
    strong_eval = evaluator.evaluate(question, strong_answer)
    weak_eval = evaluator.evaluate(question, "Threads and processes are basically the same thing.")

    assert strong_eval["overall_score"] >= 70
    assert strong_eval["overall_score"] > weak_eval["overall_score"]
    assert len(strong_eval["matched_keywords"]) >= 4


def test_answer_evaluator_detects_star_in_behavioral():
    service = InterviewService(Config.DATASET_PATH)
    question = service.get_question_by_id("beh_star_01")
    assert question is not None

    evaluator = AnswerEvaluator()
    star_answer = (
        "In that situation, our team disagreed on caching strategy for the API project. "
        "My task was to drive a data-backed decision. I built a small benchmark and collaborated with teammates to compare trade-offs. "
        "As a result, we reached a compromise that reduced p95 latency by 30%."
    )
    res = evaluator.evaluate(question, star_answer)
    assert res["breakdown"]["structure"] == 100
    assert all(res["star_detected"].values())


def test_aptitude_service_grading():
    apt = AptitudeService(Config.DATASET_PATH)
    questions = apt.get_questions(category="quantitative")
    assert len(questions) >= 2

    full_questions = apt.get_questions(category="quantitative", include_answers=True)
    answers = {q["id"]: q["correct_index"] for q in full_questions}
    graded = apt.grade_submission(answers)

    assert graded["score"] == 100
    assert graded["correct_count"] == len(full_questions)


def test_coding_service_pass_fail_and_security():
    coding = CodingService(Config.DATASET_PATH, timeout_seconds=2)

    good_solution = """
def two_sum(nums, target):
    seen = {}
    for i, num in enumerate(nums):
        comp = target - num
        if comp in seen:
            return [seen[comp], i]
        seen[num] = i
    return []
"""
    ok_res = coding.evaluate_submission("code_two_sum", good_solution)
    assert ok_res["status"] == "Accepted"
    assert ok_res["score"] == 100
    assert ok_res["passed_count"] == ok_res["total_count"]

    bad_solution = """
def two_sum(nums, target):
    return [0, 0]
"""
    fail_res = coding.evaluate_submission("code_two_sum", bad_solution)
    assert fail_res["status"] == "Wrong Answer"
    assert fail_res["score"] == 0

    restricted_solution = """
import os
def two_sum(nums, target):
    return [0, 1]
"""
    sec_res = coding.evaluate_submission("code_two_sum", restricted_solution)
    assert sec_res["status"] == "Restricted Code"

    timeout_solution = """
def two_sum(nums, target):
    while True:
        pass
"""
    timeout_res = coding.evaluate_submission("code_two_sum", timeout_solution)
    assert timeout_res["status"] == "Timeout"


def test_interview_aptitude_coding_api_and_results_page(authed_client):
    # Evaluate a mock interview answer
    eval_resp = authed_client.post(
        "/api/interview/evaluate",
        json={
            "question_id": "tech_api_02",
            "answer": "An idempotent REST API produces the same server state on repeated requests. GET, PUT, and DELETE are idempotent, whereas POST is not without an idempotency key.",
            "session_category": "technical",
            "session_role": "Backend Engineer",
        },
    )
    assert eval_resp.status_code == 200
    eval_data = eval_resp.get_json()
    assert eval_data["session_id"] >= 1
    assert eval_data["evaluation"]["overall_score"] >= 60

    # Submit an aptitude attempt
    apt_resp = authed_client.post(
        "/api/aptitude/submit",
        json={"answers": {"apt_quant_01": 1, "apt_logic_01": 2}, "category": "all"},
    )
    assert apt_resp.status_code == 200
    assert apt_resp.get_json()["score"] == 100

    # Run coding challenge
    code_resp = authed_client.post(
        "/api/coding/run",
        json={
            "challenge_id": "code_valid_parens",
            "code": (
                "def is_valid_parentheses(s):\n"
                "    pairs = {')': '(', ']': '[', '}': '{'}\n"
                "    stack = []\n"
                "    for ch in s:\n"
                "        if ch in pairs.values():\n"
                "            stack.append(ch)\n"
                "        elif ch in pairs:\n"
                "            if not stack or stack.pop() != pairs[ch]:\n"
                "                return False\n"
                "    return len(stack) == 0\n"
            ),
        },
    )
    assert code_resp.status_code == 200
    assert code_resp.get_json()["status"] == "Accepted"

    # Check dashboard & results render persisted records
    dash_resp = authed_client.get("/dashboard")
    assert dash_resp.status_code == 200
    assert b"Valid Parentheses" in dash_resp.data

    results_resp = authed_client.get("/results")
    assert results_resp.status_code == 200
    assert b"Valid Parentheses" in results_resp.data
    assert b"Session #1" in results_resp.data
