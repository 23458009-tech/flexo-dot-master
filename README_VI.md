# FLEXO DOT MASTER V2.4 – ADAPTIVE 3% FILL

## Mục tiêu
Thay cho cách xóa pixel tonal thấp về 0%, V2.4 đề xuất nâng pixel dương dưới ngưỡng lên mức phủ mục tiêu (mặc định 3%) trên những kênh CMYK được xác định có hỗ trợ màu cục bộ.

## Chức năng
- Đọc TIFF CMYK 4 kênh Photometric Separated, 8-bit/16-bit.
- Luôn phân tích đủ C/M/Y/K.
- Phát hiện pixel dương dưới ngưỡng.
- Chọn kênh liên quan dựa trên mức mực và tỷ trọng CMYK lân cận.
- Không tự thêm mực vào kênh 0%.
- Không sửa pixel từ ngưỡng trở lên.
- Neon Review theo kênh.
- Review trước khi phủ.
- Kiểm chứng trước/sau và xuất TIFF/CSV.

## Cài Windows
```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Giới hạn
- Đây là Adaptive CMYK neighborhood heuristic, chưa phải AI segmentation.
- Cần kiểm tra mặt nạ Neon, điều chỉnh bán kính, mức mực cục bộ và tỷ trọng kênh theo từng loại ảnh.
- Pixel 0% được giữ nguyên; không tự tạo mực trong vùng trắng.
- TIFF xuất chưa bảo toàn ICC profile, spot colors, overprint, multipage structure hoặc metadata RIP.
- Tonal coverage không đồng nghĩa trực tiếp với điểm tram vật lý của RIP. Kiểm tra trên RIP/proof trước khi sản xuất.
