# FLEXO DOT MASTER V3.0.1 FAST ENGINE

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


## Preset mặc định V3.0.1
Các giá trị mặc định được đặt theo ảnh thiết lập người dùng cung cấp:
- Ngưỡng tram tối thiểu 3%; superpixels 5.000; độ bám biên 8.
- Mức kênh tối thiểu 3%; tỷ trọng CMY 9%; tỷ trọng K 3%.
- Nền trắng: RGB 245; trung tính tối đa 20; bán kính 10 px; đồng thuận 0,80; tối thiểu 15 pixel vòng mẫu.
- Black Ink: K tối thiểu 75%; CMY tối thiểu 75%; độ sáng tối đa 100; độ bão hòa tối đa 100; mực hỗ trợ C/M 10%.
- Adaptive Dot Cleanup: cụm tối đa 8 px; tram trung bình tối đa 15%; mặc định chọn tự động xóa cụm nhỏ.


## Green Leaf Color Control (V3.0.2)
- Mặc định bật nhận diện vùng xanh lá từ dữ liệu device-CMYK.
- Công thức lá xanh ưu tiên C + Y + K; M bị loại bỏ chỉ trong vùng xanh đã nhận diện để tránh màu xanh tối/sẫm.
- Không áp dụng cho hoa, quả, nền trắng hoặc vùng đen trung tính.
- Có tab REVIEW riêng để xem vùng lá xanh.
- Có thể tắt tùy chọn trong sidebar nếu cần giữ nguyên M.
- Cần duyệt Neon Review và RIP proof trước sản xuất; đây là phân loại màu theo ngưỡng device-CMYK, không phải phân đoạn ngữ nghĩa AI.


## V3.0.2.1 – Back to Top test
- Bổ sung nút mũi tên nổi ở góc dưới bên phải.
- Nút chỉ hiện khi cuộn trang xuống quá 280 px.
- Nhấn nút sẽ cuộn mượt về đầu trang.
- Không gọi st.rerun, không thay đổi session_state, không xóa ảnh upload hoặc kết quả phân tích.
- Dùng `streamlit.components.v1.html` để gắn nút vào trang Streamlit cha.
- Đây là bản thử giao diện; cần kiểm tra trên trình duyệt thực tế và Streamlit Cloud vì DOM/scroll container có thể khác theo phiên bản Streamlit.

### Cách thử
1. Thay `app.py` trên GitHub bằng file trong gói này.
2. Commit và chờ Streamlit Cloud khởi động lại.
3. Cuộn xuống dưới 280 px: nút ↑ xuất hiện ở góc dưới bên phải.
4. Nhấn ↑: trang cuộn về đầu mà không tải lại ứng dụng.
5. Tải một ảnh thử, cuộn xuống khu vực kết quả, nhấn ↑ rồi xác nhận ảnh và kết quả vẫn còn.
