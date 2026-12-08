# FLEXO DOT MASTER V3.0.2.2 – EXPORT UI CLEANUP TEST

Bản thử nghiệm này chỉ loại bỏ 4 nút xuất không sử dụng khỏi giao diện:
- Tạo gói ZIP để tải
- Tải báo cáo CMYK CSV
- Tải báo cáo vùng trắng CSV
- Tải báo cáo tram rải rác CSV

Giữ lại chức năng tạo TIFF CMYK và tải TIFF CMYK đã xử lý. Giữ nguyên Neon Review, xác nhận duyệt, thuật toán xử lý, các thiết lập và nút Back to Top.

## Cập nhật thử nghiệm
1. Giải nén ZIP.
2. Thay `app.py` trên repository GitHub bằng file trong gói.
3. Commit changes và chờ Streamlit Cloud khởi động lại.
4. Tải ảnh lên, kiểm tra Neon Review và phần 6. Xuất kết quả sau khi duyệt.
5. Xác nhận 4 nút không còn, 2 chức năng TIFF vẫn hoạt động.

Kiểm tra ở môi trường tạo gói: Python compile PASS; kiểm tra nhãn giao diện PASS. Chưa chạy trực tiếp trên Streamlit Cloud của bạn.


## V3.0.2.3 – Flower Center Guard
- Cải thiện nhận diện lá xanh để không áp công thức C+Y lên nhụy hoa.
- Phát hiện cụm xanh nhỏ/gọn được bao quanh bởi vòng màu nâu/cam và loại khỏi `green_leaf_mask`.
- Vùng được bảo vệ không bị áp quy tắc lá xanh trong bước dựng `recipe_map` và loại M.
- Bổ sung `requirements.txt` đầy đủ cho triển khai Streamlit Cloud.

Lưu ý: bộ bảo vệ dựa trên hình thái cụm màu và màu vòng lân cận; cần kiểm tra kết quả trên ảnh thực tế trước khi sản xuất.
