"""Kiểm kê TOÀN BỘ nhãn nguồn CV/JD, không kết nối MySQL và không gán industry_code.

Các nhóm bên dưới chỉ dùng trình bày báo cáo. Số dòng là số dòng có nhắc đến
ít nhất một nhãn đại diện của nhóm, có thể trùng giữa nhóm; không phải nhãn chuẩn.
"""
from collections import Counter
import csv
import json
from pathlib import Path
import unicodedata

DATA = Path(__file__).resolve().parent

# (Tên nhóm để khảo sát, các thành phần nhãn JD đại diện, nhãn CV tương ứng).
# Chỉ so khớp chính xác thành phần nhãn, không suy diễn nội dung công việc.
GROUPS = [
    ("CNTT: phần mềm, hạ tầng, dữ liệu, AI, bảo mật", ["công nghệ thông tin", "it phần mềm", "it phần cứng - mạng", "cntt - phần mềm", "cntt- phần mềm", "software engineering", "software testing", "it infrastructure and operations", "data science", "artificial intelligence (ai)", "information security", "it management", "game development", "it"], ["INFORMATION-TECHNOLOGY"]),
    ("Kinh doanh – Bán hàng – Phát triển thị trường", ["bán hàng - kinh doanh", "bán hàng", "kinh doanh", "nhân viên kinh doanh", "phát triển thị trường", "business development", "sales"], ["SALES", "BUSINESS-DEVELOPMENT"]),
    ("Bán lẻ – Bán sỉ – Quản lý cửa hàng", ["bán sỉ - bán lẻ - quản lý cửa hàng", "bán lẻ", "bán sỉ", "retail and wholesale", "quản lý bán lẻ"], []),
    ("Thương mại điện tử", ["thương mại điện tử", "e-commerce", "bán lẻ điện tử"], []),
    ("Chăm sóc khách hàng – Dịch vụ khách hàng", ["chăm sóc khách hàng", "dịch vụ khách hàng", "tư vấn dịch vụ khách hàng", "chăm sóc khách hàng (customer service)", "giao dịch khách hàng"], []),
    ("Marketing – Quảng cáo – Quan hệ công chúng", ["marketing", "marketing - pr", "pr", "quảng cáo", "tiếp thị", "tiếp thị - quảng cáo", "digital marketing", "search engine marketing", "market research and analysis"], ["PUBLIC-RELATIONS"]),
    ("Truyền thông – Báo chí – Xuất bản – In ấn", ["thông tin - truyền thông - quảng cáo", "truyền hình - báo chí - biên tập", "truyền thông", "báo chí", "xuất bản - in ấn", "xuất bản", "in ấn - xuất bản", "truyền thông đa phương tiện", "online media"], ["DIGITAL-MEDIA"]),
    ("Thiết kế – Mỹ thuật – Nghệ thuật", ["thiết kế - sáng tạo nghệ thuật", "thiết kế - mỹ thuật", "thiết kế", "thiết kế đồ họa (graphic design)", "thiết kế đồ hoạ", "thiết kế đồ họa", "nghệ thuật", "mỹ thuật", "thiết kế đồ họa - web", "software design"], ["DESIGNER", "ARTS"]),
    ("Giải trí – Điện ảnh – Hoạt hình – Sự kiện", ["giải trí", "phim và truyền hình", "nghệ thuật - điện ảnh", "tổ chức sự kiện - quà tặng", "hoạt hình", "animation design", "vui chơi"], []),
    ("Kế toán – Kiểm toán – Thuế", ["kế toán", "kiểm toán", "kế toán - kiểm toán", "thuế", "kế toán nội bộ"], ["ACCOUNTANT"]),
    ("Tài chính – Đầu tư – Chứng khoán", ["tài chính - đầu tư - chứng khoán", "tài chính", "đầu tư", "chứng khoán", "chứng khoán - vàng", "quản lý đầu tư", "quản trị rủi ro"], ["FINANCE"]),
    ("Ngân hàng – Tín dụng", ["ngân hàng", "banking", "tài chính - ngân hàng", "tài chính ngân hàng", "ngân hàng - tài chính", "quy trình tín dụng số"], ["BANKING"]),
    ("Bảo hiểm", ["bảo hiểm", "tư vấn bảo hiểm"], []),
    ("Nhân sự – Tuyển dụng", ["nhân sự", "staffing and recruiting"], ["HR"]),
    ("Hành chính – Văn phòng – Thư ký – Trợ lý", ["hành chính - thư ký", "hành chính - văn phòng", "thư ký - trợ lý", "thư ký", "hành chánh", "hành chính", "trợ lý", "văn phòng"], []),
    ("Giáo dục – Đào tạo – Thư viện", ["giáo dục - đào tạo", "giáo dục", "đào tạo", "thư viện", "edtech"], ["TEACHER"]),
    ("Biên dịch – Phiên dịch – Ngoại ngữ", ["biên phiên dịch", "thông dịch viên", "phiên dịch", "biên dịch", "ngoại ngữ", "tiếng nhật", "it comtor"], []),
    ("Y tế – Chăm sóc sức khỏe", ["y tế - chăm sóc sức khỏe", "y tế", "chăm sóc sức khỏe", "y tế - dược", "sức khỏe"], ["HEALTHCARE"]),
    ("Dược phẩm", ["dược phẩm", "dược", "y tế - dược"], []),
    ("Thể dục – Thể thao – Fitness", ["thể dục", "thể thao", "thể lực"], ["FITNESS"]),
    ("Làm đẹp – Spa – Mỹ phẩm", ["làm đẹp", "spa", "thẩm mỹ", "chăm sóc cá nhân", "mỹ phẩm - trang sức", "hóa mỹ phẩm"], []),
    ("Cơ khí – Ô tô – Tự động hóa", ["cơ khí - ô tô - tự động hóa", "cơ khí", "cơ khí - chế tạo", "cơ khí chế tạo", "ô tô", "ô tô - xe máy", "tự động hóa"], ["AUTOMOBILE"]),
    ("Điện – Điện tử – Điện lạnh – Viễn thông", ["điện - điện tử - điện lạnh", "điện", "điện tử", "điện lạnh", "nhiệt lạnh", "điện công nghiệp", "viễn thông", "điện tử viễn thông", "bưu chính viễn thông"], []),
    ("Khoa học – Kỹ thuật chung", ["khoa học - kỹ thuật", "kỹ thuật", "kỹ thuật ứng dụng", "khoa học", "công nghệ cao", "kỹ thuật công nghiệp"], ["ENGINEERING"]),
    ("Sản xuất – Lắp ráp – Chế biến", ["sản xuất - lắp ráp - chế biến", "sản xuất", "vận hành sản xuất", "manufacturing and engineering", "công nghiệp"], []),
    ("Vận hành – Bảo trì – Bảo dưỡng", ["vận hành - bảo trì - bảo dưỡng", "bảo trì", "sửa chữa", "vận hành và bảo trì"], []),
    ("Quản lý chất lượng – QA/QC – Thẩm định", ["quản lý tiêu chuẩn và chất lượng", "qa-qc", "thẩm định", "giám định", "quản lý chất lượng (qa/qc)", "quản lý chất lượng (qa/ qc)", "quản lý chất lượng", "process quality assurance (pqa)"], []),
    ("Xây dựng – Kiến trúc – Nội ngoại thất", ["xây dựng", "kiến trúc - thiết kế nội ngoại thất", "kiến trúc - thiết kế nội thất", "kiến trúc", "nội thất", "ngoại thất", "nội ngoại thất", "cầu đường", "thủy lợi", "bim engineer"], ["CONSTRUCTION"]),
    ("Bất động sản", ["bất động sản", "chuyên môn bất động sản"], []),
    ("Vận tải – Lái xe – Giao nhận – Logistics", ["vận tải - lái xe - giao nhận", "vận chuyển", "giao nhận", "giao thông", "vận tải - lái xe", "tài xế", "vận tải", "logistics", "tư vấn logistics"], []),
    ("Thu mua – Kho vận – Chuỗi cung ứng", ["thu mua - kho vận - chuỗi cung ứng", "kho bãi", "thu mua", "mua hàng", "vật tư", "kho", "kho vận"], []),
    ("Xuất nhập khẩu – Ngoại thương", ["xuất nhập khẩu", "xuất - nhập khẩu", "ngoại thương"], []),
    ("Khách sạn – Nhà hàng – Du lịch – Nấu ăn", ["khách sạn - nhà hàng - du lịch", "khách sạn - nhà hàng", "khách sạn", "nhà hàng", "du lịch", "nhà hàng khách sạn", "dịch vụ ăn uống", "nấu ăn", "pha chế", "quản lý nhà hàng"], ["CHEF"]),
    ("Thực phẩm – Đồ uống – Dinh dưỡng", ["thực phẩm - đồ uống", "công nghệ thực phẩm - dinh dưỡng", "thực phẩm", "thực phẩm & đồ uống", "công nghệ thực phẩm", "dinh dưỡng"], []),
    ("Dệt may – Da giày – Thời trang", ["dệt may - da giày - thời trang", "dệt may - da giày", "dệt may", "da giày", "thời trang"], ["APPAREL"]),
    ("Nông – Lâm – Ngư nghiệp – Chăn nuôi – Thú y", ["nông - lâm - ngư nghiệp", "nông nghiệp", "lâm nghiệp", "thuỷ hải sản", "thủy sản", "hải sản", "chăn nuôi - thú y"], ["AGRICULTURE"]),
    ("Luật – Pháp lý – Tuân thủ", ["luật - pháp lý - tuân thủ", "pháp luật", "pháp lý", "luật"], ["ADVOCATE"]),
    ("Môi trường – Xử lý chất thải", ["môi trường - xử lý chất thải", "môi trường", "xử lý chất thải"], []),
    ("Hóa học – Hóa chất – Sinh học", ["hóa học - hóa sinh", "hóa học - sinh học", "hóa học", "hóa chất", "sinh học", "sinh hóa", "dầu khí - hóa chất"], []),
    ("Năng lượng – Dầu khí – Khoáng sản – Địa chất", ["khai thác năng lượng - khoáng sản - địa chất", "dầu khí", "khoáng sản", "địa chất", "trắc địa", "dầu khí - hóa chất"], []),
    ("An ninh – Bảo vệ – An toàn lao động", ["an ninh - bảo vệ", "an ninh", "bảo vệ", "vệ sỹ", "an toàn lao động"], []),
    ("Hàng không", ["hàng không"], ["AVIATION"]),
    ("Hàng hải", ["hàng hải"], []),
    ("Đồ gỗ – Thủ công mỹ nghệ", ["đồ gỗ", "thủ công mỹ nghệ"], []),
    ("Phi chính phủ – Phi lợi nhuận – Khu vực công", ["phi chính phủ", "phi lợi nhuận", "phi chính phủ - phi lợi nhuận", "công chức - viên chức"], []),
]


def key(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().strip(" []'\"").split())


def components(label):
    """Tách dấu , / ; | ngoài ngoặc tròn; không tách dấu gạch trong tên nhóm."""
    result, current, depth = [], [], 0
    for char in label:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char in ",/;|" and not depth:
            if key("".join(current)):
                result.append(key("".join(current)))
            current = []
        else:
            current.append(char)
    if key("".join(current)):
        result.append(key("".join(current)))
    return set(result)


def main():
    import pyarrow.parquet as pq
    raw = Counter()
    with pq.ParquetFile(DATA / "raw" / "tinix_jds.parquet") as file:
        expected_jds = file.metadata.num_rows
        for batch in file.iter_batches(columns=["job_industry"]):
            raw.update(label or "" for label in batch.column(0).to_pylist())
    csv.field_size_limit(2**30)
    with (DATA / "raw" / "Resume.csv").open(encoding="utf-8-sig", newline="") as file:
        cvs = Counter(row["Category"] for row in csv.DictReader(file))
    parts = {label: components(label) for label in raw}
    tags = Counter()
    for label, count in raw.items():
        tags.update({tag: count for tag in parts[label]})
    groups = []
    for name, terms, cv_labels in GROUPS:
        terms = {key(term) for term in terms}
        evidence = [(label, n) for label, n in raw.items() if parts[label] & terms]
        groups.append({"group": name, "jd_mentions": sum(n for _, n in evidence),
                       "cv_rows": sum(cvs[label] for label in cv_labels),
                       "matched_jd_terms": {t: tags[t] for t in sorted(terms) if tags[t]},
                       "cv_labels": {label: cvs[label] for label in cv_labels if cvs[label]},
                       "example_jd_labels": sorted(evidence, key=lambda x: -x[1])[:3]})
    stats = {"jd_rows": sum(raw.values()), "cv_rows": sum(cvs.values()),
             "jd_raw_labels": len(raw), "cv_raw_labels": len(cvs),
             "jd_normalized_full_labels": len({key(label) for label in raw}),
             "jd_label_components": len(tags), "presentation_groups": len(groups),
             "jd_rows_with_label_over_255_chars": sum(n for label, n in raw.items() if len(label) > 255),
             "jd_distinct_labels_over_255_chars": sum(len(label) > 255 for label in raw),
             "jd_unspecified_rows": raw["Chưa xác định"]}
    # Đối chiếu tổng và ví dụ tách nhãn; kiểm tra mỗi dòng không được đếm lặp trong một nhóm.
    assert sum(raw.values()) == expected_jds
    assert components("Kế toán / Kiểm toán") == {"kế toán", "kiểm toán"}
    assert components("Quản lý chất lượng (QA/QC)") == {"quản lý chất lượng (qa/qc)"}
    assert all(0 < group["jd_mentions"] <= expected_jds for group in groups)
    assert sum(group["cv_rows"] for group in groups) + cvs["CONSULTANT"] + cvs["BPO"] == sum(cvs.values())
    folder = DATA / "reports"
    folder.mkdir(exist_ok=True)
    note = ("Quét toàn bộ nhãn trên file nguồn, gồm cả dòng thiếu nội dung. Không đọc MySQL hiện tại. "
            "Nhóm trong báo cáo là cách gom để khảo sát, không phải nhãn đã xác minh từ nội dung JD. "
            "Số JD là số dòng có nhắc đến nhãn đại diện: một JD có thể được đếm trong nhiều nhóm. "
            "Không cộng các nhóm để suy ra tổng JD. CV được đếm theo nhãn category; CV=0 chỉ nghĩa là "
            "không có nhãn CV riêng được đối chiếu ở nhóm đó, không chứng minh nội dung CV không thuộc nhóm. "
            "Không cập nhật industry_code.")
    report = {"note": note, "stats": stats, "groups": groups,
              "cv_labels": dict(cvs.most_common()), "jd_labels": dict(raw.most_common()),
              "jd_components": dict(tags.most_common())}
    (folder / "industry_inventory.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["KIỂM KÊ TOÀN BỘ NHÃN NGÀNH CV VÀ JD", "", note, "",
             json.dumps(stats, ensure_ascii=False, indent=2), "", "NHÓM LĨNH VỰC / CHUYÊN MÔN CÓ BẰNG CHỨNG TRONG NHÃN", "",
             "STT | NHÓM | SỐ JD NHẮC ĐẾN NHÃN ĐẠI DIỆN | SỐ CV"]
    for i, group in enumerate(groups, 1):
        lines.append(f"{i} | {group['group']} | {group['jd_mentions']:,} | {group['cv_rows']:,}")
    lines += ["", "NHỮNG NHÃN KHÔNG ĐỦ ĐỂ XÁC ĐỊNH NGÀNH", "",
              "Quản lý dự án / Quản lý điều hành: là chức năng, có thể ở nhiều lĩnh vực.",
              "Tư vấn, CONSULTANT, BPO: cần đọc nhiệm vụ thực tế, không gán chung một ngành.",
              "Thực tập, mới tốt nghiệp, việc làm cấp cao: cấp bậc, không phải ngành.",
              "Làm bán thời gian, việc làm Tết: hình thức/thời điểm làm việc, không phải ngành.",
              "Lao động phổ thông, dịch vụ, nghề nghiệp khác: nhóm việc quá rộng.",
              "Chưa xác định: thiếu thông tin phân ngành.",
              "Có nhãn chứa địa điểm, kinh nghiệm, thông tin công ty: lỗi dữ liệu nguồn, cần kiểm tra.",
              "Một số nhãn dài quá 255 ký tự bị importer hiện tại cắt khi lưu MySQL; kiểm kê này dùng toàn bộ nhãn gốc.",
              "", "TOÀN BỘ 24 NHÃN CV GỐC", ""]
    lines += [f"{label}: {n:,}" for label, n in cvs.most_common()]
    lines += ["", "Các file kèm theo:",
              "industry_inventory_jd_labels.txt: mọi nhãn JD nguyên gốc và số dòng.",
              "industry_inventory_jd_components.txt: mọi thành phần nhãn sau khi tách; không phải danh mục ngành chuẩn.",
              "industry_inventory.json: số liệu, nhãn đại diện và ví dụ để đối chiếu."]
    (folder / "industry_inventory_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    for name, counts in (("jd_labels", raw), ("jd_components", tags)):
        output = [note, "", "STT | SỐ DÒNG | NHÃN", ""]
        output += [f"{i} | {n} | {label}" for i, (label, n) in enumerate(counts.most_common(), 1)]
        (folder / f"industry_inventory_{name}.txt").write_text("\n".join(output) + "\n", encoding="utf-8-sig")
    print(json.dumps(stats, ensure_ascii=False))
    for group in groups:
        print(group["group"], "| JD:", group["jd_mentions"], "| CV:", group["cv_rows"])
    print("Reports:", folder)


if __name__ == "__main__":
    main()
