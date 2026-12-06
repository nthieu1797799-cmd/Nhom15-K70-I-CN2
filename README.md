# Coreach AI

Hệ thống phân tích CV theo JD và phỏng vấn thử. Giao diện theo nhánh Gia Huy.

## Chạy dự án

Chạy tại thư mục gốc repository:

```powershell
.venv/Scripts/python.exe -m pip install -r Coreach_AI/requirements.txt
.venv/Scripts/python.exe -m streamlit run Coreach_AI/app.py
```

## Cấu trúc và nơi cần sửa

| Vị trí | Trách nhiệm | Khi nào sửa? |
|---|---|---|
| `Coreach_AI/app.py` | Khởi động, CSS chung, điều hướng, tài khoản ở sidebar | Thêm trang hoặc sửa menu |
| `Coreach_AI/app_pages/` | Giao diện từng trang | Đổi bố cục, nhãn, cách hiển thị |
| `Coreach_AI/components/cv_feedback.py` | Bảng góp ý dùng chung | Đổi cách hiển thị góp ý |
| `Coreach_AI/utils/cv_reader.py` | Điểm vào duy nhất để đọc CV | Thêm định dạng đầu vào |
| `Coreach_AI/utils/pdf_reader.py` | Đọc PDF/ảnh và OCR của Huy | Sửa OCR/API đọc ảnh |
| `Coreach_AI/utils/parser.py` | Đọc DOCX, PDF offline và làm sạch/chia mục chữ | Sửa xử lý văn bản |
| `Coreach_AI/utils/matching.py`, `scoring.py` | Đối chiếu CV–JD, tính điểm | Đổi thuật toán chấm |
| `Coreach_AI/utils/feedback.py` | Góp ý theo quy tắc và đầu vào API tương lai | Tích hợp nhận xét bằng API |
| `Coreach_AI/utils/database.py` | Kết nối và truy vấn MySQL | Sửa lưu/đọc dữ liệu |
| `Coreach_AI/utils/auth.py` | Đăng nhập OIDC, xác định người dùng | Sửa tài khoản |
| `Coreach_AI/utils/history.py` | Bản chụp kết quả, lưu và thử lưu lại | Sửa vòng đời kết quả |
| `Coreach_AI/utils/interview.py` | Prompt, gọi API, âm thanh, điều phối phiên phỏng vấn | Phát triển phỏng vấn |
| `Coreach_AI/utils/star_evaluator.py` | Chấm điểm câu trả lời theo STAR và tổng hợp báo cáo | Sửa thang điểm hoặc nhận xét STAR |
| `Coreach_AI/data/` | SQL và từ điển kỹ năng | Đổi cấu trúc bảng/dữ liệu tham khảo |
| `Coreach_AI/assets/` | CSS và logo | Đổi giao diện chung |
| `Coreach_AI/tests/` | Kiểm thử tự động | Kiểm tra sau khi sửa chức năng |

Các file `app_pages` chỉ dựng giao diện và gọi hàm. Các hàm chính có docstring
bằng tiếng Việt ngay dưới `def`. Giữ xử lý dùng lại trong `utils`, tránh sao chép
truy vấn SQL hoặc code gọi API vào nhiều trang. CSS được nạp tập trung ở `app.py`.

## Luồng phân tích

```text
Upload CV + nhập JD
  → cv_reader.read_cv()
  → PDF/ảnh: pdf_reader của Huy; DOCX: parser
  → xem trước và sửa chữ
  → matching.match_cv_jd() → scoring.calculate_score()
  → history.record_analysis() → database.save_analysis() nếu đã đăng nhập
  → bảng chấm → bảng góp ý
```

Góp ý hiện dựa trên `matched`, `partial`, `missing`; chưa gọi API nhận xét.
`feedback.build_feedback_input(snapshot)` chuẩn bị CV/JD, điểm và tiêu chí từ
đúng lần chấm để tích hợp API sau. Không tìm thấy bằng chứng không có nghĩa là
ứng viên không có kỹ năng. Điểm chấm không phải xác suất được tuyển.

## MySQL và tài khoản

Trong Workbench, chạy lần lượt:

1. `Coreach_AI/data/schema.sql` — tạo `users`, `sample_cvs`, `sample_jds`, `analysis_history`.
2. `Coreach_AI/data/migrate_legacy.sql` — sao chép JD cũ, giữ nguyên bảng cũ.
3. Tùy chọn `Coreach_AI/data/seed_demo.sql` — thêm CV/JD giả lập.

Sao chép `.streamlit/secrets.toml.example` thành `.streamlit/secrets.toml`, điền
MySQL và OIDC. Với Google, tạo OAuth client loại Web, đặt redirect URI
`http://localhost:8501/oauth2callback` ở cả Google và secrets. Tạo cookie secret:

```powershell
.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

MySQL cũng nhận biến `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`,
`MYSQL_PASSWORD`; hỗ trợ `COREACH_DB_*` cũ. `MYSQL_*` được ưu tiên.
`Coreach_AI/.env` chứa cấu hình OCR của Huy: `OPENAI_API_KEY`, `OPENAI_MODEL`.
Không commit `.env` hoặc `secrets.toml`.

| Bảng | Nội dung |
|---|---|
| `users` | Tài khoản nội bộ ánh xạ từ danh tính OIDC đã xác thực |
| `sample_cvs`, `sample_jds` | Dataset mẫu dùng tham khảo nội bộ; chưa nối vào thuật toán chấm |
| `analysis_history` | CV/JD thực tế, điểm, tiêu chí, thời gian và chủ sở hữu |

Khách vẫn phân tích được, kết quả chỉ giữ trong phiên. Người đã đăng nhập tự lưu
lịch sử; lỗi lưu có thể thử lại cùng request_id mà không tạo bản ghi trùng.
Lịch sử chỉ đọc theo user_id. Database lưu chữ, chưa lưu PDF/DOCX gốc.
`cv_analyses` cũ không tự gán vào tài khoản vì thiếu chủ sở hữu.
Nếu đã tạo bảng với cấu trúc khác, `CREATE TABLE IF NOT EXISTS` không tự sửa cấu trúc.

## Kiểm tra sau khi sửa

```powershell
.venv/Scripts/python.exe -m unittest discover -s Coreach_AI/tests -v
```

Các test dùng MySQL/model/OCR giả lập, không xác minh kết nối dịch vụ thật.
OCR có giới hạn số trang ảnh theo bộ đọc của Huy; cần kiểm tra nội dung xem trước.
Trang báo cáo phỏng vấn (`interview_report.py`) tổng hợp điểm theo khung STAR (20-20-35-25) kèm xếp loại, biểu đồ tỷ lệ hoàn thành từng thành phần, câu trả lời mẫu và xuất báo cáo Markdown/JSON từ phiên phỏng vấn hiện tại; lịch sử phỏng vấn còn nằm trong session.
Phỏng vấn thử (`mock_interview.py`) dùng cấu hình `OPENAI_MODEL` (mặc định `gpt-4o-mini`), ưu tiên hỏi theo kỹ năng còn thiếu từ CV và tự giữ lại câu trả lời nếu mất kết nối API.

## Quy ước phát triển tiếp

- Đổi giao diện: sửa `app_pages` hoặc `components`.
- Đổi thuật toán: sửa `matching`, `scoring`, `feedback`.
- Đổi API phỏng vấn: sửa `interview`; API đọc ảnh: sửa `pdf_reader`.
- Đổi dữ liệu: sửa `database` và thêm script migration tương ứng.
- Sau khi sửa: chạy test, xem diff, commit trước khi chuyển nhánh.

`import streamlit as st` là thư viện bên ngoài; `from utils.database import
save_analysis` là hàm nội bộ. `def` khai báo hàm, `class` khai báo lớp.
`st.session_state` là dữ liệu tạm của phiên; MySQL lưu bền vững.
`execute` gửi SQL; `commit` chốt giao dịch, `rollback` hủy phần chưa chốt.

Bản sao trước các lần khôi phục/lược bỏ ở `.recovery/`; stash gốc vẫn giữ nguyên.
