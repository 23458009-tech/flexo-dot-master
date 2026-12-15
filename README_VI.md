# FLEXO DOT MASTER V3.0.2.9 – AUTO REPAIR

## Sửa lỗi vùng sáng mất tram
- Bỏ việc xóa tram vùng sáng do neutral-white.
- Khi công thức màu ở vành lân cận không đạt đồng thuận, hệ thống tự suy luận công thức từ các kênh CMYK thực tế có mặt trong vành lân cận.
- Chỉ thêm tram tối thiểu 3% (8/255) trên kênh có đủ số pixel nguồn chứng minh có mực.
- Không dùng RGB để đoán công thức và không tự phát minh kênh mực.
- Nền ngoài đối tượng tiếp tục bị loại khỏi xử lý.
- Chỉ các vùng không có bằng chứng mực lân cận mới tiếp tục REVIEW và khóa xuất TIFF.

## Chạy
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Trạng thái kiểm tra
Đã kiểm tra cú pháp Python và sự hiện diện của nhánh auto-repair. Cần chạy trên TIFF CMYK thực tế, kiểm tra từng separation và RIP proof trước khi dùng sản xuất.
