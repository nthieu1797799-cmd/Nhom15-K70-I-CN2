-- Chỉ đọc dữ liệu: không UPDATE, không tự gán nhãn.
-- Chạy trong MySQL Workbench sau khi đã thêm cột industry_code.
USE coreach_ai;

-- JD: mỗi dòng kết quả là một nhãn industry có ít nhất một bản ghi chưa gán mã.
-- Số lượng chỉ đếm các bản ghi đang NULL ở thời điểm chạy.
SELECT industry, industry_code, COUNT(*) AS so_jd_chua_gan
FROM sample_jds
WHERE industry_code IS NULL
GROUP BY industry, industry_code
ORDER BY so_jd_chua_gan DESC, industry;

-- CV: nhãn gốc nằm ở cột category, không phải industry.
SELECT category, industry_code, COUNT(*) AS so_cv_chua_gan
FROM sample_cvs
WHERE industry_code IS NULL
GROUP BY category, industry_code
ORDER BY so_cv_chua_gan DESC, category;

-- Khi cần xem nội dung một nhóm, bỏ dấu -- ở câu SELECT bên dưới
-- và thay tên ngành bằng nhãn muốn kiểm tra. Đây vẫn là truy vấn chỉ đọc.
-- SELECT id, job_title, industry, industry_code, jd_text
-- FROM sample_jds
-- WHERE industry_code IS NULL AND industry = 'Tư vấn/ Chăm sóc khách hàng'
-- ORDER BY id;
