# FLEXO DOT MASTER V3.0.2.8 – BRIGHT TRAM GUARD

## Mục tiêu
Ngăn vùng sáng/trắng nằm bên trong đối tượng bị xóa tram về 0% do nhánh `neutral_white`.

## Quy tắc
- Vùng sáng nội bộ được phép nhận công thức mực cục bộ khi công thức đó có đủ bằng chứng từ vùng lân cận.
- Kênh được phủ được đặt tối thiểu theo ngưỡng cấu hình (mặc định 3% = 8/255).
- Không tự thêm kênh không có bằng chứng hỗ trợ.
- Lá xanh vẫn theo C+Y, M=0; không ép K.
- Nền trắng liên thông với biên ảnh vẫn được phân loại là nền và giữ 0%.
- Vùng sáng nội bộ không đủ bằng chứng công thức sẽ được đánh dấu REVIEW và khóa xuất TIFF để tránh xuất bản có vùng sáng mất tram.

## Chạy
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Lưu ý kiểm định
Bản này đã được kiểm tra cú pháp Python. Chưa được xác nhận bằng RIP proof hoặc thử nghiệm in thực tế.
