
import io
import csv
import math
import numpy as np
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt
from PIL import Image, ImageOps

APP_VERSION = "1.0.0"
CHANNELS = ["C", "M", "Y", "K"]

st.set_page_config(page_title="FLEXO TIFF Compare Checker", layout="wide")
st.title("FLEXO TIFF COMPARE CHECKER")
st.caption(f"Kiểm tra và đối chiếu TIFF CMYK | Version {APP_VERSION}")

st.info(
    "Công cụ này so sánh hai file TIFF CMYK: ảnh gốc và ảnh đã chỉnh sửa. "
    "Kết quả là phân tích dữ liệu ảnh, không thay thế proof màu, RIP hoặc kiểm tra bản in thực tế."
)

with st.sidebar:
    st.header("Thiết lập")
    max_side = st.selectbox("Kích thước tối đa khi tính bản đồ sai khác", [1000, 1500, 2000, 3000], index=1)
    align_target = st.selectbox("Chuẩn kích thước đối chiếu", ["Ảnh gốc (GOC)", "Ảnh chỉnh sửa (CS)"], index=0)
    threshold = st.slider("Ngưỡng tính pixel có mực (%)", 0, 20, 3)
    show_maps = st.checkbox("Hiển thị bản đồ sai khác từng kênh", value=True)

col1, col2 = st.columns(2)
with col1:
    goc_file = st.file_uploader("1. Tải ảnh gốc – GOC.tif", type=["tif", "tiff"], key="goc")
with col2:
    cs_file = st.file_uploader("2. Tải ảnh đã chỉnh sửa – CS.tif", type=["tif", "tiff"], key="cs")

def load_tiff(upload):
    upload.seek(0)
    im = Image.open(upload)
    im.load()
    dpi = im.info.get("dpi", (None, None))
    compression = im.info.get("compression", "Không xác định")
    original_mode = im.mode
    if im.mode != "CMYK":
        raise ValueError(f"File phải ở chế độ CMYK; file hiện tại là {im.mode}.")
    arr = np.asarray(im, dtype=np.uint8)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError("Không đọc được đủ 4 kênh CMYK.")
    return arr, im.size, dpi, compression, original_mode

def resize_array(arr, size):
    h, w = arr.shape[:2]
    if (w, h) == size:
        return arr
    # Pillow resize per channel to preserve CMYK channel values; do not convert through RGB.
    channels = []
    for i in range(4):
        plane = Image.fromarray(arr[:, :, i], mode="L")
        plane = plane.resize(size, Image.Resampling.LANCZOS)
        channels.append(np.asarray(plane, dtype=np.uint8))
    return np.stack(channels, axis=2)

def stats_for(arr, threshold_pct):
    threshold_value = round(threshold_pct * 2.55)
    rows = []
    for i, ch in enumerate(CHANNELS):
        x = arr[:, :, i].astype(np.float32)
        rows.append({
            "Kênh": ch,
            "Trung bình (0–255)": round(float(x.mean()), 3),
            "Độ lệch chuẩn": round(float(x.std()), 3),
            "Nhỏ nhất": int(x.min()),
            "Lớn nhất": int(x.max()),
            f"Pixel ≥ {threshold_pct}%": round(float((x >= threshold_value).mean() * 100), 3),
            "Pixel ≥ 50%": round(float((x >= 127.5).mean() * 100), 3),
            "Pixel ≥ 95%": round(float((x >= 242.25).mean() * 100), 3),
        })
    return pd.DataFrame(rows)

def pair_metrics(a, b):
    rows = []
    for i, ch in enumerate(CHANNELS):
        x = a[:, :, i].astype(np.float32)
        y = b[:, :, i].astype(np.float32)
        d = y - x
        corr = np.corrcoef(x.ravel(), y.ravel())[0, 1]
        rows.append({
            "Kênh": ch,
            "Chênh lệch trung bình (CS-GOC)": round(float(d.mean()), 3),
            "MAE": round(float(np.abs(d).mean()), 3),
            "RMSE": round(float(np.sqrt(np.mean(d*d))), 3),
            "Tương quan": round(float(corr), 5) if np.isfinite(corr) else None,
            "Pixel |Δ| > 10": round(float((np.abs(d) > 10).mean()*100), 3),
            "Pixel |Δ| > 30": round(float((np.abs(d) > 30).mean()*100), 3),
        })
    return pd.DataFrame(rows)

def preview_rgb(arr, max_dim=1400):
    h, w = arr.shape[:2]
    scale = min(1.0, max_dim / max(h, w))
    size = (max(1, int(w*scale)), max(1, int(h*scale)))
    im = Image.fromarray(arr, mode="CMYK")
    if size != (w, h):
        im = im.resize(size, Image.Resampling.LANCZOS)
    return im.convert("RGB")

def plot_hist(a, b):
    fig, axes = plt.subplots(2, 2, figsize=(12, 7))
    for i, ch in enumerate(CHANNELS):
        ax = axes.flat[i]
        ax.hist(a[:, :, i].ravel()[::max(1, a.shape[0]*a.shape[1]//250000)], bins=64,
                range=(0,255), alpha=0.55, label="GOC")
        ax.hist(b[:, :, i].ravel()[::max(1, b.shape[0]*b.shape[1]//250000)], bins=64,
                range=(0,255), alpha=0.55, label="CS")
        ax.set_title(f"Kênh {ch}")
        ax.set_xlabel("Giá trị 0–255")
        ax.set_ylabel("Số pixel")
        ax.legend()
        ax.grid(alpha=0.2)
    fig.tight_layout()
    return fig

def dpi_text(dpi):
    if not dpi or dpi[0] is None:
        return "Không có"
    return f"{dpi[0]:.1f} × {dpi[1]:.1f} DPI"

if goc_file and cs_file:
    try:
        with st.spinner("Đang đọc TIFF CMYK..."):
            goc, goc_size, goc_dpi, goc_comp, _ = load_tiff(goc_file)
            cs, cs_size, cs_dpi, cs_comp, _ = load_tiff(cs_file)
    except Exception as e:
        st.error(f"Không thể phân tích file: {e}")
        st.stop()

    st.subheader("1. Thông tin file")
    info = pd.DataFrame([
        {"Thuộc tính": "Kích thước", "GOC": f"{goc_size[0]} × {goc_size[1]}", "CS": f"{cs_size[0]} × {cs_size[1]}"},
        {"Thuộc tính": "DPI", "GOC": dpi_text(goc_dpi), "CS": dpi_text(cs_dpi)},
        {"Thuộc tính": "Chế độ màu", "GOC": "CMYK 8-bit", "CS": "CMYK 8-bit"},
        {"Thuộc tính": "Nén TIFF", "GOC": str(goc_comp), "CS": str(cs_comp)},
    ])
    st.dataframe(info, hide_index=True, use_container_width=True)

    p1, p2 = st.columns(2)
    with p1:
        st.image(preview_rgb(goc), caption="GOC – ảnh gốc", use_container_width=True)
    with p2:
        st.image(preview_rgb(cs), caption="CS – ảnh chỉnh sửa", use_container_width=True)

    st.subheader("2. Thống kê riêng từng file")
    s1, s2 = st.columns(2)
    with s1:
        st.markdown("**GOC**")
        st.dataframe(stats_for(goc, threshold), hide_index=True, use_container_width=True)
    with s2:
        st.markdown("**CS**")
        st.dataframe(stats_for(cs, threshold), hide_index=True, use_container_width=True)

    st.subheader("3. Đối chiếu định lượng theo kênh CMYK")
    if align_target == "Ảnh gốc (GOC)":
        target_size = goc_size
        aa, bb = goc, resize_array(cs, target_size)
    else:
        target_size = cs_size
        aa, bb = resize_array(goc, target_size), cs

    # Downsample only for computationally intensive pixelwise comparison.
    h, w = aa.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        small_size = (max(1, int(w*scale)), max(1, int(h*scale)))
        aa = resize_array(aa, small_size)
        bb = resize_array(bb, small_size)

    st.caption(
        f"So sánh sau khi căn kích thước về {target_size[0]} × {target_size[1]}; "
        f"bản đồ sai khác tính trên mẫu {aa.shape[1]} × {aa.shape[0]}. "
        "Nội suy kích thước có thể làm thay đổi giá trị pixel; không dùng số liệu này như phép đo tram chuẩn."
    )
    pm = pair_metrics(aa, bb)
    st.dataframe(pm, hide_index=True, use_container_width=True)

    st.subheader("4. Biểu đồ phân bố mực")
    st.pyplot(plot_hist(goc, cs), use_container_width=True)

    if show_maps:
        st.subheader("5. Bản đồ sai khác từng kênh")
        st.caption("Sáng hơn = chênh lệch tuyệt đối lớn hơn giữa CS và GOC; đây không phải bản đồ mật độ tram.")
        cols = st.columns(4)
        for i, ch in enumerate(CHANNELS):
            delta = np.abs(bb[:, :, i].astype(np.int16) - aa[:, :, i].astype(np.int16))
            with cols[i]:
                fig, ax = plt.subplots(figsize=(4, 3))
                im = ax.imshow(delta, cmap="inferno", vmin=0, vmax=80)
                ax.set_title(f"|Δ{ch}|")
                ax.axis("off")
                fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
                st.pyplot(fig, use_container_width=True)
                plt.close(fig)

    st.subheader("6. Cảnh báo kiểm tra")
    warnings = []
    for _, row in pm.iterrows():
        if row["MAE"] > 15:
            warnings.append(f"Kênh {row['Kênh']}: sai khác trung bình tuyệt đối cao (MAE {row['MAE']}).")
    for _, row in pm.iterrows():
        if row["Pixel |Δ| > 30"] > 20:
            warnings.append(f"Kênh {row['Kênh']}: hơn 20% pixel thay đổi trên 30 mức.")
    if warnings:
        for wmsg in warnings:
            st.warning(wmsg)
    else:
        st.success("Chưa phát hiện sai khác CMYK diện rộng theo các ngưỡng cảnh báo mặc định.")
    st.warning(
        "Các ngưỡng cảnh báo chỉ để sàng lọc. Một thay đổi lớn có thể là chỉnh màu có chủ đích; "
        "một lỗi tram nhỏ vẫn có thể không được phát hiện bằng thống kê toàn ảnh."
    )

    csv_buf = io.StringIO()
    pm.to_csv(csv_buf, index=False, encoding="utf-8-sig")
    st.download_button("Tải báo cáo đối chiếu CMYK (CSV)", csv_buf.getvalue().encode("utf-8-sig"),
                       file_name="FLEXO_TIFF_COMPARE_REPORT.csv", mime="text/csv")

else:
    st.markdown("""
    ### Cách sử dụng
    1. Tải `GOC.tif` vào ô ảnh gốc.
    2. Tải `CS.tif` vào ô ảnh chỉnh sửa.
    3. Xem trước hai ảnh và thông tin kích thước/DPI.
    4. Kiểm tra thống kê C, M, Y, K, sai khác từng kênh và bản đồ chênh lệch.
    5. Tải báo cáo CSV để lưu hồ sơ kiểm tra.

    **Lưu ý:** Nên dùng hai file cùng nội dung, cùng vùng crop và cùng hệ quản lý màu để đánh giá chính xác.
    """)
