# FLEXO DOT MASTER – QA CHECKER 1.0

## Mục đích
Ứng dụng Streamlit độc lập để đối chiếu TIFF CMYK gốc và TIFF sau xử lý trước RIP.
Ứng dụng chỉ đọc và thống kê, không chỉnh sửa ảnh.

## Kiểm tra
- CMYK 4 kênh, 8-bit/kênh.
- Pixel = 0 tách riêng khỏi pixel tram dương dưới ngưỡng.
- Thống kê pixel 1..(ngưỡng-1), mặc định ngưỡng 3% ≈ 8/255.
- Pixel tăng/giảm/thay đổi theo từng kênh CMYK.
- Kích thước, bit depth, photometric, compression, resolution, số trang.
- Xuất báo cáo CSV.

## Cài đặt
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Quy trình
1. Tải TIFF CMYK gốc.
2. Tải TIFF CMYK sau xử lý.
3. Chọn ngưỡng tram và chạy kiểm tra.
4. Đọc bảng theo từng kênh; tải CSV để lưu hồ sơ QA.

Lưu ý: công cụ không tự phán đoán recipe màu theo từng vật thể. Để xác nhận recipe đúng cần có mặt nạ vùng/recipe được duyệt.
