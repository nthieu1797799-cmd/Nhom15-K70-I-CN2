"""Nhập dataset CV/JD vào MySQL. Chạy --check-only để kiểm tra mà không ghi DB."""
import argparse
import csv
from pathlib import Path
import sys

import mysql.connector
import pyarrow.parquet as pq

DATA = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA.parent))
from data.db_cli import add_connection_args, connection_config
from utils.industries import classify_industry
SOURCES = {"cv": "opensporks/resumes", "jd": "tinixai/vietnamese-job-descriptions"}
SQL = {
    "cv": "INSERT INTO sample_cvs "
    "(candidate_name, job_title, category, cv_text, industry_code, source, source_record_id) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE id=id",
    "jd": "INSERT INTO sample_jds "
    "(company, job_title, industry, field, jd_text, industry_code, source, source_record_id) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE id=id",
}


def clean(value):
    """Đổi giá trị thiếu thành chuỗi rỗng, bỏ khoảng trắng đầu/cuối."""
    return "" if value is None else str(value).strip()


def convert_row(kind, row):
    """Ánh xạ cột nguồn sang bảng mẫu; bỏ dòng thiếu mã hoặc nội dung."""
    record_id = clean(row.get("ID" if kind == "cv" else "id"))
    if not record_id:
        return None
    if len(record_id) > 100:
        raise ValueError("Mã nguồn dài quá 100 ký tự; dừng để tránh trùng mã do cắt chữ.")
    if kind == "cv":
        content = clean(row.get("Resume_str"))
        if not content:
            return None
        # Dataset không có cột tên/vị trí chính xác: không tự suy đoán từ nội dung CV.
        return ("CV mẫu", "", clean(row.get("Category"))[:255], content,
                classify_industry(clean(row.get("Category"))[:255])[0], SOURCES[kind], record_id)
    if not any(clean(row.get(k)) for k in ("job_description", "requirements")):
        return None
    sections = [("Mô tả công việc", "job_description"), ("Yêu cầu", "requirements"),
                ("Quyền lợi", "benefits"), ("Địa điểm", "location"),
                ("Mức lương", "salary"), ("Hình thức", "job_type"),
                ("Kinh nghiệm", "experience_level"), ("Học vấn", "education_level"),
                ("Cấp bậc", "job_position")]
    content = "\n\n".join(f"{label}:\n{clean(row.get(key))}"
                          for label, key in sections if clean(row.get(key)))
    return (clean(row.get("company_name"))[:255], clean(row.get("job_title"))[:255],
            clean(row.get("job_industry"))[:255], "", content,
            classify_industry(clean(row.get("job_industry"))[:255])[0], SOURCES[kind], record_id)


def source_rows(kind, path):
    """Đọc từng dòng CSV hoặc từng khối Parquet, không nạp toàn bộ JD vào RAM."""
    if kind == "cv":
        csv.field_size_limit(2**30)
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if not {"ID", "Resume_str", "Category"}.issubset(reader.fieldnames or []):
                raise ValueError("CSV thiếu cột ID, Resume_str hoặc Category.")
            yield from reader
    else:
        with pq.ParquetFile(path) as file:
            required = {"id", "job_title", "company_name", "job_description", "requirements"}
            if not required.issubset(file.schema_arrow.names):
                raise ValueError("Parquet thiếu các cột JD bắt buộc.")
            for batch in file.iter_batches(batch_size=512):
                yield from batch.to_pylist()


def import_dataset(kind, path, connection, *, limit=0, batch_size=100):
    """Ghi theo đợt; commit từng đợt, bản ghi đã tồn tại được giữ nguyên khi chạy lại."""
    scanned = valid = inserted = 0
    pending = []
    cursor = connection.cursor() if connection else None

    def flush():
        nonlocal inserted
        if cursor is not None and pending:
            cursor.executemany(SQL[kind], pending)
            inserted += cursor.rowcount
            connection.commit()
        pending.clear()

    try:
        for row in source_rows(kind, path):
            if limit and scanned >= limit:
                break
            scanned += 1
            values = convert_row(kind, row)
            if values is not None:
                valid += 1
                pending.append(values)
            if len(pending) >= batch_size:
                flush()
            if scanned % 10000 == 0:
                print(f"{kind.upper()}: đã đọc {scanned:,} dòng", flush=True)
        flush()
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
    report = {"scanned": scanned, "valid": valid, "skipped": scanned - valid}
    if connection:
        report.update(inserted=inserted, existing=valid - inserted)
    print(f"{kind.upper()}: {report}", flush=True)
    return report


def main():
    """Nhận tùy chọn Terminal, kiểm tra file/bảng trước khi nhập dữ liệu."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("both", "cv", "jd"), default="both")
    parser.add_argument("--cv-file", type=Path, default=DATA / "raw" / "Resume.csv")
    parser.add_argument("--jd-file", type=Path, default=DATA / "raw" / "tinix_jds.parquet")
    parser.add_argument("--limit", type=int, default=0, help="Số dòng đọc mỗi file; 0 là toàn bộ")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--check-only", action="store_true", help="Chỉ kiểm tra file, không kết nối MySQL")
    add_connection_args(parser)
    args = parser.parse_args()
    if args.limit < 0 or not 1 <= args.batch_size <= 1000:
        parser.error("limit phải >= 0; batch-size từ 1 đến 1000")
    kinds = ("cv", "jd") if args.kind == "both" else (args.kind,)
    connection = None
    try:
        for kind in kinds:
            if not getattr(args, f"{kind}_file").is_file():
                raise ValueError(f"Không tìm thấy file {kind.upper()}.")
        if not args.check_only:
            config = connection_config(args)
            connection = mysql.connector.connect(**config)
            # Chỉ đọc kiểm tra cấu trúc; không tự tạo/xóa bảng hay thay đổi lịch sử.
            with connection.cursor() as cursor:
                for kind in kinds:
                    columns = SQL[kind].split("(", 1)[1].split(")", 1)[0]
                    cursor.execute(f"SELECT {columns} FROM sample_{kind}s LIMIT 0")
                    cursor.fetchall()
            print(f"Nhập vào {config['host']}:{config['port']}/{config['database']}", flush=True)
        for kind in kinds:
            import_dataset(kind, getattr(args, f"{kind}_file"), connection,
                           limit=args.limit, batch_size=args.batch_size)
    except mysql.connector.Error as error:
        print(f"Lỗi MySQL ({error.errno}). Kiểm tra cấu hình, chạy schema.sql và normalize_industries.py --source mysql --apply nếu bảng cũ thiếu industry_code.", file=sys.stderr)
        print("Các đợt đã commit vẫn được giữ. Có thể chạy lại để tiếp tục, không thêm trùng.", file=sys.stderr)
        return 1
    except (ValueError, OSError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1
    finally:
        if connection:
            connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
