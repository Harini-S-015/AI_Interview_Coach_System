from __future__ import annotations

from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


JOB_ROLES_CATALOG: list[dict[str, Any]] = [
    {
        "title": "Backend Engineer",
        "level": "Entry / Mid-Level",
        "required_skills": [
            "python",
            "sql",
            "rest api",
            "postgresql",
            "docker",
            "git",
            "redis",
            "microservices",
        ],
        "preferred_skills": ["flask", "django", "fastapi", "ci/cd", "aws", "linux"],
        "description": (
            "Design scalable APIs, relational databases, caching layers, microservices, "
            "authentication, and reliable backend services using Python, SQL, REST APIs, Redis, and Docker."
        ),
    },
    {
        "title": "Frontend Developer",
        "level": "Entry / Mid-Level",
        "required_skills": [
            "javascript",
            "typescript",
            "react",
            "html",
            "css",
            "git",
            "rest api",
        ],
        "preferred_skills": ["next.js", "tailwind", "vue", "angular", "graphql"],
        "description": (
            "Build responsive, accessible web interfaces and single-page applications with "
            "JavaScript, TypeScript, React, HTML, CSS, state management, and REST/GraphQL APIs."
        ),
    },
    {
        "title": "Full Stack Developer",
        "level": "Entry / Mid-Level",
        "required_skills": [
            "python",
            "javascript",
            "react",
            "sql",
            "rest api",
            "git",
            "html",
            "css",
        ],
        "preferred_skills": ["flask", "node.js", "typescript", "docker", "postgresql", "aws"],
        "description": (
            "Develop end-to-end web applications spanning frontend UI components in React/TypeScript "
            "and backend services in Python/Flask or Node.js with SQL databases and Docker."
        ),
    },
    {
        "title": "Data Scientist",
        "level": "Entry / Mid-Level",
        "required_skills": [
            "python",
            "sql",
            "machine learning",
            "pandas",
            "numpy",
            "scikit-learn",
            "statistics",
            "data analysis",
        ],
        "preferred_skills": ["nlp", "tableau", "power bi", "feature engineering", "deep learning"],
        "description": (
            "Analyze large datasets, run statistical experiments, engineer features, and build predictive "
            "machine learning models with Python, pandas, numpy, scikit-learn, and SQL."
        ),
    },
    {
        "title": "Machine Learning Engineer",
        "level": "Mid-Level",
        "required_skills": [
            "python",
            "machine learning",
            "deep learning",
            "pytorch",
            "scikit-learn",
            "docker",
            "git",
        ],
        "preferred_skills": ["tensorflow", "nlp", "llm", "aws", "kubernetes", "fastapi"],
        "description": (
            "Train, optimize, and deploy production ML and deep learning systems using PyTorch, "
            "TensorFlow, scikit-learn, NLP/LLMs, Docker, and cloud infrastructure."
        ),
    },
    {
        "title": "DevOps / Cloud Engineer",
        "level": "Mid-Level",
        "required_skills": [
            "linux",
            "docker",
            "kubernetes",
            "ci/cd",
            "aws",
            "git",
            "bash",
            "terraform",
        ],
        "preferred_skills": ["jenkins", "github actions", "nginx", "python", "azure", "gcp"],
        "description": (
            "Automate CI/CD pipelines, infrastructure as code with Terraform, container orchestration "
            "on Kubernetes, cloud deployments on AWS/GCP/Azure, and Linux reliability."
        ),
    },
    {
        "title": "Data Analyst",
        "level": "Entry Level",
        "required_skills": [
            "sql",
            "python",
            "data analysis",
            "pandas",
            "statistics",
            "tableau",
        ],
        "preferred_skills": ["power bi", "communication", "mysql", "postgresql"],
        "description": (
            "Transform business data into clear dashboards and insights using SQL, Python, pandas, "
            "statistics, Tableau, Power BI, and stakeholder communication."
        ),
    },
    {
        "title": "Software Engineer",
        "level": "Entry / Graduate",
        "required_skills": [
            "python",
            "java",
            "git",
            "sql",
            "rest api",
            "problem solving",
        ],
        "preferred_skills": ["c++", "docker", "linux", "agile", "javascript"],
        "description": (
            "Write clean, well-tested software across core backend services, data structures, "
            "algorithms, APIs, SQL databases, and agile team workflows."
        ),
    },
]


class JobRecommender:
    """Recommends best-fit roles using TF-IDF cosine similarity and skill overlap."""

    def __init__(self, catalog: list[dict[str, Any]] | None = None) -> None:
        self.catalog = catalog or JOB_ROLES_CATALOG

    def recommend(
        self,
        resume_text: str,
        extracted_skills: list[str] | None = None,
        top_k: int = 4,
    ) -> list[dict[str, Any]]:
        """Rank job roles for the candidate and explain matched skills & skill gaps."""
        cleaned_text = (resume_text or "").strip()
        skill_set = {s.lower() for s in (extracted_skills or [])}

        if not cleaned_text and not skill_set:
            return []

        candidate_doc = f"{cleaned_text} {' '.join(sorted(skill_set))}".strip()
        role_docs = [
            f"{role['title']} {role['description']} {' '.join(role['required_skills'])} {' '.join(role['preferred_skills'])}"
            for role in self.catalog
        ]

        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        tfidf_matrix = vectorizer.fit_transform([candidate_doc, *role_docs])
        similarities = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:]).flatten()

        recommendations: list[dict[str, Any]] = []
        lowered_resume = cleaned_text.lower()

        for idx, role in enumerate(self.catalog):
            required = role["required_skills"]
            preferred = role["preferred_skills"]

            matched_required = [
                s for s in required if s in skill_set or s in lowered_resume
            ]
            missing_required = [s for s in required if s not in matched_required]
            matched_preferred = [
                s for s in preferred if s in skill_set or s in lowered_resume
            ]

            req_ratio = len(matched_required) / max(1, len(required))
            pref_ratio = len(matched_preferred) / max(1, len(preferred))
            tfidf_score = float(similarities[idx])

            # Weighted blend: 55% required skill match, 20% preferred, 25% TF-IDF textual fit
            raw_score = (0.55 * req_ratio + 0.20 * pref_ratio + 0.25 * min(1.0, tfidf_score * 2.2)) * 100
            match_percentage = max(5, min(98, round(raw_score)))

            recommendations.append(
                {
                    "title": role["title"],
                    "level": role["level"],
                    "match_score": match_percentage,
                    "matched_skills": matched_required + matched_preferred,
                    "missing_skills": missing_required,
                    "description": role["description"],
                }
            )

        recommendations.sort(key=lambda r: r["match_score"], reverse=True)
        return recommendations[:top_k]
