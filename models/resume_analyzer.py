from __future__ import annotations

import io
import re
from typing import Any, BinaryIO


SKILL_TAXONOMY: dict[str, list[str]] = {
    "programming_languages": [
        "python",
        "java",
        "javascript",
        "typescript",
        "c++",
        "c#",
        "go",
        "rust",
        "sql",
        "r",
        "kotlin",
        "swift",
        "bash",
    ],
    "web_frameworks": [
        "flask",
        "django",
        "fastapi",
        "react",
        "next.js",
        "angular",
        "vue",
        "node.js",
        "express",
        "spring boot",
        "html",
        "css",
        "tailwind",
        "rest api",
        "graphql",
    ],
    "data_ml": [
        "machine learning",
        "deep learning",
        "nlp",
        "scikit-learn",
        "pytorch",
        "tensorflow",
        "pandas",
        "numpy",
        "data analysis",
        "statistics",
        "feature engineering",
        "llm",
        "computer vision",
        "tableau",
        "power bi",
    ],
    "databases": [
        "postgresql",
        "mysql",
        "sqlite",
        "mongodb",
        "redis",
        "elasticsearch",
        "dynamodb",
        "oracle",
    ],
    "cloud_devops": [
        "aws",
        "azure",
        "gcp",
        "docker",
        "kubernetes",
        "ci/cd",
        "github actions",
        "jenkins",
        "terraform",
        "linux",
        "git",
        "nginx",
        "microservices",
    ],
    "soft_skills": [
        "leadership",
        "communication",
        "agile",
        "scrum",
        "problem solving",
        "collaboration",
        "mentoring",
        "project management",
    ],
}

ROLE_TARGET_KEYWORDS: dict[str, list[str]] = {
    "Software Engineer": [
        "python",
        "java",
        "git",
        "sql",
        "rest api",
        "docker",
        "testing",
        "algorithms",
    ],
    "Backend Engineer": [
        "python",
        "sql",
        "rest api",
        "postgresql",
        "redis",
        "docker",
        "microservices",
        "ci/cd",
    ],
    "Frontend Developer": [
        "javascript",
        "typescript",
        "react",
        "html",
        "css",
        "rest api",
        "git",
        "testing",
    ],
    "Full Stack Developer": [
        "javascript",
        "typescript",
        "react",
        "python",
        "node.js",
        "sql",
        "rest api",
        "docker",
    ],
    "Data Scientist": [
        "python",
        "sql",
        "machine learning",
        "pandas",
        "numpy",
        "scikit-learn",
        "statistics",
        "data analysis",
    ],
    "Machine Learning Engineer": [
        "python",
        "machine learning",
        "deep learning",
        "pytorch",
        "tensorflow",
        "scikit-learn",
        "docker",
        "mlops",
    ],
    "DevOps Engineer": [
        "aws",
        "docker",
        "kubernetes",
        "ci/cd",
        "terraform",
        "linux",
        "git",
        "bash",
    ],
}

SECTION_HEADERS = {
    "summary": ("summary", "objective", "profile", "about"),
    "experience": ("experience", "employment", "work history", "internship"),
    "education": ("education", "university", "bachelor", "master", "degree", "b.tech", "b.s."),
    "projects": ("projects", "portfolio", "open source"),
    "skills": ("skills", "technologies", "tech stack", "competencies"),
}

ACTION_VERBS = {
    "built",
    "designed",
    "developed",
    "engineered",
    "implemented",
    "optimized",
    "reduced",
    "increased",
    "improved",
    "automated",
    "deployed",
    "architected",
    "led",
    "mentored",
    "launched",
    "scaled",
}


class ResumeAnalyzer:
    """Extracts structured skills, sections, and ATS readiness metrics from resumes."""

    @staticmethod
    def extract_text_from_file(file_stream: BinaryIO, filename: str) -> str:
        """Extract text from uploaded .txt, .md, .json, or .pdf resume files."""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"
        raw_bytes = file_stream.read()

        if ext == "pdf":
            return ResumeAnalyzer._extract_pdf_text(raw_bytes)

        for encoding in ("utf-8", "latin-1"):
            try:
                return raw_bytes.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw_bytes.decode("utf-8", errors="ignore")

    @staticmethod
    def _extract_pdf_text(raw_bytes: bytes) -> str:
        """Extract text from PDF bytes using pypdf/PyPDF2 if installed, with safe fallback."""
        for module_name in ("pypdf", "PyPDF2"):
            try:
                mod = __import__(module_name)
                reader = mod.PdfReader(io.BytesIO(raw_bytes))
                pages = [page.extract_text() or "" for page in reader.pages]
                text = "\n".join(pages).strip()
                if text:
                    return text
            except Exception:
                continue

        # Lightweight fallback: extract printable ASCII chunks from PDF content streams
        decoded = raw_bytes.decode("latin-1", errors="ignore")
        chunks = re.findall(r"\(([^()]{3,})\)", decoded)
        cleaned = " ".join(c for c in chunks if re.search(r"[a-zA-Z]{2,}", c))
        return cleaned.strip()

    @staticmethod
    def _compile_skill_pattern(skill: str) -> re.Pattern[str]:
        escaped = re.escape(skill)
        return re.compile(rf"(?<![a-zA-Z0-9]){escaped}(?![a-zA-Z0-9])", re.IGNORECASE)

    def extract_skills(self, text: str) -> tuple[dict[str, list[str]], list[str]]:
        """Return skills grouped by category and a flat deduplicated sorted list."""
        skills_by_category: dict[str, list[str]] = {}
        all_skills: list[str] = []

        for category, candidates in SKILL_TAXONOMY.items():
            matched: list[str] = []
            for skill in candidates:
                if self._compile_skill_pattern(skill).search(text):
                    matched.append(skill)
                    if skill not in all_skills:
                        all_skills.append(skill)
            if matched:
                skills_by_category[category] = matched

        return skills_by_category, sorted(all_skills)

    @staticmethod
    def extract_contact_info(text: str) -> dict[str, Any]:
        email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
        phone_match = re.search(r"(\+?\d[\d\s\-().]{7,}\d)", text)
        github_match = re.search(r"(https?://)?(www\.)?github\.com/[A-Za-z0-9_-]+", text, re.I)
        linkedin_match = re.search(
            r"(https?://)?(www\.)?linkedin\.com/in/[A-Za-z0-9_-]+", text, re.I
        )
        return {
            "email": email_match.group(0) if email_match else None,
            "phone": phone_match.group(0).strip() if phone_match else None,
            "github": github_match.group(0) if github_match else None,
            "linkedin": linkedin_match.group(0) if linkedin_match else None,
        }

    @staticmethod
    def detect_sections(text: str) -> list[str]:
        lowered = text.lower()
        found: list[str] = []
        for section, cues in SECTION_HEADERS.items():
            if any(re.search(rf"\b{re.escape(cue)}\b", lowered) for cue in cues):
                found.append(section)
        return found

    @staticmethod
    def estimate_experience_years(text: str) -> float:
        explicit = re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", text, re.I)
        if explicit:
            values = [float(v) for v in explicit if float(v) <= 40]
            if values:
                return max(values)
        years = [int(y) for y in re.findall(r"\b(20\d{2}|19\d{2})\b", text)]
        if len(years) >= 2:
            span = max(years) - min(years)
            return float(min(span, 30))
        return 0.0

    def analyze(self, text: str, target_role: str = "") -> dict[str, Any]:
        """Analyze resume text and produce an ATS score, skill breakdown, and feedback."""
        cleaned = (text or "").strip()
        if not cleaned:
            return {
                "ats_score": 0,
                "word_count": 0,
                "contact_info": {
                    "email": None,
                    "phone": None,
                    "github": None,
                    "linkedin": None,
                },
                "sections_found": [],
                "skills_by_category": {},
                "all_skills": [],
                "missing_keywords": ROLE_TARGET_KEYWORDS.get(target_role, []),
                "quantified_metrics_count": 0,
                "action_verbs_count": 0,
                "experience_years_estimate": 0.0,
                "strengths": [],
                "suggestions": [
                    "Paste or upload your resume text to receive an ATS score and tailored improvements."
                ],
                "extracted_text": "",
            }

        words = re.findall(r"\b\w+\b", cleaned)
        word_count = len(words)
        lowered = cleaned.lower()

        contact_info = self.extract_contact_info(cleaned)
        sections_found = self.detect_sections(cleaned)
        skills_by_category, all_skills = self.extract_skills(cleaned)
        experience_years = self.estimate_experience_years(cleaned)

        metrics_matches = re.findall(
            r"\b\d+(?:\.\d+)?%|\$\d+[\d,]*|\b\d+x\b|\b\d{2,}\+?\s*(?:users|requests|ms|clients|records|pipelines)",
            cleaned,
            re.I,
        )
        quantified_count = len(metrics_matches)

        action_hits = [v for v in ACTION_VERBS if re.search(rf"\b{v}\b", lowered)]
        action_verbs_count = len(action_hits)

        # Scoring components (total 100)
        contact_score = 0
        if contact_info["email"]:
            contact_score += 6
        if contact_info["phone"]:
            contact_score += 4
        if contact_info["github"] or contact_info["linkedin"]:
            contact_score += 5

        section_score = min(20, len(sections_found) * 4)
        skill_score = min(30, len(all_skills) * 3)
        impact_score = min(20, quantified_count * 4 + min(8, action_verbs_count * 2))

        # Length & target alignment (15 pts)
        length_score = 10 if 180 <= word_count <= 950 else (6 if word_count >= 80 else 2)

        target_keywords = ROLE_TARGET_KEYWORDS.get(target_role, [])
        missing_keywords: list[str] = []
        if target_keywords:
            matched_target = 0
            for kw in target_keywords:
                if self._compile_skill_pattern(kw).search(cleaned):
                    matched_target += 1
                else:
                    missing_keywords.append(kw)
            role_bonus = round((matched_target / len(target_keywords)) * 5)
        else:
            role_bonus = 5 if len(all_skills) >= 5 else 2

        ats_score = min(
            100,
            contact_score + section_score + skill_score + impact_score + length_score + role_bonus,
        )

        strengths: list[str] = []
        suggestions: list[str] = []

        if len(all_skills) >= 6:
            strengths.append(f"Strong technical skill breadth ({len(all_skills)} relevant skills detected).")
        else:
            suggestions.append("Add a dedicated Technical Skills section listing languages, frameworks, and tools.")

        if quantified_count >= 2:
            strengths.append(f"Includes {quantified_count} measurable impact metrics (%, scale, or latency numbers).")
        else:
            suggestions.append("Quantify your project and work bullet points (e.g., 'Reduced API latency by 35%').")

        if action_verbs_count >= 4:
            strengths.append("Uses strong engineering action verbs to describe ownership.")
        else:
            suggestions.append("Start bullet points with strong action verbs like Built, Designed, Optimized, or Automated.")

        if not contact_info["email"]:
            suggestions.append("Include a professional email address at the top of your resume.")
        if not (contact_info["github"] or contact_info["linkedin"]):
            suggestions.append("Add a GitHub or LinkedIn profile link so recruiters can review your work.")

        missing_sections = [s for s in ("experience", "education", "projects", "skills") if s not in sections_found]
        if missing_sections:
            suggestions.append(f"Consider adding clear headings for: {', '.join(missing_sections)}.")

        if missing_keywords:
            suggestions.append(
                f"For {target_role}, consider highlighting experience with: {', '.join(missing_keywords[:5])}."
            )

        if word_count < 150:
            suggestions.append("Your resume appears quite brief; expand project descriptions with architecture and outcomes.")
        elif word_count > 1000:
            suggestions.append("Consider tightening your resume under ~850 words for crisp 1–2 page ATS readability.")

        return {
            "ats_score": ats_score,
            "word_count": word_count,
            "contact_info": contact_info,
            "sections_found": sections_found,
            "skills_by_category": skills_by_category,
            "all_skills": all_skills,
            "missing_keywords": missing_keywords,
            "quantified_metrics_count": quantified_count,
            "action_verbs_count": action_verbs_count,
            "experience_years_estimate": experience_years,
            "strengths": strengths,
            "suggestions": suggestions,
            "extracted_text": cleaned,
        }
