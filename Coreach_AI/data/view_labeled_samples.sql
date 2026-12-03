-- CHỈ XEM CÁC MẪU ĐÃ CÓ MÃ NGÀNH. Không xóa các dòng còn NULL.
-- Mỗi bảng lấy 20 dòng và không tải cv_text/jd_text dài.
-- Run toàn bộ tạo 2 tab kết quả: JD trước, CV sau.

SELECT id, LEFT(job_title, 80) AS job_title,
       LEFT(industry, 80) AS industry, industry_code
FROM coreach_ai.sample_jds
WHERE industry_code IS NOT NULL
ORDER BY id
LIMIT 20;

SELECT id, LEFT(candidate_name, 50) AS candidate_name,
       LEFT(category, 80) AS category, industry_code
FROM coreach_ai.sample_cvs
WHERE industry_code IS NOT NULL
ORDER BY id
LIMIT 20;

-- Trang tiếp: thêm AND id > ... sau WHERE, thay ... bằng id cuối trang vừa xem.
-- Ví dụ: WHERE industry_code IS NOT NULL AND id > 30
-- Giữ nguyên ORDER BY id LIMIT 20. Không dùng SELECT * để xem danh sách.
-- Chỉ có mã ngành không có nghĩa nhãn đã được xác minh từ nội dung.
