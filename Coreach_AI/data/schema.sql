CREATE DATABASE IF NOT EXISTS coreach_ai CHARACTER SET utf8mb4;
USE coreach_ai;

-- Reference job descriptions, grouped by industry and field.
CREATE TABLE IF NOT EXISTS employer_jds (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    company VARCHAR(255) NOT NULL,
    job_title VARCHAR(255) NOT NULL,
    industry VARCHAR(100) NOT NULL,
    field VARCHAR(100) NOT NULL,
    jd_text LONGTEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_employer_jds_industry_field (industry, field)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- One row per comparison between an uploaded CV and a user-entered JD.
CREATE TABLE IF NOT EXISTS cv_analyses (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    job_position VARCHAR(255),
    company VARCHAR(255),
    jd_text LONGTEXT NOT NULL,
    overall_score DECIMAL(5, 2) NOT NULL,
    criteria JSON NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cv_text LONGTEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Upgrade the earlier table if it exists. Historical CV text is unknown.
SET @add_cv_text = IF(
    EXISTS (
        SELECT 1
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'cv_analyses'
          AND COLUMN_NAME = 'cv_text'
    ),
    'DO 0',
    'ALTER TABLE cv_analyses ADD COLUMN cv_text LONGTEXT NULL'
);
PREPARE add_cv_text FROM @add_cv_text;
EXECUTE add_cv_text;
DEALLOCATE PREPARE add_cv_text;

SHOW TABLES FROM coreach_ai;
