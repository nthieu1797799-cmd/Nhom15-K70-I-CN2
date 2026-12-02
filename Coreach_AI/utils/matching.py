import json
import re
import unicodedata
from pathlib import Path

from .scoring import calculate_score


ALIAS_FILE = Path(__file__).resolve().parents[1] / "data" / "skill_aliases.json"
RELATED_THRESHOLD = 0.55
SIMPLE_SKILL_PREFIX = r"(?:biết|thành thạo|có kỹ năng|sử dụng|knowledge of|proficiency in)\s+"


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def contains_term(text, term):
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text) is not None


def split_lines(text):
    lines = (line.strip(" \t-•*") for line in text.splitlines())
    return list(dict.fromkeys(line for line in lines if line))


def match_cv_template(cv_text, template_text, model):
    """Compare each template CV line with the evidence in the candidate CV."""
    requirements = split_lines(template_text)
    chunks = split_lines(cv_text)
    if not requirements or not chunks:
        raise ValueError("Candidate and template CVs must both contain text.")

    aliases = json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
    cv_lines = [normalize(chunk) for chunk in chunks]
    vectors = model.encode(requirements + chunks, normalize_embeddings=True)
    similarities = vectors[:len(requirements)] @ vectors[len(requirements):].T

    criteria = []
    for requirement, scores in zip(requirements, similarities):
        normalized = normalize(requirement).rstrip(".:;")
        skill_name = re.sub(rf"^{SIMPLE_SKILL_PREFIX}", "", normalized)
        related_terms = []
        simple_terms = []
        for skill, names in aliases.items():
            if any(contains_term(normalized, normalize(name)) for name in names):
                related_terms.extend(normalize(name) for name in names)
            if skill_name in {normalize(name) for name in [skill, *names]}:
                simple_terms.extend(normalize(name) for name in names)

        exact = [i for i, line in enumerate(cv_lines) if line.rstrip(".:;") == normalized]
        skill_hits = [
            i for i, line in enumerate(cv_lines)
            if any(contains_term(line, term) for term in simple_terms)
            and not re.search(r"\b(?:chưa|không|no|not|without)\b", line)
        ]
        related = [
            i for i, line in enumerate(cv_lines)
            if any(contains_term(line, term) for term in related_terms)
        ]

        if exact or skill_hits:
            best = max(exact or skill_hits, key=lambda i: scores[i])
            status = "matched"
        else:
            best = max(related, key=lambda i: scores[i]) if related else int(scores.argmax())
            status = "partial" if related or scores[best] >= RELATED_THRESHOLD else "missing"

        criteria.append({
            "criterion": requirement,
            "status": status,
            "evidence": chunks[best] if status != "missing" else "",
            "similarity": round(float(scores[best]), 3),
        })

    return {"overall_score": calculate_score(criteria), "criteria": criteria}
