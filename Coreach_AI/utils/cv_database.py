import json
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import streamlit as st

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
EMB_FILE = DATA_DIR / "resume_embeddings.npy"
META_FILE = DATA_DIR / "resume_embeddings_meta.json"

MAX_CHARS = 2000        # only the beginning of each CV is embedded
MAX_TOKENS = 256        # sequence length used by the embedding model
TOP_K = 15              # number of most similar CVs used to detect the field
KEYWORDS_PER_FIELD = 40

# Score weights (total 100). Tune these as a team.
STRUCTURE_POINTS = {
    "email": 5, "phone": 5, "summary": 5,
    "experience": 10, "education": 8, "skills": 7,
}
FIELD_POINTS = 30
KEYWORD_POINTS = 30
BREAKDOWN_MAX = {
    "structure": sum(STRUCTURE_POINTS.values()),
    "field_focus": FIELD_POINTS,
    "keywords": KEYWORD_POINTS,
}

SECTION_PATTERNS = {
    "summary": r"\b(summary|objective|profile|about me)\b|mục tiêu|giới thiệu|tóm tắt",
    "experience": r"\b(experience|employment|work history)\b|kinh nghiệm|làm việc",
    "education": r"\b(education|academic)\b|học vấn|đào tạo",
    "skills": r"\b(skills|competencies)\b|kỹ năng|chuyên môn",
}

STOPWORDS = set("""
the and for with that this from have has had are was were will would can could
you your our their his her its not but all any more most other some such than
then them they who whom which what when where while also into over under about
after before between through during each per via etc new use used using work
working worked company city state name date year years month months present
current including include includes based well high good great responsible
january february march april may june july august september october november
december
""".split())


def _driver():
    """Use mysql-connector-python, or PyMySQL if that is what is installed."""
    try:
        import mysql.connector as driver
    except ImportError:
        import pymysql as driver
    return driver


def get_connection():
    """XAMPP MySQL defaults: user root, empty password. Override with CV_DB_* in .env."""
    return _driver().connect(
        host=os.getenv("CV_DB_HOST", "localhost"),
        port=int(os.getenv("CV_DB_PORT", "3306")),
        user=os.getenv("CV_DB_USER", "root"),
        password=os.getenv("CV_DB_PASSWORD", ""),
        database=os.getenv("CV_DB_NAME", "cv_db"),
    )


def load_resumes():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, category, resume_text FROM resumes ORDER BY id")
        rows = cur.fetchall()
    finally:
        conn.close()

    seen = set()
    categories, texts = [], []
    for row_id, category, text in rows:
        if row_id in seen:          # skip rows loaded twice by load_data.py
            continue
        seen.add(row_id)
        categories.append(category)
        texts.append(text or "")
    return categories, texts


def _tokens(text: str) -> set:
    found = (t.rstrip(".-") for t in re.findall(r"[a-z][a-z+#.\-]{2,}", text.lower()))
    return {t for t in found if len(t) >= 3 and t not in STOPWORDS}

def _build_keywords(categories, texts) -> dict:
    """For each field: terms that appear in many CVs of that field
    and are more typical of it than of other fields."""
    n = len(texts)
    sizes = Counter(categories)
    df_all = Counter()
    df_field = {}
    for cat, text in zip(categories, texts):
        toks = _tokens(text)
        df_all.update(toks)
        df_field.setdefault(cat, Counter()).update(toks)

    keywords = {}
    for cat, counter in df_field.items():
        scored = []
        for term, count in counter.items():
            share_field = count / sizes[cat]
            if share_field < 0.10:
                continue
            share_all = df_all[term] / n
            scored.append((share_field * share_field / share_all, term))
        scored.sort(reverse=True)
        keywords[cat] = [term for _, term in scored[:KEYWORDS_PER_FIELD]]
    return keywords


def _encode(model, texts):
    model.max_seq_length = MAX_TOKENS
    return model.encode(
        [t[:MAX_CHARS] for t in texts],
        batch_size=32,
        normalize_embeddings=True,
        show_progress_bar=len(texts) > 1,
    )


def _load_or_build_embeddings(model, texts):
    """Encoding ~2,500 CVs is slow on CPU, so it is done once and saved to disk.
    Delete the two files in Coreach_AI/data/ if the resumes table changes."""
    if EMB_FILE.exists() and META_FILE.exists():
        meta = json.loads(META_FILE.read_text())
        if meta.get("count") == len(texts):
            return np.load(EMB_FILE)
    embeddings = _encode(model, texts)
    DATA_DIR.mkdir(exist_ok=True)
    np.save(EMB_FILE, embeddings)
    META_FILE.write_text(json.dumps({"count": len(texts)}))
    return embeddings


@st.cache_resource(show_spinner="Loading the CV database (the first time may take a few minutes)...")
def load_reference(_model):
    categories, texts = load_resumes()
    if not texts:
        raise RuntimeError("The resumes table is empty.")
    return {
        "categories": categories,
        "embeddings": _load_or_build_embeddings(_model, texts),
        "keywords": _build_keywords(categories, texts),
    }


def _has_phone(text: str) -> bool:
    for m in re.finditer(r"\+?\d[\d\s().-]{7,}\d", text):
        if 9 <= len(re.sub(r"\D", "", m.group())) <= 13:
            return True
    return False


def _check_structure(text: str) -> dict:
    found = {
        "email": bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)),
        "phone": _has_phone(text),
    }
    for name, pattern in SECTION_PATTERNS.items():
        found[name] = bool(re.search(pattern, text, re.IGNORECASE))
    return found


def analyze_cv(cv_text: str, model, reference: dict) -> dict:
    text = unicodedata.normalize("NFC", cv_text)

    # 1) Detect the field from the most similar CVs in the database
    query = _encode(model, [text])[0]
    sims = reference["embeddings"] @ query
    top = np.argsort(sims)[::-1][:TOP_K]
    votes = Counter()
    for i in top:
        votes[reference["categories"][i]] += max(float(sims[i]), 0.0)
    total_votes = sum(votes.values()) or 1.0
    ranking = [(cat, v / total_votes) for cat, v in votes.most_common(3)]
    field, confidence = ranking[0]

    # 2) CV structure (rule-based)
    structure = _check_structure(text)
    structure_score = sum(pts for key, pts in STRUCTURE_POINTS.items() if structure[key])

    # 3) Keywords typical of this field, found in the CV
    cv_tokens = _tokens(text)
    field_keywords = reference["keywords"].get(field, [])
    matched = [k for k in field_keywords if k in cv_tokens]
    missing = [k for k in field_keywords if k not in cv_tokens]
    coverage = len(matched) / len(field_keywords) if field_keywords else 0.0

    breakdown = {
        "structure": structure_score,
        "field_focus": round(FIELD_POINTS * confidence),
        "keywords": round(KEYWORD_POINTS * coverage),
    }
    total = sum(breakdown.values())
    return {
        "total": total,
        "overall_score": total,
        "breakdown": breakdown,
        "breakdown_max": BREAKDOWN_MAX,
        "field": field,
        "field_confidence": round(confidence, 2),
        "other_fields": [(c, round(s, 2)) for c, s in ranking[1:]],
        "structure": structure,
        "matched_keywords": matched,
        "missing_keywords": missing,
    }
