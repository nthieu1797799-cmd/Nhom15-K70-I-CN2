import pandas as pd
from sqlalchemy import create_engine

csv_path = r"C:\Users\Administrator\Downloads\archive\Resume.csv"

df = pd.read_csv(csv_path, usecols=["ID", "Resume_str", "Category"])
df.columns = ["id", "resume_text", "category"]
df = df.dropna().drop_duplicates(subset="id")
print("Số CV đọc được:", len(df))

# XAMPP mặc định: user root, không mật khẩu, cổng 3306
engine = create_engine("mysql+pymysql://root:@localhost:3306/cv_db?charset=utf8mb4")

df.to_sql("resumes", engine, if_exists="append", index=False, chunksize=200)
print("Đã nạp xong!")
