"""Kiểm kê ngành từ file hoặc MySQL; chỉ --source mysql --apply mới thay đổi database."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import mysql.connector

DATA = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA.parent))
from data.db_cli import add_connection_args, connection_config
from utils.industries import INDUSTRIES, classify_industry

TABLES = {"cv": ("sample_cvs", "category"), "jd": ("sample_jds", "industry")}


def inspect_columns(connection):
    """Kiểm tra cả hai bảng trước khi ALTER; thiếu bảng thì dừng, yêu cầu chạy schema.sql."""
    result = {}
    with connection.cursor() as cursor:
        for table, label in TABLES.values():
            cursor.execute(f"SHOW COLUMNS FROM {table}")
            result[table] = {row[0] for row in cursor.fetchall()}
            if not {"id", label}.issubset(result[table]):
                raise ValueError(f"{table} thiếu cột id/{label}. Kiểm tra schema.sql.")
    return result


def migrate_schema(connection, columns):
    """Migration chạy lại được: chỉ thêm cột/index còn thiếu. DDL được MySQL commit riêng."""
    with connection.cursor() as cursor:
        for table, _ in TABLES.values():
            if "industry_code" not in columns[table]:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN industry_code VARCHAR(32) NULL DEFAULT NULL")
                columns[table].add("industry_code")
            cursor.execute(f"SHOW INDEX FROM {table}")
            indexes = cursor.fetchall()
            if not any(row[3] == 1 and row[4] == "industry_code" for row in indexes):
                cursor.execute(f"ALTER TABLE {table} ADD INDEX idx_{table}_industry_code (industry_code)")


def new_stats():
    return {"total": 0, "skipped": 0, "preserved": 0, "updated": 0,
            "groups": Counter(), "pending_reasons": Counter(), "pending_labels": Counter()}


def record(stats, label, existing=None):
    """Đếm nhóm dự kiến; mã đã có được giữ nguyên, không ghi đè quyết định đã sửa tay."""
    stats["total"] += 1
    if existing is not None:
        code, reason = existing, "existing"
        stats["preserved"] += 1
    else:
        code, reason = classify_industry(label)
    stats["groups"][code or "pending"] += 1
    if code is None:
        stats["pending_reasons"][reason] += 1
        stats["pending_labels"][label or "(trống)"] += 1
    return code


def scan_files():
    """Đếm dòng hợp lệ bằng cùng bộ chuyển đổi của importer; không mở kết nối DB."""
    from data.import_samples import convert_row, source_rows
    report = {}
    for kind, filename in (("cv", "Resume.csv"), ("jd", "tinix_jds.parquet")):
        stats = new_stats()
        for row in source_rows(kind, DATA / "raw" / filename):
            values = convert_row(kind, row)
            if values is None:
                stats["skipped"] += 1
                continue
            # Cột nhãn nguồn ở vị trí 2 trong cả hai tuple của importer.
            record(stats, values[2])
        report[kind] = stats
        print(f"Đã kiểm kê {kind.upper()}: {stats['total']:,} dòng hợp lệ", flush=True)
    return report


def scan_mysql(connection, columns, *, apply=False, batch_size=1000):
    """Duyệt theo id; chỉ điền mã còn NULL, commit từng đợt và có thể chạy lại sau lỗi."""
    report = {}
    for kind, (table, label_column) in TABLES.items():
        stats = new_stats()
        last_id = 0
        code_column = "industry_code" if "industry_code" in columns[table] else "NULL"
        with connection.cursor() as cursor:
            while True:
                cursor.execute(f"SELECT id, {label_column}, {code_column} FROM {table} "
                               "WHERE id > %s ORDER BY id LIMIT %s", (last_id, batch_size))
                rows = cursor.fetchall()
                if not rows:
                    break
                pending = []
                for row_id, label, existing in rows:
                    code = record(stats, label, existing)
                    if existing is None and code is not None:
                        pending.append((code, row_id, label))
                if apply and pending:
                    try:
                        # Kiểm tra lại nhãn/NULL để không ghi đè thay đổi đồng thời của người khác.
                        cursor.executemany(f"UPDATE {table} SET industry_code=%s "
                                           f"WHERE id=%s AND {label_column} <=> %s AND industry_code IS NULL",
                                           pending)
                        stats["updated"] += cursor.rowcount
                        connection.commit()
                    except Exception:
                        connection.rollback()
                        raise
                last_id = rows[-1][0]
                if stats["total"] % 10000 == 0:
                    print(f"{kind.upper()}: đã đọc {stats['total']:,}", flush=True)
        report[kind] = stats
    return report


def save_report(report, path, mode):
    """Ghi JSON thống kê, không chứa nội dung CV/JD hay mật khẩu."""
    for stats in report.values():
        stats["pending_labels"] = dict(stats["pending_labels"].most_common())
    document = {"mode": mode, "note": "groups là kết quả phân nhóm dự kiến; MySQL giữ nguyên mã đã có.",
                "industry_names": {key: value["name"] for key, value in INDUSTRIES.items()},
                "datasets": report}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    for kind, stats in report.items():
        print(f"{kind.upper()}: {json.dumps(dict(stats['groups']), ensure_ascii=False)}")
        print(f"  Bỏ qua: {stats['skipped']}; giữ mã đã có: {stats['preserved']}; đã cập nhật DB: {stats['updated']}")
    print(f"Báo cáo: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("files", "mysql"), default="files")
    parser.add_argument("--apply", action="store_true", help="Thêm cột/index và điền mã vào MySQL")
    parser.add_argument("--report", type=Path)
    add_connection_args(parser)
    args = parser.parse_args()
    if args.apply and args.source != "mysql":
        parser.error("--apply chỉ dùng với --source mysql")
    connection = None
    try:
        if args.source == "files":
            report = scan_files()
        else:
            connection = mysql.connector.connect(**connection_config(args))
            columns = inspect_columns(connection)
            if args.apply:
                migrate_schema(connection, columns)
            report = scan_mysql(connection, columns, apply=args.apply)
        mode = f"{args.source}-{'apply' if args.apply else 'preview'}"
        save_report(report, args.report or DATA / "reports" / f"industries-{mode}.json", mode)
    except mysql.connector.Error as error:
        print(f"Lỗi MySQL ({error.errno}). Kiểm tra kết nối và chạy schema.sql nếu chưa có bảng.", file=sys.stderr)
        print("Cột/index và các đợt đã commit vẫn được giữ; có thể chạy lại cùng lệnh.", file=sys.stderr)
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
