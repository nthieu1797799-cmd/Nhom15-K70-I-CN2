-- GÁN MÃ CHO 9 NHÓM JD CÒN LẠI TRONG DANH MỤC HIỆN TẠI (KHÔNG GỒM CNTT).
-- Chạy toàn bộ file bằng MySQL Workbench trên database coreach_ai.
-- Chỉ sửa sample_jds.industry_code khi đang NULL; giữ nguyên industry và các mã đã có.
-- Danh sách IN lấy từ nhãn trong file JD và quy tắc industries.json tại thời điểm tạo file.
-- Đây là chuẩn hóa NHÃN NGUỒN, chưa xác minh nội dung từng JD.
-- Nhãn nhiều nhóm/không rõ, other và các nhóm mới ngoài danh mục được giữ nguyên.
-- Chạy lại không ghi đè mã đã có. Không tắt chế độ Safe Updates của phiên.
-- Với AUTO-COMMIT ON, mỗi UPDATE được lưu ngay; OFF thì cần COMMIT để lưu.
-- Mỗi kết quả so_dong_vua_gan là số dòng thực tế vừa sửa; bằng 0 có thể do đã gán trước đó.

USE coreach_ai;
SET NAMES utf8mb4;

-- 1. Kinh doanh – Bán hàng → sales (10 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'sales'
WHERE industry_code IS NULL
  AND industry IN (
    'Bán hàng',
    'Bán hàng - Kinh doanh',
    'Bán hàng - Kinh doanh / Bán sỉ - Bán lẻ - Quản lý cửa hàng',
    'Bán hàng / Kinh doanh',
    'Bán hàng / Kinh doanh , Bán lẻ / Bán sỉ',
    'Bán lẻ / Bán sỉ',
    'Bán sỉ - Bán lẻ - Quản lý cửa hàng',
    'Bán sỉ - Bán lẻ - Quản lý cửa hàng / Bán hàng - Kinh doanh',
    'Nhân viên kinh doanh',
    'Phát triển thị trường'
);
SELECT 'sales' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 2. Marketing – Truyền thông → marketing (14 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'marketing'
WHERE industry_code IS NULL
  AND industry IN (
    'Marketing',
    'Marketing - PR',
    'Marketing / Thông tin - Truyền thông - Quảng cáo',
    'Marketing / Thông tin - Truyền thông - Quảng cáo / Truyền hình - Báo chí - Biên tập',
    'Marketing / Truyền hình - Báo chí - Biên tập / Thông tin - Truyền thông - Quảng cáo',
    'Marketing/PR/Quảng cáo, Marketing, Digital Marketing',
    'Thông tin - Truyền thông - Quảng cáo',
    'Thông tin - Truyền thông - Quảng cáo / Marketing',
    'Thông tin - Truyền thông - Quảng cáo / Marketing / Truyền hình - Báo chí - Biên tập',
    'Thông tin - Truyền thông - Quảng cáo / Truyền hình - Báo chí - Biên tập',
    'Thông tin - Truyền thông - Quảng cáo / Truyền hình - Báo chí - Biên tập / Marketing',
    'Tiếp thị - Quảng cáo',
    'Truyền hình - Báo chí - Biên tập',
    'Truyền hình - Báo chí - Biên tập / Marketing / Thông tin - Truyền thông - Quảng cáo'
);
SELECT 'marketing' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 3. Kế toán – Tài chính – Ngân hàng → finance (35 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'finance'
WHERE industry_code IS NULL
  AND industry IN (
    'Banking',
    'Kiểm toán',
    'Kiểm toán / Kế toán',
    'Kiểm toán / Kế toán / Tài chính - Đầu tư - Chứng Khoán',
    'Kế toán',
    'Kế toán - Kiểm toán',
    'Kế toán / Kiểm toán',
    'Kế toán / Kiểm toán , Ngân hàng / Chứng khoán , Tài chính / Đầu tư',
    'Kế toán / Kiểm toán , Tài chính / Đầu tư',
    'Kế toán / Kiểm toán / Ngân hàng',
    'Kế toán / Kiểm toán / Tài chính - Đầu tư - Chứng Khoán',
    'Kế toán / Ngân hàng',
    'Kế toán / Ngân hàng / Kiểm toán',
    'Kế toán / Ngân hàng / Tài chính - Đầu tư - Chứng Khoán',
    'Kế toán / Tài chính - Đầu tư - Chứng Khoán',
    'Kế toán / Tài chính - Đầu tư - Chứng Khoán / Kiểm toán',
    'Kế toán / Tài chính - Đầu tư - Chứng Khoán / Ngân hàng',
    'Kế toán, Kiểm toán',
    'Kế toán, Tài chính / Kế toán',
    'Kế toán, Tài chính / Kế toán, Kiểm toán',
    'Kế toán, Tài chính / Kế toán, Ngân hàng/ Tài Chính',
    'Kế toán, Tài chính / Kế toán, Ngân hàng/ Tài Chính, Kiểm toán',
    'Kế toán/Kiểm toán/Thuế, Kế toán, Kế toán nội bộ',
    'Ngân hàng',
    'Ngân hàng / Tài chính - Đầu tư - Chứng Khoán',
    'Ngân hàng / Tài chính - Đầu tư - Chứng Khoán / Kế toán',
    'Ngân hàng/ Tài Chính',
    'Tài chính - Đầu tư - Chứng Khoán',
    'Tài chính - Đầu tư - Chứng Khoán / Kiểm toán / Kế toán',
    'Tài chính - Đầu tư - Chứng Khoán / Kế toán',
    'Tài chính - Đầu tư - Chứng Khoán / Kế toán / Kiểm toán',
    'Tài chính - Đầu tư - Chứng Khoán / Ngân hàng',
    'Tài chính / Kế toán',
    'Đầu tư',
    'Đầu tư, Kế toán, Ngân hàng/ Tài Chính, Kiểm toán'
);
SELECT 'finance' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 4. Nhân sự – Hành chính → hr_admin (11 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'hr_admin'
WHERE industry_code IS NULL
  AND industry IN (
    'Hành chính - Thư ký',
    'Hành chính - Thư ký / Nhân sự',
    'Hành chính - Văn phòng',
    'Hành chính - Văn phòng, Nhân sự',
    'Nhân sự',
    'Nhân sự / Hành chính - Thư ký',
    'Thư ký',
    'Thư ký - Trợ lý',
    'Thư ký - Trợ lý, Hành chính - Văn phòng, Nhân sự',
    'Thư ký / Hành chánh',
    'Thư ký / Hành chánh , Nhân sự'
);
SELECT 'hr_admin' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 5. Giáo dục – Đào tạo → education (2 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'education'
WHERE industry_code IS NULL
  AND industry IN (
    'Giáo dục - Đào tạo',
    'Giáo dục / Đào tạo'
);
SELECT 'education' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 6. Y tế – Chăm sóc sức khỏe → healthcare (6 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'healthcare'
WHERE industry_code IS NULL
  AND industry IN (
    'Chăm sóc sức khỏe / Y tế',
    'Dược phẩm',
    'Dược phẩm / Y tế - Chăm sóc sức khỏe',
    'Y tế - Chăm sóc sức khỏe',
    'Y tế - Chăm sóc sức khỏe / Dược phẩm',
    'Y tế - Dược'
);
SELECT 'healthcare' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 7. Kỹ thuật – Cơ khí → engineering (59 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'engineering'
WHERE industry_code IS NULL
  AND industry IN (
    'Bảo trì / Sửa chữa',
    'Cơ khí - Chế tạo',
    'Cơ khí - Ô tô - Tự động hóa',
    'Cơ khí - Ô tô - Tự động hóa / Khoa học - Kỹ thuật',
    'Cơ khí - Ô tô - Tự động hóa / Khoa học - Kỹ thuật / Vận hành - Bảo trì - Bảo dưỡng',
    'Cơ khí - Ô tô - Tự động hóa / Khoa học - Kỹ thuật / Điện - Điện tử - Điện lạnh',
    'Cơ khí - Ô tô - Tự động hóa / Vận hành - Bảo trì - Bảo dưỡng',
    'Cơ khí - Ô tô - Tự động hóa / Vận hành - Bảo trì - Bảo dưỡng / Khoa học - Kỹ thuật',
    'Cơ khí - Ô tô - Tự động hóa / Vận hành - Bảo trì - Bảo dưỡng / Điện - Điện tử - Điện lạnh',
    'Cơ khí - Ô tô - Tự động hóa / Điện - Điện tử - Điện lạnh',
    'Cơ khí - Ô tô - Tự động hóa / Điện - Điện tử - Điện lạnh / Khoa học - Kỹ thuật',
    'Cơ khí - Ô tô - Tự động hóa / Điện - Điện tử - Điện lạnh / Vận hành - Bảo trì - Bảo dưỡng',
    'Cơ khí chế tạo / Điện / Điện tử / Tự động hóa',
    'Khoa học - Kỹ thuật',
    'Khoa học - Kỹ thuật / Cơ khí - Ô tô - Tự động hóa',
    'Khoa học - Kỹ thuật / Cơ khí - Ô tô - Tự động hóa / Vận hành - Bảo trì - Bảo dưỡng',
    'Khoa học - Kỹ thuật / Cơ khí - Ô tô - Tự động hóa / Điện - Điện tử - Điện lạnh',
    'Khoa học - Kỹ thuật / Vận hành - Bảo trì - Bảo dưỡng',
    'Khoa học - Kỹ thuật / Vận hành - Bảo trì - Bảo dưỡng / Điện - Điện tử - Điện lạnh',
    'Khoa học - Kỹ thuật / Điện - Điện tử - Điện lạnh',
    'Khoa học - Kỹ thuật / Điện - Điện tử - Điện lạnh / Cơ khí - Ô tô - Tự động hóa',
    'Khoa học - Kỹ thuật / Điện - Điện tử - Điện lạnh / Vận hành - Bảo trì - Bảo dưỡng',
    'Kỹ thuật',
    'Kỹ thuật ứng dụng',
    'Kỹ thuật ứng dụng / Cơ khí',
    'Kỹ thuật ứng dụng / Cơ khí , Bảo trì / Sửa chữa',
    'Kỹ thuật ứng dụng / Cơ khí , Ô tô',
    'Kỹ thuật ứng dụng / Cơ khí , Ô tô , Bảo trì / Sửa chữa',
    'Kỹ thuật ứng dụng / Cơ khí , Điện / Điện tử',
    'Kỹ thuật ứng dụng / Cơ khí , Điện / Điện tử , Bảo trì / Sửa chữa',
    'Viễn Thông , Điện / Điện tử',
    'Vận hành - Bảo trì - Bảo dưỡng',
    'Vận hành - Bảo trì - Bảo dưỡng / Cơ khí - Ô tô - Tự động hóa',
    'Vận hành - Bảo trì - Bảo dưỡng / Cơ khí - Ô tô - Tự động hóa / Khoa học - Kỹ thuật',
    'Vận hành - Bảo trì - Bảo dưỡng / Cơ khí - Ô tô - Tự động hóa / Điện - Điện tử - Điện lạnh',
    'Vận hành - Bảo trì - Bảo dưỡng / Khoa học - Kỹ thuật',
    'Vận hành - Bảo trì - Bảo dưỡng / Khoa học - Kỹ thuật / Cơ khí - Ô tô - Tự động hóa',
    'Vận hành - Bảo trì - Bảo dưỡng / Khoa học - Kỹ thuật / Điện - Điện tử - Điện lạnh',
    'Vận hành - Bảo trì - Bảo dưỡng / Điện - Điện tử - Điện lạnh',
    'Vận hành - Bảo trì - Bảo dưỡng / Điện - Điện tử - Điện lạnh / Cơ khí - Ô tô - Tự động hóa',
    'Vận hành - Bảo trì - Bảo dưỡng / Điện - Điện tử - Điện lạnh / Khoa học - Kỹ thuật',
    'Ô tô',
    'Điện - Điện tử - Điện lạnh',
    'Điện - Điện tử - Điện lạnh / Cơ khí - Ô tô - Tự động hóa',
    'Điện - Điện tử - Điện lạnh / Cơ khí - Ô tô - Tự động hóa / Khoa học - Kỹ thuật',
    'Điện - Điện tử - Điện lạnh / Cơ khí - Ô tô - Tự động hóa / Vận hành - Bảo trì - Bảo dưỡng',
    'Điện - Điện tử - Điện lạnh / Khoa học - Kỹ thuật',
    'Điện - Điện tử - Điện lạnh / Khoa học - Kỹ thuật / Cơ khí - Ô tô - Tự động hóa',
    'Điện - Điện tử - Điện lạnh / Khoa học - Kỹ thuật / Vận hành - Bảo trì - Bảo dưỡng',
    'Điện - Điện tử - Điện lạnh / Vận hành - Bảo trì - Bảo dưỡng',
    'Điện - Điện tử - Điện lạnh / Vận hành - Bảo trì - Bảo dưỡng / Cơ khí - Ô tô - Tự động hóa',
    'Điện - Điện tử - Điện lạnh / Vận hành - Bảo trì - Bảo dưỡng / Khoa học - Kỹ thuật',
    'Điện - Điện tử - Điện lạnh, Bảo trì / Sửa chữa',
    'Điện - Điện tử - Điện lạnh, Cơ khí chế tạo / Điện / Điện tử / Tự động hóa',
    'Điện / Điện tử',
    'Điện / Điện tử , Bảo trì / Sửa chữa',
    'Điện / Điện tử , Ô tô , Bảo trì / Sửa chữa',
    'Điện tử viễn thông',
    'Điện/Điện tử/Viễn thông'
);
SELECT 'engineering' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 8. Xây dựng – Kiến trúc → construction (10 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'construction'
WHERE industry_code IS NULL
  AND industry IN (
    'Kiến trúc',
    'Kiến trúc - Thiết kế nội ngoại thất',
    'Kiến trúc - Thiết kế nội ngoại thất / Xây dựng',
    'Kiến trúc - Thiết kế nội thất',
    'Kiến trúc - Thiết kế nội thất, Xây dựng, Kiến trúc / Xây dựng',
    'Kiến trúc, Xây dựng',
    'Xây dựng',
    'Xây dựng , Kiến trúc',
    'Xây dựng / Kiến trúc - Thiết kế nội ngoại thất',
    'Xây dựng, Kiến trúc / Xây dựng'
);
SELECT 'construction' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- 9. Thiết kế – Sáng tạo → design (7 nhãn nguồn).
UPDATE sample_jds
SET industry_code = 'design'
WHERE industry_code IS NULL
  AND industry IN (
    'Thiết kế - Mỹ thuật',
    'Thiết kế - Sáng tạo nghệ thuật',
    'Thiết kế đồ họa',
    'Thiết kế đồ họa - Web',
    'Thiết kế, 3D Modeler, Thiết kế Đồ hoạ/Giao diện/Trải nghiệm',
    'Thiết kế, Thiết kế Đồ hoạ/Giao diện/Trải nghiệm, Thiết kế đồ họa (Graphic Design)',
    'Thiết kế, Thiết kế đồ họa (Graphic Design), Thiết kế Đồ hoạ/Giao diện/Trải nghiệm, Software Design'
);
SELECT 'design' AS nhom, ROW_COUNT() AS so_dong_vua_gan;

-- THỐNG KÊ SAU KHI CHẠY (toàn bộ bảng JD).
SELECT COALESCE(industry_code, 'chua_gan') AS nhom, COUNT(*) AS so_luong
FROM sample_jds GROUP BY industry_code ORDER BY so_luong DESC;

-- Các nhãn vẫn cần xem xét; không tự ép vào một nhóm.
SELECT industry, COUNT(*) AS so_dong_chua_gan
FROM sample_jds WHERE industry_code IS NULL
GROUP BY industry ORDER BY so_dong_chua_gan DESC, industry;
