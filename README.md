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
| `Coreach_AI/utils/cv_reader.py` | Điểm vào duy nhất để đọc CV | Thêm định dạng đầu vào |
| `Coreach_AI/utils/pdf_reader.py` | Đọc PDF/ảnh và OCR của Huy | Sửa OCR/API đọc ảnh |
| `Coreach_AI/utils/parser.py` | Đọc DOCX, PDF offline và làm sạch/chia mục chữ | Sửa xử lý văn bản |
| `Coreach_AI/utils/matching.py`, `scoring.py` | Đối chiếu CV–JD, tính điểm | Đổi thuật toán chấm |
| `Coreach_AI/utils/feedback.py` | AI Advisor, kiểm tra phản hồi và góp ý dự phòng theo quy tắc | Sửa nội dung tư vấn |
| `Coreach_AI/utils/retrieval.py`, `data/index/` | Tìm CV/JD tham khảo từ chỉ mục cục bộ đang hoạt động | Sửa truy xuất mẫu |
| `Coreach_AI/data/build_sample_index.py` | Dựng chỉ mục từ dataset gốc hoặc MySQL | Cập nhật mẫu tham khảo |
| `Coreach_AI/data/db_cli.py`, `import_samples.py` | Cấu hình kết nối và nhập dataset vào MySQL bằng CLI | Sửa công cụ nhập dữ liệu |
| `Coreach_AI/utils/industries.py`, `data/industries.json` | Quy tắc/mã ngành chung của CV và JD | Bổ sung cách viết tên ngành |
| `Coreach_AI/data/normalize_industries.py` | Thêm cột ngành cho bảng cũ, phân nhóm, xuất thống kê | Chuẩn hóa thư viện mẫu |
| `Coreach_AI/utils/interview.py` | Prompt, gọi API, âm thanh, điều phối phiên phỏng vấn | Phát triển phỏng vấn |
| `Coreach_AI/data/` | Dataset gốc, chỉ mục, SQL, từ điển và dữ liệu đánh giá | Đổi dữ liệu tham khảo |
| `Coreach_AI/assets/` | CSS và logo | Đổi giao diện chung |
| `Coreach_AI/tests/` | Kiểm thử tự động | Kiểm tra sau khi sửa chức năng |

Các file `app_pages` chỉ dựng giao diện và gọi hàm. Các hàm chính có docstring
bằng tiếng Việt ngay dưới `def`. Giữ xử lý dùng lại trong `utils`, tránh sao chép
truy vấn SQL hoặc code gọi API vào nhiều trang. CSS được nạp tập trung ở `app.py`.

## Luồng phân tích

```text
Tải file hoặc dán chữ CV/JD
  → cv_reader.read_cv() / read_jd() khi tải file
  → xem trước, sửa chữ và xác nhận điều kiện JD
  → matching.match_cv_jd() → scoring.score_criteria()
  → retrieval.retrieve_samples_for_jd() đọc chỉ mục cục bộ
  → feedback.generate_structured_advice() tạo tư vấn
  → st.session_state["match_result"] + bản chụp đầu vào của lần chấm hiện tại
  → bảng chấm → bảng góp ý
```

Điểm dựa trên bằng chứng CV–JD và các nhóm kỹ năng/kinh nghiệm/học vấn.
Mẫu tham khảo được truy xuất riêng; AI Advisor có bước kiểm tra phản hồi và
góp ý dự phòng theo quy tắc khi dịch vụ không khả dụng. Không tìm thấy bằng chứng
không có nghĩa là ứng viên không có kỹ năng. Điểm chấm không phải xác suất được tuyển.

## Dữ liệu web đang dùng

`Coreach_AI/data/index/active_version.txt` chọn phiên bản chỉ mục; hiện là `v1.0.0`.
Thư mục phiên bản chứa `index.json` và `embeddings.npy`. Web đọc các file này
để truy xuất mẫu, không đọc toàn bộ dataset gốc hoặc truy vấn MySQL mỗi lần chấm.
Thay đổi dữ liệu trong MySQL không tự cập nhật chỉ mục: cần dựng lại bằng
`data/build_sample_index.py` khi chủ động cập nhật thư viện mẫu.

Giữ `data/raw/` để nhập lại MySQL hoặc dựng lại chỉ mục; chỉ mục hiện tại chỉ chứa
một phần dataset gốc. `data/industries.json` và `data/skill_taxonomy.json` là từ điển
đang dùng; `data/eval/` và `tests/` phục vụ kiểm thử, vẫn cần cho phát triển dự án.

## MySQL và kết quả phân tích

Ứng dụng không có đăng nhập, mục Settings hoặc lịch sử phân tích CV. Chỉ giữ
kết quả hiện tại và bản chụp CV/JD tương ứng trong phiên để hiển thị bảng điểm,
góp ý và chuẩn bị đầu vào API. Khi sửa đầu vào hoặc chấm lại, kết quả cũ được
xóa/thay thế; không tích lũy các lần chấm hoặc ghi lịch sử mới vào MySQL/file.
Dashboard hiển thị điểm CV hiện tại, không thống kê lịch sử.

Dừng/khởi động lại Streamlit hoặc mở phiên mới sẽ mất kết quả tạm. Tải lại tab
(F5) cũng có thể tạo phiên mới. MySQL tiếp tục giữ dataset CV/JD mẫu.

Trong Workbench, chạy lần lượt:

1. `Coreach_AI/data/schema.sql` — tạo `users`, `sample_cvs`, `sample_jds`, `analysis_history`.
2. `Coreach_AI/data/migrate_legacy.sql` — sao chép JD cũ, giữ nguyên bảng cũ.
3. Với bảng mẫu đã tạo từ phiên bản cũ, chạy lệnh chuẩn hóa ngành bên dưới trước khi dùng importer/seed mới.
4. Tùy chọn `Coreach_AI/data/seed_demo.sql` — thêm CV/JD giả lập.

Sao chép `.streamlit/secrets.toml.example` thành `.streamlit/secrets.toml` và điền
phần `[mysql]` khi chạy công cụ nhập, chuẩn hóa hoặc dựng chỉ mục từ MySQL.
Không cần OAuth/OIDC hoặc phần `[auth]`.

MySQL cũng nhận biến `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`,
`MYSQL_PASSWORD`; hỗ trợ `COREACH_DB_*` cũ. `MYSQL_*` được ưu tiên.
`Coreach_AI/.env` chứa cấu hình OCR của Huy: `OPENAI_API_KEY`, `OPENAI_MODEL`.
Không commit `.env` hoặc `secrets.toml`.

| Bảng | Nội dung |
|---|---|
| `users` | Bảng tài khoản cũ; ứng dụng hiện không sử dụng |
| `sample_cvs`, `sample_jds` | Kho dataset mẫu; có thể dùng để dựng chỉ mục truy xuất tham khảo |
| `analysis_history` | Lịch sử bền vững cũ; ứng dụng hiện không đọc/ghi bảng này |

Không cần tài khoản để phân tích CV. Dữ liệu trong các bảng cũ
vẫn được giữ nguyên; thay đổi này không xóa dữ liệu đã lưu trong MySQL.
`cv_analyses` cũ không tự gán vào tài khoản vì thiếu chủ sở hữu.
Nếu đã tạo bảng với cấu trúc khác, `CREATE TABLE IF NOT EXISTS` không tự sửa cấu trúc.

## Nhập CV và JD thật từ dataset

Hai file đặt trong `Coreach_AI/data/raw/` (không đưa lên Git):

- `Resume.csv`: nguồn `opensporks/resumes` trên Hugging Face, bản sao Resume Dataset.
- `tinix_jds.parquet`: nguồn `tinixai/vietnamese-job-descriptions` trên Hugging Face.

Chạy `Coreach_AI/data/schema.sql` trong MySQL Workbench trước để tạo bảng.
Sau đó mở Terminal PowerShell tại thư mục gốc dự án, chạy bằng Python 3.11+:

```powershell
.venv/Scripts/python.exe -m pip install -r Coreach_AI/data/requirements-import.txt
.venv/Scripts/python.exe Coreach_AI/data/import_samples.py --check-only
.venv/Scripts/python.exe Coreach_AI/data/normalize_industries.py --source mysql --apply --host 127.0.0.1 --user root --database coreach_ai
.venv/Scripts/python.exe Coreach_AI/data/import_samples.py --host 127.0.0.1 --user root --database coreach_ai
```

Lệnh cuối nhập **cả hai file**, hỏi mật khẩu MySQL nếu chưa cấu hình trong
`.streamlit/secrets.toml`, `Coreach_AI/.env` hoặc biến môi trường. Mật khẩu không
hiện khi gõ; không truyền mật khẩu trực tiếp vào dòng lệnh. Script không lưu lại
mật khẩu vừa nhập. Việc cấu hình MySQL cho ứng dụng vẫn thực hiện riêng theo mục trên.

| Dữ liệu nguồn | Bảng/cột đích |
|---|---|
| CV: `Resume_str`, `Category`, `ID` | `sample_cvs`: `cv_text`, `category`, `source_record_id` |
| JD: `job_title`, `company_name`, `job_industry`, `id` | `sample_jds`: `job_title`, `company`, `industry`, `source_record_id` |
| JD: mô tả, yêu cầu, quyền lợi và thông tin tuyển dụng | Ghép có nhãn vào `sample_jds.jd_text` |

Không lưu `Resume_html`; CV không có tên/vị trí riêng nên dùng tên “CV mẫu” và
để trống `job_title`. Script bỏ dòng thiếu mã nguồn hoặc nội dung, cắt các nhãn
về tối đa 255 ký tự nhưng giữ toàn bộ nội dung CV/JD. Nguồn và mã nguồn chống
nhập trùng: chạy lại sẽ giữ nguyên bản ghi đã có, không cập nhật nội dung cũ.
Mỗi đợt 100 dòng được commit riêng; nếu gián đoạn, chạy lại cùng lệnh.
Không ghi vào `users` hoặc `analysis_history`.

Tùy chọn: `--kind cv` hoặc `--kind jd` để nhập riêng; `--limit 10000` để thử
10.000 dòng đầu mỗi file. Bỏ `--limit` để nhập toàn bộ. Dòng kết quả có `scanned`
(đã đọc), `valid` (hợp lệ), `skipped` (bỏ qua); khi nhập có thêm `inserted`
(thêm mới) và `existing` (đã có).

Sau khi nhập, chạy trong Workbench:

```sql
USE coreach_ai;
SELECT source, COUNT(*) AS so_cv FROM sample_cvs GROUP BY source;
SELECT source, COUNT(*) AS so_jd FROM sample_jds GROUP BY source;
SELECT id, category, LEFT(cv_text, 300) AS noi_dung FROM sample_cvs LIMIT 5;
SELECT id, job_title, LEFT(jd_text, 300) AS noi_dung FROM sample_jds LIMIT 5;
```

Nhập dữ liệu chỉ bổ sung thư viện mẫu; chưa tự nối thư viện này vào thuật toán chấm.

## Chuẩn hóa 10 nhóm ngành của CV và JD

Hai bảng có thêm `industry_code` và index để lọc. Nhãn gốc đã lưu ở
`sample_cvs.category` / `sample_jds.industry` không bị sửa bởi script chuẩn hóa.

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
| SQL `NULL` | Chờ kiểm tra: thiếu nhãn, nhãn chưa có quy tắc hoặc nhiều nhóm |

`data/industries.json` là từ điển: mỗi nhóm có `name` (tên hiển thị) và `aliases`
(các tên tương đương). `utils/industries.py` là code Python tự viết; hàm
`classify_industry()` trả mã ngành và lý do. `json`, `re`, `unicodedata` là thư viện
chuẩn Python dùng để đọc JSON, tách nhãn và chuẩn hóa Unicode. Không cần gọi API.

Ví dụ `INFORMATION-TECHNOLOGY` và `IT Phần mềm` đều thành `it`.
`Kế toán / Kiểm toán` thành `finance`. `Giáo dục - Đào tạo / Chăm sóc khách hàng`
còn nhiều nhóm nên để NULL, không tự chọn ngành đầu tiên. `CONSULTANT` và `BPO`
chưa đủ thông tin cũng để NULL. `AGRICULTURE` được nhận diện là ngoài phạm vi nên
vào `other`. Đây là phân nhóm theo nhãn, chưa phải đánh giá độ phù hợp CV–JD.

Chạy trong Terminal tại gốc dự án (Python 3.11+, cài `data/requirements-import.txt`):

```powershell
# Xem thống kê hai file, không cần MySQL và không ghi DB:
.venv/Scripts/python.exe Coreach_AI/data/normalize_industries.py --source files

# Xem trước trên dữ liệu đang có trong MySQL, không ALTER/UPDATE:
.venv/Scripts/python.exe Coreach_AI/data/normalize_industries.py --source mysql

# Áp dụng: tự thêm cột/index còn thiếu và điền mã cho dữ liệu cũ:
.venv/Scripts/python.exe Coreach_AI/data/normalize_industries.py --source mysql --apply
```

Mặc định kết nối `127.0.0.1:3306`, user `root`, database `coreach_ai` nếu chưa có
cấu hình. Có thể truyền `--host`, `--port`, `--user`, `--database`; mật khẩu nhập
ẩn trong Terminal. `data/db_cli.py` chứa phần đọc cấu hình chung cho cả hai script.
Chưa có bảng thì chạy `schema.sql` trong Workbench trước. Với bảng cũ, chạy lại
`schema.sql` không tự thêm cột: phải chạy lệnh `--source mysql --apply`.

Migration không xóa bảng/dòng, không sửa nội dung CV/JD/lịch sử, chỉ điền mã đang
NULL; mã đã có được giữ nguyên kể cả mã đã sửa tay. DDL thêm cột/index được MySQL
commit riêng; dữ liệu được commit theo đợt. Nếu gián đoạn có thể chạy lại cùng lệnh.
Nhập mới bằng `import_samples.py` tự phân ngành; bản ghi đã tồn tại được giữ nguyên.
Sau khi sao chép dữ liệu cũ bằng `migrate_legacy.sql`, chạy chuẩn hóa để điền mã.

Khi chạy script, báo cáo được tạo ở `Coreach_AI/data/reports/industries-files-preview.json` hoặc
`industries-mysql-preview.json` / `industries-mysql-apply.json`, tùy lệnh chạy.
`groups` là số dòng phân nhóm dự kiến, `pending_labels` liệt kê nhãn cần kiểm tra,
`updated` là số dòng thực sự cập nhật DB. Thống kê file tính trên dòng hợp lệ,
không phải số bản ghi chắc chắn đang có trong MySQL. Báo cáo không chứa nội dung CV.
Importer hiện giới hạn nhãn nguồn 255 ký tự theo schema; thống kê dùng cùng giới hạn.
File dữ liệu gốc vẫn giữ nhãn đầy đủ để đối chiếu những trường hợp bị cắt.

Để bổ sung cách gọi ngành, sửa `aliases` trong JSON rồi chạy lại thống kê file để
kiểm tra trước. Chạy lại lệnh MySQL sẽ thử phân loại các dòng còn NULL, không đổi
những mã đã gán. Không đưa một alias vào hai nhóm khác nhau.

Kiểm tra kết quả thực tế trong Workbench:

```sql
USE coreach_ai;
SELECT 'CV' AS loai, COALESCE(industry_code, 'pending') AS nhom, COUNT(*) AS so_luong
FROM sample_cvs GROUP BY industry_code
UNION ALL
SELECT 'JD', COALESCE(industry_code, 'pending'), COUNT(*)
FROM sample_jds GROUP BY industry_code;

SELECT id, category, industry_code FROM sample_cvs WHERE industry_code = 'it' LIMIT 10;
SELECT id, job_title, industry FROM sample_jds WHERE industry_code IS NULL LIMIT 20;
```

Trong Python, `search_samples("cv", industry_code="it")` và
`search_samples("jd", industry_code="it")` lọc cùng mã ngành; `industry_code="pending"`
lọc các dòng NULL. Không truyền mã thì tìm như cũ. Chưa thêm bộ chọn ngành vào giao diện.

### Kiểm kê tất cả nhãn nguồn, không giới hạn trong 10 nhóm

```powershell
.venv/Scripts/python.exe Coreach_AI/data/audit_industry_labels.py
```

Script chỉ đọc hai file trong `data/raw`, không truy cập MySQL, không thay quy tắc
phân nhóm hay mã đã gán. Kết quả trong `data/reports`:

- `industry_inventory_summary.txt`: nhóm lĩnh vực/chuyên môn để khảo sát, số dòng nhắc đến nhãn đại diện và toàn bộ nhãn CV.
- `industry_inventory_jd_labels.txt`: toàn bộ nhãn JD nguyên gốc kèm số dòng.
- `industry_inventory_jd_components.txt`: các thành phần nhãn ghép, có giữ cụm trong ngoặc tròn.
- `industry_inventory.json`: số liệu và nhãn đại diện dùng để đối chiếu báo cáo.

Thống kê này tính trên tất cả dòng nguồn, kể cả dòng thiếu nội dung mà importer
sẽ bỏ qua. Các nhóm khảo sát có thể giao nhau; số đếm JD là số dòng chứa nhãn đại
diện, không phải số JD đã xác minh ngành. Nhãn CV bằng 0 trong một nhóm chỉ có
nghĩa là chưa có nhãn riêng tương ứng trong bảng đối chiếu. Nhãn nguồn có cả chức
danh, cấp bậc và dữ liệu sai nên không dùng số nhãn khác nhau làm số ngành chuẩn.

### Gán 9 nhóm JD còn lại bằng Workbench

Mở `Coreach_AI/data/assign_remaining_jd_industries.sql` trong Workbench rồi chạy
toàn bộ file. Bảng `sample_jds` phải có cột `industry_code` trước khi chạy.
File chứa 9 câu UPDATE cho `sales`, `marketing`, `finance`, `hr_admin`,
`education`, `healthcare`, `engineering`, `construction`, `design` và thống kê kết quả.
Chỉ các dòng đang NULL với nhãn thuộc danh sách IN mới được sửa; giữ nguyên nhãn
gốc và mã đã có. File không sửa CV, không gán CNTT/other và không mở rộng lên 45 nhóm.
Mỗi danh sách IN được đối chiếu với nhãn nguồn và quy tắc hiện tại; chưa xác minh
nội dung từng JD. Nếu quy tắc JSON thay đổi về sau, dùng script chuẩn hóa Python
để áp dụng quy tắc mới. File SQL không tự cập nhật theo JSON.

## Kiểm tra sau khi sửa

```powershell
.venv/Scripts/python.exe -m unittest discover -s Coreach_AI/tests -v
```

Các test dùng MySQL/model/OCR giả lập, không xác minh kết nối dịch vụ thật.
OCR có giới hạn số trang ảnh theo bộ đọc của Huy; cần kiểm tra nội dung xem trước.
Báo cáo phỏng vấn tổng hợp câu trả lời và điểm rubric trong phiên hiện tại.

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
- Đổi thuật toán: sửa `matching`, `scoring`, `feedback`.
- Đổi API phỏng vấn: sửa `interview`; API đọc ảnh: sửa `pdf_reader`.
- Đổi dữ liệu: sửa công cụ trong `data/`; sửa `utils/retrieval.py` nếu đổi cách tìm mẫu.
- Sau khi sửa: chạy test, xem diff, commit trước khi chuyển nhánh.

`import streamlit as st` là thư viện bên ngoài; `from utils.matching import
match_cv_jd` là hàm nội bộ. `def` khai báo hàm, `class` khai báo lớp.
`st.session_state` giữ kết quả CV hiện tại; MySQL lưu bền vững dataset mẫu.
`execute` gửi SQL; `commit` chốt giao dịch, `rollback` hủy phần chưa chốt.

## Dọn file ngày 03/12/2026

Các file đã xác nhận không còn dùng được lưu bên ngoài repository tại
`D:/Coreach_AI_backups/cleanup-20261203-001/removed-files.zip`, giữ nguyên đường dẫn
tương đối để có thể khôi phục. Danh sách từng file, lý do và SHA-256 nằm trong
`docs/cleanup_20261203.json`. Thư mục `before-edit/` cạnh ZIP giữ README và `.gitignore`
trước khi cập nhật tài liệu.

- Đã chuyển module `utils/database.py` và 5 bài test của luồng MySQL/đăng nhập/lịch sử cũ.
  Web và các công cụ nhập dữ liệu hiện không gọi module này.
- Đã chuyển các bản sao cũ trong `.recovery/`, 8 báo cáo đã sinh trong `data/reports/`
  và bytecode `__pycache__` của dự án. Báo cáo và bytecode có thể được tạo lại;
  `data/reports/` được bỏ qua trong Git để không lẫn với mã nguồn.
- Giữ dataset gốc, chỉ mục đang dùng, từ điển, SQL/công cụ bảo trì, BA,
  test còn dùng, `.env`, cấu hình theme, `.venv` và cache model.
- Không chạy SQL, không xóa dữ liệu MySQL và không thay mã giao diện/chấm điểm.

Nếu cần khôi phục một file, giải nén ZIP ra thư mục tạm rồi chép đúng file đó
về đường dẫn tương đối trong dự án; tránh ghi đè toàn bộ dự án đang phát triển.
