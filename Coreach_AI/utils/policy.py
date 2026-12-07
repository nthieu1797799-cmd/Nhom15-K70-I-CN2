"""Chính sách chấm điểm, giới hạn đầu vào, mã lỗi và phiên bản chuẩn theo tài liệu BA v1.0."""

SCHEMA_VERSION = "1.0.0"
PARSER_VERSION = "1.0.0"
POLICY_VERSION = "1.0.0"
INDEX_VERSION = "1.1.0"
EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_VERSION = EMBEDDING_MODEL_NAME

# Giới hạn đầu vào (mục 5 BA)
MAX_FILE_BYTES = 5_000_000  # BR-IN-01: 5 MB theo hệ thập phân; thống nhất biên kiểm tra.
MAX_CLEANED_CHARS = 50_000  # BR-IN-02: giới hạn sau làm sạch cho mỗi CV/JD, không cắt âm thầm.
MAX_OCR_IMAGE_PAGES = 4     # BR-IN-03: số trang scan/ảnh tối đa gửi OCR mặc định.
OCR_TIMEOUT_SECONDS = 60    # NFR-02: timeout đề xuất cho OCR.
MAX_METADATA_CHARS = 255    # SC-02: độ dài tối đa của vị trí và tên công ty.

# Trọng số và thang điểm (mục 8, 9 BA)
GROUP_WEIGHTS: dict[str, float] = {
    "skills": 0.50,
    "experience": 0.35,
    "education": 0.15,
}
GROUP_LABELS_VI: dict[str, str] = {
    "skills": "Kỹ năng",
    "experience": "Kinh nghiệm & Vai trò",
    "education": "Học vấn & Chứng chỉ",
}

PRIORITY_WEIGHTS: dict[str, float] = {
    "required": 2.0,
    "preferred": 1.0,
    "unspecified": 1.0,
}
PRIORITY_LABELS_VI: dict[str, str] = {
    "required": "Bắt buộc",
    "preferred": "Ưu tiên",
    "unspecified": "Chưa rõ (cần xác nhận)",
}

STATUS_VALUES: dict[str, float] = {
    "matched": 1.0,
    "partial": 0.5,
    "not_met": 0.0,
    "not_found": 0.0,
}
STATUS_LABELS_VI: dict[str, str] = {
    "matched": "Đáp ứng",
    "partial": "Cần làm rõ",
    "not_met": "Chưa đạt",
    "not_found": "Chưa thấy",
    "unknown": "Chưa đủ dữ liệu",
}

# Ngưỡng ứng viên & truy xuất (mục 8, 12 BA)
RELATED_THRESHOLD = 0.55
MAX_SAMPLES_PER_KIND = 3
RETRIEVAL_TOP_K_PER_BRANCH = 100
RETRIEVAL_FUSION_TOP_K = 50
RRF_K = 60
MIN_SAMPLE_SCORE = 0.005

# Mã lỗi chuẩn (mục 19 BA)
ERROR_INPUT_EMPTY = "INPUT_EMPTY"
ERROR_INPUT_TOO_LARGE = "INPUT_TOO_LARGE"
ERROR_UNSUPPORTED_FILE = "UNSUPPORTED_FILE"
ERROR_PARSE_FAILED = "PARSE_FAILED"
ERROR_EXTRACTION_INCOMPLETE = "EXTRACTION_INCOMPLETE"
ERROR_NO_REQUIREMENTS = "NO_REQUIREMENTS"
ERROR_CONFLICTING_REQUIREMENTS = "CONFLICTING_REQUIREMENTS"
ERROR_MATCHER_UNAVAILABLE = "MATCHER_UNAVAILABLE"
ERROR_RETRIEVAL_UNAVAILABLE = "RETRIEVAL_UNAVAILABLE"
ERROR_ADVISOR_UNAVAILABLE = "ADVISOR_UNAVAILABLE"

SUPPORTED_CV_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED_JD_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".webp"}
