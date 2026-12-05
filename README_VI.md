# FLEXO DOT MASTER V2.5 – WHITE OBJECT FILL

- TIFF CMYK 4 kênh Photometric Separated, uint8/uint16.
- Pixel dương dưới ngưỡng: đề xuất phủ mức mục tiêu trên kênh CMYK được hỗ trợ cục bộ.
- Pixel trắng 0% nằm trong vùng trắng khép kín bên trong đối tượng: đề xuất phủ mức mục tiêu theo kênh màu chủ đạo lân cận.
- Nền trắng chạm biên ảnh được loại khỏi mặt nạ tự động.
- Không tự phủ cả bốn kênh; Review trước khi xử lý.

## Cài Windows
```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Giới hạn
Phát hiện trắng bên trong hiện dùng heuristic hình thái, không phải AI segmentation. Vùng trắng mở ra nền hoặc vật thể trắng trên nền trắng có thể bị bỏ sót. TIFF xuất chưa bảo toàn ICC, spot colors, overprint, multipage và metadata RIP. Kiểm tra trên RIP/proof trước sản xuất.
