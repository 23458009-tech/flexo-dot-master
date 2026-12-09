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


## V3.0.2.4 – PRESERVE AND RAISE TRAM
- Sửa lỗi logic: trước đây pixel dưới ngưỡng nhưng không thuộc recipe có thể bị đưa vào `low_remove` và đặt về 0.
- Nay thao tác nâng tram chỉ áp dụng trên kênh thuộc công thức màu được duyệt (`recipe_map`) và vùng đối tượng.
- Giá trị dưới ngưỡng, kể cả pixel 0, trên kênh thuộc recipe được nâng lên mức ngưỡng cấu hình.
- Kênh không thuộc recipe được giữ nguyên dữ liệu gốc, không bị xóa do thao tác nâng tram.
- Ngoại lệ theo quy tắc đối tượng: vùng lá xanh được khóa M=0; không ảnh hưởng các vùng nhụy/hoa đã được bảo vệ khỏi mask lá.
- Tự động xóa tram rải rác vẫn là tính năng riêng, mặc định tắt; chỉ chạy nếu người dùng chủ động bật.

Lưu ý: mức nâng tối thiểu được điều khiển bằng ngưỡng tram trong giao diện. Kiểm tra recipe map và preview trước khi xuất TIFF/RIP.


## V3.0.2.4 – PRESERVE AND RAISE TRAM
- Sửa lỗi: pixel dưới ngưỡng nhưng ngoài công thức màu không còn bị xóa về 0.
- Nâng mọi giá trị dưới ngưỡng (kể cả 0) lên ngưỡng cấu hình, nhưng chỉ tại pixel thuộc kênh trong recipe map đã duyệt.
- Kênh ngoài recipe được giữ nguyên dữ liệu đầu vào.
- Lá xanh tiếp tục là ngoại lệ có chủ đích: C+Y, M=0.
- Chế độ tram rải rác mặc định chuyển thành REVIEW; tự động xóa cụm nhỏ không còn được bật mặc định.

Lưu ý: nâng tram chỉ áp dụng theo recipe map. Cần xem vùng mask và kiểm tra TIFF sau xử lý; không nên dùng thao tác tự động xóa cụm nhỏ cho file sản xuất nếu chưa duyệt.
