# FLEXO DOT MASTER V3.0.2.7 – PROCESS ENGINE

Đây là ứng dụng **xử lý dữ liệu ảnh TIFF CMYK thực tế**, không phải công cụ so sánh hai file.

## Chức năng
1. Đọc TIFF CMYK Separated 8-bit (ưu tiên) và ảnh raster/PDF để REVIEW.
2. Phân tích recipe CMYK theo vùng.
3. Nâng tram dương dưới ngưỡng lên ngưỡng tối thiểu trên các kênh thuộc recipe đã nhận diện.
4. Xử lý vùng trắng nội bộ theo cơ chế hỗ trợ mực lân cận; vùng không đủ bằng chứng chuyển REVIEW.
5. Lá xanh: recipe C+Y, khóa M=0 trên vùng nhận diện; K được giới hạn theo thông số.
6. Tram rải rác: mặc định chỉ REVIEW, không tự xóa.
7. Đen: mặc định bảo toàn công thức CMYK gốc. Chỉ tái tạo khi người vận hành chủ động bật, khi đó công thức là K+C, M=0, Y=0.
8. Xuất TIFF CMYK và gói ZIP gồm TIFF, mask neon, báo cáo CSV.

## Cài đặt và chạy
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Quy trình chạy dữ liệu
- Tải TIFF gốc.
- Điều chỉnh ngưỡng tram (mặc định 3%).
- Nhấn **PHÂN TÍCH CMYK** để chạy engine xử lý.
- Kiểm tra các mask neon, vùng trắng REVIEW, vùng tram rải rác.
- Chỉ sau khi duyệt, tải TIFF CMYK đã xử lý.

## Các thay đổi an toàn so với V3.0.2.6
- Tram rải rác chuyển về mặc định REVIEW-only; không tự xóa.
- Công thức đen gốc được giữ nguyên mặc định; bỏ hành vi tự ghi đè đen thành K+M/C.
- Tùy chọn tái tạo đen nếu bật chỉ dùng K+C, M=0, Y=0.
- Lá xanh vẫn theo C+Y, M=0; không tự nâng K trên toàn vùng lá.

## Giới hạn
Recipe map vẫn là nhận diện tự động theo vùng; các vùng không chắc chắn cần người vận hành duyệt. QA trong app là sàng lọc kỹ thuật, không thay thế proof/RIP test và duyệt bản in.
