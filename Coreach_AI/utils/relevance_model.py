"""Nạp và suy luận bộ mô hình ML đã huấn luyện cho lọc dòng JD, lọc dòng CV và hiệu chỉnh khớp ngữ nghĩa."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from utils.relevance_features import content_tokens, extract_semantic_pair_features, has_domain_bridge

MODEL_ARTIFACT_PATH = Path(__file__).resolve().parents[1] / "data" / "models" / "relevance_models.joblib"


@lru_cache(maxsize=1)
def load_relevance_models(path: str | None = None) -> dict[str, Any] | None:
    """Nạp gói mô hình đã huấn luyện từ đĩa (chỉ đọc 1 lần; trả None nếu chưa huấn luyện)."""
    target = Path(path) if path else MODEL_ARTIFACT_PATH
    if not target.is_file():
        return None
    try:
        import joblib

        bundle = joblib.load(target)
        return bundle if isinstance(bundle, dict) else None
    except Exception:
        return None


def clear_relevance_model_cache() -> None:
    load_relevance_models.cache_clear()


def predict_jd_line_is_noise(line: str, *, threshold: float | None = None) -> tuple[bool, float]:
    """Dự đoán xác suất một dòng JD/poster là nhiễu (không phải tiêu chí đánh giá ứng viên)."""
    bundle = load_relevance_models()
    if not bundle or "jd_relevance_clf" not in bundle:
        return False, 0.0
    clf = bundle["jd_relevance_clf"]
    prob_req = float(clf.predict_proba([line])[0][1])
    prob_noise = 1.0 - prob_req
    cut = threshold if threshold is not None else float(bundle.get("thresholds", {}).get("jd_noise_prob_threshold", 0.72))
    return prob_noise >= cut, round(prob_noise, 4)


def predict_cv_line_is_noise(line: str, *, threshold: float | None = None) -> tuple[bool, float]:
    """Dự đoán xác suất một dòng CV là nhiễu (tên cá nhân, liên hệ, giải phong trào, kỹ năng sáo rỗng)."""
    bundle = load_relevance_models()
    if not bundle or "cv_relevance_clf" not in bundle:
        return False, 0.0
    clf = bundle["cv_relevance_clf"]
    prob_useful = float(clf.predict_proba([line])[0][1])
    prob_noise = 1.0 - prob_useful
    cut = threshold if threshold is not None else float(bundle.get("thresholds", {}).get("cv_noise_prob_threshold", 0.75))
    return prob_noise >= cut, round(prob_noise, 4)


def evaluate_semantic_pair_calibrated(
    query_text: str,
    evidence_text: str,
    evidence_section: str,
    cosine_sim: float,
    *,
    base_threshold: float = 0.55,
) -> tuple[bool, float]:
    """Đánh giá cặp văn bản tự do bằng bộ hiệu chỉnh ML + hàng rào chống khớp nhầm chuỗi ngắn (vd 'Lý' <-> 'CẨM TÚ')."""
    q_toks = content_tokens(query_text)
    e_toks = content_tokens(evidence_text)
    bridge = has_domain_bridge(query_text, evidence_text)

    # Hàng rào cứng chống hubness: không bao giờ khớp thuần cosine cho chuỗi 1 từ quá ngắn không có cầu nối miền.
    if not bridge:
        if len(q_toks) < 2 or len(e_toks) < 2:
            return False, 0.0
        if len(query_text.strip()) < 8 or len(evidence_text.strip()) < 8:
            return False, 0.0
        if evidence_section == "other" and len(e_toks) <= 2:
            return False, 0.0

    # Nếu có cầu nối miền xác thực (vd lớp 1-12 <-> THCS/THPT, lịch linh hoạt <-> linh hoạt) thì chấp nhận ngay.
    if bridge and cosine_sim >= 0.30:
        return True, max(0.85, float(cosine_sim))

    bundle = load_relevance_models()
    if bundle and "semantic_match_clf" in bundle:
        clf = bundle["semantic_match_clf"]
        feats = extract_semantic_pair_features(query_text, evidence_text, evidence_section, cosine_sim)
        prob_match = float(clf.predict_proba([feats])[0][1])
        cut = float(bundle.get("thresholds", {}).get("semantic_match_prob_threshold", 0.62))
        # Vẫn yêu cầu cosine tối thiểu hợp lý để không nhận cặp hoàn toàn xa nghĩa.
        return (prob_match >= cut and cosine_sim >= base_threshold), round(prob_match, 4)

    # Fallback khi chưa có model: yêu cầu cosine cao hơn rõ rệt (>= 0.72) nếu không trùng từ nội dung.
    return cosine_sim >= max(base_threshold, 0.72), round(float(cosine_sim), 4)
