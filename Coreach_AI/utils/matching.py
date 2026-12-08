"""Đối chiếu từng điều kiện JD với bằng chứng CV có kiểm soát ngưỡng, phủ định và nhóm AND/OR (E-03: FR-15..20)."""

import re
from typing import Any
from uuid import uuid4

from utils.contracts import (
    CVProfile,
    CriterionResult,
    Evidence,
    JDRequirement,
    build_analysis_report,
    compute_input_hash,
)
from utils.extraction import (
    CERTIFICATION_CUE_PATTERNS,
    _classify_cv_clause_polarity,
    _intervals_total_months,
    _merge_intervals,
    _ym_to_int,
    extract_education_level,
    extract_roles,
    extract_score_metrics,
    extract_skills,
    get_related_skills,
    normalize_text,
    parse_cv_structured,
    parse_jd_structured,
)
from utils.policy import (
    EMBEDDING_VERSION,
    ERROR_CONFLICTING_REQUIREMENTS,
    ERROR_NO_REQUIREMENTS,
    INDEX_VERSION,
    PRIORITY_WEIGHTS,
    RELATED_THRESHOLD,
    STATUS_LABELS_VI,
    STATUS_VALUES,
)
from utils.relevance_features import has_domain_bridge, has_strong_domain_match
from utils.relevance_model import evaluate_semantic_pair_calibrated
from utils.scoring import score_criteria

DEGREE_LABELS = {
    "college": "Cao đẳng",
    "bachelor": "Đại học / Cử nhân",
    "master": "Thạc sĩ",
    "phd": "Tiến sĩ",
}
DEGREE_RANKS = {"college": 2, "bachelor": 3, "master": 4, "phd": 5}

_JD_ACCEPTS_STUDENT = re.compile(
    r"\b(?:sinh\s+viên|đang\s+học|undergraduate|student)\b",
    re.IGNORECASE,
)
_JD_REQUIRES_GRADUATED = re.compile(
    r"\b(?:đã\s+tốt\s+nghiệp|tốt\s+nghiệp|graduated)\b",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[a-zA-Z0-9À-ỹ+#.]+")
_FREE_TEXT_STOPWORDS = {
    "có", "kỹ", "kĩ", "năng", "kinh", "nghiệm", "ưu", "tiên", "bắt", "buộc",
    "yêu", "cầu", "tối", "thiểu", "ít", "nhất", "tháng", "năm", "làm", "việc",
    "với", "trong", "về", "và", "hoặc", "các", "của", "cho", "được", "biết",
    "thành", "thạo", "sử", "dụng", "khả", "tại", "vị", "trí", "tốt", "môn",
    "công", "ty", "ứng", "viên", "đang", "là", "đã", "từng", "một", "những",
    "cần", "nhiều", "cao", "dạy", "hệ", "thống", "phần", "mềm", "chuyên",
    "must", "have", "required", "preferred", "minimum", "least", "experience",
    "skills", "skill", "years", "year", "months", "month", "good", "strong",
    "with", "and", "or", "in", "for", "the", "of", "to", "a", "an",
}


def _content_tokens(text: str) -> list[str]:
    """Tách các từ nội dung cốt lõi (bỏ hư từ/tiền tố JD) để đối chiếu đa ngành."""
    tokens = []
    for raw in _WORD_RE.findall(normalize_text(text)):
        tok = raw.strip(".")
        if len(tok) < 2 or tok.isdigit() or tok in _FREE_TEXT_STOPWORDS:
            continue
        tokens.append(tok)
    return list(dict.fromkeys(tokens))


def _is_positive_cv_evidence(ev: Evidence) -> bool:
    """Chỉ dùng bằng chứng khẳng định từ CV (không khớp các câu phủ định hoặc mong muốn học)."""
    return _classify_cv_clause_polarity(ev.quote) == "affirmed"


_CERT_LEVEL_KEYWORDS = {
    "associate", "professional", "practitioner", "foundational", "specialty",
    "architect", "developer", "administrator", "engineer", "advanced", "foundation",
    "pmp", "istqb", "cka", "ckad", "cks", "acca", "cpa", "cfa",
}

_AMBIGUOUS_SINGLE_SYLLABLES = {
    "lý", "chính", "học", "sinh", "viên", "nhân", "sự", "nghiệp", "trình", "độ",
    "hành", "quản", "tài", "công", "tâm", "vật", "pháp", "kinh", "doanh", "trung",
    "tiếp", "giao", "phân", "tích", "thiết", "kế", "phát", "triển",
}


def _extract_bigrams(text: str) -> set[str]:
    """Lấy các cụm 2 từ liền kề để chống trùng nhầm âm tiết đơn tiếng Việt (vd 'vật lý' vs 'tâm lý')."""
    words = [raw.strip(".") for raw in _WORD_RE.findall(normalize_text(text)) if len(raw.strip(".")) >= 2]
    return {f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)}


def _lexical_best_match(query_text: str, cv_evidences: list[Evidence]) -> tuple[Evidence | None, float, int, int]:
    """Tìm bằng chứng CV khớp từ khóa nội dung + cụm từ ghép tiếng Việt mạnh nhất."""
    req_tokens = _content_tokens(query_text)
    if not req_tokens or not cv_evidences:
        return None, 0.0, 0, len(req_tokens)
    req_set = set(req_tokens)
    req_bigrams = _extract_bigrams(query_text)
    best_ev: Evidence | None = None
    best_score = -1.0
    best_ratio = 0.0
    best_hits = 0

    for ev in cv_evidences:
        ev_tokens = set(_content_tokens(ev.quote))
        if not ev_tokens:
            continue
        ev_bigrams = _extract_bigrams(ev.quote)
        shared_bigrams = req_bigrams & ev_bigrams
        bigram_words = {w for bg in shared_bigrams for w in bg.split()}

        # Âm tiết đơn mơ hồ (vd 'lý', 'chính', 'học') chỉ được tính nếu khớp theo cụm 2 từ liền kề.
        matched_tokens = set()
        for tok in req_set & ev_tokens:
            if tok in _AMBIGUOUS_SINGLE_SYLLABLES and len(req_set) > 1 and tok not in bigram_words:
                continue
            matched_tokens.add(tok)

        hits = len(matched_tokens)
        if hits == 0:
            continue
        ratio = hits / len(req_set)
        sec_bonus = 0.02 if ev.section in {"experience", "skills", "projects", "certifications"} else (
            -0.05 if ev.section == "activities" else 0.0
        )
        score = ratio + sec_bonus + (0.01 * len(shared_bigrams))
        if score > best_score:
            best_score = score
            best_ev = ev
            best_ratio = ratio
            best_hits = hits

    return best_ev, best_ratio, best_hits, len(req_tokens)


def _semantic_ranked_matches(
    query_text: str,
    cv_evidences: list[Evidence],
    model: Any,
    *,
    cv_vector_cache: dict[str, Any] | None = None,
) -> list[tuple[Evidence, float]]:
    """Tính độ tương đồng cosine cho toàn bộ bằng chứng CV và sắp giảm dần."""
    if model is None or not cv_evidences:
        return []
    if cv_vector_cache is not None and all(ev.evidence_id in cv_vector_cache for ev in cv_evidences):
        import numpy as np

        q_vec = model.encode([query_text], normalize_embeddings=True)[0]
        ev_mat = np.asarray([cv_vector_cache[ev.evidence_id] for ev in cv_evidences])
        sims = q_vec @ ev_mat.T
    else:
        texts = [ev.quote for ev in cv_evidences]
        vectors = model.encode([query_text, *texts], normalize_embeddings=True)
        sims = vectors[0] @ vectors[1:].T

    ranked = [(cv_evidences[idx], round(float(sims[idx]), 3)) for idx in range(len(cv_evidences))]
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked


def _semantic_best_match(
    query_text: str,
    cv_evidences: list[Evidence],
    model: Any,
    *,
    cv_vector_cache: dict[str, Any] | None = None,
) -> tuple[Evidence | None, float]:
    """Tìm ứng viên bằng chứng bằng SentenceTransformer; tái dùng vector CV đã mã hóa theo lô."""
    ranked = _semantic_ranked_matches(query_text, cv_evidences, model, cv_vector_cache=cv_vector_cache)
    return ranked[0] if ranked else (None, 0.0)


def _employment_intervals_for_target(
    cv_profile: CVProfile,
    *,
    role_id: str | None = None,
    skill_id: str | None = None,
    raw_text: str = "",
) -> tuple[int, int, bool, list[str]]:
    """Tính khoảng tháng (min, max, uncertain, evidence_ids) hợp nhất cho vai trò hoặc kỹ năng cụ thể (BR-CV-02, BR-CV-04)."""
    snap_y, snap_m = (int(p) for p in cv_profile.snapshot_month.split("-"))
    snap_ym_int = _ym_to_int(snap_y, snap_m)

    domain_tokens = set(_content_tokens(raw_text)) if (not role_id and not skill_id and raw_text) else set()
    matched_emps = []
    for emp in cv_profile.employment:
        if role_id:
            emp_roles = set(extract_roles(f"{emp.role}\n{emp.responsibilities}"))
            if role_id in emp_roles or emp.role == role_id:
                matched_emps.append(emp)
        elif skill_id:
            if skill_id in emp.skills:
                matched_emps.append(emp)
        elif domain_tokens:
            emp_tokens = set(_content_tokens(f"{emp.role}\n{emp.responsibilities}"))
            if domain_tokens & emp_tokens:
                matched_emps.append(emp)
        else:
            matched_emps.append(emp)

    # Nếu không có emp nào gán trực tiếp, thử kiểm tra SkillFact có related_employment_ids.
    if skill_id and not matched_emps:
        emp_ids = {
            eid
            for fact in cv_profile.skills
            if fact.skill_id == skill_id and fact.polarity == "affirmed"
            for eid in fact.related_employment_ids
        }
        matched_emps = [emp for emp in cv_profile.employment if emp.employment_id in emp_ids]

    if not matched_emps:
        return 0, 0, False, []

    min_intervals: list[tuple[int, int]] = []
    max_intervals: list[tuple[int, int]] = []
    explicit_months = 0
    uncertain = False
    ev_ids: list[str] = []

    for emp in matched_emps:
        for ev_id in emp.evidence_ids:
            if ev_id not in ev_ids:
                ev_ids.append(ev_id)
        if emp.date_precision == "month" and emp.start_month and emp.end_exclusive_month:
            sy, sm = (int(p) for p in emp.start_month.split("-"))
            ey, em = (int(p) for p in emp.end_exclusive_month.split("-"))
            iv = (_ym_to_int(sy, sm), _ym_to_int(ey, em))
            min_intervals.append(iv)
            max_intervals.append(iv)
        elif emp.date_precision == "year" and emp.start_month and emp.end_exclusive_month:
            uncertain = True
            sy, _ = (int(p) for p in emp.start_month.split("-"))
            ey_excl, em_excl = (int(p) for p in emp.end_exclusive_month.split("-"))
            s_max = _ym_to_int(sy, 12)
            s_min = _ym_to_int(sy, 1)
            e_max = snap_ym_int + 1 if emp.is_current else _ym_to_int(ey_excl, em_excl)
            e_min = snap_ym_int + 1 if emp.is_current else (_ym_to_int(ey_excl - 1, 1) + 1)
            if e_min > s_max:
                min_intervals.append((s_max, e_min))
            else:
                min_intervals.append((s_max, s_max + 1))
            max_intervals.append((s_min, max(s_min + 1, e_max)))
        elif emp.min_months is not None:
            explicit_months += emp.min_months
        elif min_intervals or max_intervals or explicit_months > 0:
            uncertain = True

    min_total = _intervals_total_months(_merge_intervals(min_intervals)) + explicit_months
    max_total = _intervals_total_months(_merge_intervals(max_intervals)) + explicit_months
    if min_total != max_total:
        uncertain = True
    return min_total, max_total, uncertain, ev_ids


def _resolve_and_group(statuses: list[str]) -> str:
    if any(s == "not_met" for s in statuses):
        return "not_met"
    if any(s == "unknown" for s in statuses):
        return "unknown"
    if any(s == "not_found" for s in statuses):
        return "not_found"
    if any(s == "partial" for s in statuses):
        return "partial"
    return "matched"


def _resolve_or_group(statuses: list[str]) -> str:
    if any(s == "matched" for s in statuses):
        return "matched"
    if any(s == "unknown" for s in statuses):
        return "unknown"
    if any(s == "partial" for s in statuses):
        return "partial"
    if statuses and all(s == "not_met" for s in statuses):
        return "not_met"
    return "not_found"


def _evaluate_leaf(
    req: JDRequirement,
    cv_profile: CVProfile,
    ev_map: dict[str, Evidence],
    model: Any = None,
    *,
    cv_vector_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Đánh giá một điều kiện lá trên CVProfile và trả kết quả kèm bằng chứng, reason_code và giải thích."""
    # Chỉ đối chiếu trên bằng chứng thuộc CV và loại bỏ mục thông tin liên hệ (P0 fix).
    ev_list = [
        ev for ev in ev_map.values()
        if ev.document_type == "cv" and ev.section != "contact"
    ]
    extraction_incomplete = cv_profile.extraction_incomplete

    # 0a. Yêu cầu ngưỡng điểm ngoại ngữ / GPA (min_score: IELTS 7.0, TOEIC 750, GPA 3.2...).
    if req.operator == "min_score" and req.unit:
        target_metric = str(req.unit).lower()
        expected_score = float(req.expected_value)
        metric_label = target_metric.upper()

        negated_evs: list[Evidence] = []
        numeric_hits: list[tuple[float, Evidence]] = []
        unscored_hits: list[Evidence] = []
        for ev in ev_list:
            ev_metrics = [val for m, val in extract_score_metrics(ev.quote) if m == target_metric]
            if not ev_metrics:
                continue
            if not _is_positive_cv_evidence(ev):
                negated_evs.append(ev)
                continue
            for val in ev_metrics:
                if val is not None:
                    numeric_hits.append((val, ev))
                else:
                    unscored_hits.append(ev)

        if numeric_hits:
            best_score, best_ev = max(numeric_hits, key=lambda pair: pair[0])
            if best_score >= expected_score:
                return {
                    "status": "matched",
                    "evidence_ids": [best_ev.evidence_id],
                    "evidence": best_ev.quote,
                    "reason_code": "MATCHED_SCORE_THRESHOLD",
                    "explanation": f"CV đạt {metric_label} {best_score:g} (đáp ứng ngưỡng yêu cầu ≥ {expected_score:g}).",
                    "similarity": None,
                }
            return {
                "status": "not_met",
                "evidence_ids": [best_ev.evidence_id],
                "evidence": best_ev.quote,
                "reason_code": "NOT_MET_SCORE_BELOW_THRESHOLD",
                "explanation": f"CV ghi {metric_label} {best_score:g}, thấp hơn ngưỡng yêu cầu {expected_score:g}.",
                "similarity": None,
            }

        if negated_evs:
            quotes = " | ".join(ev.quote for ev in negated_evs)
            return {
                "status": "not_met",
                "evidence_ids": [ev.evidence_id for ev in negated_evs],
                "evidence": quotes,
                "reason_code": "NOT_MET_EXPLICIT_NEGATION",
                "explanation": f"CV nêu rõ chưa có {metric_label} ('{quotes}').",
                "similarity": None,
            }

        if unscored_hits:
            quotes = " | ".join(ev.quote for ev in unscored_hits)
            return {
                "status": "partial",
                "evidence_ids": [ev.evidence_id for ev in unscored_hits],
                "evidence": quotes,
                "reason_code": "PARTIAL_SCORE_MISSING",
                "explanation": f"CV có nhắc {metric_label} nhưng chưa nêu điểm số cụ thể để đối chiếu ngưỡng {expected_score:g}.",
                "similarity": None,
            }

        if extraction_incomplete:
            return {
                "status": "unknown",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                "explanation": f"Chưa thấy điểm {metric_label} và tài liệu còn phần chưa đọc hết.",
                "similarity": None,
            }
        return {
            "status": "not_found",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "NOT_FOUND_SCORE_METRIC",
            "explanation": f"Chưa thấy bằng chứng {metric_label} ≥ {expected_score:g} trong nội dung CV đã xác nhận.",
            "similarity": None,
        }

    # 0b. Yêu cầu chứng chỉ riêng biệt (has_cert: không nhầm với việc chỉ liệt kê kỹ năng).
    if req.operator == "has_cert":
        cert_label = req.skill_id or req.raw_text
        if req.skill_id:
            negated_skill_facts = [
                f for f in cv_profile.skills
                if f.skill_id == req.skill_id and f.polarity == "negated"
            ]
            if negated_skill_facts:
                ev_ids = list(dict.fromkeys(eid for f in negated_skill_facts for eid in f.evidence_ids))
                quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
                return {
                    "status": "not_met",
                    "evidence_ids": ev_ids,
                    "evidence": quotes,
                    "reason_code": "NOT_MET_EXPLICIT_NEGATION",
                    "explanation": f"CV nêu rõ chưa có/chưa dùng {cert_label} ('{quotes}').",
                    "similarity": None,
                }

        cert_candidates = [
            ev for ev in ev_list
            if ev.section == "certifications" or CERTIFICATION_CUE_PATTERNS.search(ev.quote)
        ]
        negated_cert_evs: list[Evidence] = []
        matched_cert_evs: list[Evidence] = []
        req_level_tokens = {
            tok for tok in _content_tokens(req.raw_text) if tok in _CERT_LEVEL_KEYWORDS
        }
        req_core_tokens = {
            tok for tok in _content_tokens(req.raw_text)
            if tok not in {"chứng", "chỉ", "chứng", "nhận", "certificate", "certification", "certified", "license", "licence"}
        }

        for ev in cert_candidates:
            ev_skills = set(extract_skills(ev.quote))
            ev_tokens = set(_content_tokens(ev.quote))
            is_target = bool(
                (req.skill_id and req.skill_id in ev_skills)
                or (req_core_tokens and len(req_core_tokens & ev_tokens) >= max(1, min(2, len(req_core_tokens))))
            )
            if not is_target:
                continue
            if not _is_positive_cv_evidence(ev):
                negated_cert_evs.append(ev)
            else:
                matched_cert_evs.append(ev)

        if matched_cert_evs:
            if req_level_tokens:
                level_ok = [
                    ev for ev in matched_cert_evs
                    if req_level_tokens.issubset(set(_content_tokens(ev.quote)))
                ]
                if not level_ok:
                    quotes = " | ".join(ev.quote for ev in matched_cert_evs)
                    return {
                        "status": "partial",
                        "evidence_ids": [ev.evidence_id for ev in matched_cert_evs],
                        "evidence": quotes,
                        "reason_code": "PARTIAL_CERT_LEVEL_UNCONFIRMED",
                        "explanation": f"CV có nhắc chứng chỉ {cert_label} nhưng chưa xác nhận đúng cấp độ/hiệu lực theo yêu cầu.",
                        "similarity": None,
                    }
                matched_cert_evs = level_ok
            quotes = " | ".join(ev.quote for ev in matched_cert_evs)
            return {
                "status": "matched",
                "evidence_ids": [ev.evidence_id for ev in matched_cert_evs],
                "evidence": quotes,
                "reason_code": "MATCHED_CERTIFICATION",
                "explanation": f"CV có bằng chứng chứng chỉ phù hợp ({cert_label}).",
                "similarity": None,
            }

        if negated_cert_evs:
            quotes = " | ".join(ev.quote for ev in negated_cert_evs)
            return {
                "status": "not_met",
                "evidence_ids": [ev.evidence_id for ev in negated_cert_evs],
                "evidence": quotes,
                "reason_code": "NOT_MET_EXPLICIT_NEGATION",
                "explanation": f"CV phủ định có chứng chỉ {cert_label} ('{quotes}').",
                "similarity": None,
            }

        if extraction_incomplete:
            return {
                "status": "unknown",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                "explanation": f"Chưa thấy bằng chứng chứng chỉ {cert_label} và tài liệu còn phần chưa đọc hết.",
                "similarity": None,
            }
        return {
            "status": "not_found",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "NOT_FOUND_CERTIFICATION",
            "explanation": f"Chưa thấy bằng chứng chứng chỉ {cert_label} trong CV (việc chỉ liệt kê kỹ năng không thay thế chứng chỉ).",
            "similarity": None,
        }

    # 1. Yêu cầu thời gian kinh nghiệm (min_months)
    if req.operator == "min_months":
        expected_months = int(req.expected_value or 0)
        target_label = req.role_id or req.skill_id or "kinh nghiệm làm việc"

        # Nếu là kỹ năng và CV phủ định rõ ràng -> not_met
        if req.skill_id:
            negated = [
                f for f in cv_profile.skills
                if f.skill_id == req.skill_id and f.polarity == "negated"
            ]
            if negated:
                ev_ids = list(dict.fromkeys(eid for f in negated for eid in f.evidence_ids))
                quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
                return {
                    "status": "not_met",
                    "evidence_ids": ev_ids,
                    "evidence": quotes,
                    "reason_code": "NOT_MET_EXPLICIT_NEGATION",
                    "explanation": f"CV phủ định kinh nghiệm với {req.skill_id} ('{quotes}').",
                    "similarity": None,
                }

        min_m, max_m, uncertain, emp_ev_ids = _employment_intervals_for_target(
            cv_profile, role_id=req.role_id, skill_id=req.skill_id, raw_text=req.raw_text
        )
        related_used: list[str] = []
        if max_m == 0 and req.skill_id:
            rel_candidates = get_related_skills(req.skill_id)
            for rel_sk in rel_candidates:
                r_min, r_max, r_unc, r_evs = _employment_intervals_for_target(
                    cv_profile, skill_id=rel_sk
                )
                if r_max > max_m:
                    min_m, max_m, uncertain, emp_ev_ids = r_min, r_max, r_unc, r_evs
                    related_used = [rel_sk]

        if max_m > 0:
            quotes = " | ".join(ev_map[eid].quote for eid in emp_ev_ids if eid in ev_map)
            if min_m >= expected_months:
                if related_used:
                    return {
                        "status": "partial",
                        "evidence_ids": emp_ev_ids,
                        "evidence": quotes,
                        "reason_code": "PARTIAL_RELATED_SKILL_DURATION",
                        "explanation": (
                            f"CV thể hiện {min_m} tháng với kỹ năng liên quan ({', '.join(related_used)}), "
                            f"cần xác nhận đáp ứng trực tiếp ngưỡng {expected_months} tháng {target_label}."
                        ),
                        "similarity": None,
                    }
                return {
                    "status": "matched",
                    "evidence_ids": emp_ev_ids,
                    "evidence": quotes,
                    "reason_code": "MATCHED_DURATION",
                    "explanation": f"CV thể hiện khoảng {min_m} tháng kinh nghiệm {target_label}, đáp ứng yêu cầu {expected_months} tháng.",
                    "similarity": None,
                }
            if max_m >= expected_months and uncertain:
                return {
                    "status": "unknown",
                    "evidence_ids": emp_ev_ids,
                    "evidence": quotes,
                    "reason_code": "UNKNOWN_AMBIGUOUS_DATE_RANGE",
                    "explanation": (
                        f"Mốc thời gian chỉ nêu năm nên kinh nghiệm {target_label} nằm trong khoảng "
                        f"{min_m}–{max_m} tháng, chưa thể chốt trước ngưỡng {expected_months} tháng."
                    ),
                    "similarity": None,
                }
            if extraction_incomplete:
                return {
                    "status": "unknown",
                    "evidence_ids": emp_ev_ids,
                    "evidence": quotes,
                    "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                    "explanation": (
                        f"Phần đã đọc mới thấy {max_m}/{expected_months} tháng cho {target_label}, "
                        "nhưng tài liệu đọc chưa đầy đủ nên chưa chốt."
                    ),
                    "similarity": None,
                }
            return {
                "status": "not_met",
                "evidence_ids": emp_ev_ids,
                "evidence": quotes,
                "reason_code": "NOT_MET_DURATION_INSUFFICIENT",
                "explanation": (
                    f"CV thể hiện {max_m} tháng kinh nghiệm {target_label}, thấp hơn yêu cầu {expected_months} tháng."
                ),
                "similarity": None,
            }

        # Không có khoảng thời gian làm việc gắn với kỹ năng/vai trò này.
        if req.skill_id:
            affirmed_non_work = [
                f for f in cv_profile.skills
                if f.skill_id == req.skill_id and f.polarity == "affirmed"
            ]
            if affirmed_non_work:
                ev_ids = list(dict.fromkeys(eid for f in affirmed_non_work for eid in f.evidence_ids))
                quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
                if extraction_incomplete:
                    return {
                        "status": "unknown",
                        "evidence_ids": ev_ids,
                        "evidence": quotes,
                        "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                        "explanation": f"Thấy nhắc {req.skill_id} nhưng chưa rõ số tháng do nội dung CV chưa đọc đủ.",
                        "similarity": None,
                    }
                if req.priority == "required":
                    return {
                        "status": "not_met",
                        "evidence_ids": ev_ids,
                        "evidence": quotes,
                        "reason_code": "NOT_MET_NO_COMMERCIAL_DURATION",
                        "explanation": (
                            f"CV chỉ liệt kê hoặc nhắc tới {req.skill_id} ở mục kỹ năng/học tập, "
                            f"chưa chứng minh được {expected_months} tháng kinh nghiệm thực tế (BR-CV-04)."
                        ),
                        "similarity": None,
                    }
                return {
                    "status": "partial",
                    "evidence_ids": ev_ids,
                    "evidence": quotes,
                    "reason_code": "PARTIAL_NO_DURATION",
                    "explanation": (
                        f"CV có nhắc {req.skill_id} nhưng chưa liên kết với số tháng công việc để đối chiếu ngưỡng {expected_months} tháng."
                    ),
                    "similarity": None,
                }

        if extraction_incomplete:
            return {
                "status": "unknown",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                "explanation": f"Chưa thấy bằng chứng kinh nghiệm {target_label} và tài liệu còn trang chưa đọc hết.",
                "similarity": None,
            }
        # Nếu CV có mốc kinh nghiệm có thời lượng đã đọc đầy đủ nhưng vai trò/thời lượng khác hoặc bằng 0:
        if any(emp.min_months is not None for emp in cv_profile.employment):
            return {
                "status": "not_met",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "NOT_MET_DURATION_MISSING",
                "explanation": f"Trong các mốc kinh nghiệm đã xác nhận, chưa ghi nhận thời gian {target_label} đạt {expected_months} tháng.",
                "similarity": None,
            }
        return {
            "status": "not_found",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "NOT_FOUND_NO_EXPERIENCE_EVIDENCE",
            "explanation": f"Chưa thấy bằng chứng thời gian kinh nghiệm {target_label} trong nội dung CV đã xác nhận.",
            "similarity": None,
        }

    # 2. Yêu cầu học vấn / bằng cấp (degree_min)
    if req.operator == "degree_min":
        req_level = str(req.expected_value or "bachelor")
        req_rank = DEGREE_RANKS.get(req_level, 3)
        req_label = DEGREE_LABELS.get(req_level, req_level)

        matching_edu = [e for e in cv_profile.education if int(e.get("degree_rank", 0)) >= req_rank]
        if matching_edu:
            ev_ids = list(dict.fromkeys(eid for e in matching_edu for eid in e.get("evidence_ids", [])))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            all_in_progress = all(bool(e.get("in_progress", False)) for e in matching_edu)
            if (
                all_in_progress
                and _JD_REQUIRES_GRADUATED.search(req.raw_text)
                and not _JD_ACCEPTS_STUDENT.search(req.raw_text)
            ):
                return {
                    "status": "partial",
                    "evidence_ids": ev_ids,
                    "evidence": quotes,
                    "reason_code": "PARTIAL_EDUCATION_IN_PROGRESS",
                    "explanation": f"CV thể hiện đang theo học bậc {req_label}, chưa xác nhận đã tốt nghiệp.",
                    "similarity": None,
                }
            return {
                "status": "matched",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "MATCHED_EDUCATION",
                "explanation": f"CV có bằng cấp phù hợp yêu cầu ({req_label}).",
                "similarity": None,
            }
        lower_edu = [e for e in cv_profile.education if 0 < int(e.get("degree_rank", 0)) < req_rank]
        if lower_edu:
            ev_ids = list(dict.fromkeys(eid for e in lower_edu for eid in e.get("evidence_ids", [])))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            return {
                "status": "not_met",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "NOT_MET_EDUCATION_LEVEL",
                "explanation": f"Trình độ học vấn trong CV chưa đạt ngưỡng {req_label}.",
                "similarity": None,
            }
        if extraction_incomplete:
            return {
                "status": "unknown",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                "explanation": "Chưa thấy thông tin bằng cấp và tài liệu có phần chưa đọc đầy đủ.",
                "similarity": None,
            }
        return {
            "status": "not_found",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "NOT_FOUND_EDUCATION",
            "explanation": f"Chưa thấy bằng chứng về trình độ {req_label} trong nội dung đã xác nhận.",
            "similarity": None,
        }

    # 3. Yêu cầu kỹ năng đơn (skill_id)
    if req.skill_id:
        facts = [f for f in cv_profile.skills if f.skill_id == req.skill_id]
        affirmed = [f for f in facts if f.polarity == "affirmed"]
        work_or_proj = [f for f in affirmed if f.context in {"work", "project"}]
        listed_or_other = [f for f in affirmed if f.context in {"listed_skill", "other"}]
        work_or_proj_or_list = work_or_proj + listed_or_other
        edu_or_cert_only = [f for f in affirmed if f.context in {"education", "certification"}]
        negated = [f for f in facts if f.polarity == "negated"]
        desired = [f for f in facts if f.polarity == "desired"]

        if work_or_proj_or_list:
            # Nếu JD yêu cầu "thành thạo" mà CV chỉ liệt kê kỹ năng tự khai (không có bằng chứng công việc/dự án) -> partial.
            if req.proficiency_required == "proficient" and not work_or_proj:
                ev_ids = list(dict.fromkeys(eid for f in listed_or_other for eid in f.evidence_ids))
                quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
                return {
                    "status": "partial",
                    "evidence_ids": ev_ids,
                    "evidence": quotes,
                    "reason_code": "PARTIAL_PROFICIENCY_UNVERIFIED",
                    "explanation": (
                        f"CV chỉ liệt kê kỹ năng {req.skill_id} ở mục tự khai, "
                        "chưa có bằng chứng áp dụng trong công việc hoặc dự án để xác nhận mức 'thành thạo'."
                    ),
                    "similarity": None,
                }
            chosen_facts = work_or_proj if (req.proficiency_required == "proficient" and work_or_proj) else work_or_proj_or_list
            ev_ids = list(dict.fromkeys(eid for f in chosen_facts for eid in f.evidence_ids))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            return {
                "status": "matched",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "MATCHED_SKILL_EVIDENCE",
                "explanation": f"CV có bằng chứng sử dụng {req.skill_id}.",
                "similarity": None,
            }

        if edu_or_cert_only:
            ev_ids = list(dict.fromkeys(eid for f in edu_or_cert_only for eid in f.evidence_ids))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            if req.skill_id == "Tiếng Anh" and any(
                m_name in {"ielts", "toeic", "toefl"} and m_val is not None
                for m_name, m_val in extract_score_metrics(quotes)
            ):
                return {
                    "status": "matched",
                    "evidence_ids": ev_ids,
                    "evidence": quotes,
                    "reason_code": "MATCHED_LANGUAGE_CERT",
                    "explanation": f"CV có chứng chỉ/điểm kiểm định năng lực Tiếng Anh ({quotes}).",
                    "similarity": None,
                }
            return {
                "status": "partial",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "PARTIAL_ACADEMIC_OR_CERT_CONTEXT",
                "explanation": (
                    f"CV nhắc tới {req.skill_id} trong ngữ cảnh học tập hoặc chứng chỉ; "
                    "cần làm rõ kinh nghiệm áp dụng thực tế."
                ),
                "similarity": None,
            }

        if negated:
            ev_ids = list(dict.fromkeys(eid for f in negated for eid in f.evidence_ids))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            return {
                "status": "not_met",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "NOT_MET_EXPLICIT_NEGATION",
                "explanation": f"CV nêu rõ chưa sử dụng {req.skill_id} ('{quotes}').",
                "similarity": None,
            }

        # Kiểm tra kỹ năng liên quan có quản lý (BR-CV-05: ví dụ PostgreSQL liên quan SQL).
        related_names = get_related_skills(req.skill_id)
        related_facts = [
            f for f in cv_profile.skills
            if f.skill_id in related_names and f.polarity == "affirmed"
        ]
        if related_facts:
            ev_ids = list(dict.fromkeys(eid for f in related_facts for eid in f.evidence_ids))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            rel_list = ", ".join(dict.fromkeys(f.skill_id for f in related_facts))
            return {
                "status": "partial",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "PARTIAL_RELATED_SKILL",
                "explanation": (
                    f"CV chưa nêu trực tiếp '{req.skill_id}' nhưng có bằng chứng kỹ năng liên quan ({rel_list})."
                ),
                "similarity": None,
            }

        if desired:
            ev_ids = list(dict.fromkeys(eid for f in desired for eid in f.evidence_ids))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            return {
                "status": "not_found",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "NOT_FOUND_DESIRE_ONLY",
                "explanation": (
                    f"CV chỉ nêu mong muốn học {req.skill_id} ('{quotes}'), chưa phải bằng chứng đã thực hành."
                ),
                "similarity": None,
            }

        if extraction_incomplete:
            return {
                "status": "unknown",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                "explanation": f"Chưa thấy {req.skill_id} trong phần đã đọc và tài liệu chưa được trích xuất đầy đủ.",
                "similarity": None,
            }

        return {
            "status": "not_found",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "NOT_FOUND_NO_EVIDENCE",
            "explanation": f"Chưa thấy bằng chứng về {req.skill_id} trong nội dung CV đã xác nhận.",
            "similarity": None,
        }

    # 4. Yêu cầu vai trò (không gắn số năm)
    if req.role_id:
        matching_emps = [
            emp for emp in cv_profile.employment
            if emp.role == req.role_id or req.role_id in extract_roles(f"{emp.role}\n{emp.responsibilities}")
        ]
        if matching_emps:
            ev_ids = list(dict.fromkeys(eid for emp in matching_emps for eid in emp.evidence_ids))
            quotes = " | ".join(ev_map[eid].quote for eid in ev_ids if eid in ev_map)
            return {
                "status": "matched",
                "evidence_ids": ev_ids,
                "evidence": quotes,
                "reason_code": "MATCHED_ROLE_EVIDENCE",
                "explanation": f"CV có kinh nghiệm ở vai trò {req.role_id}.",
                "similarity": None,
            }
        if cv_profile.role_title == req.role_id:
            return {
                "status": "partial",
                "evidence_ids": [],
                "evidence": req.role_id,
                "reason_code": "PARTIAL_ROLE_MENTIONED",
                "explanation": f"CV có nhắc tới {req.role_id} nhưng chưa rõ mốc công việc cụ thể.",
                "similarity": None,
            }
        if extraction_incomplete:
            return {
                "status": "unknown",
                "evidence_ids": [],
                "evidence": "",
                "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
                "explanation": f"Chưa thấy kinh nghiệm {req.role_id} và tài liệu còn phần chưa đọc.",
                "similarity": None,
            }
        return {
            "status": "not_found",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "NOT_FOUND_ROLE",
            "explanation": f"Chưa thấy bằng chứng kinh nghiệm vai trò {req.role_id} trong CV đã xác nhận.",
            "similarity": None,
        }

    # 5. Yêu cầu văn bản tự do chưa ánh xạ thực thể chuẩn: đối chiếu chính xác + từ khóa nội dung + cosine trên CV.
    positive_cv_evs = [ev for ev in ev_list if _is_positive_cv_evidence(ev)]
    norm_req = normalize_text(req.raw_text)
    for ev in positive_cv_evs:
        if normalize_text(ev.quote) == norm_req:
            return {
                "status": "matched",
                "evidence_ids": [ev.evidence_id],
                "evidence": ev.quote,
                "reason_code": "MATCHED_TEXT_EXACT",
                "explanation": "Tìm thấy câu khớp trực tiếp trong nội dung CV.",
                "similarity": 1.0,
            }

    # 5a. Kiểm tra cầu nối miền xác thực (vd CNTT/triển khai hệ thống song ngữ; lớp 1-12 <-> THCS/THPT; lịch linh hoạt).
    sec_priority = {"experience": 5, "projects": 4, "education": 3, "summary": 3, "skills": 2, "awards": 1, "certifications": 1}
    strong_hits = [ev for ev in positive_cv_evs if has_strong_domain_match(req.raw_text, ev.quote, ev.section)]
    if strong_hits:
        strong_hits.sort(key=lambda ev: (sec_priority.get(ev.section, 0), len(ev.quote)), reverse=True)
        top_strong = strong_hits[0]
        return {
            "status": "matched",
            "evidence_ids": [top_strong.evidence_id],
            "evidence": top_strong.quote,
            "reason_code": "MATCHED_DOMAIN_EQUIVALENCE",
            "explanation": (
                f"CV có bằng chứng chuyên môn trực tiếp đáp ứng yêu cầu ('{top_strong.quote}')."
            ),
            "similarity": None,
        }

    bridge_hits = [ev for ev in positive_cv_evs if has_domain_bridge(req.raw_text, ev.quote)]
    if bridge_hits:
        bridge_hits.sort(key=lambda ev: (sec_priority.get(ev.section, 0), len(ev.quote)), reverse=True)
        top_bridge = bridge_hits[0]
        return {
            "status": "partial",
            "evidence_ids": [top_bridge.evidence_id],
            "evidence": top_bridge.quote,
            "reason_code": "PARTIAL_DOMAIN_EQUIVALENCE",
            "explanation": (
                f"CV có bằng chứng liên quan trực tiếp theo ngữ cảnh chuyên môn ('{top_bridge.quote}'); "
                "cần đối chiếu phạm vi cụ thể theo yêu cầu JD."
            ),
            "similarity": None,
        }

    lex_ev, lex_ratio, lex_hits, req_tok_count = _lexical_best_match(req.raw_text, positive_cv_evs)
    if lex_ev is not None:
        if (lex_hits >= 2 and lex_ratio >= 0.85) or (req_tok_count == 1 and lex_hits == 1 and len(_content_tokens(req.raw_text)[0]) >= 4):
            return {
                "status": "matched",
                "evidence_ids": [lex_ev.evidence_id],
                "evidence": lex_ev.quote,
                "reason_code": "MATCHED_TEXT_LEXICAL",
                "explanation": f"Tìm thấy bằng chứng khớp nội dung cốt lõi trong CV ('{lex_ev.quote}').",
                "similarity": round(lex_ratio, 3),
            }
        if lex_hits >= 2 and lex_ratio >= 0.45:
            return {
                "status": "partial",
                "evidence_ids": [lex_ev.evidence_id],
                "evidence": lex_ev.quote,
                "reason_code": "PARTIAL_LEXICAL_OVERLAP",
                "explanation": (
                    f"CV đáp ứng một phần yêu cầu ({lex_hits}/{req_tok_count} từ khóa nội dung khớp tại '{lex_ev.quote}')."
                ),
                "similarity": round(lex_ratio, 3),
            }

    ranked_sem = _semantic_ranked_matches(
        req.raw_text, positive_cv_evs, model, cv_vector_cache=cv_vector_cache
    )
    best_ev: Evidence | None = ranked_sem[0][0] if ranked_sem else None
    sim: float = ranked_sem[0][1] if ranked_sem else 0.0
    for cand_ev, cand_sim in ranked_sem[:5]:
        accepted, cal_prob = evaluate_semantic_pair_calibrated(
            req.raw_text,
            cand_ev.quote,
            cand_ev.section,
            cand_sim,
            base_threshold=RELATED_THRESHOLD,
        )
        if accepted:
            return {
                "status": "partial",
                "evidence_ids": [cand_ev.evidence_id],
                "evidence": cand_ev.quote,
                "reason_code": "PARTIAL_SEMANTIC_CANDIDATE",
                "explanation": (
                    f"Có đoạn liên quan về ngữ nghĩa đã qua bộ hiệu chỉnh ML "
                    f"(cosine={cand_sim:.2f}, độ tin cậy={cal_prob:.0%}), cần người dùng đối chiếu mức độ đáp ứng."
                ),
                "similarity": cand_sim,
            }

    if extraction_incomplete:
        return {
            "status": "unknown",
            "evidence_ids": [],
            "evidence": "",
            "reason_code": "UNKNOWN_EXTRACTION_INCOMPLETE",
            "explanation": "Chưa tìm thấy bằng chứng khớp và tài liệu CV chưa được đọc hết.",
            "similarity": sim if best_ev else None,
        }
    return {
        "status": "not_found",
        "evidence_ids": [],
        "evidence": "",
        "reason_code": "NOT_FOUND_NO_EVIDENCE",
        "explanation": "Chưa tìm thấy bằng chứng phù hợp trong nội dung CV đã xác nhận.",
        "similarity": sim if best_ev else None,
    }


def evaluate_requirement(
    req: JDRequirement,
    cv_profile: CVProfile,
    ev_map: dict[str, Evidence],
    model: Any = None,
    *,
    cv_vector_cache: dict[str, Any] | None = None,
) -> CriterionResult:
    """Đánh giá một JDRequirement (đơn hoặc nhóm AND/OR) và trả CriterionResult chuẩn."""
    weight = float(PRIORITY_WEIGHTS.get(req.priority, 1.0))

    if req.logic_group in {"and", "or"} and req.children:
        child_checks: list[dict[str, Any]] = []
        child_statuses: list[str] = []
        agg_ev_ids: list[str] = []

        for child in req.children:
            leaf = _evaluate_leaf(
                child, cv_profile, ev_map, model=model, cv_vector_cache=cv_vector_cache
            )
            child_statuses.append(leaf["status"])
            for eid in leaf["evidence_ids"]:
                if eid not in agg_ev_ids:
                    agg_ev_ids.append(eid)
            child_checks.append({
                "requirement_id": child.requirement_id,
                "label": child.skill_id or child.role_id or child.raw_text,
                "status": leaf["status"],
                "reason_code": leaf["reason_code"],
                "explanation": leaf["explanation"],
                "evidence_ids": leaf["evidence_ids"],
                "evidence": leaf["evidence"],
            })

        group_status = (
            _resolve_and_group(child_statuses)
            if req.logic_group == "and"
            else _resolve_or_group(child_statuses)
        )
        quotes = " | ".join(ev_map[eid].quote for eid in agg_ev_ids if eid in ev_map)
        summary_parts = [
            f"{c['label']}: {STATUS_LABELS_VI.get(c['status'], c['status'])}"
            for c in child_checks
        ]
        reason_code = (
            f"GROUP_{req.logic_group.upper()}_{group_status.upper()}"
        )
        group_vi = STATUS_LABELS_VI.get(group_status, group_status)
        explanation = (
            f"Nhóm {req.logic_group.upper()} ({', '.join(summary_parts)}) → kết luận {group_vi}."
        )
        return CriterionResult(
            requirement_id=req.requirement_id,
            requirement=req.raw_text,
            group=req.category,
            priority=req.priority,
            status=group_status,
            weight=weight,
            value=None if group_status == "unknown" else STATUS_VALUES[group_status],
            evidence_ids=agg_ev_ids,
            evidence=quotes,
            reason_code=reason_code,
            explanation=explanation,
            component_checks=child_checks,
            similarity=None,
            source_evidence_ids=list(req.source_evidence_ids),
        )

    leaf = _evaluate_leaf(
        req, cv_profile, ev_map, model=model, cv_vector_cache=cv_vector_cache
    )
    status = leaf["status"]
    return CriterionResult(
        requirement_id=req.requirement_id,
        requirement=req.raw_text,
        group=req.category,
        priority=req.priority,
        status=status,
        weight=weight,
        value=None if status == "unknown" else STATUS_VALUES[status],
        evidence_ids=leaf["evidence_ids"],
        evidence=leaf["evidence"],
        reason_code=leaf["reason_code"],
        explanation=leaf["explanation"],
        component_checks=[],
        similarity=leaf["similarity"],
        source_evidence_ids=list(req.source_evidence_ids),
    )


def evaluate_cv_jd(
    cv_text: str,
    jd_text: str,
    model: Any = None,
    *,
    cv_profile: CVProfile | None = None,
    jd_requirements: list[JDRequirement] | None = None,
    jd_evidences: list[Evidence] | None = None,
    extraction_incomplete: bool = False,
    warnings: list[dict[str, str]] | None = None,
    job_position: str = "",
    company: str = "",
    cv_mode: str = "paste",
    jd_mode: str = "paste",
    request_id: str | None = None,
    input_hash: str | None = None,
    snapshot_month: str | None = None,
    allow_conflicts: bool = False,
) -> dict[str, Any]:
    """Chạy đầy đủ pipeline đánh giá có căn cứ từ dữ liệu đã xác nhận và trả AnalysisReport chuẩn."""
    if not cv_text.strip() or not jd_text.strip():
        raise ValueError("Nội dung CV và JD đều không được trống.")

    if cv_profile is None:
        cv_profile = parse_cv_structured(
            cv_text,
            snapshot_month=snapshot_month,
            extraction_incomplete=extraction_incomplete,
        )
    elif extraction_incomplete:
        cv_profile.extraction_incomplete = True

    if jd_requirements is None or jd_evidences is None:
        parsed_jd = parse_jd_structured(jd_text)
        jd_requirements = parsed_jd["requirements"]
        jd_evidences = parsed_jd["evidences"]
        conflicts = parsed_jd["conflicts"]
    else:
        conflicts = [
            {"target": r.role_id or r.skill_id or r.requirement_id, "note": r.conflict_note}
            for r in jd_requirements if r.include_in_scoring and r.conflict
        ]

    active_reqs = [req for req in jd_requirements if req.include_in_scoring]
    if not active_reqs:
        raise ValueError(
            f"{ERROR_NO_REQUIREMENTS}: JD chưa có điều kiện đánh giá hợp lệ (ví dụ chỉ chứa quyền lợi hoặc giới thiệu công ty). "
            "Vui lòng bổ sung yêu cầu tuyển dụng trước khi chấm."
        )

    unresolved_conflicts = [req for req in active_reqs if req.conflict]
    if unresolved_conflicts and not allow_conflicts:
        notes = "; ".join(dict.fromkeys(req.conflict_note for req in unresolved_conflicts if req.conflict_note))
        raise ValueError(
            f"{ERROR_CONFLICTING_REQUIREMENTS}: JD có điều kiện mâu thuẫn cần xác nhận trước khi chấm ({notes})."
        )

    ev_map: dict[str, Evidence] = {ev.evidence_id: ev for ev in cv_profile.evidences}
    for ev in jd_evidences:
        ev_map[ev.evidence_id] = ev

    # Mã hóa vector bằng chứng CV 1 lần theo lô cho cả phiên chấm (tối ưu độ trễ Mốc 4).
    cv_vector_cache: dict[str, Any] | None = None
    scorable_cv_evs = [ev for ev in cv_profile.evidences if ev.section != "contact"]
    if model is not None and scorable_cv_evs:
        try:
            batch_vecs = model.encode([ev.quote for ev in scorable_cv_evs], normalize_embeddings=True)
            cv_vector_cache = {
                ev.evidence_id: batch_vecs[idx]
                for idx, ev in enumerate(scorable_cv_evs)
            }
        except Exception:
            cv_vector_cache = None

    criteria_dicts = [
        evaluate_requirement(
            req, cv_profile, ev_map, model=model, cv_vector_cache=cv_vector_cache
        ).to_dict()
        for req in active_reqs
    ]
    scoring = score_criteria(criteria_dicts)

    keywords = {
        "matched": [],
        "related_needs_clarification": [],
        "not_found": [],
        "explicitly_not_met": [],
    }
    for item in criteria_dicts:
        label = item["requirement"]
        st_name = item["status"]
        if st_name == "matched":
            keywords["matched"].append(label)
        elif st_name in {"partial", "unknown"}:
            keywords["related_needs_clarification"].append(label)
        elif st_name == "not_met":
            keywords["explicitly_not_met"].append(label)
        else:
            keywords["not_found"].append(label)

    req_dicts = [req.to_dict() for req in active_reqs]
    resolved_hash = input_hash or compute_input_hash(
        cv_text=cv_text,
        jd_text=jd_text,
        cv_mode=cv_mode,
        jd_mode=jd_mode,
        confirmed_requirements=req_dicts,
        job_position=job_position,
        company=company,
    )
    resolved_req_id = request_id or str(uuid4())

    report_warnings = list(warnings or [])
    if cv_profile.extraction_incomplete:
        report_warnings.append({
            "code": "EXTRACTION_INCOMPLETE",
            "message": "Nội dung CV chưa được trích xuất đầy đủ; các tiêu chí thiếu dữ kiện được đánh 'Chưa đủ dữ liệu'.",
        })
    if cv_profile.work_duration_uncertain:
        report_warnings.append({
            "code": "DATE_PRECISION_YEAR",
            "message": "Một số mốc kinh nghiệm chỉ ghi theo năm nên tổng số tháng có khoảng bất định.",
        })
    if conflicts:
        for cf in conflicts:
            report_warnings.append({
                "code": "CONFLICTING_REQUIREMENTS",
                "message": cf.get("note", "Có điều kiện mâu thuẫn trong JD."),
            })

    return build_analysis_report(
        request_id=resolved_req_id,
        input_hash=resolved_hash,
        scores=scoring["scores"],
        mandatory=scoring["mandatory"],
        criteria=criteria_dicts,
        keywords=keywords,
        evidences={k: v.to_dict() for k, v in ev_map.items()},
        warnings=report_warnings,
        report_status="needs_confirmation" if scoring["scores"]["has_unknown"] else "complete",
        retrieval_status="unavailable",
        advisor_status="unavailable",
        job_position=job_position,
        company=company,
        embedding_version=EMBEDDING_VERSION if model is not None else None,
        index_version=INDEX_VERSION,
    )


def match_cv_jd(cv_text: str, jd_text: str, model: Any = None, **kwargs: Any) -> dict[str, Any]:
    """Điểm vào tương thích cho UI và kiểm thử; trả đầy đủ AnalysisReport."""
    return evaluate_cv_jd(cv_text, jd_text, model=model, **kwargs)
