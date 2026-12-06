"""Tầng dữ liệu: kết nối MySQL, đọc thư viện mẫu và ghi/đọc lịch sử theo chủ sở hữu."""
from contextlib import contextmanager
import hashlib
import json
import logging
import math
import os

# Thư viện cài thêm mysql-connector-python: kết nối và gửi SQL tới MySQL.
import mysql.connector
import streamlit as st

logger = logging.getLogger(__name__)


class DatabaseError(RuntimeError):
    """Lớp lỗi tự định nghĩa, kế thừa RuntimeError; thông báo an toàn để hiển thị trên giao diện."""


def database_config():
    """Trả dict cấu hình MySQL từ secrets và biến môi trường; biến môi trường được ưu tiên."""
    try:
        config = dict(st.secrets.get("mysql", {}))
    except FileNotFoundError:
        config = {}
    for name in ("host", "port", "user", "password", "database"):
        # Tương thích cấu hình COREACH_DB_* của nhánh hiện tại, ưu tiên MYSQL_* nếu có.
        value = os.getenv(f"MYSQL_{name.upper()}", os.getenv(f"COREACH_DB_{name.upper()}"))
        if value is not None:
            config[name] = value
    if not config.get("user") or "password" not in config:
        raise DatabaseError("Chưa cấu hình MySQL. Xem phần thiết lập trong README.")
    try:
        config["port"] = int(config.get("port", 3306))
    except (TypeError, ValueError) as exc:
        raise DatabaseError("MYSQL_PORT phải là số nguyên.") from exc
    config.setdefault("host", "127.0.0.1")
    config.setdefault("database", "coreach_ai")
    config.update(charset="utf8mb4", connection_timeout=5, time_zone="+00:00")
    return config


@contextmanager
def cursor(*, write=False):
    """Mở kết nối và nhường con trỏ cho khối with; write=True thì commit, lỗi MySQL thì rollback, cuối cùng đóng kết nối."""
    connection = None
    db_cursor = None
    try:
        connection = mysql.connector.connect(**database_config())
        # Con trỏ thực thi SQL; dictionary=True trả từng dòng dưới dạng dict tên_cột: giá_trị.
        db_cursor = connection.cursor(dictionary=True)
        yield db_cursor
        if write:
            # commit xác nhận giao dịch ghi; trước bước này thay đổi chưa được chốt.
            connection.commit()
    except mysql.connector.Error as exc:
        if connection is not None:
            # rollback hủy các thay đổi chưa commit của giao dịch đang lỗi.
            connection.rollback()
        logger.exception("MySQL operation failed")
        raise DatabaseError(
            "Không truy cập được MySQL. Kiểm tra kết nối, tài khoản và chạy schema.sql."
        ) from exc
    finally:
        if db_cursor is not None:
            db_cursor.close()
        if connection is not None:
            connection.close()


def get_or_create_user(issuer, subject, display_name):
    """Nhận issuer, subject đã xác thực và tên hiển thị; tạo nếu chưa có rồi trả dict id/display_name của tài khoản."""
    if not issuer or not subject:
        raise ValueError("Verified OIDC issuer and subject are required.")
    identity = json.dumps([issuer, subject], ensure_ascii=False)
    auth_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    with cursor(write=True) as db:
        # execute là phương thức của thư viện MySQL; %s nhận giá trị riêng ở tham số thứ hai.
        # Không ghép trực tiếp dữ liệu người dùng vào chuỗi SQL.
        db.execute(
            "INSERT INTO users (auth_key, display_name) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
            (auth_key, str(display_name or "Người dùng")[:255]),
        )
        db.execute("SELECT id, display_name FROM users WHERE auth_key = %s", (auth_key,))
        return db.fetchone()


def _owner(user_id):
    """Kiểm tra user_id là số nguyên dương; trả lại ID hợp lệ hoặc phát sinh ValueError. Đây là hàm nội bộ."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("A signed-in user ID is required.")
    return user_id


def save_analysis(user_id, snapshot):
    """Ghi snapshot vào analysis_history của user_id và trả ID bản ghi; cùng request_id thì không ghi trùng hay sửa kết quả cũ."""
    user_id = _owner(user_id)
    score = float(snapshot["result"]["overall_score"])
    if not math.isfinite(score) or not 0 <= score <= 100:
        raise ValueError("Score must be between 0 and 100.")
    if not snapshot["cv_text"].strip() or not snapshot["jd_text"].strip():
        raise ValueError("CV and JD cannot be empty.")
    with cursor(write=True) as db:
        db.execute(
            "INSERT INTO analysis_history "
            "(user_id, request_id, cv_filename, cv_file_type, cv_text, jd_text, "
            "job_position, company, overall_score, criteria) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
            (user_id, snapshot["request_id"], snapshot["cv_filename"][:255],
             snapshot["cv_file_type"], snapshot["cv_text"], snapshot["jd_text"],
             snapshot["job_position"][:255], snapshot["company"][:255], score,
             json.dumps(snapshot["result"]["criteria"], ensure_ascii=False)),
        )
        return db.lastrowid


def list_history(user_id, *, limit=20, offset=0):
    """Trả danh sách lịch sử của user_id theo thứ tự mới nhất; limit là số dòng, offset là số dòng bỏ qua để phân trang."""
    user_id = _owner(user_id)
    with cursor() as db:
        db.execute(
            "SELECT id, cv_filename, job_position, company, overall_score, created_at "
            "FROM analysis_history WHERE user_id = %s "
            "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (user_id, max(1, min(int(limit), 100)), max(0, int(offset))),
        )
        return db.fetchall()


def get_analysis(user_id, analysis_id):
    """Trả chi tiết analysis_id nếu thuộc user_id, ngược lại trả None; chuyển JSON tiêu chí thành cấu trúc Python."""
    user_id = _owner(user_id)
    with cursor() as db:
        db.execute(
            "SELECT * FROM analysis_history WHERE user_id = %s AND id = %s",
            (user_id, int(analysis_id)),
        )
        row = db.fetchone()
    if row:
        row["criteria"] = json.loads(row["criteria"]) if isinstance(row["criteria"], str) else row["criteria"]
        row["overall_score"] = float(row["overall_score"])
    return row


def history_summary(user_id):
    """Trả số lần phân tích và điểm trung bình của riêng user_id để Dashboard hiển thị."""
    user_id = _owner(user_id)
    with cursor() as db:
        db.execute(
            "SELECT COUNT(*) AS total, COALESCE(AVG(overall_score), 0) AS average_score "
            "FROM analysis_history WHERE user_id = %s", (user_id,),
        )
        return db.fetchone()


def search_samples(kind, query=""):
    """Nhận kind=cv/jd và từ khóa; trả tối đa 50 dòng thông tin tóm tắt, chưa tải nội dung CV/JD dài."""
    if kind == "cv":
        sql = ("SELECT id, candidate_name, job_title, category FROM sample_cvs "
               "WHERE job_title LIKE %s OR category LIKE %s ORDER BY id LIMIT 50")
    elif kind == "jd":
        sql = ("SELECT id, company, job_title, industry FROM sample_jds "
               "WHERE job_title LIKE %s OR industry LIKE %s ORDER BY id LIMIT 50")
    else:
        raise ValueError("Unknown sample kind.")
    with cursor() as db:
        term = f"%{query.strip()[:255]}%"
        db.execute(sql, (term, term))
        return db.fetchall()


def get_sample(kind, sample_id):
    """Nhận loại mẫu và ID; trả toàn bộ dữ liệu của một CV/JD mẫu hoặc None nếu không tìm thấy."""
    table = {"cv": "sample_cvs", "jd": "sample_jds"}.get(kind)
    if table is None:
        raise ValueError("Unknown sample kind.")
    with cursor() as db:
        db.execute(f"SELECT * FROM {table} WHERE id = %s", (int(sample_id),))
        return db.fetchone()
