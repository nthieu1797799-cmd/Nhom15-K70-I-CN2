# Coreach AI (ROLEMATCH)

Hệ thống hỗ trợ ứng viên **đối chiếu CV theo mô tả công việc (JD)** kèm lọc thông minh + học máy cục bộ, truy xuất kho mẫu tham khảo đa ngành, tư vấn chỉnh sửa hồ sơ trung thực và **luyện phỏng vấn thử chấm điểm theo rubric 0–4 & khung STAR (`20 - 20 - 35 - 25`)**.

---

## 1. Tính năng & Thành phần AI/ML cốt lõi

1. **Đọc & chuẩn hóa hồ sơ đa định dạng (`PDF`, `DOCX`, `PNG`, `JPG`, `WEBP`):**
   - Tự động nhận diện định dạng thực tế theo magic bytes và kiểm tra tệp khóa mật khẩu.
   - Tách bố cục **PDF 2 cột** cục bộ bằng `PyMuPDF` (`Header → Cột trái → Cột phải → Footer`), đọc `DOCX` có bảng lồng bằng `python-docx`, và dùng **OpenAI Vision OCR** (`gpt-6-luna`) với prompt riêng cho CV (`OCR_PROMPT`) và ảnh/poster JD (`JD_OCR_PROMPT`), giới hạn mặc định 4 trang ảnh/tệp.
   - Cho phép xem trước, chỉnh sửa văn bản trích xuất và xác nhận tiêu chí JD trước khi chấm điểm.

2. **Lọc thông minh Hybrid & Bộ 3 mô hình Machine Learning cục bộ (`v2.0.0`):**
   - **Tầng lọc trực tuyến (`content_filter.py`):** Dùng `gpt-6-luna` (Strict JSON Schema + kiểm chứng trích dẫn gốc `source_quote`) để nhận diện poster tuyển sinh, loại bỏ nội dung marketing/nhiễu và gom nhóm tiêu chí `AND/OR`.
   - **Bộ 3 mô hình ML cục bộ (`relevance_models.joblib`):** `jd_relevance_clf` và `cv_relevance_clf` (Word + Char_wb TF-IDF + LogisticRegression) lọc dòng nhiễu khi ngoại tuyến; `semantic_match_calibrator` (8 đặc trưng trong `relevance_features.py` + `MiniLM-L12-v2`) hiệu chỉnh khớp ngữ nghĩa tự do và triệt tiêu lỗi ghép nhầm tên riêng tiếng Việt.

3. **Đối chiếu ngữ nghĩa CV – JD & Chính sách điểm 50/35/15 (`extraction.py`, `matching.py`, `scoring.py`):**
   - Mã hóa đa ngôn ngữ Việt – Anh bằng `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` kết hợp từ điển `skill_taxonomy.json` (53 kỹ năng, 18 vai trò, 4 bậc học vấn).
   - Xử lý phủ định theo mệnh đề, gộp khoảng thời gian chồng lấp (interval union), kiểm tra chứng chỉ & ngưỡng điểm ngoại ngữ (IELTS/TOEIC/TOEFL/HSK/GPA), điều kiện bắt buộc (Mandatory Gate) và truy ngược vị trí bằng chứng `[text_start, text_end]` 100%.

4. **Truy xuất kho mẫu Hybrid (`v1.1.0`), AI Advisor & Đánh giá STAR CV:**
   - Truy xuất 0–3 JD mẫu & 0–3 CV mẫu bằng **BM25 + Dense Vector + RRF** từ chỉ mục cục bộ cân bằng 10 ngành `v1.1.0` (772 tài liệu, 2.197 chunk) — hoàn toàn độc lập, không cần MySQL.
   - **AI Advisor (`feedback.py`):** Nhận đầu vào đã che PII (`privacy.py`), sinh góp ý theo Strict JSON Schema kèm validator chặn bịa số liệu/kỹ năng và có bộ dự phòng quy tắc đa ngành.
   - **Đánh giá STAR cho CV (`star_grading.py`, `star_review.py`):** Tùy chọn bật theo phiên, chấm riêng theo thang `/10` không ảnh hưởng điểm CV–JD. Xuất báo cáo tổng hợp PDF trong RAM (`pdf_export.py`).

5. **Phỏng vấn thử tương tác & Báo cáo STAR (`20 - 20 - 35 - 25`):**
   - Kiểm duyệt vị trí tự nhập (`Khác`) tức thì bằng regex + OpenAI `gpt-6-luna`.
   - Sinh tối đa **5 câu hỏi/phiên**, ưu tiên xoáy vào kỹ năng thiếu từ kết quả CV–JD, hỗ trợ tùy chọn **giám sát toàn màn hình (DVS)**, thu âm câu trả lời (ưu tiên OpenAI STT, dự phòng `SpeechRecognition`) và tự động đọc câu hỏi/phản hồi bằng **OpenAI TTS** (`audio_player`).
   - Đánh giá theo **rubric 0–4** (tách câu kỹ thuật với câu hành vi) kết hợp chấm chi tiết **STAR (`20-20-35-25`)** bằng Structured Outputs (`Pydantic`), kiểm chứng trích dẫn chống ảo giác, xếp loại năng lực, vẽ biểu đồ tỷ lệ hoàn thành STAR, sinh câu mẫu gợi ý và xuất báo cáo **Markdown (`.md`)** hoặc **JSON (`.json`)**.

---

## 2. Yêu cầu hệ thống & Cài đặt

Yêu cầu **Python 3.11+** trên Windows / macOS / Linux. Thực hiện tại thư mục gốc của repository:

### Bước 1: Tạo môi trường ảo và cài đặt thư viện

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r Coreach_AI/requirements.txt
```

### Bước 2: Cấu hình khóa OpenAI API

Tạo tệp `Coreach_AI/.env` (không commit tệp này lên Git) để bật Vision OCR, Lọc thông minh trực tuyến, AI Advisor, Phỏng vấn thử (TTS/STT/LLM) và Chấm điểm STAR:

```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-6-luna
```

*(Tùy chọn: `OPENAI_INTERVIEW_MODEL`, `OPENAI_STAR_MODEL`, `OPENAI_STT_MODEL`. Không cần MySQL hay Google OAuth để chạy hệ thống.)*

### Bước 3: Khởi chạy ứng dụng

```powershell
.venv/Scripts/python.exe -m streamlit run Coreach_AI/app.py
```

Hoặc chạy trực tiếp `Coreach_AI/app.py` (tự thiết lập `HF_HOME` cục bộ và khởi chạy Streamlit), sau đó mở trình duyệt tại `http://localhost:8501`.

---

## 3. Luồng hoạt động chính

### A. Luồng sàng lọc & phân tích CV theo JD

```text
Tải tệp (PDF / DOCX / Ảnh CV & Poster JD) hoặc dán văn bản
  → utils/cv_reader.py (PyMuPDF 2 cột / python-docx / OpenAI Vision OCR)
  → utils/content_filter.py (Lọc thông minh Hybrid + ML lọc nhiễu)
  → Xem trước, chỉnh sửa văn bản & xác nhận tiêu chí JD
  → utils/extraction.py → utils/matching.py (MiniLM + ML Calibrator) → utils/scoring.py (50/35/15)
  → utils/retrieval.py (BM25 + Dense + RRF trên chỉ mục cục bộ v1.1.0)
  → utils/feedback.py (AI Advisor đã che PII + Validator)
  → Kết quả lưu tạm theo phiên (st.session_state) → Báo cáo 5 tab, STAR CV & Xuất PDF RAM
```

*Lưu ý diễn giải kết quả:* Trạng thái `Chưa tìm thấy bằng chứng` chỉ phản ánh chưa có minh chứng rõ trong văn bản CV hiện tại, không đồng nghĩa ứng viên không có kỹ năng đó. Điểm phù hợp dùng để định hướng cải thiện hồ sơ, không phải xác suất trúng tuyển.

### B. Luồng phỏng vấn thử & báo cáo STAR

```text
Chọn vị trí (có kiểm duyệt vị trí 'Khác' bằng gpt-6-luna) & độ khó + tùy chọn gắn ngữ cảnh CV–JD / DVS toàn màn hình
  → utils/interview.py sinh câu hỏi (tối đa 5 câu/phiên, ưu tiên kỹ năng thiếu từ CV)
  → Phát giọng đọc câu hỏi tự động qua OpenAI TTS (components/audio_player)
  → Ứng viên trả lời bằng giọng nói (OpenAI STT / SpeechRecognition) hoặc nhập văn bản
  → Đánh giá rubric 0–4 + chấm chi tiết STAR (20-20-35-25) bằng utils/star_evaluator.py
  → Trang Báo cáo phỏng vấn tổng hợp điểm, biểu đồ STAR, gợi ý câu mẫu & xuất .md / .json
```

---

## 4. Cấu trúc mã nguồn

| Đường dẫn | Trách nhiệm chính |
|---|---|
| `Coreach_AI/app.py` | Điểm khởi chạy ứng dụng, nạp CSS tập trung và điều hướng sidebar |
| `Coreach_AI/app_pages/` | Giao diện 5 trang: `dashboard.py`, `cv_screening.py`, `cv_analysis.py`, `mock_interview.py`, `interview_report.py` |
| `Coreach_AI/components/` | Thành phần dùng chung: `cv_feedback.py`, `star_review.py` (dduwc), `fullscreen_monitor.py` (DVS), `audio_player/` (phát âm thanh tự động) |
| `Coreach_AI/utils/cv_reader.py`, `pdf_reader.py`, `parser.py` | Đọc PDF 2 cột, DOCX, ảnh/poster qua Vision OCR và chuẩn hóa văn bản |
| `Coreach_AI/utils/content_filter.py`, `relevance_features.py`, `relevance_model.py` | Lọc thông minh Hybrid (gpt-6-luna + kiểm chứng trích dẫn) và nạp bộ 3 mô hình ML cục bộ |
| `Coreach_AI/utils/extraction.py`, `matching.py`, `scoring.py`, `policy.py`, `contracts.py`, `privacy.py` | Hợp đồng dữ liệu, che PII, bóc tách cấu trúc, đối chiếu ngữ nghĩa & chấm điểm 50/35/15 |
| `Coreach_AI/utils/retrieval.py`, `industries.py` | Truy xuất kho mẫu Hybrid (BM25 + Dense + RRF) và chuẩn hóa 10 nhóm ngành |
| `Coreach_AI/utils/feedback.py`, `star_grading.py`, `pdf_export.py` | AI Advisor kiểm chứng, chấm STAR CV và xuất báo cáo PDF Unicode trong RAM |
| `Coreach_AI/utils/interview.py`, `star_evaluator.py` | Điều phối phỏng vấn thử, kiểm duyệt vị trí, STT/TTS, rubric 0–4, chấm STAR `20-20-35-25` và xuất `.md`/`.json` |
| `Coreach_AI/data/` | Chỉ mục `index/v1.1.0/`, mô hình ML `models/relevance_models.joblib`, `skill_taxonomy.json`, `industries.json`, `training/`, `eval/`, `build_sample_index.py`, `train_relevance_models.py` |
| `Coreach_AI/assets/` | Giao diện `style.css` và biểu tượng hệ thống |
| `Coreach_AI/tests/` | Bộ kiểm thử đơn vị, 18 ca nghiệm thu BA (`AT-01..AT-18`), benchmark (`eval_benchmark.py`) và kiểm thử UI (`AppTest`) |

---

## 5. Dữ liệu cục bộ, Phân nhóm ngành & Quyền riêng tư

- **Phiên làm việc (không lưu lâu dài, không dùng MySQL):** Ứng dụng không có đăng nhập, không lưu CV vào cơ sở dữ liệu; kết quả hiện tại chỉ nằm tạm trong `st.session_state`.
- **Chỉ mục kho mẫu `v1.1.0`:** Chọn qua `Coreach_AI/data/index/active_version.txt`, gồm `index.json` và `embeddings.npy` (772 tài liệu = 472 JD + 300 CV cân bằng 10 ngành: `it`, `sales`, `marketing`, `finance`, `hr_admin`, `education`, `healthcare`, `engineering`, `construction`, `design`, cùng `other` / `None`).
- **Dựng lại chỉ mục / huấn luyện lại ML (tùy chọn khi có `Coreach_AI/data/raw/`):**
  ```powershell
  .venv/Scripts/python.exe Coreach_AI/data/build_sample_index.py --with-embeddings
  .venv/Scripts/python.exe Coreach_AI/data/train_relevance_models.py
  ```
- **Dọn tệp MySQL cũ (03/12/2026):** Toàn bộ kịch bản MySQL cũ (`database.py`, `*.sql`, `mysql-connector-python`,...) đã được gỡ bỏ và kiểm kê SHA-256 tại `docs/cleanup_20261203.json`.

---

## 6. Kiểm thử tự động, Benchmark & Quy ước phát triển

Chạy bộ kiểm thử tự động và benchmark từ thư mục gốc repository:

```powershell
.venv/Scripts/python.exe -m unittest discover -s Coreach_AI/tests -v
.venv/Scripts/python.exe Coreach_AI/tests/eval_benchmark.py --with-semantic
```

**Quy ước đóng góp mã nguồn:**
- Giao diện đặt trong `Coreach_AI/app_pages/` và `Coreach_AI/components/` (không khôi phục thư mục `pages/` cũ); toàn bộ nghiệp vụ, mô hình và lời gọi API đặt tại `Coreach_AI/utils/`.
- Không commit khóa bí mật hoặc cấu hình cá nhân (`.env`, `.streamlit/secrets.toml`) và không đẩy tệp dữ liệu thô/cache nặng (`.cache/`, `data/raw/`).
- Luôn chạy kiểm thử tự động và kiểm tra `git diff` trước khi tạo commit hoặc gộp vào `main`.
