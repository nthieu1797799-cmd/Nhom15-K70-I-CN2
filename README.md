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
| `Coreach_AI/app.py` | Khởi động, CSS chung, điều hướng ở sidebar | Thêm trang hoặc sửa menu |
| `Coreach_AI/app_pages/` | Giao diện từng trang | Đổi bố cục, nhãn, cách hiển thị |
| `Coreach_AI/components/cv_feedback.py` | Bảng góp ý dùng chung | Đổi cách hiển thị góp ý |
| `Coreach_AI/components/fullscreen_monitor.py` | Theo dõi toàn màn hình cho mô phỏng phỏng vấn (DVS) | Sửa cơ chế giám sát toàn màn hình |
| `Coreach_AI/components/star_review.py` | Giao diện tab Đánh giá STAR (dduwc) | Đổi hiển thị đánh giá STAR |
| `Coreach_AI/utils/cv_reader.py` | Điểm vào duy nhất để đọc CV/JD tải lên | Thêm định dạng đầu vào |
| `Coreach_AI/utils/pdf_reader.py` | Đọc PDF/ảnh và OCR của Huy | Sửa OCR/API đọc ảnh |
| `Coreach_AI/utils/parser.py` | Đọc DOCX, PDF offline và làm sạch/chia mục chữ | Sửa xử lý văn bản |
| `Coreach_AI/utils/matching.py`, `scoring.py` | Đối chiếu CV–JD, tính điểm | Đổi thuật toán chấm |
| `Coreach_AI/utils/feedback.py` | AI Advisor, kiểm tra phản hồi và góp ý dự phòng theo quy tắc | Sửa nội dung tư vấn |
| `Coreach_AI/utils/star_grading.py` | Chấm cách viết CV theo STAR qua OpenAI | Sửa prompt/schema đánh giá STAR |
| `Coreach_AI/utils/retrieval.py`, `data/index/` | Tìm CV/JD tham khảo từ chỉ mục cục bộ đang hoạt động | Sửa truy xuất mẫu |
| `Coreach_AI/data/build_sample_index.py` | Dựng chỉ mục cục bộ từ dataset gốc (`data/raw/`) | Cập nhật kho mẫu tham khảo |
| `Coreach_AI/utils/industries.py`, `data/industries.json` | Quy tắc/mã ngành chung của CV và JD | Bổ sung cách viết tên ngành |
| `Coreach_AI/utils/interview.py` | Prompt, gọi API, âm thanh, điều phối phiên phỏng vấn | Phát triển phỏng vấn |
| `Coreach_AI/utils/star_evaluator.py` | Chấm điểm câu trả lời phỏng vấn theo STAR (20-20-35-25) và xuất báo cáo Markdown | Sửa thang điểm hoặc nhận xét STAR phỏng vấn |
| `Coreach_AI/data/` | Chỉ mục cục bộ, từ điển ngành/kỹ năng và dữ liệu đánh giá | Đổi dữ liệu tham khảo |
| `Coreach_AI/assets/` | CSS và logo | Đổi giao diện chung |
| `Coreach_AI/tests/` | Kiểm thử tự động | Kiểm tra sau khi sửa chức năng |

Các file `app_pages` chỉ dựng giao diện và gọi hàm. Các hàm chính có docstring
bằng tiếng Việt ngay dưới `def`. Giữ xử lý dùng lại trong `utils`, tránh sao chép
code gọi API vào nhiều trang. CSS được nạp tập trung ở `app.py`.

## Luồng phân tích

```text
Tải file hoặc dán chữ CV/JD
  → cv_reader.read_cv() / read_jd() khi tải file
  → xem trước, sửa chữ và xác nhận điều kiện JD
  → matching.match_cv_jd() → scoring.score_criteria()
  → retrieval.retrieve_samples_for_jd() đọc chỉ mục cục bộ
  → feedback.generate_structured_advice() tạo tư vấn
  → st.session_state["match_result"] + bản chụp đầu vào của lần chấm hiện tại
  → bảng chấm → bảng góp ý / đánh giá STAR
```

Điểm dựa trên bằng chứng CV–JD và các nhóm kỹ năng/kinh nghiệm/học vấn.
Mẫu tham khảo được truy xuất riêng; AI Advisor có bước kiểm tra phản hồi và
góp ý dự phòng theo quy tắc khi dịch vụ không khả dụng. Không tìm thấy bằng chứng
không có nghĩa là ứng viên không có kỹ năng. Điểm chấm không phải xác suất được tuyển.

## Dữ liệu web đang dùng

`Coreach_AI/data/index/active_version.txt` chọn phiên bản chỉ mục; hiện là `v1.1.0`.
Thư mục phiên bản chứa `index.json` và `embeddings.npy`. Web đọc trực tiếp các
file này để truy xuất mẫu, không dùng MySQL và không đọc toàn bộ dataset gốc mỗi
lần chấm.

Nếu muốn dựng lại hoặc mở rộng chỉ mục từ hai file nguồn gốc trong `Coreach_AI/data/raw/`
(`Resume.csv` và `tinix_jds.parquet`, không đưa lên Git; cần cài `pyarrow` để đọc Parquet):

```powershell
.venv/Scripts/python.exe Coreach_AI/data/build_sample_index.py --with-embeddings
```

`data/industries.json` và `data/skill_taxonomy.json` là từ điển đang dùng;
`data/eval/` và `tests/` phục vụ kiểm thử, vẫn cần cho phát triển dự án.

## Phiên làm việc và cấu hình API

Ứng dụng không có đăng nhập, mục Settings, MySQL hay lưu lịch sử phân tích CV.
Chỉ giữ kết quả hiện tại và bản chụp CV/JD tương ứng trong `st.session_state`
để hiển thị bảng điểm, góp ý, đánh giá STAR và chuẩn bị đầu vào API. Khi sửa đầu
vào hoặc chấm lại, kết quả cũ được xóa/thay thế. Dashboard hiển thị điểm CV hiện
tại, không thống kê lịch sử.

Dừng/khởi động lại Streamlit hoặc mở phiên mới sẽ mất kết quả tạm. Tải lại tab
(F5) cũng có thể tạo phiên mới.

- `Coreach_AI/.env` chứa cấu hình API: `OPENAI_API_KEY`, `OPENAI_MODEL` (và tùy chọn `OPENAI_STAR_MODEL`).
- Không cần OAuth/OIDC, không cần `[mysql]` hay `[auth]`.
- Không commit `.env` hoặc `.streamlit/secrets.toml`.

## Phân nhóm 10 ngành của CV và JD

| Mã | Tên nhóm |
|---|---|
| `it` | Công nghệ thông tin |
| `sales` | Kinh doanh – Bán hàng |
| `marketing` | Marketing – Truyền thông |
| `finance` | Kế toán – Tài chính – Ngân hàng |
| `hr_admin` | Nhân sự – Hành chính |
| `education` | Giáo dục – Đào tạo |
| `healthcare` | Y tế – Chăm sóc sức khỏe |
| `engineering` | Kỹ thuật – Cơ khí |
| `construction` | Xây dựng – Kiến trúc |
| `design` | Thiết kế – Sáng tạo |
| `other` | Nhãn đã biết, nhưng ngoài phạm vi 10 nhóm |
| `None` | Chờ kiểm tra: thiếu nhãn, nhãn chưa có quy tắc hoặc nhiều nhóm |

`data/industries.json` là từ điển: mỗi nhóm có `name` (tên hiển thị) và `aliases`
(các tên tương đương). `utils/industries.py` cung cấp hàm `classify_industry()`
trả mã ngành và lý do, không cần gọi API.

Để kiểm kê toàn bộ nhãn nguồn trên hai file gốc trong `Coreach_AI/data/raw/`
(nếu có sẵn trên máy, không cần MySQL):

```powershell
.venv/Scripts/python.exe Coreach_AI/data/audit_industry_labels.py
```

Kết quả được xuất vào `Coreach_AI/data/reports/` (được bỏ qua trong Git).

## Kiểm tra sau khi sửa

```powershell
.venv/Scripts/python.exe -m unittest discover -s Coreach_AI/tests -v
```

Các test dùng model/OCR/API giả lập, không xác minh kết nối dịch vụ thật.
OCR có giới hạn số trang ảnh theo bộ đọc của Huy; cần kiểm tra nội dung xem trước.
Báo cáo phỏng vấn (`interview_report.py`) tổng hợp câu trả lời theo rubric 0–4, hỗ trợ chấm chi tiết theo khung STAR (20–20–35–25) và xuất báo cáo Markdown từ phiên hiện tại.

## Quy ước phát triển tiếp

### Chức năng gộp từ DVS và dduwc

- **DVS:** Phỏng vấn thử kết thúc sau 5 câu. Bật tùy chọn theo dõi toàn màn hình
  trước khi bắt đầu để thử chế độ mô phỏng. Bộ đếm chỉ hoạt động khi trang phỏng vấn
  đang mở. Báo cáo giữ điểm rubric gốc và hiển thị riêng điểm sau điều chỉnh:
  0–1 lần thoát không trừ; 2/3/4 lần trừ 30%/50%/70%; từ 5 lần trừ 100%.
- **dduwc:** Sau khi phân tích CV–JD, mở tab **Đánh giá STAR** trong trang kết quả
  và bấm nút đánh giá. Chức năng dùng đúng văn bản CV đã xác nhận, che thông tin cá nhân
  trước khi gửi OpenAI và lưu phản hồi trong phiên hiện tại. Điểm STAR /10 độc lập
  với điểm phù hợp CV–JD /100. Cần `OPENAI_API_KEY`; có thể đặt `OPENAI_STAR_MODEL`
  để chọn model riêng, nếu bỏ trống sẽ dùng `OPENAI_MODEL`.

Code giao diện nằm trong `app_pages/` và `components/`; không khôi phục thư mục
`pages/` cũ vì Streamlit tự phát hiện thư mục này và có thể mở nhầm trang cũ.

### Quy ước chung

- Đổi giao diện: sửa `app_pages` hoặc `components`.
- Đổi thuật toán: sửa `matching`, `scoring`, `feedback`, `star_grading`.
- Đổi API phỏng vấn: sửa `interview`; API đọc ảnh: sửa `pdf_reader`.
- Đổi dữ liệu: sửa công cụ trong `data/`; sửa `utils/retrieval.py` nếu đổi cách tìm mẫu.
- Sau khi sửa: chạy test, xem diff, commit trước khi chuyển nhánh.

## Dọn file ngày 03/12/2026

Các file đã xác nhận không còn dùng ở đợt dọn đầu được lưu bên ngoài repository tại
`D:/Coreach_AI_backups/cleanup-20261203-001/removed-files.zip`, giữ nguyên đường dẫn
tương đối để có thể khôi phục. Danh sách từng file, lý do và SHA-256 nằm trong
`docs/cleanup_20261203.json`.

- Đã gỡ bỏ hoàn toàn phần MySQL cũ không còn sử dụng: `utils/database.py`, các script
  `import_samples.py`, `normalize_industries.py`, `db_cli.py`, `requirements-import.txt`,
  các file `.sql` trong `Coreach_AI/data/`, dependency `mysql-connector-python`,
  cùng các test chỉ dành cho MySQL (`test_database_history.py`, `test_import_samples.py`
  và nhóm test migration trong `test_industries.py`).
- Đã tách các hàm đọc dataset gốc vào `data/build_sample_index.py` để vẫn dựng lại
  được chỉ mục cục bộ từ `data/raw/` khi cần.
- Đã chuyển các bản sao cũ trong `.recovery/`, báo cáo đã sinh trong `data/reports/`
  và bytecode `__pycache__` ra ngoài repository.
