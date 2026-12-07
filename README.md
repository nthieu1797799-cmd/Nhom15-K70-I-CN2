# Coreach AI

Hệ thống hỗ trợ ứng viên **đối chiếu CV theo mô tả công việc (JD)** và **luyện phỏng vấn thử chấm điểm theo khung STAR** tích hợp Trí tuệ nhân tạo.

---

## 1. Tính năng & Thành phần AI cốt lõi

1. **Đọc & chuẩn hóa hồ sơ đa định dạng (`PDF`, `DOCX`, `PNG`, `JPG`, `WEBP`):**
   - Tự động nhận diện định dạng thực tế theo magic bytes và kiểm tra file khóa mật khẩu.
   - Kết hợp đọc văn bản trực tiếp bằng `PyMuPDF` / `python-docx` với **OpenAI Vision OCR** cho các trang PDF scan hoặc ảnh chụp CV (giới hạn tối đa 4 trang ảnh mỗi tệp để tối ưu chi phí và tốc độ).
   - Cho phép xem trước và chỉnh sửa văn bản trích xuất trước khi đưa vào phân tích.

2. **Đối chiếu ngữ nghĩa CV – JD (`SentenceTransformers` + Rule-based Matching):**
   - Mã hóa đa ngôn ngữ Việt – Anh bằng mô hình `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`.
   - Kết hợp độ tương đồng cosine (ngưỡng `0.55`), từ điển bí danh kỹ năng (`skill_aliases.json`) và bộ lọc từ phủ định để phân loại từng yêu cầu JD thành `Matched` (đáp ứng), `Insufficient evidence` (bằng chứng một phần) hoặc `Not found` (chưa tìm thấy), kèm trích dẫn bằng chứng từ CV và bảng góp ý cải thiện.

3. **Phỏng vấn thử tương tác bằng giọng nói & văn bản (AI Mock Interview):**
   - Sinh chuỗi tối đa **5 câu hỏi tình huống** theo vị trí ứng tuyển (có sẵn hoặc tự nhập) và cấp độ khó (`Beginner`, `Intermediate`, `Advanced`), tự động ưu tiên xoáy vào các kỹ năng còn thiếu (`missing` / `partial`) rút ra từ bước phân tích CV.
   - Hỗ trợ thu âm câu trả lời tiếng Việt chuyển thành văn bản (`SpeechRecognition`) và phát âm thanh phản hồi của AI (`gTTS`).

4. **Đánh giá & chấm điểm phỏng vấn theo khung STAR (`20 - 20 - 35 - 25`):**
   - Chấm điểm định lượng qua **OpenAI Structured Outputs (`Pydantic`)** với `temperature = 0.1`: **Situation (20đ) – Task (20đ) – Action (35đ) – Result (25đ)**.
   - **Cơ chế chống ảo giác (Evidence-First):** Bắt buộc trích nguyên văn bằng chứng từ câu trả lời trước khi chấm; tự động hạ trần điểm thành phần xuống `<= 5.0` nếu thiếu bằng chứng hoặc trích dẫn không khớp thực tế, giới hạn tổng điểm `<= 20.0` nếu trả lời lạc đề (`is_off_topic`), và tính tổng điểm xác định bằng Python.
   - Sinh gợi ý câu trả lời mẫu (`sample_answer`), xếp loại năng lực, vẽ biểu đồ tỷ lệ hoàn thành từng thành phần STAR và cho phép tải báo cáo dạng **Markdown (`.md`)** hoặc **JSON (`.json`)**.

---

## 2. Yêu cầu hệ thống & Cài đặt

Yêu cầu **Python 3.11+** trên Windows / macOS / Linux. Thực hiện tại thư mục gốc của repository:

### Bước 1: Tạo môi trường ảo và cài đặt thư viện

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r Coreach_AI/requirements.txt
```

### Bước 2: Cấu hình khóa OpenAI API

Tạo tệp `Coreach_AI/.env` (không commit tệp này lên Git) để bật các chức năng Vision OCR, Phỏng vấn thử và Chấm điểm STAR:

```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

> **Lưu ý:** Không bắt buộc phải cài đặt MySQL hay Google OAuth để chạy demo. Ở chế độ mặc định (Khách), hệ thống hoạt động đầy đủ mọi chức năng phân tích CV–JD, phỏng vấn thử và xuất báo cáo STAR ngay trong phiên làm việc.

### Bước 3: Khởi chạy ứng dụng

```powershell
.venv/Scripts/python.exe -m streamlit run Coreach_AI/app.py
```

Mở trình duyệt tại địa chỉ `http://localhost:8501`.

---

## 3. Luồng hoạt động chính

### A. Luồng sàng lọc & phân tích CV theo JD
```text
Tải file CV (PDF / DOCX / Ảnh) + Nhập JD (mỗi dòng một yêu cầu)
  → utils/cv_reader.py (PyMuPDF / python-docx / OpenAI Vision OCR)
  → Xem trước & chỉnh sửa văn bản CV trích xuất
  → utils/matching.py (SentenceTransformer + skill_aliases.json) → utils/scoring.py
  → utils/history.py → utils/database.py (tự động lưu MySQL nếu đã đăng nhập)
  → Bảng đối chiếu bằng chứng từng tiêu chí JD → Bảng góp ý cải thiện CV
```

*Lưu ý diễn giải kết quả:* Trạng thái `Not found` có nghĩa là chưa tìm thấy minh chứng rõ ràng trong văn bản CV hiện tại, không đồng nghĩa ứng viên không có kỹ năng đó. Điểm phù hợp CV–JD dùng để định hướng cải thiện hồ sơ, không phải xác suất trúng tuyển.

### B. Luồng phỏng vấn thử & báo cáo STAR
```text
Chọn vị trí & độ khó (tự động lấy danh sách kỹ năng thiếu từ kết quả CV–JD nếu có)
  → utils/interview.py sinh câu hỏi tình huống (tối đa 5 câu/phiên)
  → Ứng viên trả lời bằng giọng nói (SpeechRecognition) hoặc nhập văn bản
  → AI phản hồi trực tiếp (+ phát giọng đọc tiếng Việt qua gTTS)
  → utils/star_evaluator.py chấm điểm cấu trúc STAR (20-20-35-25) & kiểm chứng trích dẫn
  → Trang Interview Report tổng hợp điểm, biểu đồ STAR, câu mẫu gợi ý & xuất .md / .json
```

---

## 4. Cấu trúc mã nguồn

| Đường dẫn | Trách nhiệm chính |
|---|---|
| `Coreach_AI/app.py` | Điểm khởi chạy ứng dụng, nạp CSS tập trung, thanh điều hướng và khung tài khoản |
| `Coreach_AI/app_pages/` | Giao diện 6 trang: `dashboard.py`, `cv_screening.py`, `cv_analysis.py`, `mock_interview.py`, `interview_report.py`, `analysis_history.py` |
| `Coreach_AI/components/cv_feedback.py` | Thành phần hiển thị bảng điểm mạnh, điểm cần làm rõ và gợi ý cải thiện CV |
| `Coreach_AI/utils/cv_reader.py` | Điểm vào thống nhất để đọc và tiền xử lý tệp CV tải lên |
| `Coreach_AI/utils/pdf_reader.py` | Nhận diện định dạng nhị phân, trích xuất chữ PDF và gọi OpenAI Vision OCR cho trang scan/ảnh |
| `Coreach_AI/utils/parser.py` | Đọc DOCX/PDF cục bộ, làm sạch văn bản và tách các mục trong CV |
| `Coreach_AI/utils/matching.py`, `scoring.py` | Mã hóa câu bằng `SentenceTransformer`, đối chiếu tiêu chí CV–JD và tính điểm tổng hợp |
| `Coreach_AI/utils/feedback.py` | Tổng hợp nhận xét cải thiện theo quy tắc và chuẩn bị dữ liệu đầu vào từ bản chụp phân tích |
| `Coreach_AI/utils/interview.py` | Điều phối phiên phỏng vấn thử, xây dựng prompt, xử lý nhận dạng/tổng hợp giọng nói |
| `Coreach_AI/utils/star_evaluator.py` | Chấm điểm câu trả lời phỏng vấn theo khung STAR (`20-20-35-25`), kiểm chứng trích dẫn và xuất báo cáo |
| `Coreach_AI/utils/database.py`, `auth.py`, `history.py` | Kết nối MySQL, xác thực người dùng OIDC và lưu/truy xuất lịch sử phân tích cá nhân |
| `Coreach_AI/data/` | Từ điển bí danh kỹ năng (`skill_aliases.json`) và các kịch bản khởi tạo MySQL (`schema.sql`, `migrate_legacy.sql`, `seed_demo.sql`) |
| `Coreach_AI/assets/` | Bộ giao diện `style.css` và biểu tượng hệ thống |
| `Coreach_AI/tests/` | Bộ kiểm thử đơn vị và kiểm thử giao diện tự động (`unittest` & Streamlit `AppTest`) |

---

## 5. Cấu hình MySQL & Đăng nhập cá nhân (Tùy chọn)

Chỉ cần thiết lập mục này nếu muốn bật tính năng **Đăng nhập OIDC** và lưu bền vững **Lịch sử phân tích CV** theo từng tài khoản:

1. Khởi tạo cơ sở dữ liệu trên MySQL 8.0+ theo thứ tự:
   - `Coreach_AI/data/schema.sql` — tạo các bảng `users`, `sample_cvs`, `sample_jds`, `analysis_history`.
   - `Coreach_AI/data/migrate_legacy.sql` *(tùy chọn)* — chuyển đổi dữ liệu cũ nếu có.
   - `Coreach_AI/data/seed_demo.sql` *(tùy chọn)* — nạp dữ liệu CV/JD mẫu phục vụ thử nghiệm.
2. Sao chép `.streamlit/secrets.toml.example` thành `.streamlit/secrets.toml` (không commit tệp này) và điền thông tin `[mysql]` cùng `[auth]` (OAuth 2.0 / OIDC Web Client với Redirect URI `http://localhost:8501/oauth2callback`).
3. Sinh chuỗi `cookie_secret` ngẫu nhiên để điền vào `[auth]`:
   ```powershell
   .venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   *(Ngoài `secrets.toml`, kết nối MySQL cũng hỗ trợ đọc qua các biến môi trường `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`).*

---

## 6. Kiểm thử tự động & Quy ước phát triển

Chạy bộ kiểm thử tự động từ thư mục gốc repository (sử dụng mock cho MySQL, OCR và LLM nên không tiêu tốn quota API thật):

```powershell
.venv/Scripts/python.exe -m unittest discover -s Coreach_AI/tests -v
```

**Quy ước đóng góp mã nguồn:**
- Các tệp trong `Coreach_AI/app_pages/` chỉ đảm nhiệm dựng giao diện và gọi hàm xử lý; toàn bộ nghiệp vụ, truy vấn dữ liệu và lời gọi API đặt tại `Coreach_AI/utils/`.
- Không lưu khóa bí mật hoặc cấu hình cá nhân (`.env`, `.streamlit/secrets.toml`) vào Git.
- Luôn chạy kiểm thử tự động và rà soát `git diff` trước khi tạo commit hoặc gộp nhánh.
