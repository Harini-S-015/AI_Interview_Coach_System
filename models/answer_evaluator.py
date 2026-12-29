from __future__ import annotations

import re
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


FILLER_WORDS = {
    "um",
    "uh",
    "like",
    "basically",
    "actually",
    "literally",
    "you know",
    "kind of",
    "sort of",
}

STAR_CUES = {
    "situation": ("situation", "context", "when i was", "during", "at my", "project", "team"),
    "task": ("task", "goal", "responsible", "needed to", "challenge", "problem", "objective"),
    "action": ("i built", "i designed", "i talked", "i proposed", "i implemented", "action", "steps", "we decided", "i tested"),
    "result": ("result", "outcome", "impact", "reduced", "increased", "improved", "delivered", "learned", "%"),
}


class AnswerEvaluator:
    """Evaluates interview responses using TF-IDF similarity, concept coverage, and STAR structure."""

    @staticmethod
    def _semantic_similarity(candidate: str, reference: str) -> float:
        if not candidate.strip() or not reference.strip():
            return 0.0
        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        try:
            matrix = vectorizer.fit_transform([candidate, reference])
            sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
            return max(0.0, min(1.0, sim))
        except ValueError:
            return 0.0

    @staticmethod
    def _count_fillers(text: str) -> int:
        lowered = text.lower()
        count = 0
        for filler in FILLER_WORDS:
            count += len(re.findall(rf"\b{re.escape(filler)}\b", lowered))
        return count

    @staticmethod
    def _detect_star_components(text: str) -> dict[str, bool]:
        lowered = text.lower()
        return {
            component: any(cue in lowered for cue in cues)
            for component, cues in STAR_CUES.items()
        }

    def evaluate(
        self,
        question: dict[str, Any],
        candidate_answer: str,
    ) -> dict[str, Any]:
        """Evaluate a candidate's answer against a structured question definition."""
        answer = (candidate_answer or "").strip()
        reference = question.get("reference_answer", "")
        keywords: list[str] = question.get("keywords", [])
        category = question.get("category", "technical").lower()

        if not answer:
            return {
                "overall_score": 0,
                "grade": "No Answer",
                "breakdown": {
                    "relevance": 0,
                    "keyword_coverage": 0,
                    "clarity": 0,
                    "structure": 0,
                },
                "matched_keywords": [],
                "missing_keywords": keywords,
                "star_detected": {},
                "strengths": [],
                "improvements": ["Provide a detailed response addressing the core question."],
                "sample_answer": reference,
            }

        words = re.findall(r"\b\w+\b", answer)
        word_count = len(words)
        sentences = [s.strip() for s in re.split(r"[.!?]+", answer) if s.strip()]

        # 1. Keyword coverage (0-100)
        lowered_answer = answer.lower()
        matched_keywords = [kw for kw in keywords if kw.lower() in lowered_answer]
        missing_keywords = [kw for kw in keywords if kw not in matched_keywords]
        kw_ratio = (len(matched_keywords) / len(keywords)) if keywords else 0.7
        keyword_score = round(min(100, kw_ratio * 115))  # generous cap if most keywords hit

        # 2. Semantic relevance (0-100)
        sim = self._semantic_similarity(answer, reference)
        relevance_score = round(min(100, (sim * 1.85) * 100))
        if matched_keywords and relevance_score < 35:
            relevance_score = max(relevance_score, min(65, 25 + len(matched_keywords) * 8))

        # 3. Clarity & conciseness (0-100)
        filler_count = self._count_fillers(answer)
        if word_count < 12:
            length_pts = 30
        elif word_count < 30:
            length_pts = 65
        elif word_count <= 220:
            length_pts = 95
        else:
            length_pts = 80

        sentence_bonus = 5 if len(sentences) >= 2 else 0
        filler_penalty = min(25, filler_count * 6)
        clarity_score = max(15, min(100, length_pts + sentence_bonus - filler_penalty))

        # 4. Structure / STAR score (0-100)
        star_detected: dict[str, bool] = {}
        if category in ("behavioral", "hr"):
            star_detected = self._detect_star_components(answer)
            star_hits = sum(1 for v in star_detected.values() if v)
            structure_score = round((star_hits / 4) * 100)
        else:
            has_examples_or_tradeoffs = any(
                cue in lowered_answer
                for cue in ("for example", "such as", "however", "trade-off", "whereas", "because", "therefore")
            )
            structure_score = 85 if (len(sentences) >= 2 and has_examples_or_tradeoffs) else (70 if len(sentences) >= 2 else 45)

        # Weighted overall score
        if category in ("behavioral", "hr"):
            overall = round(
                0.25 * relevance_score
                + 0.20 * keyword_score
                + 0.25 * clarity_score
                + 0.30 * structure_score
            )
        else:
            overall = round(
                0.35 * relevance_score
                + 0.35 * keyword_score
                + 0.15 * clarity_score
                + 0.15 * structure_score
            )

        overall = max(0, min(100, overall))

        if overall >= 80:
            grade = "Excellent"
        elif overall >= 62:
            grade = "Strong"
        elif overall >= 42:
            grade = "Needs Refinement"
        else:
            grade = "Weak"

        strengths: list[str] = []
        improvements: list[str] = []

        if matched_keywords:
            strengths.append(f"Covered key concepts: {', '.join(matched_keywords[:5])}.")
        if word_count >= 35 and clarity_score >= 75:
            strengths.append("Clear, well-paced explanation with appropriate depth.")
        if category in ("behavioral", "hr") and sum(star_detected.values()) >= 3:
            strengths.append("Effectively followed the STAR storytelling structure.")

        if missing_keywords:
            improvements.append(
                f"Incorporate missing concepts to strengthen depth: {', '.join(missing_keywords[:4])}."
            )
        if word_count < 25:
            improvements.append("Elaborate further with concrete reasoning, examples, or trade-offs.")
        if filler_count >= 2:
            improvements.append(f"Reduce filler words ({filler_count} detected) for sharper delivery.")
        if category in ("behavioral", "hr"):
            missing_star = [k.upper() for k, v in star_detected.items() if not v]
            if missing_star:
                improvements.append(
                    f"Explicitly clarify the {', '.join(missing_star)} part(s) of your STAR story."
                )
        elif structure_score < 75:
            improvements.append("Add a brief concrete example or mention trade-offs to elevate your answer.")

        if not improvements:
            improvements.append("Great response! Try timing yourself under 90 seconds to keep delivery crisp.")

        return {
            "overall_score": overall,
            "grade": grade,
            "breakdown": {
                "relevance": relevance_score,
                "keyword_coverage": keyword_score,
                "clarity": clarity_score,
                "structure": structure_score,
            },
            "matched_keywords": matched_keywords,
            "missing_keywords": missing_keywords,
            "star_detected": star_detected,
            "strengths": strengths,
            "improvements": improvements,
            "sample_answer": reference,
        }
