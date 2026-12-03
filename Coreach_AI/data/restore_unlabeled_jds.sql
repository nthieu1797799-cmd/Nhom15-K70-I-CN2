-- KHÔI PHỤC JD từ bản sao do archive_unlabeled_jds.sql tạo.
-- Chỉ chạy khi muốn đưa các JD chưa phân ngành trở lại sample_jds.
-- Giữ nguyên ID và nội dung gốc; không ghi đè dòng đang tồn tại.
-- Không thay đổi CV, lịch sử hoặc xóa bảng sao lưu.

USE coreach_ai;
START TRANSACTION;

INSERT INTO sample_jds
    (id, company, job_title, industry, field, industry_code,
     jd_text, source, source_record_id, created_at)
SELECT b.id, b.company, b.job_title, b.industry, b.field, b.industry_code,
       b.jd_text, b.source, b.source_record_id, b.created_at
FROM sample_jds_null_backup_20261202 AS b
WHERE TRUE
ON DUPLICATE KEY UPDATE id = sample_jds.id;

SELECT ROW_COUNT() AS so_jd_vua_khoi_phuc;
COMMIT;

-- Đếm bản sao chưa có bản giống đầy đủ trong bảng chính.
-- Có thể do trùng ID/nguồn hoặc dòng hiện tại đã được sửa/gán mã ngành.
-- Không ghi đè tự động những trường hợp này; giữ bảng sao lưu để kiểm tra.
SELECT COUNT(*) AS so_ban_sao_chua_khop_bang_chinh
FROM sample_jds_null_backup_20261202 AS b
LEFT JOIN sample_jds AS j
  ON j.id = b.id
  AND (CAST(j.company AS BINARY) <=> CAST(b.company AS BINARY))
  AND (CAST(j.job_title AS BINARY) <=> CAST(b.job_title AS BINARY))
  AND (CAST(j.industry AS BINARY) <=> CAST(b.industry AS BINARY))
  AND (CAST(j.field AS BINARY) <=> CAST(b.field AS BINARY))
  AND (CAST(j.industry_code AS BINARY) <=> CAST(b.industry_code AS BINARY))
  AND (CAST(j.jd_text AS BINARY) <=> CAST(b.jd_text AS BINARY))
  AND (CAST(j.source AS BINARY) <=> CAST(b.source AS BINARY))
  AND (CAST(j.source_record_id AS BINARY) <=> CAST(b.source_record_id AS BINARY))
  AND (j.created_at <=> b.created_at)
WHERE j.id IS NULL;

-- Nếu Output có lỗi, không coi là khôi phục hoàn tất.
