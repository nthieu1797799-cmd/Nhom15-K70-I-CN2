"""Hợp đồng dữ liệu nghiệp vụ và chuẩn kết quả thống nhất (mục 18 và 19 BA)."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any

from utils.policy import (
    EMBEDDING_VERSION,
    INDEX_VERSION,
    PARSER_VERSION,
    POLICY_VERSION,
    SCHEMA_VERSION,
)


def utc_now_iso() -> str:
    """Trả dấu thời gian UTC ISO-8601 phục vụ snapshot và báo cáo."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def current_snapshot_month() -> str:
    """Trả tháng hiện tại (YYYY-MM) để đóng mốc 'hiện tại' trong snapshot (BR-CV-03)."""
    return datetime.now().strftime("%Y-%m")


def compute_input_hash(
    *,
    cv_text: str,
    jd_text: str,
    cv_mode: str,
    jd_mode: str,
    confirmed_requirements: list[dict[str, Any]] | None = None,
    job_position: str = "",
    company: str = "",
) -> str:
    """Tính mã băm SHA-256 bất biến cho đầu vào và cấu trúc đã xác nhận (FR-06, UC-01)."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "policy_version": POLICY_VERSION,
        "cv_text": cv_text,
        "jd_text": jd_text,
        "cv_mode": cv_mode,
        "jd_mode": jd_mode,
        "job_position": job_position.strip(),
        "company": company.strip(),
        "confirmed_requirements": confirmed_requirements or [],
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return sha256(encoded).hexdigest()


@dataclass
class Evidence:
    """Bằng chứng trích từ văn bản đã xác nhận, kèm offset để truy ngược nguồn 100%."""

    evidence_id: str
    document_type: str  # "cv" | "jd"
    section: str
    quote: str
    text_start: int | None = None
    text_end: int | None = None
    page: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SkillFact:
    """Sự kiện kỹ năng trong CV, phân biệt ngữ cảnh và cực tính phủ định/mong muốn."""

    skill_id: str
    name: str
    context: str  # "work" | "project" | "education" | "certification" | "listed_skill" | "desire" | "other"
    polarity: str  # "affirmed" | "negated" | "desired"
    evidence_ids: list[str] = field(default_factory=list)
    related_employment_ids: list[str] = field(default_factory=list)
    duration_months: int | None = None
    duration_uncertain: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Employment:
    """Mốc kinh nghiệm làm việc/dự án với khoảng thời gian chuẩn hóa theo tháng."""

    employment_id: str
    role: str
    start_month: str | None = None  # YYYY-MM
    end_month: str | None = None    # YYYY-MM (exclusive upper bound after normalization) or raw inclusive
    end_exclusive_month: str | None = None
    date_precision: str = "unknown"  # "month" | "year" | "unknown"
    min_months: int | None = None
    max_months: int | None = None
    is_current: bool = False
    responsibilities: str = ""
    skills: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CVProfile:
    """Hồ sơ CV bóc tách có cấu trúc và bằng chứng truy ngược nguồn."""

    role_title: str | None = None
    seniority: str | None = None
    skills: list[SkillFact] = field(default_factory=list)
    employment: list[Employment] = field(default_factory=list)
    projects: list[dict[str, Any]] = field(default_factory=list)
    education: list[dict[str, Any]] = field(default_factory=list)
    certifications: list[dict[str, Any]] = field(default_factory=list)
    evidences: list[Evidence] = field(default_factory=list)
    dropped_lines: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    extraction_incomplete: bool = False
    total_work_months: int = 0
    total_work_months_min: int = 0
    total_work_months_max: int = 0
    work_duration_uncertain: bool = False
    snapshot_month: str = field(default_factory=current_snapshot_month)

    def to_dict(self) -> dict[str, Any]:
        return {
            "role_title": self.role_title,
            "seniority": self.seniority,
            "skills": [item.to_dict() for item in self.skills],
            "employment": [item.to_dict() for item in self.employment],
            "projects": list(self.projects),
            "education": list(self.education),
            "certifications": list(self.certifications),
            "evidences": [item.to_dict() for item in self.evidences],
            "dropped_lines": list(self.dropped_lines),
            "warnings": list(self.warnings),
            "extraction_incomplete": self.extraction_incomplete,
            "total_work_months": self.total_work_months,
            "total_work_months_min": self.total_work_months_min,
            "total_work_months_max": self.total_work_months_max,
            "work_duration_uncertain": self.work_duration_uncertain,
            "snapshot_month": self.snapshot_month,
        }


@dataclass
class JDRequirement:
    """Một điều kiện đánh giá độc lập hoặc nhóm logic AND/OR bóc tách từ JD."""

    requirement_id: str
    category: str  # "skills" | "experience" | "education"
    priority: str  # "required" | "preferred" | "unspecified"
    operator: str  # "has" | "has_cert" | "min_score" | "min_months" | "degree_min" | "and" | "or"
    raw_text: str
    skill_id: str | None = None
    role_id: str | None = None
    expected_value: Any = None
    unit: str | None = None
    proficiency_required: str | None = None  # "proficient" | None
    logic_group: str | None = None  # "and" | "or" | None
    children: list["JDRequirement"] = field(default_factory=list)
    source_evidence_ids: list[str] = field(default_factory=list)
    classification: str = "requirement"  # "requirement" | "responsibility" | "benefit" | "company_intro" | "non_requirement"
    include_in_scoring: bool = True
    conflict: bool = False
    conflict_note: str = ""
    user_note: str = ""
    canonical_key: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "category": self.category,
            "priority": self.priority,
            "operator": self.operator,
            "raw_text": self.raw_text,
            "skill_id": self.skill_id,
            "role_id": self.role_id,
            "expected_value": self.expected_value,
            "unit": self.unit,
            "proficiency_required": self.proficiency_required,
            "logic_group": self.logic_group,
            "children": [child.to_dict() for child in self.children],
            "source_evidence_ids": list(self.source_evidence_ids),
            "classification": self.classification,
            "include_in_scoring": self.include_in_scoring,
            "conflict": self.conflict,
            "conflict_note": self.conflict_note,
            "user_note": self.user_note,
            "canonical_key": self.canonical_key,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JDRequirement":
        children = [cls.from_dict(child) for child in data.get("children", [])]
        return cls(
            requirement_id=data["requirement_id"],
            category=data.get("category", "skills"),
            priority=data.get("priority", "unspecified"),
            operator=data.get("operator", "has"),
            raw_text=data.get("raw_text", ""),
            skill_id=data.get("skill_id"),
            role_id=data.get("role_id"),
            expected_value=data.get("expected_value"),
            unit=data.get("unit"),
            proficiency_required=data.get("proficiency_required"),
            logic_group=data.get("logic_group"),
            children=children,
            source_evidence_ids=list(data.get("source_evidence_ids", [])),
            classification=data.get("classification", "requirement"),
            include_in_scoring=bool(data.get("include_in_scoring", True)),
            conflict=bool(data.get("conflict", False)),
            conflict_note=data.get("conflict_note", ""),
            user_note=data.get("user_note", ""),
            canonical_key=data.get("canonical_key", ""),
        )


@dataclass
class CriterionResult:
    """Kết quả đánh giá một tiêu chí JD kèm bằng chứng, lý do và các nhánh con."""

    requirement_id: str
    requirement: str
    group: str
    priority: str
    status: str  # "matched" | "partial" | "not_met" | "not_found" | "unknown"
    weight: float
    value: float | None
    evidence_ids: list[str] = field(default_factory=list)
    evidence: str = ""
    reason_code: str = ""
    explanation: str = ""
    component_checks: list[dict[str, Any]] = field(default_factory=list)
    similarity: float | None = None
    source_evidence_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_analysis_report(
    *,
    request_id: str,
    input_hash: str,
    scores: dict[str, Any],
    mandatory: dict[str, Any],
    criteria: list[dict[str, Any]],
    keywords: dict[str, list[str]],
    evidences: dict[str, dict[str, Any]],
    samples: dict[str, Any] | None = None,
    advice: dict[str, Any] | None = None,
    warnings: list[dict[str, str]] | None = None,
    report_status: str = "complete",
    retrieval_status: str = "unavailable",
    advisor_status: str = "unavailable",
    job_position: str = "",
    company: str = "",
    embedding_version: str | None = EMBEDDING_VERSION,
    index_version: str | None = INDEX_VERSION,
) -> dict[str, Any]:
    """Dựng AnalysisReport chuẩn dùng chung giữa UI, Advisor, PDF export và kiểm thử (FR-36)."""
    if scores.get("overall") is None:
        report_status = "needs_confirmation"
    elif retrieval_status in {"unavailable", "error"} or advisor_status in {"unavailable", "error"}:
        if report_status == "complete":
            report_status = "partial"

    return {
        "request_id": request_id,
        "input_hash": input_hash,
        "analyzed_at": utc_now_iso(),
        "schema_version": SCHEMA_VERSION,
        "parser_version": PARSER_VERSION,
        "policy_version": POLICY_VERSION,
        "embedding_version": embedding_version,
        "index_version": index_version,
        "job_position": job_position.strip(),
        "company": company.strip(),
        "report_status": report_status,
        "retrieval_status": retrieval_status,
        "advisor_status": advisor_status,
        "warnings": list(warnings or []),
        "scores": scores,
        "overall_score": scores.get("overall"),  # Tương thích nhanh cho widget/metric đơn giản.
        "mandatory": mandatory,
        "criteria": criteria,
        "keywords": keywords,
        "evidences": evidences,
        "samples": samples or {
            "jd_samples": [],
            "cv_samples": [],
            "actual_counts": {"jd": 0, "cv": 0},
            "source": "none",
            "reasons": [],
            "disclaimer": "Mẫu tham khảo, chưa xác minh tuyển dụng. Không làm thay đổi điểm CV-JD.",
        },
        "advice": advice or {
            "summary": "",
            "strengths": [],
            "gaps": [],
            "action_plan": [],
            "rewrite_examples": [],
            "limitations": [],
            "source": "rules",
        },
        "limitations": [
            "Điểm số phản ánh mức đáp ứng quy tắc trên nội dung CV/JD đã xác nhận, không phải xác suất trúng tuyển.",
            "Trạng thái 'Chưa thấy' chỉ có nghĩa chưa tìm thấy bằng chứng trong văn bản đã xác nhận.",
            "Mẫu tham khảo từ thư viện không phải nhãn tuyển dụng đã xác minh và không thay đổi điểm trực tiếp.",
        ],
    }
