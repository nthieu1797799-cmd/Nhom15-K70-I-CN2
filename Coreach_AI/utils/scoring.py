POINTS = {"matched": 1, "partial": 0.5, "missing": 0}


def calculate_score(criteria):
    if not criteria:
        return 0.0
    return round(100 * sum(POINTS[row["status"]] for row in criteria) / len(criteria), 1)
