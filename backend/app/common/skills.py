"""The skill vocabulary shared by resumes, profiles and job postings.

Skills are only recognised from a curated list, so a resume and a job posting
are compared in the same terms. Names have one display spelling; `skill_key`
folds common alternative spellings ("Postgres", "k8s") onto it.
"""

import re
from collections.abc import Iterable
from typing import Final

# Skills recognised in resumes and job postings. Matching is case-insensitive and on whole
# words, with the display spelling below. Short or ambiguous words (Go, R, C)
# are left out because they match ordinary English.
KNOWN_SKILLS: Final = (
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Golang", "Rust", "Kotlin",
    "Swift", "Scala", "Ruby", "PHP", "Perl", "Dart", "Elixir", "Haskell", "MATLAB",
    "SQL", "NoSQL", "PostgreSQL", "MySQL", "SQLite", "Oracle", "SQL Server", "MongoDB",
    "Redis", "Cassandra", "DynamoDB", "Elasticsearch", "Snowflake", "BigQuery",
    "React", "React Native", "Angular", "Vue.js", "Next.js", "Svelte", "Redux", "HTML",
    "CSS", "Sass", "Tailwind CSS", "Node.js", "Express", "NestJS", "Django", "Flask",
    "FastAPI", "Spring", "Spring Boot", "Hibernate", ".NET", "ASP.NET", "Ruby on Rails",
    "Laravel", "GraphQL", "REST", "gRPC", "WebSockets", "Microservices",
    "AWS", "Azure", "Google Cloud", "GCP", "Docker", "Kubernetes", "Terraform", "Ansible",
    "Jenkins", "GitHub Actions", "GitLab CI", "CI/CD", "Linux", "Bash", "PowerShell",
    "Nginx", "Kafka", "RabbitMQ", "Airflow", "Spark", "Hadoop", "Databricks", "dbt",
    "Pandas", "NumPy", "scikit-learn", "TensorFlow", "PyTorch", "Keras", "OpenCV",
    "Machine Learning", "Deep Learning", "NLP", "Computer Vision", "LLM", "Data Analysis",
    "Data Engineering", "Data Science", "Statistics", "Power BI", "Tableau", "Excel",
    "Git", "Jira", "Confluence", "Figma", "Agile", "Scrum", "Kanban", "TDD",
    "Unit Testing", "Selenium", "Cypress", "Playwright", "Jest", "pytest", "JUnit",
    "Android", "iOS", "Flutter", "Unity", "Salesforce", "SAP", "ServiceNow",
    "Project Management", "Product Management", "Technical Writing", "UX Design",
    "UI Design", "SEO", "Digital Marketing", "Communication", "Leadership",
    "Team Management", "Stakeholder Management", "Problem Solving",
)  # fmt: skip


# Alternative spellings a person might type, folded onto a known skill.
_ALIASES: Final = {
    "js": "javascript", "ts": "typescript", "go": "golang", "go lang": "golang",
    "postgres": "postgresql", "postgre sql": "postgresql", "k8s": "kubernetes",
    "node": "node.js", "nodejs": "node.js", "reactjs": "react", "react.js": "react",
    "vue": "vue.js", "vuejs": "vue.js", "nextjs": "next.js", "gcp": "google cloud",
    "google cloud platform": "google cloud", "amazon web services": "aws",
    "ml": "machine learning", "sklearn": "scikit-learn", "c sharp": "c#", "cpp": "c++",
    "dotnet": ".net", "rails": "ruby on rails", "tailwind": "tailwind css",
    "ci cd": "ci/cd", "cicd": "ci/cd", "mssql": "sql server", "ms sql": "sql server",
    "nest.js": "nestjs", "express.js": "express", "expressjs": "express",
    "restful": "rest", "rest api": "rest", "rest apis": "rest",
}  # fmt: skip

# Knowing the skill on the left means knowing the ones on the right as well.
# Only safe, literal implications: never "Django implies Python".
_IMPLIES: Final = {
    "postgresql": ("sql",), "mysql": ("sql",), "sqlite": ("sql",), "sql server": ("sql",),
    "oracle": ("sql",), "spring boot": ("spring",), "asp.net": (".net",),
    "github actions": ("ci/cd",), "gitlab ci": ("ci/cd",), "jenkins": ("ci/cd",),
    "react native": ("react",), "next.js": ("react",),
}  # fmt: skip

# In job postings these are ordinary English words unless capitalised
# ("Spring" the framework, "spring" the season), so they match case-sensitively.
_CASE_SENSITIVE_IN_POSTINGS: Final = frozenset({
    "REST", "Spring", "Express", "Excel", "Unity", "Swift", "Rust", "Dart", "Spark",
    "Oracle", "SAP", "SEO", "Elixir", "Jest", "Flask", "Git", "Bash", "Agile", "Scrum",
    "Statistics", "Leadership", "Communication",
})  # fmt: skip

# Soft skills appear in nearly every posting and cannot be checked; they are
# never counted when comparing a person with a job.
_NOT_COMPARED: Final = frozenset({
    "Communication", "Leadership", "Problem Solving", "Team Management",
    "Stakeholder Management",
})  # fmt: skip

# Extra spellings recognised in postings: (display name, spelling, case-sensitive).
# "Go" is deliberately absent: it matches "Go-to-market"; postings must say Golang.
_POSTING_ALIASES: Final = (
    ("PostgreSQL", "Postgres", False), ("Kubernetes", "k8s", False),
    ("Node.js", "NodeJS", False), ("React", "ReactJS", False), ("React", "React.js", False),
    ("Vue.js", "Vue", False), ("Vue.js", "VueJS", False), ("Google Cloud", "GCP", False),
    ("Google Cloud", "Google Cloud Platform", False), ("AWS", "Amazon Web Services", False),
    ("Machine Learning", "ML", True), ("C#", "C Sharp", False),
    ("REST", "RESTful", False), ("CI/CD", "CI / CD", False), ("Express", "Express.js", False),
)  # fmt: skip


def _pattern(text: str, *, case_sensitive: bool) -> re.Pattern[str]:
    # Whole words only; "+", "#" and "." count as part of a word ("C++", ".NET"),
    # so "Vue" does not also match inside "Vue.js".
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(rf"(?<![\w+#.]){re.escape(text)}(?![\w+#]|\.\w)", flags)


# Resumes keep their original, more lenient rule (Phase 2 behaviour).
_RESUME_PATTERNS: Final = [
    (skill, re.compile(rf"(?<![\w+#.]){re.escape(skill)}(?![\w+#])", re.IGNORECASE))
    for skill in KNOWN_SKILLS
]
_POSTING_PATTERNS: Final = [
    (skill, _pattern(skill, case_sensitive=skill in _CASE_SENSITIVE_IN_POSTINGS))
    for skill in KNOWN_SKILLS
    if skill not in _NOT_COMPARED and skill != "GCP"
] + [
    (skill, _pattern(alias, case_sensitive=case_sensitive))
    for skill, alias, case_sensitive in _POSTING_ALIASES
]


def find_skills_in_resume(text: str) -> list[str]:
    """Known skills mentioned anywhere in a resume (case-insensitive)."""
    return [skill for skill, pattern in _RESUME_PATTERNS if pattern.search(text)]


def find_skills_in_posting(text: str) -> list[str]:
    """Comparable known skills a job posting mentions, in list order, without repeats."""
    found = {skill for skill, pattern in _POSTING_PATTERNS if pattern.search(text)}
    return [skill for skill in KNOWN_SKILLS if skill in found]


def skill_key(name: str) -> str:
    """Comparison key: case-insensitive, alternative spellings folded together."""
    key = " ".join(name.lower().split())
    return _ALIASES.get(key, key)


def expand_skill_keys(names: Iterable[str]) -> set[str]:
    """Keys for `names` plus the skills they literally imply (PostgreSQL -> SQL)."""
    keys = {skill_key(name) for name in names if name.strip()}
    for key in list(keys):
        keys.update(_IMPLIES.get(key, ()))
    return keys
