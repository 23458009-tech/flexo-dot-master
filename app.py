import io
import math
import hashlib
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageCms
import tifffile
import fitz

st.set_page_config(
    page_title="FLEXO DOT MASTER V2.0",
    page_icon="🖨️",
    layout="wide",
)

CHANNELS = ("C", "M", "Y", "K")
NEON = {
    "C": (0, 235, 255),       # cyan neon
    "M": (255, 0, 220),       # magenta neon
    "Y": (255, 238, 0),       # yellow neon
    "K": (255, 40, 40),       # red neon
}

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def _to_hwc(arr: np.ndarray, axes: Optional[str] = None):
    """Normalize TIFF samples to H x W x Samples where possible."""
    arr = np.asarray(arr)
    if arr.ndim == 2:
        return arr, "GRAY"
    if arr.ndim != 3:
        raise ValueError(f"Không hỗ trợ TIFF có {arr.ndim} chiều.")
    if axes:
        axes = axes.upper()
        if "Y" in axes and "X" in axes and "S" in axes:
            yi, xi, si = axes.index("Y"), axes.index("X"), axes.index("S")
            return np.moveaxis(arr, (yi, xi, si), (0, 1, 2)), "HWC"
        if "Y" in axes and "X" in axes and "C" in axes:
            yi, xi, ci = axes.index("Y"), axes.index("X"), axes.index("C")
            return np.moveaxis(arr, (yi, xi, ci), (0, 1, 2)), "HWC"
    # Common planar TIFF: S,Y,X or C,Y,X
    if arr.shape[0] in (3, 4, 5):
        return np.moveaxis(arr, 0, -1), "HWC"
    if arr.shape[-1] in (3, 4, 5):
        return arr, "HWC"
    raise ValueError(f"Không xác định được trục kênh màu TIFF: shape={arr.shape}, axes={axes}")

def read_tiff(raw: bytes):
    with tifffile.TiffFile(io.BytesIO(raw)) as tf:
        page = tf.pages[0]
        arr = page.asarray()
        axes = getattr(tf.series[0], "axes", None)
        photo_obj = page.photometric
        photometric = getattr(photo_obj, "name", str(photo_obj)).lower()
        try:
            photo_value = int(photo_obj)
        except Exception:
            photo_value = -1
        is_separated = ("separated" in photometric) or (photo_value == 5)
        dtype = arr.dtype
        if dtype not in (np.uint8, np.uint16):
            raise ValueError(f"TIFF hiện hỗ trợ uint8/uint16; file đang là {dtype}.")
        normalized, layout = _to_hwc(arr, axes)
        if layout == "GRAY":
            mode = "GRAY"
            samples = normalized[:, :, None]
        else:
            samples = normalized
            spp = samples.shape[2]
            if is_separated and spp >= 4:
                mode = "CMYK"
                samples = samples[:, :, :4]
            elif spp == 4:
                # 4-channel non-separated TIFF is commonly RGBA; do not mislabel as CMYK.
                mode = "RGBA"
                samples = samples[:, :, :4]
            elif spp == 3:
                mode = "RGB"
                samples = samples[:, :, :3]
            elif spp == 1:
                mode = "GRAY"
                samples = samples[:, :, :1]
            else:
                raise ValueError(f"Không hỗ trợ {spp} samples/pixel.")
        info = {
            "format": "TIFF",
            "source_mode": mode,
            "dtype": str(dtype),
            "bits": dtype.itemsize * 8,
            "width": int(samples.shape[1]),
            "height": int(samples.shape[0]),
            "photometric": photometric,
            "axes": axes or "unknown",
            "resolution": getattr(page, "tags", {}).get("XResolution").value
                if getattr(page, "tags", {}).get("XResolution") else None,
        }
        return samples, info

def read_raster(raw: bytes, filename: str):
    im = Image.open(io.BytesIO(raw))
    im.seek(0)
    mode = im.mode
    if mode == "CMYK":
        arr = np.asarray(im, dtype=np.uint8)
        info = {"format": im.format or "IMAGE", "source_mode": "CMYK", "dtype": "uint8",
                "bits": 8, "width": im.width, "height": im.height,
                "photometric": "CMYK Pillow", "axes": "HWC", "resolution": im.info.get("dpi")}
        return arr, info
    if mode in ("RGB", "RGBA", "L", "LA", "P", "1"):
        rgb = im.convert("RGB")
        arr = np.asarray(rgb, dtype=np.uint8)
        info = {"format": im.format or "IMAGE", "source_mode": "RGB_ESTIMATE",
                "dtype": "uint8", "bits": 8, "width": im.width, "height": im.height,
                "photometric": "RGB", "axes": "HWC", "resolution": im.info.get("dpi")}
        return arr, info
    raise ValueError(f"Chế độ ảnh {mode} chưa được hỗ trợ.")

def load_input(uploaded, pdf_page=0, pdf_dpi=300):
    raw = uploaded.getvalue()
    name = uploaded.name.lower()
    if name.endswith((".tif", ".tiff")):
        arr, info = read_tiff(raw)
        return arr, info, raw
    if name.endswith(".pdf"):
        doc = fitz.open(stream=raw, filetype="pdf")
        if pdf_page < 0 or pdf_page >= len(doc):
            raise ValueError("Trang PDF không hợp lệ.")
        page = doc.load_page(pdf_page)
        pix = page.get_pixmap(matrix=fitz.Matrix(pdf_dpi/72, pdf_dpi/72), alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
        info = {"format": "PDF raster", "source_mode": "RGB_ESTIMATE", "dtype": "uint8",
                "bits": 8, "width": pix.width, "height": pix.height,
                "photometric": "PDF rendered RGB", "axes": "HWC", "resolution": pdf_dpi,
                "pdf_pages": len(doc)}
        return arr, info, raw
    arr, info = read_raster(raw, uploaded.name)
    return arr, info, raw

def to_cmyk_coverage(samples: np.ndarray, info: dict):
    mode = info["source_mode"]
    if mode == "CMYK":
        maxv = np.iinfo(samples.dtype).max
        # In conventional CMYK sample data, 0 means no ink and max means full ink.
        cov = samples.astype(np.float32) * (100.0 / maxv)
        preview_samples = np.clip(np.rint(samples.astype(np.float32) * (255.0 / maxv)), 0, 255).astype(np.uint8)
        preview = Image.fromarray(preview_samples, mode="CMYK").convert("RGB")
        quality = "CMYK nguồn: đọc trực tiếp giá trị kênh."
        return cov, preview, quality, "native"
    if mode == "RGBA":
        rgb = samples[:, :, :3].astype(np.uint8)
        rgb_image = Image.fromarray(rgb, mode="RGB")
        cmyk = np.asarray(rgb_image.convert("CMYK"), dtype=np.uint8)
        cov = cmyk.astype(np.float32) * (100.0 / 255.0)
        return cov, rgb_image, "TIFF RGBA: bỏ alpha để xem ảnh và chuyển CMYK ước tính.", "estimated"
    if mode in ("RGB_ESTIMATE", "RGB"):
        rgb = Image.fromarray(samples.astype(np.uint8), mode="RGB")
        cmyk = np.asarray(rgb.convert("CMYK"), dtype=np.uint8)
        cov = cmyk.astype(np.float32) * (100.0 / 255.0)
        quality = "RGB/PDF: CMYK ước tính bằng chuyển đổi Pillow mặc định; không phải phép đo separation ICC sản xuất."
        return cov, rgb, quality, "estimated"
    if mode == "GRAY":
        gray = samples[:, :, 0].astype(np.float32)
        # Grayscale is represented as K-only estimate; RGB preview for display.
        k = 100.0 - gray * (100.0 / np.iinfo(samples.dtype).max)
        cov = np.zeros((*gray.shape, 4), dtype=np.float32)
        cov[:, :, 3] = k
        preview = Image.fromarray(samples[:, :, 0].astype(np.uint8), mode="L").convert("RGB")
        return cov, preview, "Grayscale: ánh xạ sang kênh K ước tính.", "estimated"
    raise ValueError("Không thể chuyển nguồn thành dữ liệu CMYK phân tích.")

def build_masks(coverage, threshold, selected_channels):
    masks = {}
    max_stats = []
    for idx, channel in enumerate(CHANNELS):
        if channel not in selected_channels:
            continue
        plane = coverage[:, :, idx]
        # Strictly positive and strictly below threshold; 0% is excluded.
        mask = (plane > 0.0) & (plane < threshold)
        masks[channel] = mask
        count = int(np.count_nonzero(mask))
        total = int(mask.size)
        max_stats.append({
            "Kênh": channel,
            "Pixel dưới ngưỡng": count,
            "Tổng pixel": total,
            "Tỷ lệ pixel (%)": round(count / total * 100.0, 5) if total else 0.0,
            "Pixel 0%": int(np.count_nonzero(plane == 0.0)),
            "Pixel từ ngưỡng trở lên": int(np.count_nonzero(plane >= threshold)),
            "Tram thấp TB (%)": round(float(plane[mask].mean()), 4) if count else None,
            "Tram thấp nhỏ nhất (%)": round(float(plane[mask].min()), 4) if count else None,
            "Tram thấp lớn nhất (%)": round(float(plane[mask].max()), 4) if count else None,
        })
    return masks, pd.DataFrame(max_stats)

def make_preview(preview, masks, selected_channels, opacity=0.68, outline=False, max_side=2200):
    base = np.asarray(preview.convert("RGB")).copy()
    h, w = base.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        new_size = (max(1, int(w*scale)), max(1, int(h*scale)))
        base_img = Image.fromarray(base).resize(new_size, Image.Resampling.LANCZOS)
        base = np.asarray(base_img).copy()
    else:
        scale = 1.0
    overlay = base.copy()
    for ch in selected_channels:
        if ch not in masks:
            continue
        mask = masks[ch]
        if scale != 1.0:
            m = Image.fromarray((mask.astype(np.uint8)*255), mode="L")
            mask = np.asarray(m.resize((base.shape[1], base.shape[0]), Image.Resampling.NEAREST)) > 0
        color = np.array(NEON[ch], dtype=np.uint8)
        if outline:
            # Outline mask using erosion; keeps underlying detail visible.
            import cv2
            u8 = mask.astype(np.uint8)
            eroded = cv2.erode(u8, np.ones((3,3), np.uint8), iterations=1)
            edge = mask & (eroded == 0)
            overlay[edge] = color
        else:
            overlay[mask] = (color * opacity + overlay[mask] * (1-opacity)).astype(np.uint8)
    return Image.fromarray(overlay)

def apply_operation(coverage, masks, selected_channels, action, threshold):
    out = coverage.copy()
    changed = {}
    for idx, ch in enumerate(CHANNELS):
        if ch not in selected_channels or ch not in masks:
            continue
        mask = masks[ch]
        plane = out[:, :, idx]
        before = plane.copy()
        if action == "remove":
            plane[mask] = 0.0
        elif action == "fill":
            plane[mask] = threshold
        else:
            raise ValueError("Thao tác không hợp lệ.")
        changed[ch] = int(np.count_nonzero(before != plane))
    return out, changed

def coverage_to_uint(coverage, dtype):
    maxv = np.iinfo(dtype).max
    return np.clip(np.rint(coverage * maxv / 100.0), 0, maxv).astype(dtype)

def export_tiff_cmyk(coverage, source_dtype, dpi=None):
    arr = coverage_to_uint(coverage, source_dtype)
    bio = io.BytesIO()
    # TIFF photometric separated, contiguous CMYK samples.
    kwargs = {"photometric": "separated", "planarconfig": "contig", "metadata": {"axes": "YXS"}}
    if dpi:
        try:
            kwargs["resolution"] = (float(dpi), float(dpi))
            kwargs["resolutionunit"] = "INCH"
        except Exception:
            pass
    tifffile.imwrite(bio, arr, **kwargs)
    return bio.getvalue()

def make_csv(masks, coverage):
    rows = []
    for ci, ch in enumerate(CHANNELS):
        if ch not in masks:
            continue
        m = masks[ch]
        vals = coverage[:, :, ci][m]
        rows.append({
            "Channel": ch,
            "Flagged_pixels": int(m.sum()),
            "Image_pixels": int(m.size),
            "Flagged_percent": float(m.mean()*100.0),
            "Mean_tonal_percent": float(vals.mean()) if vals.size else 0.0,
            "Min_tonal_percent": float(vals.min()) if vals.size else 0.0,
            "Max_tonal_percent": float(vals.max()) if vals.size else 0.0,
        })
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")

st.title("🖨️ FLEXO DOT MASTER V2.0")
st.caption("PIXEL INSPECTION TEST · CMYK low-tone detection · Neon review · Controlled correction")

with st.sidebar:
    st.header("Thiết lập phân tích")
    threshold = st.number_input("Ngưỡng tonal (%)", min_value=0.01, max_value=20.0, value=3.0, step=0.1, format="%.2f")
    channels = st.multiselect("Kênh phân tích", list(CHANNELS), default=list(CHANNELS))
    neon_mode = st.radio("Hiển thị cảnh báo", ["Tô neon", "Viền neon"])
    opacity = st.slider("Độ đậm Neon", 0.15, 0.95, 0.68, 0.05)
    st.divider()
    st.caption("Quy ước: C = cyan, M = magenta, Y = yellow, K = black. Pixel đúng 0% không bị đánh dấu.")

uploaded = st.file_uploader("Tải ảnh để kiểm tra", type=["tif", "tiff", "png", "jpg", "jpeg", "pdf"])

if uploaded is None:
    st.info("Tải một file để bắt đầu kiểm tra. Khuyến nghị dùng TIFF CMYK gốc để đo trực tiếp từng kênh.")
    st.stop()

pdf_page, pdf_dpi = 0, 300
if uploaded.name.lower().endswith(".pdf"):
    p1, p2 = st.columns(2)
    with p1:
        pdf_page = int(st.number_input("Trang PDF (bắt đầu từ 1)", min_value=1, value=1)) - 1
    with p2:
        pdf_dpi = st.selectbox("DPI raster hóa PDF", [150, 200, 300, 400, 600], index=2)

try:
    samples, info, original_bytes = load_input(uploaded, pdf_page, pdf_dpi)
    coverage, preview, quality, measurement_mode = to_cmyk_coverage(samples, info)
except Exception as exc:
    st.error(f"Không đọc được file: {exc}")
    st.stop()

if coverage.ndim != 3 or coverage.shape[2] != 4:
    st.error("Không tạo được dữ liệu CMYK 4 kênh để phân tích.")
    st.stop()
if not channels:
    st.warning("Chọn ít nhất một kênh CMYK.")
    st.stop()

masks, stats_df = build_masks(coverage, float(threshold), channels)

st.subheader("1 · Thông tin file")
a, b, c, d = st.columns(4)
a.metric("Kích thước", f"{info['width']:,} × {info['height']:,} px")
b.metric("Bit depth", f"{info['bits']}-bit")
c.metric("Hệ màu nguồn", info["source_mode"])
d.metric("Ngưỡng", f"{threshold:g}%")
st.caption(f"Định dạng: {info['format']} · Kiểu dữ liệu: {info['dtype']} · Photometric: {info['photometric']} · SHA-256: {sha256(original_bytes)[:16]}…")
if measurement_mode == "estimated":
    st.warning(quality + " Không dùng số liệu ước tính này làm xác nhận separation sản xuất.")
else:
    st.success(quality)
if info["source_mode"] == "CMYK" and info["bits"] == 16:
    st.info("TIFF CMYK 16-bit được giữ ở 16-bit trong dữ liệu phân tích và file xuất. Bản xem trước có thể được giản lược để hiển thị.")

st.subheader("2 · Thống kê pixel dưới ngưỡng")
st.dataframe(stats_df, use_container_width=True, hide_index=True)
total_flagged = sum(int(m.sum()) for m in masks.values())
st.metric("Tổng pixel cảnh báo trên các kênh đã chọn", f"{total_flagged:,}")

st.subheader("3 · Neon Pixel Map")
st.caption("Màu cảnh báo theo kênh: Cyan, Magenta, Yellow và Red cho kênh K. Bản đồ chỉ là lớp xem trước, không được ghi vào file xuất.")
overlay = make_preview(preview, masks, channels, opacity, neon_mode == "Viền neon")
left, right = st.columns([1.5, 1])
with left:
    st.image(overlay, caption="Ảnh gốc + bản đồ pixel cảnh báo", use_container_width=True)
with right:
    st.image(preview, caption="Ảnh gốc", use_container_width=True)

st.subheader("4 · Review và xử lý")
st.warning("Đây là chế độ Review: hệ thống chỉ phát hiện pixel có tonal dương dưới ngưỡng. Chưa có AI ngữ nghĩa trong bản kiểm tra này; không tự suy đoán pixel nào là chi tiết quan trọng.")
select_all = st.checkbox(f"Chọn tất cả pixel dưới {threshold:g}% trong các kênh đang bật")
selected_channels = channels
if select_all:
    st.success(f"Đã chọn {total_flagged:,} pixel-kênh để xử lý.")
else:
    st.info("Chưa chọn toàn bộ. Bạn có thể chọn kênh cần xử lý ở mục bên dưới.")
    selected_channels = st.multiselect("Chọn kênh áp dụng", channels, default=channels, key="edit_channels")

action_label = st.radio("Thao tác", ["Xóa tram (đặt về 0%)", f"Phủ tram (nâng lên {threshold:g}%)"], horizontal=True)
action = "remove" if action_label.startswith("Xóa") else "fill"
confirm = st.checkbox("Tôi xác nhận áp dụng thao tác lên toàn bộ pixel được chọn. File gốc không bị ghi đè.")
if st.button("Tạo bản xử lý xem trước", type="primary",
              disabled=(not confirm or total_flagged == 0 or (not select_all and not selected_channels))):
    chosen = channels if select_all else selected_channels
    edited, changed = apply_operation(coverage, masks, chosen, action, float(threshold))
    st.session_state["fdm_v2_edited"] = edited
    st.session_state["fdm_v2_changed"] = changed
    st.session_state["fdm_v2_source_hash"] = sha256(original_bytes)
    st.session_state["fdm_v2_action"] = action
    st.success("Đã tạo bản xử lý trong bộ nhớ. File gốc vẫn nguyên vẹn.")

edited = st.session_state.get("fdm_v2_edited")
if edited is not None and st.session_state.get("fdm_v2_source_hash") == sha256(original_bytes):
    st.subheader("5 · Kiểm tra trước / sau")
    # Preview generated from edited CMYK coverage. For display only.
    edited_u8 = coverage_to_uint(edited, np.uint8)
    after_preview = Image.fromarray(edited_u8, mode="CMYK").convert("RGB")
    before_col, after_col = st.columns(2)
    before_col.image(preview, caption="Trước xử lý", use_container_width=True)
    after_col.image(after_preview, caption="Sau xử lý (xem trước)", use_container_width=True)

    # Verify selected channel values after correction.
    verify_masks, verify_stats = build_masks(edited, float(threshold), channels)
    st.markdown("**Kiểm tra lại pixel dưới ngưỡng sau xử lý**")
    st.dataframe(verify_stats, use_container_width=True, hide_index=True)

    dpi = info.get("resolution")
    out_bytes = export_tiff_cmyk(edited, samples.dtype, dpi if isinstance(dpi, (int, float)) else None)
    st.download_button("Tải TIFF CMYK đã xử lý", out_bytes,
                       file_name="flexo_dot_master_pixel_processed.tif", mime="image/tiff")
    st.download_button("Tải báo cáo CSV", make_csv(masks, coverage),
                       file_name="flexo_dot_master_pixel_report.csv", mime="text/csv")
    if st.button("Hủy bản xử lý và quay về ảnh gốc"):
        for key in ("fdm_v2_edited", "fdm_v2_changed", "fdm_v2_source_hash", "fdm_v2_action"):
            st.session_state.pop(key, None)
        st.rerun()

with st.expander("Giới hạn kỹ thuật cần biết trước khi dùng sản xuất"):
    st.markdown("""
- Bản này là **Pixel Inspection Test**, chưa tích hợp AI Cloud, AI segmentation hoặc AI detail protection.
- TIFF CMYK được đọc trực tiếp khi TIFF khai báo photometric Separated và có 4 kênh. Cần xác minh file TIFF thực tế, ICC, inkset và quy ước dữ liệu trước khi dùng sản xuất.
- RGB, PNG, JPG và PDF được chuyển sang CMYK ước tính bằng Pillow; số liệu không phải separation ICC đã được nhà in phê duyệt.
- PDF được raster hóa trang đã chọn; không bảo toàn vector, font, spot color, overprint, transparency hoặc cấu trúc separation.
- Phát hiện dưới ngưỡng không đồng nghĩa với phát hiện điểm tram vật lý do RIP tạo ra. Muốn kiểm tra AM/FM/LPI, cần phân tích raster screening từ RIP.
- File TIFF xuất là CMYK được tái tạo từ coverage; ICC profile nguồn và metadata sản xuất chưa được nhúng/bảo toàn. Hãy kiểm tra bằng RIP và proof trước khi sử dụng.
- Chế độ phủ đặt mọi pixel dương dưới ngưỡng thành đúng ngưỡng; đây là phép hiệu chỉnh trực tiếp, không phải thuật toán bảo toàn chuyển sắc.
""")
