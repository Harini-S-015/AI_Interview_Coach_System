from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class AptitudeService:
    """Provides aptitude quiz retrieval and automated scoring with explanations."""

    def __init__(self, dataset_path: str | Path) -> None:
        self.dataset_path = Path(dataset_path)

    def _load_questions(self) -> list[dict[str, Any]]:
        if not self.dataset_path.exists():
            return []
        data = json.loads(self.dataset_path.read_text(encoding="utf-8"))
        return data.get("aptitude_questions", [])

    def get_questions(self, category: str = "all", include_answers: bool = False) -> list[dict[str, Any]]:
        questions = self._load_questions()
        if category and category.lower() != "all":
            questions = [q for q in questions if q.get("category", "").lower() == category.lower()]

        if include_answers:
            return questions

        sanitized: list[dict[str, Any]] = []
        for q in questions:
            sanitized.append(
                {
                    "id": q["id"],
                    "category": q["category"],
                    "difficulty": q["difficulty"],
                    "question": q["question"],
                    "options": q["options"],
                }
            )
        return sanitized

    def grade_submission(self, answers: dict[str, int]) -> dict[str, Any]:
        """Grade a mapping of {question_id: selected_option_index}."""
        all_questions = {q["id"]: q for q in self._load_questions()}
        if not answers:
            return {
                "score": 0,
                "correct_count": 0,
                "total_count": 0,
                "category_breakdown": {},
                "results": [],
            }

        results: list[dict[str, Any]] = []
        category_stats: dict[str, dict[str, int]] = {}
        correct_count = 0

        for qid, selected in answers.items():
            q = all_questions.get(qid)
            if not q:
                continue

            cat = q.get("category", "general")
            category_stats.setdefault(cat, {"correct": 0, "total": 0})
            category_stats[cat]["total"] += 1

            try:
                selected_idx = int(selected)
            except (TypeError, ValueError):
                selected_idx = -1

            is_correct = selected_idx == q["correct_index"]
            if is_correct:
                correct_count += 1
                category_stats[cat]["correct"] += 1

            options = q["options"]
            results.append(
                {
                    "question_id": qid,
                    "category": cat,
                    "question": q["question"],
                    "selected_index": selected_idx,
                    "selected_text": options[selected_idx] if 0 <= selected_idx < len(options) else "Not answered",
                    "correct_index": q["correct_index"],
                    "correct_text": options[q["correct_index"]],
                    "is_correct": is_correct,
                    "explanation": q.get("explanation", ""),
                }
            )

        total_count = len(results)
        score = round((correct_count / total_count) * 100) if total_count else 0

        return {
            "score": score,
            "correct_count": correct_count,
            "total_count": total_count,
            "category_breakdown": category_stats,
            "results": results,
        }
