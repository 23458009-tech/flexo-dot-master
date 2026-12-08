# FLEXO DOT MASTER V3.0.2.4 – WHITE/GREEN BALANCE

## Hai sửa đổi chính

### 1. Bảo vệ vùng trắng trung tính
- Phân tích các thành phần trắng nội bộ theo lượng mực CMYK trung bình.
- Thành phần có tổng mực trung bình rất thấp và K gần 0 được xem là trắng trung tính.
- Không lấy công thức màu vòng ngoài để phủ lên vùng này.
- Xóa tram CMYK tồn dư trong vùng trắng trung tính đã nhận diện.
- Vùng trắng ngà/vàng có lượng mực cao hơn ngưỡng bảo vệ sẽ không bị ép thành trắng; tiếp tục theo quy trình REVIEW.

### 2. Cân bằng lá xanh đậm
- C+Y là công thức nền cho lá xanh.
- Không tự nâng K lên ngưỡng 3% trên toàn bộ vùng lá.
- Loại M trong vùng lá đã nhận diện.
- Thêm thanh điều chỉnh giới hạn K tối đa; mặc định 22%.
- Loại các cụm xanh giả nhỏ hơn 12 pixel để hạn chế đốm xanh rơi trên cánh hoa.

## Kế thừa từ V3.0.2.3
- Giữ giao diện và quy trình V3.0.2.2.
- Giữ kiểm tra hỗ trợ mực thực tế trước khi phủ vùng trắng.
- Giữ Neon Review, sparse-dot review và xuất TIFF CMYK.
- Không thay đổi file gốc.

## Cách kiểm tra
1. Cài app.py mới lên repository.
2. Chạy lại đúng file nguồn đã dùng để tạo TIFF (24).
3. Kiểm tra riêng mask vùng trắng trung tính, mask lá xanh và các kênh C/M/Y/K.
4. Xem proof trên RIP trước khi in.

Lưu ý: ngưỡng bảo vệ trắng trung tính được thiết kế thận trọng. Trên ảnh có vùng trắng ngà cần giữ sắc vàng rất nhẹ, kiểm tra mask trắng trước khi duyệt xuất.


## V3.0.2.5 – Single Image Quality Audit
- Bổ sung kiểm tra chất lượng trên chính ảnh CMYK sau xử lý.
- Không yêu cầu tải file thứ hai; không so sánh GOC với CS.
- Thống kê C/M/Y/K, TAC trung bình/P95/tối đa, pixel vượt ngưỡng TAC.
- Sàng lọc vùng gần trắng còn mực, vùng xanh neon nghi vấn, pixel K cao.
- Hiển thị pixel tram rải rác và vùng trắng cần REVIEW.
- Có bản đồ vùng nghi vấn và xuất báo cáo CSV.

Lưu ý: nhận diện gần trắng/xanh neon dựa trên heuristic từ preview RGB, cần người vận hành duyệt. TAC 300% là ngưỡng mặc định để sàng lọc, không phải tiêu chuẩn chung; cần điều chỉnh theo điều kiện in thực tế.


## V3.0.2.6 – C+Y NO MAGENTA (hotfix)
- Khóa M=0 trên toàn bộ vùng lá xanh đã được nhận diện.
- Thực hiện khóa M sau bước Black Rebuild để không bị công thức đen cộng M trở lại.
- Giữ giới hạn K của vùng lá theo slider hiện tại.
- QA bổ sung chỉ số `Pixel lá xanh còn M > 0`; nếu khác 0 sẽ cảnh báo lỗi công thức.

Quy tắc: trên vùng `green_leaf_mask`, công thức lá xanh là C+Y, M=0. Đây là khóa cứng cho các pixel được nhận diện là lá xanh; vùng lá bị bỏ sót bởi bộ nhận diện vẫn cần kiểm tra mask và hiệu chỉnh ngưỡng nhận diện.


## V3.0.2.6 – Dependency Fix (Streamlit Cloud)
- Bổ sung `requirements.txt` đầy đủ cho các thư viện được `app.py` import.
- Khắc phục lỗi khởi động `ModuleNotFoundError: No module named 'tifffile'`.
- Bao gồm Streamlit, NumPy, Pandas, tifffile, Pillow, SciPy và scikit-image.

### Cập nhật trên GitHub
1. Tải `requirements.txt` trong gói ZIP này lên thư mục gốc repository (cùng cấp với `app.py`).
2. Kiểm tra tên file chính xác là `requirements.txt`, không phải `requirements.txt.txt`.
3. Commit và Push.
4. Trên Streamlit Cloud chọn Reboot app nếu chưa tự khởi động lại.

Nếu repository đã có `requirements.txt`, hãy hợp nhất các dòng dependency trên vào file hiện tại, không xóa các thư viện khác mà app đang dùng.
