from __future__ import annotations
import io
import numpy as np
import pandas as pd
import streamlit as st
import tifffile
from PIL import Image

APP_VERSION = "FLEXO DOT MASTER QA CHECKER 1.0"
CHANNELS = ("C", "M", "Y", "K")

st.set_page_config(page_title="FLEXO DOT MASTER – QA CHECKER", page_icon="🖨️", layout="wide")
st.title("FLEXO DOT MASTER – QA CHECKER")
st.caption("Kiểm tra TIFF CMYK trước RIP • Chế độ chỉ đọc, không chỉnh sửa dữ liệu ảnh")

def get_tag(page, name, default=None):
    tag = page.tags.get(name)
    if tag is None:
        return default
    try:
        return tag.value
    except Exception:
        return default

def load_tiff(upload):
    raw = upload.getvalue()
    with tifffile.TiffFile(io.BytesIO(raw)) as tf:
        page = tf.pages[0]
        arr = page.asarray()
        meta = {
            "width": int(page.imagewidth),
            "height": int(page.imagelength),
            "bitspersample": get_tag(page, "BitsPerSample"),
            "samplesperpixel": int(get_tag(page, "SamplesPerPixel", 1)),
            "photometric": str(get_tag(page, "PhotometricInterpretation", "unknown")),
            "compression": str(get_tag(page, "Compression", "unknown")),
            "xresolution": get_tag(page, "XResolution"),
            "yresolution": get_tag(page, "YResolution"),
            "resolution_unit": str(get_tag(page, "ResolutionUnit", "unknown")),
            "pages": len(tf.pages),
            "bytes": len(raw),
        }
    # TIFF CMYK separated is expected as H x W x 4. Do not silently convert RGB.
    if arr.ndim == 3 and arr.shape[-1] == 4:
        cmyk = arr
    elif arr.ndim == 3 and arr.shape[0] == 4 and arr.shape[-1] != 4:
        cmyk = np.moveaxis(arr, 0, -1)
    else:
        raise ValueError(f"Không nhận diện được TIFF CMYK 4 kênh. Shape đọc được: {arr.shape}")
    if cmyk.dtype != np.uint8:
        raise ValueError(f"Yêu cầu TIFF 8-bit/kênh. Dtype hiện tại: {cmyk.dtype}")
    return cmyk, meta

def resolution_value(v):
    try:
        if isinstance(v, tuple) and len(v) == 2:
            return float(v[0]) / float(v[1]) if v[1] else None
        return float(v)
    except Exception:
        return None

def channel_stats(arr, label, threshold):
    rows = []
    total = arr.shape[0] * arr.shape[1]
    for i, ch in enumerate(CHANNELS):
        plane = arr[:, :, i]
        zero = int(np.count_nonzero(plane == 0))
        low = int(np.count_nonzero((plane > 0) & (plane < threshold)))
        at_floor = int(np.count_nonzero(plane == threshold))
        below = zero + low
        rows.append({
            "File": label, "Kênh": ch,
            "Pixel = 0": zero,
            "Pixel 1 đến ngưỡng-1": low,
            "Pixel dưới ngưỡng (kể cả 0)": below,
            "Pixel đúng ngưỡng": at_floor,
            "Pixel trên ngưỡng": int(total - below - at_floor),
            "% pixel 1 đến ngưỡng-1": round(low * 100 / total, 5),
            "% pixel dưới ngưỡng kể cả 0": round(below * 100 / total, 5),
            "Min": int(plane.min()), "Max": int(plane.max()),
        })
    return rows

def compare_arrays(original, processed):
    if original.shape != processed.shape:
        raise ValueError(f"Kích thước/shape không khớp: gốc {original.shape}, xử lý {processed.shape}")
    rows = []
    for i, ch in enumerate(CHANNELS):
        a = original[:, :, i].astype(np.int16)
        b = processed[:, :, i].astype(np.int16)
        d = b - a
        rows.append({
            "Kênh": ch,
            "Pixel thay đổi": int(np.count_nonzero(d)),
            "Pixel tăng": int(np.count_nonzero(d > 0)),
            "Pixel giảm": int(np.count_nonzero(d < 0)),
            "Tổng mức thay đổi tuyệt đối": int(np.abs(d).sum()),
            "Mức tăng lớn nhất": int(d.max()),
            "Mức giảm lớn nhất": int(d.min()),
            "Giá trị trung bình gốc": round(float(a.mean()), 5),
            "Giá trị trung bình sau": round(float(b.mean()), 5),
        })
    return rows

def meta_rows(label, meta):
    return [
        {"Thuộc tính": "Kích thước", "File": label, "Giá trị": f'{meta["width"]} × {meta["height"]}'},
        {"Thuộc tính": "Bit depth", "File": label, "Giá trị": str(meta["bitspersample"])},
        {"Thuộc tính": "Samples per pixel", "File": label, "Giá trị": str(meta["samplesperpixel"])},
        {"Thuộc tính": "Photometric", "File": label, "Giá trị": meta["photometric"]},
        {"Thuộc tính": "Compression", "File": label, "Giá trị": meta["compression"]},
        {"Thuộc tính": "XResolution", "File": label, "Giá trị": str(meta["xresolution"])},
        {"Thuộc tính": "YResolution", "File": label, "Giá trị": str(meta["yresolution"])},
        {"Thuộc tính": "ResolutionUnit", "File": label, "Giá trị": meta["resolution_unit"]},
        {"Thuộc tính": "Số trang", "File": label, "Giá trị": str(meta["pages"])},
        {"Thuộc tính": "Dung lượng (byte)", "File": label, "Giá trị": str(meta["bytes"])},
    ]

threshold_pct = st.number_input("Ngưỡng tram (%)", min_value=0.1, max_value=20.0, value=3.0, step=0.1)
threshold = int(round(threshold_pct * 255 / 100))
st.info(f"Ngưỡng quy đổi: {threshold_pct:.2f}% ≈ {threshold}/255. Pixel = 0 được báo cáo riêng; nhóm pixel 1 đến {max(threshold-1, 0)} là nhóm tram dương dưới ngưỡng.")

left, right = st.columns(2)
with left:
    original_file = st.file_uploader("1. TIFF GỐC (CMYK 8-bit)", type=["tif", "tiff"], key="original")
with right:
    processed_file = st.file_uploader("2. TIFF SAU XỬ LÝ (CMYK 8-bit)", type=["tif", "tiff"], key="processed")

if st.button("CHẠY KIỂM TRA QA", type="primary", use_container_width=True):
    if not original_file or not processed_file:
        st.error("Vui lòng tải lên cả TIFF gốc và TIFF sau xử lý.")
        st.stop()
    try:
        with st.spinner("Đang đọc TIFF và đối chiếu từng kênh CMYK..."):
            orig, om = load_tiff(original_file)
            proc, pm = load_tiff(processed_file)
            if orig.shape != proc.shape:
                st.error(f"KHÔNG ĐẠT: shape không khớp. Gốc {orig.shape}; sau xử lý {proc.shape}.")
                st.stop()
            low_df = pd.DataFrame(channel_stats(orig, "Gốc", threshold) + channel_stats(proc, "Sau xử lý", threshold))
            diff_df = pd.DataFrame(compare_arrays(orig, proc))
            metadata_df = pd.DataFrame(meta_rows("Gốc", om) + meta_rows("Sau xử lý", pm))
        st.success("Đã hoàn tất đối chiếu pixel và metadata. Không có dữ liệu nào bị chỉnh sửa.")
        st.subheader("1. Kiểm tra tram dưới ngưỡng")
        st.dataframe(low_df, use_container_width=True, hide_index=True)
        st.caption("Đọc đúng theo giá trị kênh: 1–7 là tram dương dưới 3% khi ngưỡng = 8; giá trị 0 được tách riêng, không gộp nhầm vào tram dương.")
        st.subheader("2. So sánh pixel gốc và sau xử lý")
        st.dataframe(diff_df, use_container_width=True, hide_index=True)
        st.subheader("3. Metadata TIFF")
        st.dataframe(metadata_df, use_container_width=True, hide_index=True)

        # QA flags: exact geometry and 8-bit CMYK are required; metadata differences are surfaced, not auto-failed.
        flags = []
        for label, meta in [("Gốc", om), ("Sau xử lý", pm)]:
            if meta["samplesperpixel"] != 4:
                flags.append(f"{label}: SamplesPerPixel không bằng 4.")
            if "SEPARATED" not in meta["photometric"].upper() and "5" not in meta["photometric"]:
                flags.append(f"{label}: Photometric chưa xác nhận là CMYK separated ({meta['photometric']}).")
        if om["width"] != pm["width"] or om["height"] != pm["height"]:
            flags.append("Kích thước đầu ra khác file gốc.")
        if om["bitspersample"] != pm["bitspersample"]:
            flags.append("Bit depth đầu ra khác file gốc.")
        st.subheader("4. Kết luận QA")
        if flags:
            for f in flags:
                st.warning(f)
        else:
            st.success("Các kiểm tra cấu trúc cơ bản đạt: 4 kênh, kích thước và bit depth được giữ nguyên.")
        st.warning("Lưu ý: QA này xác nhận số liệu pixel và cấu trúc TIFF. Nó không thể tự kết luận công thức màu của từng vật thể là đúng nếu không có mặt nạ vùng/recipe đã được người dùng duyệt.")

        csv_buf = io.StringIO()
        pd.concat([
            low_df.assign(Bang="Thong_ke_tram"),
            diff_df.assign(Bang="So_sanh_pixel").rename(columns={"Kênh":"Kênh"}),
        ], ignore_index=True, sort=False).to_csv(csv_buf, index=False, encoding="utf-8-sig")
        st.download_button("Tải báo cáo CSV", csv_buf.getvalue().encode("utf-8-sig"),
                           file_name="FLEXO_QA_REPORT.csv", mime="text/csv")
    except Exception as e:
        st.error(f"Không thể kiểm tra: {e}")

st.divider()
st.caption("QA Checker 1.0 • Chỉ đọc TIFF • Không tự nâng tram, không xóa pixel, không đổi công thức CMYK.")
