# FLEXO DOT MASTER V2.3 – COLOR INTERSECTION TEST

## Chức năng
- Phân tích đủ 4 kênh CMYK.
- Phát hiện và đề xuất xóa pixel dương dưới ngưỡng (mặc định 3%).
- Phát hiện ứng viên vùng giao thoa màu dựa trên CMYK nhiều kênh và biến thiên kênh chủ đạo lân cận.
- Vùng giao thoa có thể được chọn để xóa kể cả khi tonal >= 3%, nhưng chỉ sau Review.
- Không tự tạo viền tram 3%; không blur/feather/morphology.
- Xóa đúng pixel-kênh đã chọn; giữ nguyên pixel ngoài vùng chọn.
- Xuất TIFF và báo cáo CSV.

## Cài đặt Windows
Python 3.11 hoặc 3.12:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Mở http://localhost:8501

## Lưu ý quan trọng
- Chỉ hỗ trợ TIFF CMYK 4 kênh Photometric Separated, uint8/uint16.
- Phát hiện giao thoa màu là heuristic, không phải AI segmentation. Nó có thể đánh dấu ranh giới chuyển màu hợp lệ. Review bằng mắt trước khi bật xóa giao thoa.
- Không tự động xóa vùng giao thoa.
- Không bảo toàn ICC profile, spot colors, overprint, multipage structure và metadata RIP trong TIFF xuất.
- Tonal coverage không đồng nghĩa điểm tram vật lý do RIP tạo ra.
- Kiểm tra file trên RIP/proof trước khi dùng sản xuất.
