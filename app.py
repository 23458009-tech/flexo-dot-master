import io
import hashlib
import numpy as np
import pandas as pd
import streamlit as st
import tifffile
from PIL import Image
from scipy.ndimage import uniform_filter

st.set_page_config(page_title="FLEXO DOT MASTER V2.4", page_icon="🖨️", layout="wide")

CHANNELS = ("C", "M", "Y", "K")
NEON = {
    "C": np.array([0, 235, 255], dtype=np.uint8),
    "M": np.array([255, 0, 220], dtype=np.uint8),
    "Y": np.array([255, 238, 0], dtype=np.uint8),
    "K": np.array([255, 45, 45], dtype=np.uint8),
}

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def normalize_axes(arr, axes):
    if arr.ndim != 3:
        raise ValueError(f"Yêu cầu TIFF 3 chiều, shape={arr.shape}")
    axes = (axes or "").upper()
    if len(axes) == 3 and "Y" in axes and "X" in axes:
        si = next((i for i, a in enumerate(axes) if a in ("S", "C")), None)
        if si is not None:
            return np.moveaxis(arr, (axes.index("Y"), axes.index("X"), si), (0, 1, 2))
    if arr.shape[-1] == 4 and arr.shape[0] != 4:
        return arr
    if arr.shape[0] == 4 and arr.shape[-1] != 4:
        return np.moveaxis(arr, 0, -1)
    raise ValueError(f"Không xác định được trục CMYK: shape={arr.shape}, axes={axes}")

def read_tiff(raw):
    with tifffile.TiffFile(io.BytesIO(raw)) as tf:
        if not tf.pages:
            raise ValueError("TIFF không có trang.")
        page = tf.pages[0]
        arr = page.asarray()
        photo = page.photometric
        try:
            photo_num = int(photo)
        except Exception:
            photo_num = -1
        photo_name = getattr(photo, "name", str(photo)).lower()
        if photo_num != 5 and "separated" not in photo_name:
            raise ValueError(f"TIFF không khai báo Photometric Separated (CMYK): {photo_name}")
        if arr.dtype not in (np.uint8, np.uint16):
            raise ValueError(f"Chỉ hỗ trợ TIFF uint8/uint16, nhận được {arr.dtype}")
        samples = normalize_axes(arr, getattr(tf.series[0], "axes", ""))
        if samples.shape[2] != 4:
            raise ValueError(f"Cần đúng 4 kênh CMYK, file có {samples.shape[2]} samples.")
        dpi = None
        tag = page.tags.get("XResolution")
        if tag:
            try:
                v = tag.value
                dpi = float(v[0]) / float(v[1]) if isinstance(v, tuple) else float(v)
            except Exception:
                pass
        info = {
            "width": samples.shape[1], "height": samples.shape[0],
            "bits": samples.dtype.itemsize * 8, "dtype": samples.dtype,
            "axes": getattr(tf.series[0], "axes", "unknown"),
            "photometric": photo_name, "dpi": dpi, "pages": len(tf.pages)
        }
        return samples.copy(), info

def threshold_sample(dtype, percent):
    maxv = np.iinfo(dtype).max
    return int(np.ceil(float(percent) * maxv / 100.0) - 1)

def target_sample(dtype, percent):
    maxv = np.iinfo(dtype).max
    return int(np.rint(float(percent) * maxv / 100.0))

def analyze_and_build_fill_masks(samples, threshold, target, radius, min_local, min_share):
    """
    Candidate low-tone samples are positive and strictly below threshold.
    A channel is eligible only when its local neighborhood has sufficient
    absolute coverage and relative share. Existing 0% samples are never filled.
    """
    maxv = np.iinfo(samples.dtype).max
    coverage = samples.astype(np.float32) * (100.0 / maxv)
    size = max(3, int(radius) * 2 + 1)
    if size % 2 == 0:
        size += 1

    local_mean = np.stack(
        [uniform_filter(coverage[:, :, i], size=size, mode="reflect") for i in range(4)],
        axis=2
    )
    local_total = local_mean.sum(axis=2, keepdims=True)
    local_share = np.divide(
        local_mean, local_total,
        out=np.zeros_like(local_mean),
        where=local_total > 1e-8
    )

    cutoff = threshold_sample(samples.dtype, threshold)
    target_value = target_sample(samples.dtype, target)
    masks = {}
    rows = []

    for i, ch in enumerate(CHANNELS):
        plane = samples[:, :, i]
        low_positive = (plane > 0) & (plane <= cutoff)

        # Both tests must pass: local absolute ink support and local channel share.
        channel_supported = (
            (local_mean[:, :, i] >= float(min_local)) &
            (local_share[:, :, i] >= float(min_share) / 100.0)
        )
        fill_mask = low_positive & channel_supported
        rejected = low_positive & ~channel_supported
        masks[ch] = fill_mask

        low_values = coverage[:, :, i][low_positive]
        rows.append({
            "Kênh": ch,
            "Pixel dương dưới ngưỡng": int(low_positive.sum()),
            "Được đề xuất phủ": int(fill_mask.sum()),
            "Không phủ (kênh không đủ hỗ trợ cục bộ)": int(rejected.sum()),
            "Pixel 0% được giữ": int((plane == 0).sum()),
            "Pixel từ ngưỡng trở lên được giữ": int((plane > cutoff).sum()),
            "Tonal thấp nhỏ nhất (%)": round(float(low_values.min()), 5) if low_values.size else None,
            "Tonal thấp lớn nhất (%)": round(float(low_values.max()), 5) if low_values.size else None,
            "Tonal cục bộ trung bình (%)": round(float(local_mean[:, :, i][low_positive].mean()), 5) if low_values.size else None,
        })

    return masks, pd.DataFrame(rows), local_mean, local_share, cutoff, target_value

def preview_cmyk(samples):
    maxv = np.iinfo(samples.dtype).max
    u8 = np.rint(samples.astype(np.float64) * 255.0 / maxv).clip(0,255).astype(np.uint8)
    return Image.fromarray(u8, mode="CMYK").convert("RGB")

def neon_overlay(preview, masks, channels, opacity=0.72, max_side=2200):
    base = np.asarray(preview.convert("RGB"))
    h, w = base.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        size = (max(1, int(w*scale)), max(1, int(h*scale)))
        base = np.asarray(Image.fromarray(base).resize(size, Image.Resampling.LANCZOS)).copy()
    else:
        base = base.copy()
    out = base.copy()
    for ch in channels:
        mask = masks[ch]
        if scale < 1:
            mask = np.asarray(
                Image.fromarray(mask.astype(np.uint8)*255, mode="L").resize(
                    (out.shape[1], out.shape[0]), Image.Resampling.NEAREST
                )
            ) > 0
        out[mask] = (NEON[ch] * opacity + out[mask] * (1-opacity)).astype(np.uint8)
    return Image.fromarray(out)

def apply_fill(samples, masks, channels, target_value):
    result = samples.copy()
    changed = {}
    for i, ch in enumerate(CHANNELS):
        if ch not in channels:
            continue
        mask = masks[ch]
        before = result[:, :, i].copy()
        result[:, :, i][mask] = target_value
        changed[ch] = int(np.count_nonzero(before != result[:, :, i]))
    return result, changed

def verify_fill(before, after, masks, channels, threshold, target_value):
    cutoff = threshold_sample(before.dtype, threshold)
    rows = []
    for i, ch in enumerate(CHANNELS):
        b, a = before[:, :, i], after[:, :, i]
        if ch in channels:
            selected = masks[ch]
            outside = ~selected
            selected_ok = bool(np.all(a[selected] == target_value))
            outside_ok = bool(np.array_equal(a[outside], b[outside]))
            zeros_ok = bool(np.array_equal(a[b == 0], b[b == 0]))
            above_ok = bool(np.array_equal(a[b > cutoff], b[b > cutoff]))
            rows.append({
                "Kênh": ch,
                "Pixel được duyệt đạt mức phủ mục tiêu": selected_ok,
                "Pixel ngoài vùng chọn giữ nguyên": outside_ok,
                "Pixel 0% giữ nguyên": zeros_ok,
                "Pixel từ ngưỡng trở lên giữ nguyên": above_ok,
                "Số pixel-kênh thay đổi": int(np.count_nonzero(a != b)),
                "Kiểm chứng": selected_ok and outside_ok and zeros_ok and above_ok
            })
        else:
            rows.append({
                "Kênh": ch,
                "Pixel được duyệt đạt mức phủ mục tiêu": "Không xử lý",
                "Pixel ngoài vùng chọn giữ nguyên": bool(np.array_equal(a,b)),
                "Pixel 0% giữ nguyên": bool(np.array_equal(a[b == 0], b[b == 0])),
                "Pixel từ ngưỡng trở lên giữ nguyên": bool(np.array_equal(a[b > cutoff], b[b > cutoff])),
                "Số pixel-kênh thay đổi": 0,
                "Kiểm chứng": bool(np.array_equal(a,b))
            })
    return pd.DataFrame(rows)

def export_tiff(samples, dpi=None):
    bio = io.BytesIO()
    kwargs = {"photometric": "separated", "planarconfig": "contig", "metadata": {"axes": "YXS"}}
    if dpi:
        kwargs["resolution"] = (float(dpi), float(dpi))
        kwargs["resolutionunit"] = "INCH"
    tifffile.imwrite(bio, samples, **kwargs)
    return bio.getvalue()

st.title("🖨️ FLEXO DOT MASTER V2.4")
st.caption("ADAPTIVE COLOR-AWARE FILL · TARGET 3% · CMYK · PIXEL REVIEW")

with st.sidebar:
    st.header("Thiết lập phân tích")
    threshold = st.number_input("Ngưỡng phát hiện tonal (%)", 0.01, 20.0, 3.0, 0.1, format="%.2f")
    target = st.number_input("Mức phủ mục tiêu (%)", 0.1, 20.0, 3.0, 0.1, format="%.2f")
    show_channels = st.multiselect("Kênh Neon", list(CHANNELS), default=list(CHANNELS))
    opacity = st.slider("Độ đậm Neon", 0.15, 0.95, 0.72, 0.05)
    st.divider()
    st.subheader("Adaptive color channel")
    radius = st.slider("Bán kính phân tích lân cận (pixel)", 1, 30, 5)
    min_local = st.number_input("Mức mực cục bộ tối thiểu (%)", 0.0, 30.0, 0.5, 0.1)
    min_share = st.number_input("Tỷ trọng kênh cục bộ tối thiểu (%)", 0.0, 100.0, 5.0, 1.0)
    st.caption("Bộ lọc kênh dùng dữ liệu CMYK lân cận. Đây là heuristic, chưa phải AI nhận diện ngữ nghĩa đối tượng.")

uploaded = st.file_uploader("Tải TIFF CMYK gốc", type=["tif", "tiff"])
if uploaded is None:
    st.info("Bản V2.4 yêu cầu TIFF CMYK 4 kênh Photometric Separated, 8-bit hoặc 16-bit.")
    st.stop()
if not show_channels:
    st.warning("Chọn ít nhất một kênh Neon.")
    st.stop()

raw = uploaded.getvalue()
try:
    original, info = read_tiff(raw)
except Exception as e:
    st.error(f"Không đọc được file: {e}")
    st.stop()

masks, stats, local_mean, local_share, cutoff, target_value = analyze_and_build_fill_masks(
    original, float(threshold), float(target), int(radius), float(min_local), float(min_share)
)
preview = preview_cmyk(original)
total = sum(int(m.sum()) for m in masks.values())

st.subheader("1 · Thông tin file")
c1,c2,c3,c4 = st.columns(4)
c1.metric("Kích thước", f"{info['width']:,} × {info['height']:,} px")
c2.metric("Bit depth", f"{info['bits']}-bit")
c3.metric("Ngưỡng phát hiện", f"{threshold:g}%")
c4.metric("Mức phủ mục tiêu", f"{target:g}%")
st.caption(f"Photometric: {info['photometric']} · Axes: {info['axes']} · DPI: {info['dpi'] or 'không rõ'} · SHA-256: {sha256(raw)[:20]}…")

st.subheader("2 · Phân tích đủ bốn kênh CMYK")
st.dataframe(stats, use_container_width=True, hide_index=True)
st.info(
    f"Chỉ pixel dương dưới {threshold:g}% trên kênh có hỗ trợ màu cục bộ mới được đề xuất phủ lên {target:g}%. "
    "Pixel 0% không được tự tạo mực; pixel từ ngưỡng trở lên được giữ nguyên."
)

st.subheader("3 · Neon Review theo kênh")
overlay = neon_overlay(preview, masks, show_channels, opacity)
a,b = st.columns(2)
a.image(preview, caption="Ảnh gốc", use_container_width=True)
b.image(overlay, caption="Vùng được đề xuất phủ 3% (Neon theo kênh)", use_container_width=True)

with st.expander("Xem mặt nạ riêng từng kênh"):
    cols = st.columns(4)
    for i,ch in enumerate(CHANNELS):
        mask_img = Image.fromarray(masks[ch].astype(np.uint8)*255, mode="L")
        cols[i].image(mask_img, caption=f"{ch} · {int(masks[ch].sum()):,} pixel", use_container_width=True)

st.subheader("4 · Review và phủ theo màu chủ đạo")
st.warning(
    "Không xóa về 0%. Pixel được duyệt sẽ được nâng đúng kênh liên quan lên mức phủ mục tiêu. "
    "Kênh 0% không được tự thêm mực; kênh không đủ bằng chứng màu cục bộ sẽ không được đề xuất."
)
process_channels = st.multiselect(
    "Kênh được duyệt phủ",
    list(CHANNELS),
    default=list(CHANNELS),
    help="Cả C/M/Y/K luôn được phân tích. Chỉ kênh được duyệt mới được sửa."
)
select_all = st.checkbox(f"Chọn tất cả pixel-kênh được đề xuất ({total:,})")
confirm = st.checkbox("Tôi đã xem Neon và xác nhận tạo bản sao xử lý; không ghi đè file gốc.")

if st.button(
    f"Phủ pixel được duyệt lên {target:g}%",
    type="primary",
    disabled=(not process_channels or not select_all or not confirm or total == 0)
):
    cleaned, changed = apply_fill(original, masks, process_channels, target_value)
    verification = verify_fill(original, cleaned, masks, process_channels, float(threshold), target_value)
    st.session_state["v24_cleaned"] = cleaned
    st.session_state["v24_hash"] = sha256(raw)
    st.session_state["v24_verification"] = verification
    st.session_state["v24_changed"] = changed
    st.success("Đã tạo bản sao phủ màu. File gốc không bị ghi đè.")

cleaned = st.session_state.get("v24_cleaned")
if cleaned is not None and st.session_state.get("v24_hash") == sha256(raw):
    st.subheader("5 · Kiểm chứng trước và sau")
    after = preview_cmyk(cleaned)
    x,y = st.columns(2)
    x.image(preview, caption="Trước xử lý", use_container_width=True)
    y.image(after, caption="Sau xử lý", use_container_width=True)
    verification = st.session_state["v24_verification"]
    st.dataframe(verification, use_container_width=True, hide_index=True)
    all_ok = all(bool(v) for v in verification["Kiểm chứng"].tolist())
    if all_ok:
        st.success("Kiểm chứng đạt: pixel được duyệt đạt mức mục tiêu; pixel 0%, pixel ngoài mặt nạ và pixel từ ngưỡng trở lên được giữ nguyên.")
    else:
        st.error("Kiểm chứng không đạt. Không xuất file.")
    output = export_tiff(cleaned, info["dpi"])
    st.download_button(
        "Tải TIFF CMYK đã phủ",
        output,
        "FLEXO_DOT_MASTER_V2_4_ADAPTIVE_FILL.tif",
        "image/tiff",
        disabled=not all_ok
    )
    report = stats.to_csv(index=False) + "\n\n" + verification.to_csv(index=False)
    st.download_button(
        "Tải báo cáo CSV",
        report.encode("utf-8-sig"),
        "FLEXO_DOT_MASTER_V2_4_REPORT.csv",
        "text/csv"
    )
    if st.button("Hủy bản xử lý trong phiên"):
        for key in ("v24_cleaned", "v24_hash", "v24_verification", "v24_changed"):
            st.session_state.pop(key, None)
        st.rerun()

with st.expander("Giới hạn kỹ thuật trước khi sản xuất"):
    st.markdown("""
- V2.4 không xóa pixel xuống 0%. Nó chỉ nâng pixel dương dưới ngưỡng lên mức phủ mục tiêu trên những kênh được bộ lọc cục bộ đề xuất và người dùng duyệt.
- Pixel 0% được giữ nguyên để tránh tự tạo màu ở vùng trắng/không có mực.
- Pixel từ ngưỡng phát hiện trở lên được giữ nguyên.
- Kênh liên quan được suy ra bằng trung bình và tỷ trọng CMYK trong vùng lân cận. Đây là heuristic, chưa phải AI nhận diện đối tượng/segmentation.
- Bộ lọc có thể cần tinh chỉnh theo độ phân giải, cấu trúc ảnh, ICC profile và đặc tính tách màu. Hãy kiểm tra Neon trước khi xử lý.
- TIFF xuất chưa bảo toàn ICC profile, spot colors, overprint, multipage structure hoặc metadata RIP.
- Tonal coverage trong TIFF không đồng nghĩa trực tiếp với điểm tram vật lý do RIP tạo ra. Cần kiểm tra file đầu ra trên RIP/proof trước sản xuất.
""")
