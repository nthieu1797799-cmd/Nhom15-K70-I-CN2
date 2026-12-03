-- File SQL, không phải Python. Chạy bằng MySQL Workbench để tạo cấu trúc bảng.
-- MySQL 8.0+: chạy file này trước, sau đó migrate_legacy.sql nếu đã có dữ liệu cũ.
CREATE DATABASE IF NOT EXISTS coreach_ai CHARACTER SET utf8mb4;
USE coreach_ai;

-- Tài khoản: auth_key là mã băm cặp iss/sub đã xác thực; không lưu mật khẩu Google.
CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    auth_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    display_name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- JD mẫu: source + source_record_id nhận diện duy nhất một tin trong dataset nguồn.
CREATE TABLE IF NOT EXISTS sample_jds (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    company VARCHAR(255) NOT NULL,
    job_title VARCHAR(255) NOT NULL,
    industry VARCHAR(255) NOT NULL DEFAULT '',
    field VARCHAR(255) NOT NULL DEFAULT '',
    -- NULL: chờ kiểm tra; other: ngoài 10 nhóm. Giữ nhãn gốc ở industry.
    industry_code VARCHAR(32) NULL DEFAULT NULL,
    jd_text LONGTEXT NOT NULL,
    source VARCHAR(100) NOT NULL,
    source_record_id VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_sample_jds_source (source, source_record_id),
    INDEX idx_sample_jds_industry (industry),
    INDEX idx_sample_jds_industry_code (industry_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- CV mẫu: chỉ chứa thư viện mẫu, không tự thêm CV của người dùng vào đây.
CREATE TABLE IF NOT EXISTS sample_cvs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    candidate_name VARCHAR(255) NOT NULL DEFAULT 'CV mẫu',
    job_title VARCHAR(255) NOT NULL DEFAULT '',
    category VARCHAR(255) NOT NULL DEFAULT '',
    -- Nhãn gốc ở category; mã dùng chung với sample_jds.
    industry_code VARCHAR(32) NULL DEFAULT NULL,
    cv_text LONGTEXT NOT NULL,
    source VARCHAR(100) NOT NULL,
    source_record_id VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_sample_cvs_source (source, source_record_id),
    INDEX idx_sample_cvs_category (category),
    INDEX idx_sample_cvs_industry_code (industry_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Lịch sử: giữ bản chụp đầu vào/kết quả; sửa mẫu không sửa lịch sử. Không lưu bytes PDF/DOCX.
-- user_id là khóa ngoại chỉ chủ sở hữu; criteria JSON chứa danh sách đánh giá từng yêu cầu.
-- UNIQUE(user_id, request_id) chống lưu trùng khi người dùng bấm thử lưu lại.
-- INDEX(user_id, created_at, id) hỗ trợ truy vấn lịch sử riêng theo thời gian.
CREATE TABLE IF NOT EXISTS analysis_history (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    request_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    cv_filename VARCHAR(255) NOT NULL,
    cv_file_type VARCHAR(10) NOT NULL,
    cv_text LONGTEXT NOT NULL,
    jd_text LONGTEXT NOT NULL,
    job_position VARCHAR(255) NOT NULL DEFAULT '',
    company VARCHAR(255) NOT NULL DEFAULT '',
    overall_score DECIMAL(5, 2) NOT NULL,
    criteria JSON NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_history_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT chk_history_score CHECK (overall_score BETWEEN 0 AND 100),
    UNIQUE KEY uq_history_request (user_id, request_id),
    INDEX idx_history_user_created (user_id, created_at, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
