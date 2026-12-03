-- Chạy schema.sql trước. File này sao chép JD cũ; có thể chạy lại mà không thêm trùng.
-- Không dùng DROP/DELETE/RENAME, nên không xóa hoặc đổi tên bảng cũ.
USE coreach_ai;
SET @copy_jds = IF(
    EXISTS (SELECT 1 FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'employer_jds'),
    'INSERT INTO sample_jds
     (company, job_title, industry, field, jd_text, source, source_record_id, created_at)
     SELECT company, job_title, industry, field, jd_text,
            ''legacy_employer_jds'', CAST(id AS CHAR), created_at
     FROM employer_jds
     ON DUPLICATE KEY UPDATE id = sample_jds.id',
    'DO 0'
);
-- PREPARE tạo câu lệnh từ chuỗi: chỉ sao chép nếu bảng employer_jds tồn tại.
PREPARE copy_jds FROM @copy_jds;
EXECUTE copy_jds;
DEALLOCATE PREPARE copy_jds;

-- Giữ employer_jds làm bản sao dự phòng; chương trình mới chỉ đọc sample_jds.
-- Sau khi sao chép, chạy normalize_industries.py --source mysql --apply để điền mã ngành.
-- cv_analyses chứa kết quả phân tích cũ, không phải thư viện CV mẫu.
-- Không chuyển vào lịch sử cá nhân vì chưa xác định được chủ sở hữu từng dòng.
