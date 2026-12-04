# FLEXO DOT MASTER

Ứng dụng Streamlit kiểm tra vùng tram thấp, hiển thị cảnh báo Neon và cho phép người vận hành chọn vùng để xóa hoặc nâng lên ngưỡng tram tối thiểu.

## A. Chạy thử trên Windows

Cài Python 3.11 hoặc 3.12. Mở CMD tại thư mục dự án và chạy:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Mở `http://localhost:8501`.

## B. Đưa website lên Internet bằng Streamlit Community Cloud

### 1. Tạo repository GitHub
- Tạo tài khoản GitHub nếu chưa có.
- Tạo repository mới, ví dụ `flexo-dot-master`.
- Tải lên 2 file `app.py` và `requirements.txt` ở thư mục gốc repository.
- Không tải file mẫu khách hàng hoặc file sản xuất lên repository.

### 2. Deploy
- Đăng nhập Streamlit Community Cloud bằng GitHub.
- Chọn tạo app mới (Create app).
- Chọn repository `flexo-dot-master`, branch `main`, file chính `app.py`.
- Chọn Deploy.
- Sau khi deploy, Streamlit cấp URL dạng `https://ten-app.streamlit.app`.
- Có thể chỉnh app URL trong phần cài đặt ứng dụng nếu tên còn khả dụng.

### 3. Chia sẻ
Gửi URL `https://...streamlit.app` cho người cần truy cập. Nếu app để public, bất kỳ ai có URL đều có thể mở ứng dụng. Không tải dữ liệu khách hàng nhạy cảm lên dịch vụ public nếu chưa được phép.

## C. Bảo mật và vận hành
- Streamlit Community Cloud phù hợp demo, thử nghiệm và nhóm nhỏ; tài nguyên, dung lượng upload và thời gian xử lý có giới hạn theo chính sách dịch vụ.
- App hiện chưa có đăng nhập riêng, phân quyền, nhật ký thao tác hay lưu trữ an toàn theo người dùng.
- Nếu cần dùng cho dữ liệu sản xuất/khách hàng, nên triển khai trên máy chủ riêng có HTTPS, đăng nhập, giới hạn dung lượng, giới hạn loại file, quét file độc hại, chính sách xóa file và backup.
- Không lưu file upload vào GitHub.
- Kiểm tra lại kết quả bằng RIP/proof và tiêu chuẩn Flexo của nhà in.

## D. Giới hạn kỹ thuật của MVP
- CMYK gốc: đọc giá trị kênh trực tiếp.
- RGB/PDF: chuyển đổi CMYK ước tính, chưa quản lý ICC.
- PDF: raster hóa trang để phân tích; không giữ vector, font, Spot Color, overprint hay separation gốc.
- Phát hiện dựa trên pixel coverage dưới ngưỡng, chưa phải phân tích screening AM/FM/Hybrid từ RIP.
