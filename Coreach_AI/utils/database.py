import json
import os


def save_analysis(cv_text, jd_text, job_position, company, result):
    password = os.getenv("COREACH_DB_PASSWORD")
    user = os.getenv("COREACH_DB_USER")
    if not user or password is None:
        return False

    import mysql.connector

    try:
        _insert_analysis(mysql.connector, user, password, cv_text, jd_text,
                         job_position, company, result)
    except mysql.connector.Error as error:
        raise RuntimeError(f"MySQL error {error.errno}") from error
    return True


def _insert_analysis(connector, user, password, cv_text, jd_text, job_position, company, result):
    with connector.connect(
        host="127.0.0.1",
        port=3306,
        user=user,
        password=password,
        database="coreach_ai",
        charset="utf8mb4",
        connection_timeout=5,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO cv_analyses
                    (cv_text, jd_text, job_position, company, overall_score, criteria)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    cv_text, jd_text, job_position, company, result["overall_score"],
                    json.dumps(result["criteria"], ensure_ascii=False),
                ),
            )
        connection.commit()
