# FLEXO DOT MASTER V2.9

## Chạy trên Windows

Cài Python 3.10–3.12, mở PowerShell tại thư mục dự án:

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Mở `http://localhost:8501`.

## Triển khai Streamlit Community Cloud

Đẩy `app.py`, `requirements.txt` và thư mục `.streamlit/config.toml` lên GitHub.
Trên Streamlit Community Cloud chọn repository, branch `main`, main file `app.py`, sau đó Deploy/Reboot.

## Định dạng và giới hạn

- Giới hạn upload cấu hình: 500 MB/file.
- Ưu tiên TIFF CMYK Separated 8-bit.
- TIFF nén được hỗ trợ khi codec tương ứng có trong `imagecodecs`.
- TIFF nhiều trang: hiện đọc trang đầu.
- TIFF 16-bit: phân tích preview sau chuẩn hóa 8-bit; khóa xuất TIFF sản xuất để tránh mất bit-depth.
- PNG/JPG/PDF: CMYK được ước lượng từ RGB, chỉ dùng REVIEW, không dùng làm separation sản xuất.
- Giới hạn 500 MB không bảo đảm đủ RAM để xử lý file lớn. TIFF giải nén có thể chiếm nhiều lần dung lượng upload.

## Chức năng

1. Kiểm tra bốn kênh C/M/Y/K.
2. Phân tích tram dương dưới ngưỡng tối thiểu; nâng kênh hợp lệ lên ngưỡng hoặc đề xuất xóa kênh không thuộc recipe cục bộ.
3. Nhận diện nền trắng nối với biên ảnh để giữ 0%.
4. Tìm vùng trắng nội bộ, phủ theo recipe lân cận khi đạt đồng thuận; vùng mơ hồ đưa vào REVIEW.
5. BLACK INK CONTROL: vùng tối trung tính có K và ít nhất hai kênh CMY được tái cấu trúc thành K=100% + một kênh hỗ trợ C hoặc M, Y=0%. Đây là heuristic, cần duyệt kỹ.
6. ADAPTIVE DOT CLEANUP: phát hiện cụm tram nhỏ không thuộc recipe cục bộ. Mặc định chỉ đánh dấu REVIEW. Có tùy chọn tự động xóa cụm nhỏ; chỉ bật sau khi kiểm tra mask.
7. Neon Review từng kênh và xuất TIFF/mask/CSV khi người dùng duyệt.

## Lưu ý kỹ thuật quan trọng

- Thông số "CMY tối thiểu để tính kênh chồng (%)" đã mở rộng 0–100%, mặc định 3%.
- Các thông số tỷ lệ kênh được mở rộng phạm vi 0–100% phù hợp.
- Thuật toán hiện là phân tích pixel + superpixels + connected components, chưa phải AI phân đoạn ngữ nghĩa. Nó không thể tự hiểu chắc chắn mọi đối tượng như râu, cánh buồm, hoa, highlight. Các vùng mơ hồ cần REVIEW.
- Cần kiểm tra profile ICC, trapping, minimum dot, plate/press characteristics và RIP proof trước sản xuất.


## Fix upload 500 MB (V2.9.1)

V2.9.1 đặt đồng thời:
- `server.maxUploadSize = 500` trong `.streamlit/config.toml`
- `max_upload_size=500` trực tiếp trên `st.file_uploader()`

Yêu cầu `streamlit>=1.54` để hỗ trợ tham số `max_upload_size` của widget.
Đảm bảo `.streamlit/config.toml` nằm ở thư mục gốc repository, cùng cấp `app.py`,
không nằm trong một thư mục con khác.
