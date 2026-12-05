import io
import hashlib
import numpy as np
import pandas as pd
import streamlit as st
import tifffile
from PIL import Image
from scipy.ndimage import minimum_filter, maximum_filter

st.set_page_config(page_title="FLEXO DOT MASTER V2.3", page_icon="🖨️", layout="wide")

CHANNELS = ("C", "M", "Y", "K")
NEON = {
    "C": np.array([0, 235, 255], dtype=np.uint8),
    "M": np.array([255, 0, 220], dtype=np.uint8),
    "Y": np.array([255, 238, 0], dtype=np.uint8),
    "K": np.array([255, 45, 45], dtype=np.uint8),
}
INTERSECTION_NEON = np.array([255, 120, 0], dtype=np.uint8)

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def normalize_axes(arr, axes):
    if arr.ndim != 3:
        raise ValueError(f"Yêu cầu TIFF 3 chiều (YXS hoặc SYX), shape={arr.shape}")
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
            raise ValueError(f"TIFF không khai báo CMYK Photometric Separated: {photo_name}")
        if arr.dtype not in (np.uint8, np.uint16):
            raise ValueError(f"Chỉ hỗ trợ uint8/uint16; file là {arr.dtype}")
        samples = normalize_axes(arr, getattr(tf.series[0], "axes", ""))
        if samples.shape[2] != 4:
            raise ValueError(f"Cần đúng 4 kênh CMYK, file có {samples.shape[2]} samples.")
        xres = page.tags.get("XResolution")
        dpi = None
        if xres:
            try:
                v = xres.value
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

def cutoff_for_threshold(dtype, threshold):
    maxv = np.iinfo(dtype).max
    return int(np.ceil(float(threshold) * maxv / 100.0) - 1)

def analyze_low_tone(samples, threshold):
    cutoff = cutoff_for_threshold(samples.dtype, threshold)
    masks, rows = {}, []
    total = samples.shape[0] * samples.shape[1]
    for i, ch in enumerate(CHANNELS):
        plane = samples[:, :, i]
        mask = (plane > 0) & (plane <= cutoff)
        masks[ch] = mask
        vals = plane[mask].astype(np.float64) * 100.0 / np.iinfo(samples.dtype).max
        rows.append({
            "Kênh": ch,
            "Pixel dương dưới ngưỡng": int(mask.sum()),
            "Pixel 0%": int((plane == 0).sum()),
            "Pixel từ ngưỡng trở lên": int((plane > cutoff).sum()),
            "Tỷ lệ cảnh báo (%)": round(float(mask.sum()) / total * 100, 6),
            "Tonal thấp TB (%)": round(float(vals.mean()), 5) if vals.size else None,
        })
    return masks, pd.DataFrame(rows), cutoff

def analyze_intersections(samples, min_active_channels=2, neighborhood=3):
    """
    Review-only heuristic:
    - pixel has at least N non-zero ink channels
    - dominant CMYK channel label changes within its local neighborhood
    Candidate masks are NOT automatic proof of an unwanted color fringe.
    They may include legitimate color transitions and must be visually reviewed.
    """
    coverage = samples.astype(np.float32) * (100.0 / np.iinfo(samples.dtype).max)
    active = coverage > 0
    active_count = active.sum(axis=2)
    dominant = np.argmax(coverage, axis=2).astype(np.uint8)
    size = int(neighborhood)
    if size < 3:
        size = 3
    if size % 2 == 0:
        size += 1
    local_min = minimum_filter(dominant, size=size, mode="nearest")
    local_max = maximum_filter(dominant, size=size, mode="nearest")
    transition = local_min != local_max
    multi_ink = active_count >= int(min_active_channels)
    shared_boundary = multi_ink & transition
    masks = {ch: (shared_boundary & active[:, :, i]) for i, ch in enumerate(CHANNELS)}
    rows = []
    for ch in CHANNELS:
        m = masks[ch]
        rows.append({
            "Kênh": ch,
            "Pixel giao thoa đề xuất": int(m.sum()),
            "Lưu ý": "Chỉ đề xuất Review; có thể là chuyển màu hợp lệ"
        })
    return masks, pd.DataFrame(rows), shared_boundary

def preview_cmyk(samples):
    maxv = np.iinfo(samples.dtype).max
    u8 = np.rint(samples.astype(np.float64) * 255.0 / maxv).clip(0, 255).astype(np.uint8)
    return Image.fromarray(u8, mode="CMYK").convert("RGB")

def make_overlay(preview, low_masks, intersection_masks, show_channels, opacity=0.72, max_side=2200):
    base = np.asarray(preview.convert("RGB"))
    h, w = base.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        size = (max(1, int(w*scale)), max(1, int(h*scale)))
        base = np.asarray(Image.fromarray(base).resize(size, Image.Resampling.LANCZOS)).copy()
    else:
        base = base.copy()
    out = base.copy()

    def resize_mask(mask):
        if scale >= 1:
            return mask
        return np.asarray(Image.fromarray(mask.astype(np.uint8)*255, mode="L").resize(
            (out.shape[1], out.shape[0]), Image.Resampling.NEAREST
        )) > 0

    # Low-tone flags use channel colors.
    for ch in show_channels:
        m = resize_mask(low_masks[ch])
        out[m] = (NEON[ch] * opacity + out[m] * (1-opacity)).astype(np.uint8)

    # Intersection candidates use orange, layered after low-tone colors.
    union = np.zeros((h, w), dtype=bool)
    for ch in show_channels:
        union |= intersection_masks[ch]
    union = resize_mask(union)
    out[union] = (INTERSECTION_NEON * opacity + out[union] * (1-opacity)).astype(np.uint8)
    return Image.fromarray(out)

def remove_selected(samples, low_masks, intersection_masks,
                    channels, remove_low, remove_intersection):
    result = samples.copy()
    changed = {}
    for i, ch in enumerate(CHANNELS):
        if ch not in channels:
            continue
        mask = np.zeros(samples.shape[:2], dtype=bool)
        if remove_low:
            mask |= low_masks[ch]
        if remove_intersection:
            mask |= intersection_masks[ch]
        before = result[:, :, i].copy()
        result[:, :, i][mask] = 0
        changed[ch] = int(np.count_nonzero(before != result[:, :, i]))
    return result, changed

def verify_result(before, after, low_masks, intersection_masks,
                  channels, remove_low, remove_intersection, threshold):
    cutoff = cutoff_for_threshold(before.dtype, threshold)
    rows = []
    for i, ch in enumerate(CHANNELS):
        b, a = before[:, :, i], after[:, :, i]
        if ch not in channels:
            rows.append({"Kênh": ch, "Kết quả": "Không chọn xử lý", "Kiểm chứng": bool(np.array_equal(a,b))})
            continue
        selected = np.zeros(b.shape, dtype=bool)
        if remove_low:
            selected |= low_masks[ch]
        if remove_intersection:
            selected |= intersection_masks[ch]
        unselected = ~selected
        rows.append({
            "Kênh": ch,
            "Pixel được chọn đã về 0%": bool(np.all(a[selected] == 0)),
            "Pixel ngoài vùng chọn giữ nguyên": bool(np.array_equal(a[unselected], b[unselected])),
            "Số pixel-kênh thay đổi": int(np.count_nonzero(a != b)),
            "Kiểm chứng": bool(np.all(a[selected] == 0) and np.array_equal(a[unselected], b[unselected]))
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

st.title("🖨️ FLEXO DOT MASTER V2.3")
st.caption("PRECISE CMYK CLEANUP · COLOR INTERSECTION REVIEW · NO ARTIFICIAL 3% OUTLINE")

with st.sidebar:
    st.header("Thiết lập")
    threshold = st.number_input("Ngưỡng tram thấp (%)", 0.01, 20.0, 3.0, 0.1, format="%.2f")
    show_channels = st.multiselect("Kênh hiển thị", list(CHANNELS), default=list(CHANNELS))
    opacity = st.slider("Độ đậm Neon", 0.15, 0.95, 0.72, 0.05)
    st.divider()
    st.subheader("Phát hiện giao thoa màu")
    min_active = st.selectbox("Số kênh mực cùng hiện diện tối thiểu", [2, 3, 4], index=0)
    neighborhood = st.select_slider("Kích thước vùng lân cận", options=[3, 5, 7, 9, 11], value=3)
    st.caption("Bộ phát hiện giao thoa là heuristic theo CMYK và biến thiên kênh chủ đạo; chỉ tạo vùng Review, không tự xóa.")

uploaded = st.file_uploader("Tải TIFF CMYK gốc", type=["tif", "tiff"])
if uploaded is None:
    st.info("Tải TIFF CMYK 4 kênh Photometric Separated để bắt đầu.")
    st.stop()
if not show_channels:
    st.warning("Chọn ít nhất một kênh để hiển thị Neon.")
    st.stop()

raw = uploaded.getvalue()
try:
    original, info = read_tiff(raw)
except Exception as e:
    st.error(f"Không đọc được TIFF: {e}")
    st.stop()

preview = preview_cmyk(original)
low_masks, low_stats, cutoff = analyze_low_tone(original, float(threshold))
intersection_masks, intersection_stats, intersection_union = analyze_intersections(
    original, min_active_channels=min_active, neighborhood=neighborhood
)
low_total = sum(int(m.sum()) for m in low_masks.values())
intersection_total = sum(int(intersection_masks[ch].sum()) for ch in CHANNELS)

st.subheader("1 · Thông tin file")
a,b,c,d = st.columns(4)
a.metric("Kích thước", f"{info['width']:,} × {info['height']:,} px")
b.metric("Bit depth", f"{info['bits']}-bit")
c.metric("Pixel tram thấp", f"{low_total:,}")
d.metric("Pixel giao thoa đề xuất", f"{intersection_total:,}")
st.caption(f"Photometric: {info['photometric']} · Axes: {info['axes']} · DPI: {info['dpi'] or 'không rõ'} · SHA-256: {sha256(raw)[:20]}…")

st.subheader("2 · Phân tích tram thấp trên đủ CMYK")
st.dataframe(low_stats, use_container_width=True, hide_index=True)
st.info(
    f"Pixel dương dưới {threshold:g}% được đề xuất xóa trên từng kênh khi người dùng duyệt. "
    "Pixel 0% được giữ nguyên."
)

st.subheader("3 · Phân tích vùng giao thoa màu")
st.dataframe(intersection_stats, use_container_width=True, hide_index=True)
st.warning(
    "Vùng cam là ứng viên giao thoa, không phải kết luận chắc chắn có lỗi in. "
    "Thuật toán dựa trên số kênh mực cùng hiện diện và sự thay đổi kênh chủ đạo lân cận. "
    "Nó có thể đánh dấu cả vùng chuyển màu hợp lệ; bắt buộc Review trước khi xóa."
)

st.subheader("4 · Neon Review")
overlay = make_overlay(preview, low_masks, intersection_masks, show_channels, opacity)
p1,p2 = st.columns(2)
p1.image(preview, caption="Ảnh gốc", use_container_width=True)
p2.image(overlay, caption="Neon: màu theo kênh = tram thấp; cam = vùng giao thoa cần Review", use_container_width=True)

with st.expander("Xem riêng mặt nạ từng kênh"):
    cols = st.columns(4)
    for i,ch in enumerate(CHANNELS):
        cols[i].image(Image.fromarray(low_masks[ch].astype(np.uint8)*255), caption=f"{ch} · tram thấp", use_container_width=True)
        cols[i].image(Image.fromarray(intersection_masks[ch].astype(np.uint8)*255), caption=f"{ch} · giao thoa", use_container_width=True)

st.subheader("5 · Chọn cách xử lý")
remove_low = st.checkbox(f"A. Xóa pixel dương dưới {threshold:g}% về 0%")
remove_intersection = st.checkbox(
    "B. Cho phép xóa pixel tại vùng giao thoa màu, kể cả tonal từ 3% trở lên",
    value=False
)
if remove_intersection:
    st.error(
        "Chế độ B có thể xóa pixel từ 3% trở lên. Chỉ bật sau khi đã kiểm tra lớp Neon cam. "
        "Không tạo viền mới; chỉ xóa đúng pixel giao thoa được chọn."
    )

process_channels = st.multiselect(
    "Kênh được duyệt xử lý",
    list(CHANNELS),
    default=list(CHANNELS),
    help="Cả bốn kênh luôn được phân tích. Chọn kênh tại đây để cho phép xóa."
)
select_all = st.checkbox("Chọn tất cả pixel ứng viên trong các nhóm xử lý đã bật")
confirm = st.checkbox("Tôi đã Review và xác nhận xử lý bản sao; không ghi đè file gốc.")

if st.button(
    "Tạo bản xử lý xem trước",
    type="primary",
    disabled=(not (remove_low or remove_intersection) or not process_channels or not select_all or not confirm)
):
    cleaned, changed = remove_selected(
        original, low_masks, intersection_masks, process_channels,
        remove_low, remove_intersection
    )
    verification = verify_result(
        original, cleaned, low_masks, intersection_masks, process_channels,
        remove_low, remove_intersection, float(threshold)
    )
    st.session_state["v23_cleaned"] = cleaned
    st.session_state["v23_hash"] = sha256(raw)
    st.session_state["v23_verification"] = verification
    st.session_state["v23_changed"] = changed
    st.success("Đã tạo bản sao xử lý; ảnh gốc không bị ghi đè.")

cleaned = st.session_state.get("v23_cleaned")
if cleaned is not None and st.session_state.get("v23_hash") == sha256(raw):
    st.subheader("6 · Kiểm chứng trước / sau")
    after = preview_cmyk(cleaned)
    x,y = st.columns(2)
    x.image(preview, caption="Trước xử lý", use_container_width=True)
    y.image(after, caption="Sau xử lý", use_container_width=True)
    verification = st.session_state["v23_verification"]
    st.dataframe(verification, use_container_width=True, hide_index=True)
    all_ok = all(bool(v) for v in verification["Kiểm chứng"].tolist())
    if all_ok:
        st.success("Kiểm chứng đạt: chỉ các pixel-kênh đã chọn bị thay đổi; các pixel ngoài vùng chọn được giữ nguyên.")
    else:
        st.error("Kiểm chứng không đạt. Không xuất file.")
    out = export_tiff(cleaned, info["dpi"])
    st.download_button(
        "Tải TIFF CMYK đã xử lý",
        out,
        "FLEXO_DOT_MASTER_V2_3_PROCESSED.tif",
        "image/tiff",
        disabled=not all_ok
    )
    csv = low_stats.to_csv(index=False) + "\n\n" + intersection_stats.to_csv(index=False) + "\n\n" + verification.to_csv(index=False)
    st.download_button("Tải báo cáo CSV", csv.encode("utf-8-sig"), "FLEXO_DOT_MASTER_V2_3_REPORT.csv", "text/csv")
    if st.button("Hủy bản xử lý"):
        for key in ("v23_cleaned", "v23_hash", "v23_verification", "v23_changed"):
            st.session_state.pop(key, None)
        st.rerun()

with st.expander("Giới hạn kỹ thuật trước khi dùng sản xuất"):
    st.markdown("""
- Chỉ nhận TIFF CMYK 4 kênh, Photometric Separated, 8-bit hoặc 16-bit.
- Phân tích đủ C/M/Y/K; lựa chọn kênh chỉ giới hạn thao tác được duyệt.
- Không có thuật toán nào trong bản này tự sinh viền 3%. Chế độ xóa chỉ đặt pixel đã chọn về 0.
- Bộ phát hiện giao thoa màu hiện là heuristic dựa trên số kênh mực cùng hiện diện và thay đổi kênh chủ đạo lân cận. Nó không hiểu ngữ nghĩa đối tượng và có thể đánh dấu vùng chuyển màu hợp lệ.
- Vùng giao thoa được đưa ra Review; không tự xóa.
- TIFF xuất chưa bảo toàn ICC profile, spot colors, overprint, multipage structure hoặc metadata RIP.
- Tonal coverage dưới 3% không đồng nghĩa điểm tram vật lý dưới 3%; phân tích AM/FM/LPI cần raster screening đầu ra RIP.
- Bắt buộc kiểm tra TIFF xuất trên RIP/proof trước khi sản xuất.
""")
