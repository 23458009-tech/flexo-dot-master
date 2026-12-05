# FLEXO DOT MASTER V2.8

## Chạy trên Windows

1. Cài Python 3.10–3.12.
2. Giải nén thư mục.
3. Mở CMD/PowerShell tại thư mục dự án.
4. Tạo môi trường ảo:

```powershell
py -m venv .venv
.venv\Scripts\activate
```

5. Cài thư viện:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

6. Chạy ứng dụng:

```powershell
streamlit run app.py
```

Trình duyệt sẽ mở tại http://localhost:8501.

## Đưa lên Streamlit Community Cloud

Đẩy `app.py` và `requirements.txt` lên GitHub repository. Trên Streamlit Community Cloud, chọn repository, branch `main`, main file `app.py`, rồi Deploy.

## Định dạng đầu vào

- Khuyến nghị: TIFF CMYK 8-bit, 4 kênh, Photometric Separated.
- PNG/JPG/PDF: chỉ dùng để preview và ước lượng CMYK. Không dùng kết quả ước lượng làm separation sản xuất.
- PDF được render thành RGB theo trang/DPI đã chọn; ứng dụng hiện không đọc trực tiếp PDF separations.

## Các quy tắc hiện có

- Ngưỡng tram cấu hình mặc định 3%.
- Pixel dương dưới ngưỡng: nâng kênh thuộc công thức màu cục bộ; kênh không thuộc công thức được đề xuất xóa.
- Vùng trắng gần trắng không nối với biên ảnh: lấy mẫu công thức màu ở vòng lân cận; nếu đồng thuận đủ cao thì đề xuất phủ theo kênh đó, nếu không thì đưa vào danh sách REVIEW.
- Nền trắng gần trắng nối với biên ảnh: giữ nguyên.
- Black Ink Control: phát hiện vùng tối ít bão hòa có K và ít nhất hai kênh CMY; tái cấu trúc thành K=100% + một kênh hỗ trợ C hoặc M, Y=0%.
- Mọi thao tác hiển thị dưới dạng Neon Review và chỉ tải TIFF khi người dùng xác nhận.

## Lưu ý sản xuất

Đây là bộ phân tích pixel/heuristic, chưa phải AI phân đoạn ngữ nghĩa. Không thể tự hiểu chắc chắn râu trắng, áo trắng, highlight hay nền trắng trong mọi ảnh. Các vùng mơ hồ phải được duyệt bằng mask. Cần kiểm tra profile ICC, trapping, minimum dot, plate/press characteristics và RIP proof trước khi in.
