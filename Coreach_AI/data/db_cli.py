"""Cấu hình MySQL dùng chung cho các script Terminal, độc lập với Streamlit."""
from getpass import getpass
import os
from pathlib import Path
import tomllib

from dotenv import load_dotenv


def add_connection_args(parser):
    """Thêm tùy chọn kết nối; mật khẩu chỉ nhập ẩn hoặc đọc từ cấu hình."""
    for key in ("host", "user", "database"):
        parser.add_argument(f"--{key}")
    parser.add_argument("--port", type=int)


def connection_config(args):
    """Ưu tiên: tham số lệnh > biến môi trường > .env > secrets > mặc định."""
    app = Path(__file__).resolve().parents[1]
    load_dotenv(app / ".env")
    config = {}
    secrets = app.parent / ".streamlit" / "secrets.toml"
    if secrets.exists():
        with secrets.open("rb") as file:
            config = tomllib.load(file).get("mysql", {})
    for key, default in (("host", "127.0.0.1"), ("port", 3306), ("user", "root"),
                         ("database", "coreach_ai"), ("password", None)):
        value = os.getenv(f"MYSQL_{key.upper()}", os.getenv(f"COREACH_DB_{key.upper()}"))
        if value is not None:
            config[key] = value
        config.setdefault(key, default)
        if getattr(args, key, None) is not None:
            config[key] = getattr(args, key)
    if config["password"] is None:
        config["password"] = getpass("Mật khẩu MySQL (không hiển thị khi gõ): ")
    config["port"] = int(config["port"])
    config.update(charset="utf8mb4", connection_timeout=10, autocommit=False)
    return config
