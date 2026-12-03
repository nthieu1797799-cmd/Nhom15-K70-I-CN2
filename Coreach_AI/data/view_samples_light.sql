-- Xem thư viện mẫu bằng truy vấn nhỏ để tránh bảng kết quả bị nặng.
-- Chỉ đọc, không thay đổi dữ liệu. Có thể chọn từng SELECT rồi Run.

-- 20 JD đầu tiên: không lấy jd_text dài ra bảng danh sách.
SELECT id, LEFT(job_title, 80) AS job_title,
       LEFT(industry, 80) AS industry, industry_code
FROM coreach_ai.sample_jds
ORDER BY id
LIMIT 20;

-- 20 CV đầu tiên: không lấy cv_text dài ra bảng danh sách.
SELECT id, LEFT(candidate_name, 50) AS candidate_name,
       LEFT(category, 80) AS category, industry_code
FROM coreach_ai.sample_cvs
ORDER BY id
LIMIT 20;

-- Trang tiếp: thay số 20 dưới đây bằng id cuối cùng bạn thấy ở trang trước.
-- SELECT id, LEFT(job_title, 80) AS job_title,
--        LEFT(industry, 80) AS industry, industry_code
-- FROM coreach_ai.sample_jds
-- WHERE id > 20 ORDER BY id LIMIT 20;

-- Xem trước nội dung một JD: thay 1 bằng id muốn xem và bỏ dấu --.
-- SELECT id, LEFT(jd_text, 500) AS noi_dung_xem_truoc
-- FROM coreach_ai.sample_jds WHERE id = 1;

-- Xem trước nội dung một CV: thay 1 bằng id muốn xem và bỏ dấu --.
-- SELECT id, LEFT(cv_text, 500) AS noi_dung_xem_truoc
-- FROM coreach_ai.sample_cvs WHERE id = 1;
