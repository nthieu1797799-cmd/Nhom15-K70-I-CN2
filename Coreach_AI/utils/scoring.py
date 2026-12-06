"""Quy đổi trạng thái từng yêu cầu thành điểm phù hợp tổng thể từ 0 đến 100."""
POINTS = {"matched": 1, "partial": 0.5, "missing": 0}


def calculate_score(criteria):
    """Trả điểm phần trăm: matched=1, partial=0.5, missing=0; lấy trung bình, nhân 100 và làm tròn một chữ số."""
    if not criteria:
        return 0.0
    return round(100 * sum(POINTS[row["status"]] for row in criteria) / len(criteria), 1)
