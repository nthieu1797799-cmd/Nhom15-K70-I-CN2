"""Tính điểm theo nhóm 50/35/15, quy tắc N/A, khoảng điểm unknown, coverage và mandatory gate (mục 9, 10 BA)."""

from typing import Any

from utils.policy import (
    ERROR_NO_REQUIREMENTS,
    GROUP_LABELS_VI,
    GROUP_WEIGHTS,
    PRIORITY_WEIGHTS,
    STATUS_VALUES,
)


def calculate_score(criteria: list[dict[str, Any]]) -> float | None:
    """Tính nhanh điểm tổng 0-100 hoặc None nếu có tiêu chí unknown (tương thích ngược)."""
    if not criteria:
        return 0.0
    summary = score_criteria(criteria)
    return summary["overall"]


def score_criteria(criteria: list[dict[str, Any]]) -> dict[str, Any]:
    """Áp dụng đầy đủ chính sách tính điểm v1: nhóm 50/35/15, phân bổ N/A, khoảng điểm [L,U], coverage và mandatory gate."""
    if not criteria:
        raise ValueError(f"{ERROR_NO_REQUIREMENTS}: JD chưa có điều kiện đánh giá hợp lệ.")

    grouped: dict[str, list[dict[str, Any]]] = {g: [] for g in GROUP_WEIGHTS}
    for row in criteria:
        group = row.get("group", "skills")
        if group not in grouped:
            group = "skills"
        grouped[group].append(row)

    applicable_groups = [g for g, items in grouped.items() if items]
    if not applicable_groups:
        raise ValueError(f"{ERROR_NO_REQUIREMENTS}: JD chưa có điều kiện đánh giá hợp lệ.")

    total_base = sum(GROUP_WEIGHTS[g] for g in applicable_groups)
    applicable_weights = {
        g: (GROUP_WEIGHTS[g] / total_base if g in applicable_groups else 0.0)
        for g in GROUP_WEIGHTS
    }

    group_details: dict[str, dict[str, Any]] = {}
    has_unknown_any = False

    for g in GROUP_WEIGHTS:
        items = grouped[g]
        if not items:
            group_details[g] = {
                "group": g,
                "label": GROUP_LABELS_VI[g],
                "applicable": False,
                "status": "na",
                "base_weight": GROUP_WEIGHTS[g],
                "effective_weight": 0.0,
                "score": None,
                "lower_bound": None,
                "upper_bound": None,
                "lower_unrounded": 0.0,
                "upper_unrounded": 0.0,
                "coverage": 100.0,
                "count": 0,
            }
            continue

        total_a = 0.0
        known_a = 0.0
        lower_num = 0.0
        upper_num = 0.0
        group_unknown = False

        for row in items:
            priority = row.get("priority", "unspecified")
            a_i = float(row.get("weight", PRIORITY_WEIGHTS.get(priority, 1.0)))
            status = row["status"]
            total_a += a_i
            if status == "unknown":
                group_unknown = True
                has_unknown_any = True
                lower_num += a_i * 0.0
                upper_num += a_i * 1.0
            else:
                known_a += a_i
                val = STATUS_VALUES.get(status, 0.0)
                lower_num += a_i * val
                upper_num += a_i * val

        lower_raw = 100.0 * lower_num / total_a
        upper_raw = 100.0 * upper_num / total_a
        cov_raw = 100.0 * known_a / total_a

        group_details[g] = {
            "group": g,
            "label": GROUP_LABELS_VI[g],
            "applicable": True,
            "status": "unknown" if group_unknown else "evaluated",
            "base_weight": GROUP_WEIGHTS[g],
            "effective_weight": round(applicable_weights[g], 4),
            "score": None if group_unknown else round(lower_raw, 1),
            "lower_bound": round(lower_raw, 1),
            "upper_bound": round(upper_raw, 1),
            "lower_unrounded": lower_raw,
            "upper_unrounded": upper_raw,
            "coverage": round(cov_raw, 1),
            "count": len(items),
        }

    overall_lower_raw = sum(
        applicable_weights[g] * group_details[g]["lower_unrounded"]
        for g in applicable_groups
    )
    overall_upper_raw = sum(
        applicable_weights[g] * group_details[g]["upper_unrounded"]
        for g in applicable_groups
    )
    overall_cov_raw = sum(
        applicable_weights[g] * group_details[g]["coverage"]
        for g in applicable_groups
    )

    if has_unknown_any:
        overall = None
        lower_bound = round(overall_lower_raw, 1)
        upper_bound = round(overall_upper_raw, 1)
    else:
        overall = round(overall_lower_raw, 1)
        lower_bound = overall
        upper_bound = overall

    # Tính mandatory_gate riêng biệt (FR-20)
    required_items = [row for row in criteria if row.get("priority") == "required"]
    mandatory_issues: list[dict[str, str]] = []
    if not required_items:
        mandatory_gate = "not_applicable"
    else:
        for row in required_items:
            if row["status"] != "matched":
                mandatory_issues.append({
                    "requirement_id": row["requirement_id"],
                    "requirement": row["requirement"],
                    "status": row["status"],
                    "reason_code": row.get("reason_code", ""),
                })
        if any(row["status"] in {"not_met", "not_found"} for row in required_items):
            mandatory_gate = "fail"
        elif any(row["status"] in {"partial", "unknown"} for row in required_items):
            mandatory_gate = "pending"
        else:
            mandatory_gate = "pass"

    scores_payload = {
        "overall": overall,
        "lower_bound": lower_bound,
        "upper_bound": upper_bound,
        "coverage": round(overall_cov_raw, 1),
        "skills": group_details["skills"]["score"],
        "experience": group_details["experience"]["score"],
        "education": group_details["education"]["score"],
        "groups": group_details,
        "applicable_weights": {
            g: round(applicable_weights[g], 4) for g in GROUP_WEIGHTS
        },
        "has_unknown": has_unknown_any,
    }
    mandatory_payload = {
        "mandatory_gate": mandatory_gate,
        "required_count": len(required_items),
        "issues": mandatory_issues,
    }
    return {
        "overall": overall,
        "scores": scores_payload,
        "mandatory": mandatory_payload,
    }
