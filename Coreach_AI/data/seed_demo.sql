-- Dữ liệu giả lập để thử chức năng: không phải ứng viên hoặc tin tuyển dụng thật.
-- Chạy schema.sql trước; bảng cũ cần chạy normalize_industries.py --source mysql --apply. ON DUPLICATE KEY giúp chạy lại mà không thêm mẫu trùng.
USE coreach_ai;
INSERT INTO sample_jds
    (company, job_title, industry, field, jd_text, source, source_record_id, industry_code)
VALUES ('Công ty Demo', 'Python Developer Intern', 'Công nghệ thông tin', 'Backend',
        'Sử dụng Python.\nBiết MySQL.\nBiết Git.\nCó khả năng làm việc nhóm.', 'demo', 'python-intern', 'it')
ON DUPLICATE KEY UPDATE id = sample_jds.id;

INSERT INTO sample_cvs
    (candidate_name, job_title, category, cv_text, source, source_record_id, industry_code)
VALUES ('Ứng viên Demo', 'Python Developer Intern', 'Information Technology',
        'KỸ NĂNG\nPython, MySQL, Git\nDỰ ÁN\nXây dựng REST API quản lý sinh viên bằng Python và MySQL trong nhóm 4 người.',
        'demo', 'python-intern', 'it')
ON DUPLICATE KEY UPDATE id = sample_cvs.id;
