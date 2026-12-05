# FLEXO DOT MASTER V3.0 FAST ENGINE

## Cài đặt Windows
```powershell
py -m venv .venv
.venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Deploy
Đưa `app.py`, `requirements.txt` và `.streamlit/config.toml` lên GitHub. Trên Streamlit Cloud chọn `app.py` rồi Deploy/Reboot.

## Tối ưu trong V3.0
- SLIC chạy trên preview tối đa 1600 px cạnh dài; recipe map được nội suy về kích thước ảnh gốc.
- Histogram NumPy vector hóa q80 thay vòng lặp Python theo từng superpixel.
- Thống kê component tram rải rác và chọn kênh hỗ trợ đen dùng `bincount`.
- TIFF đọc trực tiếp từ đối tượng upload, tránh tạo thêm bản sao bằng `getvalue()`.
- TIFF/ZIP chỉ được mã hóa khi người dùng yêu cầu tạo file, không mã hóa lại ở mọi lần Streamlit rerun.
- Giảm số superpixels mặc định từ 15.000 xuống 5.000.

## Giới hạn quan trọng
- CMYK gốc không bị resize khi hiệu chỉnh hoặc xuất.
- Bản đồ công thức màu được nhận diện trên preview rồi nội suy nearest-neighbor; chi tiết rất nhỏ ở ranh giới có thể cần REVIEW.
- Lựa chọn kênh hỗ trợ K+C/K+M trong component đen dùng trung bình C/M thay median để tăng tốc; cần duyệt và RIP proof.
- Một số công đoạn nền trắng và mask vẫn cần RAM theo kích thước pixel đã giải nén. Upload 500 MB không đồng nghĩa máy chủ Streamlit Cloud đủ RAM để xử lý mọi TIFF 500 MB.
- TIFF 16-bit vẫn chỉ REVIEW sau chuẩn hóa 8-bit và khóa xuất sản xuất; PDF/RGB chỉ ước lượng CMYK.
- Công cụ không thay thế kiểm tra separations, ICC, trapping, minimum dot và RIP proof.
