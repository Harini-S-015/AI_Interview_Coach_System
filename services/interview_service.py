from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from models.answer_evaluator import AnswerEvaluator


class InterviewService:
    """Manages mock interview question selection and AI answer evaluation."""

    def __init__(self, dataset_path: str | Path) -> None:
        self.dataset_path = Path(dataset_path)
        self.evaluator = AnswerEvaluator()

    def _load_questions(self) -> list[dict[str, Any]]:
        if not self.dataset_path.exists():
            return []
        data = json.loads(self.dataset_path.read_text(encoding="utf-8"))
        return data.get("interview_questions", [])

    def get_questions(
        self,
        category: str = "all",
        role: str = "all",
        difficulty: str = "all",
        limit: int = 5,
        shuffle: bool = False,
    ) -> list[dict[str, Any]]:
        questions = self._load_questions()

        filtered = questions
        if category and category.lower() != "all":
            filtered = [q for q in filtered if q.get("category", "").lower() == category.lower()]

        if role and role.lower() != "all":
            role_matches = [
                q
                for q in filtered
                if q.get("role", "").lower() in (role.lower(), "general")
            ]
            if role_matches:
                filtered = role_matches

        if difficulty and difficulty.lower() != "all":
            diff_matches = [
                q for q in filtered if q.get("difficulty", "").lower() == difficulty.lower()
            ]
            if diff_matches:
                filtered = diff_matches

        if not filtered:
            filtered = questions

        result = list(filtered)
        if shuffle:
            random.shuffle(result)

        return result[:limit] if limit > 0 else result

    def get_question_by_id(self, question_id: str) -> dict[str, Any] | None:
        for q in self._load_questions():
            if q.get("id") == question_id:
                return q
        return None

    def evaluate_answer(self, question_id: str, candidate_answer: str) -> dict[str, Any]:
        question = self.get_question_by_id(question_id)
        if not question:
            raise ValueError(f"Question '{question_id}' not found.")

        evaluation = self.evaluator.evaluate(question, candidate_answer)
        evaluation["question_id"] = question["id"]
        evaluation["question_text"] = question["question"]
        evaluation["category"] = question["category"]
        return evaluation
