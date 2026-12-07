"""Huấn luyện và kiểm định bộ mô hình ML lọc dòng JD, lọc dòng CV và hiệu chỉnh khớp ngữ nghĩa."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import re
import sys
from typing import Any

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import StandardScaler

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from utils.parser import clean_text
from utils.policy import EMBEDDING_MODEL_NAME
from utils.relevance_features import extract_semantic_pair_features

CURATED_FILE = APP_ROOT / "data" / "training" / "curated_training_data.json"
RAW_JD_FILE = APP_ROOT / "data" / "raw" / "tinix_jds.parquet"
RAW_CV_FILE = APP_ROOT / "data" / "raw" / "Resume.csv"
DEFAULT_MODEL_PATH = APP_ROOT / "data" / "models" / "relevance_models.joblib"
DEFAULT_REPORT_PATH = APP_ROOT / "data" / "models" / "training_report.json"

_SPLIT_BULLET_RE = re.compile(r"(?:\r?\n|(?:\s+[-•*+]\s+))")


def _extract_clauses(blob: str, *, max_clauses: int = 4) -> list[str]:
    if not blob:
        return []
    out: list[str] = []
    for raw in _SPLIT_BULLET_RE.split(str(blob)):
        line = " ".join(raw.strip(" \t-•*+:;.").split())
        if 8 <= len(line) <= 220:
            out.append(line)
        if len(out) >= max_clauses:
            break
    return out


def _sample_raw_jd_clauses(max_per_class: int = 2500, seed: int = 42) -> tuple[list[str], list[str]]:
    """Lấy mẫu câu yêu cầu thật (positive) và phúc lợi/lương/giới thiệu (negative) từ tinix_jds.parquet."""
    if not RAW_JD_FILE.is_file():
        return [], []
    import pyarrow.parquet as pq

    rng = random.Random(seed)
    pos_pool: list[str] = []
    neg_pool: list[str] = []

    with pq.ParquetFile(RAW_JD_FILE) as pf:
        batch_count = 0
        for batch in pf.iter_batches(
            batch_size=512,
            columns=["requirements", "benefits", "salary", "location", "company_name"],
        ):
            batch_count += 1
            if batch_count % 5 != 1:
                continue
            for row in batch.to_pylist():
                if len(pos_pool) < max_per_class * 2:
                    for cl in _extract_clauses(row.get("requirements") or "", max_clauses=2):
                        low = cl.casefold()
                        if any(skip in low for skip in ("yêu cầu:", "yêu cầu công việc", "yêu cầu ứng viên")) and len(cl) < 25:
                            continue
                        pos_pool.append(cl)
                if len(neg_pool) < max_per_class * 2:
                    for cl in _extract_clauses(row.get("benefits") or "", max_clauses=2):
                        low = cl.casefold()
                        if any(skip in low for skip in ("quyền lợi:", "phúc lợi:")) and len(cl) < 20:
                            continue
                        neg_pool.append(cl)
                    sal = str(row.get("salary") or "").strip()
                    if 4 <= len(sal) <= 80:
                        neg_pool.append(f"Mức lương: {sal}")
            if len(pos_pool) >= max_per_class * 2 and len(neg_pool) >= max_per_class * 2:
                break

    pos_unique = list(dict.fromkeys(pos_pool))
    neg_unique = list(dict.fromkeys(neg_pool))
    rng.shuffle(pos_unique)
    rng.shuffle(neg_unique)
    return pos_unique[:max_per_class], neg_unique[:max_per_class]


def _sample_raw_cv_lines(max_pos: int = 1200, max_neg: int = 400, seed: int = 42) -> tuple[list[str], list[str]]:
    """Lấy mẫu dòng kinh nghiệm/kỹ năng thực tế từ Resume.csv để bổ sung độ đa dạng đa ngành."""
    if not RAW_CV_FILE.is_file():
        return [], []
    rng = random.Random(seed)
    csv.field_size_limit(2**30)
    pos_pool: list[str] = []
    neg_pool: list[str] = []
    action_cues = re.compile(
        r"\b(?:developed|managed|designed|implemented|built|led|created|analyzed|taught|assisted|worked|"
        r"bachelor|master|university|certificate|certified|python|sql|excel|java|accounting|marketing|sales)\b",
        re.IGNORECASE,
    )
    noise_cues = re.compile(
        r"\b(?:references available|hobbies|interests|marital status|date of birth|nationality|"
        r"phone|email|street|avenue|curriculum vitae)\b",
        re.IGNORECASE,
    )

    with RAW_CV_FILE.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for idx, row in enumerate(reader):
            if idx > 1500:
                break
            text = clean_text(str(row.get("Resume_str") or ""))
            for sent in re.split(r"(?:\n|\.\s+)", text):
                line = " ".join(sent.strip(" \t-•*").split())
                if not (15 <= len(line) <= 180):
                    continue
                if noise_cues.search(line) and not action_cues.search(line):
                    if len(neg_pool) < max_neg * 2:
                        neg_pool.append(line)
                elif action_cues.search(line) and not noise_cues.search(line):
                    if len(pos_pool) < max_pos * 2:
                        pos_pool.append(line)

    pos_unique = list(dict.fromkeys(pos_pool))
    neg_unique = list(dict.fromkeys(neg_pool))
    rng.shuffle(pos_unique)
    rng.shuffle(neg_unique)
    return pos_unique[:max_pos], neg_unique[:max_neg]


def _build_text_clf_pipeline() -> Pipeline:
    """Pipeline TF-IDF kết hợp word n-gram + char_wb n-gram (bắt tốt dấu tiếng Việt và câu ngắn) + LogisticRegression."""
    features = FeatureUnion([
        (
            "word",
            TfidfVectorizer(
                ngram_range=(1, 2),
                sublinear_tf=True,
                min_df=1,
                max_features=20000,
                lowercase=True,
            ),
        ),
        (
            "char",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                sublinear_tf=True,
                min_df=2,
                max_features=30000,
                lowercase=True,
            ),
        ),
    ])
    return Pipeline([
        ("features", features),
        (
            "clf",
            LogisticRegression(
                C=2.5,
                class_weight="balanced",
                max_iter=1000,
                random_state=42,
            ),
        ),
    ])


def _train_and_eval_binary_text_model(
    texts: list[str],
    labels: list[int],
    sample_weights: list[float],
    *,
    name: str,
) -> tuple[Pipeline, dict[str, Any]]:
    x_train, x_val, y_train, y_val, w_train, _ = train_test_split(
        texts,
        labels,
        sample_weights,
        test_size=0.2,
        stratify=labels,
        random_state=42,
    )
    eval_pipe = _build_text_clf_pipeline()
    eval_pipe.fit(x_train, y_train, clf__sample_weight=np.asarray(w_train, dtype=float))
    preds = eval_pipe.predict(x_val)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(_build_text_clf_pipeline(), texts, labels, cv=cv, scoring="f1")

    # Huấn luyện lại trên 100% tập dữ liệu để lưu artifact cuối cùng.
    final_pipe = _build_text_clf_pipeline()
    final_pipe.fit(texts, labels, clf__sample_weight=np.asarray(sample_weights, dtype=float))

    metrics = {
        "name": name,
        "total_samples": len(texts),
        "positive_samples": int(sum(labels)),
        "negative_samples": int(len(labels) - sum(labels)),
        "holdout_f1": round(float(f1_score(y_val, preds)), 4),
        "holdout_precision": round(float(precision_score(y_val, preds)), 4),
        "holdout_recall": round(float(recall_score(y_val, preds)), 4),
        "cv5_f1_mean": round(float(np.mean(cv_scores)), 4),
        "cv5_f1_std": round(float(np.std(cv_scores)), 4),
        "holdout_report": classification_report(y_val, preds, output_dict=True, zero_division=0),
    }
    return final_pipe, metrics


def _train_semantic_calibrator(semantic_pairs: list[dict[str, Any]]) -> tuple[Pipeline, dict[str, Any]]:
    """Huấn luyện bộ hiệu chỉnh khớp ngữ nghĩa trên vector thật từ MiniLM-L12-v2 + đặc trưng cấu trúc."""
    os.environ.setdefault("HF_HOME", str(APP_ROOT.parent / ".cache" / "huggingface"))
    from sentence_transformers import SentenceTransformer

    try:
        st_model = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception:
        st_model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    queries = [p["query"] for p in semantic_pairs]
    evidences = [p["evidence"] for p in semantic_pairs]
    q_vecs = st_model.encode(queries, normalize_embeddings=True)
    e_vecs = st_model.encode(evidences, normalize_embeddings=True)
    cosines = np.sum(q_vecs * e_vecs, axis=1)

    x_rows = [
        extract_semantic_pair_features(
            pair["query"],
            pair["evidence"],
            pair.get("section", "other"),
            float(cosines[idx]),
        )
        for idx, pair in enumerate(semantic_pairs)
    ]
    x_mat = np.asarray(x_rows, dtype=float)
    y_vec = np.asarray([int(p["label"]) for p in semantic_pairs], dtype=int)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    base_pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(C=1.5, class_weight="balanced", max_iter=1000, random_state=42)),
    ])
    cv_f1 = cross_val_score(base_pipe, x_mat, y_vec, cv=cv, scoring="f1")

    final_pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(C=1.5, class_weight="balanced", max_iter=1000, random_state=42)),
    ])
    final_pipe.fit(x_mat, y_vec)
    train_preds = final_pipe.predict(x_mat)

    hard_neg_cosines = [
        round(float(cosines[i]), 3)
        for i, p in enumerate(semantic_pairs)
        if p["label"] == 0 and float(cosines[i]) >= 0.55
    ]

    metrics = {
        "name": "semantic_match_calibrator",
        "embedding_model": EMBEDDING_MODEL_NAME,
        "total_pairs": len(semantic_pairs),
        "positive_pairs": int(np.sum(y_vec == 1)),
        "negative_pairs": int(np.sum(y_vec == 0)),
        "hard_negatives_above_old_threshold_055": len(hard_neg_cosines),
        "cv5_f1_mean": round(float(np.mean(cv_f1)), 4),
        "cv5_f1_std": round(float(np.std(cv_f1)), 4),
        "fit_f1": round(float(f1_score(y_vec, train_preds)), 4),
        "fit_precision": round(float(precision_score(y_vec, train_preds)), 4),
        "fit_recall": round(float(recall_score(y_vec, train_preds)), 4),
    }
    return final_pipe, metrics


def train_all_models(
    *,
    max_jd_raw: int = 2000,
    max_cv_raw: int = 1000,
    output_model_path: Path = DEFAULT_MODEL_PATH,
    output_report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    curated = json.loads(CURATED_FILE.read_text(encoding="utf-8"))

    # 1) Tập huấn luyện bộ lọc dòng JD (raw tinix_jds.parquet + curated poster/JD tiếng Việt, tăng trọng số curated).
    raw_jd_pos, raw_jd_neg = _sample_raw_jd_clauses(max_per_class=max_jd_raw)
    cur_jd_pos = list(curated["jd_positive"])
    cur_jd_neg = list(curated["jd_negative"])

    jd_texts = raw_jd_pos + raw_jd_neg + cur_jd_pos + cur_jd_neg
    jd_labels = [1] * len(raw_jd_pos) + [0] * len(raw_jd_neg) + [1] * len(cur_jd_pos) + [0] * len(cur_jd_neg)
    jd_weights = [1.0] * (len(raw_jd_pos) + len(raw_jd_neg)) + [6.0] * (len(cur_jd_pos) + len(cur_jd_neg))
    jd_clf, jd_metrics = _train_and_eval_binary_text_model(
        jd_texts, jd_labels, jd_weights, name="jd_relevance_clf"
    )

    # 2) Tập huấn luyện bộ lọc dòng CV (raw Resume.csv + curated CV tiếng Việt/Anh).
    raw_cv_pos, raw_cv_neg = _sample_raw_cv_lines(max_pos=max_cv_raw, max_neg=350)
    cur_cv_pos = list(curated["cv_positive"])
    cur_cv_neg = list(curated["cv_negative"])

    cv_texts = raw_cv_pos + raw_cv_neg + cur_cv_pos + cur_cv_neg
    cv_labels = [1] * len(raw_cv_pos) + [0] * len(raw_cv_neg) + [1] * len(cur_cv_pos) + [0] * len(cur_cv_neg)
    cv_weights = [1.0] * (len(raw_cv_pos) + len(raw_cv_neg)) + [5.0] * (len(cur_cv_pos) + len(cur_cv_neg))
    cv_clf, cv_metrics = _train_and_eval_binary_text_model(
        cv_texts, cv_labels, cv_weights, name="cv_relevance_clf"
    )

    # 3) Huấn luyện bộ hiệu chỉnh khớp ngữ nghĩa trên embedding MiniLM thật.
    sem_clf, sem_metrics = _train_semantic_calibrator(curated["semantic_pairs"])

    artifact = {
        "version": "2.0.0",
        "trained_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "embedding_model": EMBEDDING_MODEL_NAME,
        "jd_relevance_clf": jd_clf,
        "cv_relevance_clf": cv_clf,
        "semantic_match_clf": sem_clf,
        "thresholds": {
            "jd_noise_prob_threshold": 0.72,
            "cv_noise_prob_threshold": 0.75,
            "semantic_match_prob_threshold": 0.62,
        },
        "metrics": {
            "jd_relevance": jd_metrics,
            "cv_relevance": cv_metrics,
            "semantic_calibrator": sem_metrics,
        },
    }

    output_model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, output_model_path, compress=3)

    report = {
        "version": artifact["version"],
        "trained_at_utc": artifact["trained_at_utc"],
        "model_path": str(output_model_path),
        "thresholds": artifact["thresholds"],
        "metrics": artifact["metrics"],
    }
    output_report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Huấn luyện bộ lọc ML cho CV/JD và hiệu chỉnh ngữ nghĩa Coreach AI.")
    parser.add_argument("--max-jd-raw", type=int, default=2000)
    parser.add_argument("--max-cv-raw", type=int, default=1000)
    args = parser.parse_args()
    report = train_all_models(max_jd_raw=args.max_jd_raw, max_cv_raw=args.max_cv_raw)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
