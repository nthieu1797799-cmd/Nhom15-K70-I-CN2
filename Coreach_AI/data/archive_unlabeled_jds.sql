-- CHUYỂN JD CHƯA GÁN MÃ NGÀNH SANG BẢNG SAO LƯU.
-- Mở file bằng MySQL Workbench, đọc phần này rồi Run toàn bộ.
-- Có thay đổi dữ liệu: xóa khỏi sample_jds các dòng industry_code IS NULL
-- sau khi đã sao lưu đầy đủ. Không sửa sample_cvs hoặc analysis_history.
-- NULL là chưa phân ngành, không có nghĩa JD không có nội dung.
-- Dành cho cấu trúc sample_jds trong schema.sql của dự án.
-- Bảng sao lưu vẫn chiếm dung lượng đĩa; không tự động xóa bảng này.
-- Không chạy import/normalize trong lúc chạy file này.
-- Khôi phục bằng restore_unlabeled_jds.sql nếu cần.

USE coreach_ai;

SELECT COUNT(*) AS so_jd_chua_gan_truoc_khi_chuyen
FROM sample_jds
WHERE industry_code IS NULL;

-- LIKE sao chép cấu trúc và chỉ mục. Chạy lại không ghi đè bản sao cũ.
CREATE TABLE IF NOT EXISTS sample_jds_null_backup_20261202 LIKE sample_jds;

START TRANSACTION;

INSERT INTO sample_jds_null_backup_20261202
    (id, company, job_title, industry, field, industry_code,
     jd_text, source, source_record_id, created_at)
SELECT j.id, j.company, j.job_title, j.industry, j.field, j.industry_code,
       j.jd_text, j.source, j.source_record_id, j.created_at
FROM sample_jds AS j
WHERE j.industry_code IS NULL
ON DUPLICATE KEY UPDATE id = sample_jds_null_backup_20261202.id;

-- Chỉ xóa dòng có bản sao giống đầy đủ; dòng đã sửa/gán nhãn sẽ được giữ.
-- <=> so sánh cả NULL; CAST AS BINARY so sánh chính xác chữ và khoảng trắng.
-- Nếu sao lưu bị lỗi, điều kiện này vẫn không xóa dòng chưa có bản sao khớp.
DELETE j
FROM sample_jds AS j
INNER JOIN sample_jds_null_backup_20261202 AS b ON b.id = j.id
WHERE j.industry_code IS NULL
  AND b.industry_code IS NULL
  AND (CAST(j.company AS BINARY) <=> CAST(b.company AS BINARY))
  AND (CAST(j.job_title AS BINARY) <=> CAST(b.job_title AS BINARY))
  AND (CAST(j.industry AS BINARY) <=> CAST(b.industry AS BINARY))
  AND (CAST(j.field AS BINARY) <=> CAST(b.field AS BINARY))
  AND (CAST(j.jd_text AS BINARY) <=> CAST(b.jd_text AS BINARY))
  AND (CAST(j.source AS BINARY) <=> CAST(b.source AS BINARY))
  AND (CAST(j.source_record_id AS BINARY) <=> CAST(b.source_record_id AS BINARY))
  AND (j.created_at <=> b.created_at);

SELECT ROW_COUNT() AS so_jd_vua_xoa_khoi_bang_chinh;
COMMIT;

-- Kết quả nhỏ, không tải nội dung dài lên Workbench.
SELECT
    (SELECT COUNT(*) FROM sample_jds) AS jd_con_trong_bang_chinh,
    (SELECT COUNT(*) FROM sample_jds WHERE industry_code IS NULL) AS jd_con_null,
    (SELECT COUNT(*) FROM sample_jds_null_backup_20261202) AS jd_trong_ban_sao;

-- Nếu jd_con_null > 0: có dòng chưa được chuyển. Không xóa cưỡng bức;
-- kiểm tra Output và bản sao trước (có thể dòng đã thay đổi từ lần sao lưu cũ).
-- Nếu Output có lỗi: không coi là hoàn tất; chạy ROLLBACK; nếu còn giao dịch mở.
-- Để xem dữ liệu sau đó, dùng view_labeled_samples.sql (20 dòng mỗi bảng).
