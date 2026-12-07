# FLEXO TIFF COMPARE CHECKER 1.0.0

## Mục đích
Ứng dụng Streamlit để kiểm tra và đối chiếu hai file TIFF CMYK 8-bit:
- GOC: ảnh gốc.
- CS: ảnh đã chỉnh sửa.

## Chức năng
- Đọc thông tin TIFF: kích thước, DPI, chế độ màu, kiểu nén.
- Xem trước ảnh.
- Thống kê riêng C, M, Y, K: trung bình, độ lệch chuẩn, min/max, tỷ lệ pixel theo ngưỡng.
- Căn kích thước hai ảnh để so sánh.
- Tính chênh lệch trung bình, MAE, RMSE, tương quan và tỷ lệ pixel sai khác.
- Vẽ histogram và bản đồ sai khác theo từng kênh.
- Xuất báo cáo CSV.

## Cài đặt trên Windows

Mở CMD tại thư mục chứa app.py:

```bat
py -m venv .venv
.venv\Scripts\activate
py -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Mở địa chỉ local mà Streamlit hiển thị trên trình duyệt.

## Lưu ý kỹ thuật
- Chỉ nhận TIFF CMYK 8-bit, 4 kênh.
- Khi hai ảnh khác kích thước, chương trình nội suy từng kênh CMYK để căn kích thước trước khi so sánh. Chọn ảnh gốc làm chuẩn thường phù hợp khi muốn so sánh bản chỉnh sửa với nguồn.
- Nội suy và khác biệt DPI có thể ảnh hưởng giá trị pixel. Vì vậy MAE/RMSE là chỉ số so sánh ảnh đã căn kích thước, không phải phép đo tram hoặc phép đo màu chuẩn.
- Preview RGB do Pillow chuyển đổi phục vụ quan sát nhanh; chưa áp dụng ICC profile / proof setup.
- Không dùng công cụ này để xác nhận trực tiếp chất lượng bản in, dot gain, TVI, trapping, moiré hoặc chuẩn G7/ISO. Muốn kiểm tra các mục đó cần dữ liệu RIP, profile, thông số máy in và thước đo phù hợp.
