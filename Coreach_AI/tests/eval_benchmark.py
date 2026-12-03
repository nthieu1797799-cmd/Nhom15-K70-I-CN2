"""Đánh giá chất lượng độc lập (E-08: FR-37): Trích xuất, Baseline A vs Baseline B, Truy xuất và Độ trễ."""

from collections import Counter
import json
from pathlib import Path
import sys
import time

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from utils.extraction import extract_skills, parse_cv_structured, parse_jd_structured
from utils.matching import evaluate_cv_jd
from utils.retrieval import retrieve_samples_for_jd


def baseline_a_predict(cv_text: str, jd_line: str) -> str:
    """Mô phỏng Baseline A (logic cũ): khớp chuỗi/alias cơ bản theo dòng, không kiểm soát năm/phủ định."""
    cv_lower = cv_text.casefold()
    jd_lower = jd_line.casefold()
    cv_skills = set(extract_skills(cv_text))
    jd_skills = set(extract_skills(jd_line))
    if jd_skills:
        if jd_skills.issubset(cv_skills):
            return "matched"
        if jd_skills & cv_skills:
            return "partial"
        return "not_found"
    # Với câu học vấn/vai trò, Baseline A kiểm tra từ khóa thô.
    if any(tok in cv_lower for tok in ("đại học", "bachelor", "backend", "data analyst") if tok in jd_lower):
        return "matched"
    return "not_found"


def macro_f1(y_true: list[str], y_pred: list[str], labels: list[str]) -> float:
    f1s = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p == lbl)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lbl and p == lbl)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p != lbl)
        if tp + fp + fn == 0:
            continue
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        f1s.append(f1)
    return round(sum(f1s) / len(f1s), 4) if f1s else 0.0


def run_benchmark() -> dict:
    pairs = json.loads((APP_ROOT / "data" / "eval" / "labeled_pairs.json").read_text(encoding="utf-8"))
    queries = json.loads((APP_ROOT / "data" / "eval" / "retrieval_queries.json").read_text(encoding="utf-8"))

    y_true: list[str] = []
    y_pred_a: list[str] = []
    y_pred_b: list[str] = []
    tag_stats: dict[str, list[tuple[str, str]]] = {}
    offset_checks_ok = 0
    offset_checks_total = 0
    matching_latencies_ms: list[float] = []

    for pair in pairs:
        cv_text = pair["cv_text"]
        jd_text = pair["jd_text"]
        t0 = time.perf_counter()
        cv_profile = parse_cv_structured(cv_text, extraction_incomplete=pair["extraction_incomplete"])
        jd_parsed = parse_jd_structured(jd_text)
        report = evaluate_cv_jd(
            cv_text,
            jd_text,
            cv_profile=cv_profile,
            jd_requirements=jd_parsed["requirements"],
            jd_evidences=jd_parsed["evidences"],
            extraction_incomplete=pair["extraction_incomplete"],
        )
        matching_latencies_ms.append((time.perf_counter() - t0) * 1000)

        for ev in cv_profile.evidences:
            offset_checks_total += 1
            if ev.text_start is not None and ev.text_end is not None and cv_profile and pair["cv_text"]:
                from utils.parser import clean_text
                cleaned = clean_text(cv_text)
                if cleaned[ev.text_start:ev.text_end] == ev.quote:
                    offset_checks_ok += 1

        for exp, got in zip(pair["expected_requirements"], report["criteria"]):
            truth = exp["status"]
            pred_b = got["status"]
            pred_a = baseline_a_predict(cv_text, got["requirement"])
            y_true.append(truth)
            y_pred_a.append(pred_a)
            y_pred_b.append(pred_b)
            tag_stats.setdefault(exp["tag"], []).append((truth, pred_b))

    labels = ["matched", "partial", "not_met", "not_found"]
    f1_a = macro_f1(y_true, y_pred_a, labels)
    f1_b = macro_f1(y_true, y_pred_b, labels)

    tag_acc = {
        tag: {
            "total": len(items),
            "correct": sum(1 for t, p in items if t == p),
            "accuracy": round(sum(1 for t, p in items if t == p) / len(items), 4),
        }
        for tag, items in tag_stats.items()
    }

    # Đánh giá truy xuất (30 truy vấn đại diện) trên chỉ mục đã xây.
    ret_latencies_ms: list[float] = []
    relevant_hits = 0
    ndcg_scores: list[float] = []
    total_returned = 0
    useful_returned = 0

    for q in queries:
        reqs = parse_jd_structured(q["jd_text"])["requirements"]
        t0 = time.perf_counter()
        res = retrieve_samples_for_jd(
            reqs,
            job_position=q["job_position"],
            industry_code=q.get("industry_code"),
        )
        ret_latencies_ms.append((time.perf_counter() - t0) * 1000)
        combined = res["samples"]["jd_samples"] + res["samples"]["cv_samples"]
        exp_terms = [t.casefold() for t in q["expected_terms"]]

        def _is_rel(sample: dict) -> int:
            blob = f"{sample.get('title', '')} {sample.get('reason', '')} {sample.get('snippet', '')}".casefold()
            return 1 if any(term in blob for term in exp_terms) else 0

        jd_top3 = res["samples"]["jd_samples"][:3]
        rels = [_is_rel(s) for s in jd_top3]
        if any(rels):
            relevant_hits += 1
        total_returned += len(jd_top3)
        useful_returned += sum(rels)

        import math
        dcg = sum(r / math.log2(i + 2) for i, r in enumerate(rels))
        idcg = sum(1 / math.log2(i + 2) for i in range(len(rels))) if rels else 1.0
        ndcg_scores.append(dcg / idcg if idcg else 0.0)

    def _pct(vals: list[float], p: float) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        idx = min(len(s) - 1, int(round(p * (len(s) - 1))))
        return round(s[idx], 2)

    return {
        "extraction": {
            "evidence_offsets_valid": offset_checks_ok,
            "evidence_offsets_total": offset_checks_total,
            "evidence_trace_rate": round(offset_checks_ok / max(1, offset_checks_total), 4),
        },
        "matching": {
            "total_criteria": len(y_true),
            "baseline_a_macro_f1": f1_a,
            "baseline_b_macro_f1": f1_b,
            "baseline_a_confusion": dict(Counter(zip(y_true, y_pred_a))),
            "baseline_b_confusion": dict(Counter(zip(y_true, y_pred_b))),
            "by_tag": tag_acc,
            "latency_p50_ms": _pct(matching_latencies_ms, 0.50),
            "latency_p95_ms": _pct(matching_latencies_ms, 0.95),
        },
        "retrieval": {
            "queries": len(queries),
            "hit_at_3_rate": round(relevant_hits / max(1, len(queries)), 4),
            "useful_in_top3_ratio": round(useful_returned / max(1, total_returned), 4),
            "mean_ndcg_at_3": round(sum(ndcg_scores) / max(1, len(ndcg_scores)), 4),
            "latency_p50_ms": _pct(ret_latencies_ms, 0.50),
            "latency_p95_ms": _pct(ret_latencies_ms, 0.95),
        },
    }


if __name__ == "__main__":
    summary = run_benchmark()
    # Chuyển tuple keys của confusion matrix sang string để in JSON sạch.
    for key in ("baseline_a_confusion", "baseline_b_confusion"):
        summary["matching"][key] = {f"{k[0]}->{k[1]}": v for k, v in summary["matching"][key].items()}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
