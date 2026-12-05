# FLEXO DOT MASTER V2.8 - CMYK Pixel Inspection
# Streamlit application. Review-first: inspect masks and proposals before exporting.
# NOTE: RGB/PNG/JPG/PDF inputs do not contain reliable original CMYK separations.
# For production-grade channel inspection, use an original CMYK TIFF.

from __future__ import annotations

import io
import math
import zipfile
from dataclasses import dataclass
from typing import Dict, Tuple, Optional

import numpy as np
import pandas as pd
import streamlit as st
import tifffile
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from skimage.segmentation import slic

APP_VERSION = "2.8"
CHANNELS = ("C", "M", "Y", "K")
NEON = {
    "C": (0, 235, 255),
    "M": (255, 0, 220),
    "Y": (255, 238, 0),
    "K": (255, 45, 45),
}

st.set_page_config(
    page_title="FLEXO DOT MASTER",
    page_icon="🖨️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .main .block-container {padding-top: 1.5rem; padding-bottom: 2rem;}
    div[data-testid="stMetric"] {background: rgba(120,120,120,.06); padding: 12px; border-radius: 10px;}
    </style>
    """,
    unsafe_allow_html=True,
)


@dataclass
class SourceImage:
    cmyk: np.ndarray
    rgb: np.ndarray
    width: int
    height: int
    dpi_x: float
    dpi_y: float
    source_mode: str
    exact_cmyk: bool
    warnings: list[str]


def pil_rgb_array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"), dtype=np.uint8)


def read_tiff_cmyk(raw: bytes) -> SourceImage:
    warnings = []
    with tifffile.TiffFile(io.BytesIO(raw)) as tf:
        page = tf.pages[0]
        arr = page.asarray()
        photometric = int(page.photometric) if page.photometric is not None else -1
        xres = page.tags.get("XResolution")
        yres = page.tags.get("YResolution")
        unit = page.tags.get("ResolutionUnit")
        dpi_x = float(xres.value[0] / xres.value[1]) if xres else 72.0
        dpi_y = float(yres.value[0] / yres.value[1]) if yres else dpi_x
        if unit and int(unit.value) == 3:  # centimeter -> inch
            dpi_x *= 2.54
            dpi_y *= 2.54
        elif unit and int(unit.value) == 1:
            dpi_x = dpi_y = 72.0

    # Accept contiguous (H,W,4) or planar (4,H,W) TIFF.
    if arr.ndim == 3 and arr.shape[-1] == 4:
        cmyk = arr
    elif arr.ndim == 3 and arr.shape[0] == 4:
        cmyk = np.moveaxis(arr, 0, -1)
    else:
        raise ValueError(
            f"TIFF không có 4 kênh CMYK rõ ràng. Shape={arr.shape}. "
            "Hãy dùng TIFF CMYK 8-bit đã tách kênh."
        )

    if cmyk.dtype != np.uint8:
        if np.issubdtype(cmyk.dtype, np.integer):
            maxv = np.iinfo(cmyk.dtype).max
            cmyk = np.rint(cmyk.astype(np.float32) * 255.0 / maxv).astype(np.uint8)
            warnings.append("Nguồn không phải 8-bit; đã chuẩn hóa về 8-bit để phân tích.")
        else:
            raise ValueError("Chỉ hỗ trợ TIFF CMYK integer 8/16-bit.")

    if photometric != 5:
        warnings.append(
            "Tag PhotometricInterpretation không xác nhận Separated/CMYK. "
            "Hãy xác minh file nguồn trước khi dùng cho RIP."
        )

    cmyk = np.ascontiguousarray(cmyk)
    pil = Image.fromarray(cmyk, mode="CMYK")
    rgb = pil_rgb_array(pil)
    h, w = cmyk.shape[:2]
    return SourceImage(cmyk, rgb, w, h, dpi_x, dpi_y, "TIFF CMYK", photometric == 5, warnings)


def read_raster_or_pdf(name: str, raw: bytes, pdf_page: int = 0, pdf_dpi: int = 180) -> SourceImage:
    suffix = name.lower().rsplit(".", 1)[-1]
    warnings = [
        "Nguồn RGB/PDF không bảo đảm giữ được bốn bản tách mực CMYK gốc.",
        "CMYK trong trường hợp này được ước lượng từ RGB để REVIEW; không dùng làm bản tách mực sản xuất."
    ]
    if suffix == "pdf":
        try:
            import fitz
        except ImportError as e:
            raise RuntimeError("Thiếu PyMuPDF. Cài bằng: pip install pymupdf") from e
        doc = fitz.open(stream=raw, filetype="pdf")
        if len(doc) == 0:
            raise ValueError("PDF không có trang.")
        page_index = min(max(pdf_page, 0), len(doc) - 1)
        page = doc.load_page(page_index)
        scale = pdf_dpi / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        dpi_x = dpi_y = float(pdf_dpi)
        warnings.append(
            f"Đã render trang {page_index + 1}/{len(doc)} ở {pdf_dpi} DPI. "
            "PDF render RGB không thay thế được việc đọc separations PDF."
        )
    else:
        image = Image.open(io.BytesIO(raw))
        if image.mode == "CMYK":
            cmyk = np.asarray(image, dtype=np.uint8)
            rgb = pil_rgb_array(image)
            h, w = cmyk.shape[:2]
            return SourceImage(
                cmyk, rgb, w, h, 72.0, 72.0, "Raster CMYK", False,
                warnings + ["Raster CMYK không phải TIFF separated; kiểm tra profile/metadata trước khi xuất."]
            )
        image = image.convert("RGB")
        dpi = image.info.get("dpi", (72, 72))
        dpi_x, dpi_y = float(dpi[0]), float(dpi[1])

    rgb = pil_rgb_array(image)
    # Approximate CMYK values. This is only a visual-review fallback.
    cmyk = np.asarray(image.convert("CMYK"), dtype=np.uint8)
    h, w = cmyk.shape[:2]
    return SourceImage(cmyk, rgb, w, h, dpi_x, dpi_y, "RGB/PDF -> estimated CMYK", False, warnings)


def connected_white_background(rgb: np.ndarray, white_min: int, neutral_range: int) -> Tuple[np.ndarray, np.ndarray]:
    mn = rgb.min(axis=2)
    mx = rgb.max(axis=2)
    nearwhite = (mn >= white_min) & ((mx - mn) <= neutral_range)
    edge = np.zeros(nearwhite.shape, dtype=bool)
    edge[0, :] = nearwhite[0, :]
    edge[-1, :] = nearwhite[-1, :]
    edge[:, 0] = nearwhite[:, 0]
    edge[:, -1] = nearwhite[:, -1]
    bg = ndi.binary_propagation(edge, mask=nearwhite)
    return nearwhite, bg


def build_black_mask(rgb: np.ndarray, cmyk: np.ndarray, foreground: np.ndarray,
                     k_min: float, chroma_min: float, lum_max: float, sat_max: float) -> np.ndarray:
    cov = cmyk.astype(np.float32) * (100.0 / 255.0)
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    sat = rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2).astype(np.int16)
    chroma_count = (cov[:, :, :3] >= chroma_min).sum(axis=2)
    candidate = (
        (cov[:, :, 3] >= k_min)
        & (lum <= lum_max)
        & (sat <= sat_max)
        & (chroma_count >= 2)
        & foreground
    )
    # Close pinholes but do not expand outside source-black candidate.
    closed = ndi.binary_closing(candidate, structure=np.ones((3, 3), dtype=bool), iterations=1)
    return candidate & ndi.binary_dilation(closed, structure=np.ones((3, 3), dtype=bool), iterations=1)


def local_recipes(rgb: np.ndarray, cmyk: np.ndarray, foreground: np.ndarray,
                  black_mask: np.ndarray, n_segments: int, compactness: float,
                  min_channel_pct: float, min_share_pct: float, k_share_pct: float):
    segments = slic(
        rgb, n_segments=int(n_segments), compactness=float(compactness),
        sigma=0.6, start_label=0, channel_axis=-1, convert2lab=True
    )
    nseg = int(segments.max()) + 1
    cov = cmyk.astype(np.float32) * (100.0 / 255.0)
    active = np.zeros((nseg, 4), dtype=bool)
    recipe_conf = np.zeros(nseg, dtype=np.float32)

    for sid in range(nseg):
        region = (segments == sid) & foreground & ~black_mask
        if int(region.sum()) < 4:
            continue
        vals = cov[region]
        stable = vals[vals.max(axis=1) >= 5.0]
        if len(stable) < 4:
            stable = vals
        q80 = np.percentile(stable, 80, axis=0)
        cmy_total = float(q80[:3].sum())
        shares = q80[:3] / cmy_total if cmy_total > 1e-8 else np.zeros(3)
        for ci in range(3):
            active[sid, ci] = (q80[ci] >= min_channel_pct) and (shares[ci] >= min_share_pct / 100.0)
        active[sid, 3] = (
            (q80[3] >= min_channel_pct)
            and (q80[3] / max(float(q80.sum()), 1e-8) >= k_share_pct / 100.0)
        )
        recipe_conf[sid] = float(np.max(shares)) if cmy_total > 1e-8 else 0.0

    return segments, active[segments], recipe_conf[segments]


def analyze_image(src: SourceImage, cfg: dict):
    original = src.cmyk.copy()
    rgb = src.rgb
    h, w = original.shape[:2]
    cov = original.astype(np.float32) * (100.0 / 255.0)

    nearwhite, background = connected_white_background(
        rgb, cfg["white_min"], cfg["white_neutral"]
    )
    foreground = ~background

    black_mask = build_black_mask(
        rgb, original, foreground,
        cfg["black_k_min"], cfg["black_chroma_min"],
        cfg["black_lum_max"], cfg["black_sat_max"]
    )

    segments, recipe_map, recipe_conf = local_recipes(
        rgb, original, foreground, black_mask,
        cfg["n_segments"], cfg["compactness"],
        cfg["min_channel_pct"], cfg["min_share_pct"], cfg["k_share_pct"]
    )

    # Positive values below threshold are raised only in channels allowed by local recipe.
    # Other sub-threshold channel contamination is proposed for removal.
    threshold_sample = max(1, int(math.ceil(cfg["threshold_pct"] * 255.0 / 100.0)))
    low_raise, low_remove = {}, {}
    for ci, ch in enumerate(CHANNELS):
        low = (original[:, :, ci] > 0) & (original[:, :, ci] < threshold_sample)
        low_raise[ch] = low & recipe_map[:, :, ci] & foreground & ~black_mask
        low_remove[ch] = low & ~low_raise[ch] & foreground & ~black_mask

    # Internal white components: no max-size cutoff. Use surrounding recipe consensus.
    # Large or ambiguous white objects are retained in a REVIEW mask, not auto-filled.
    white_candidate = nearwhite & ~background
    labels, nlab = ndi.label(white_candidate)
    white_fill = {ch: np.zeros((h, w), dtype=bool) for ch in CHANNELS}
    white_review = np.zeros((h, w), dtype=bool)
    white_component_rows = []

    for cid in range(1, nlab + 1):
        comp = labels == cid
        area = int(comp.sum())
        if area < 2:
            continue
        ring = ndi.binary_dilation(comp, iterations=cfg["white_ring_px"]) & foreground & ~comp & ~black_mask
        if int(ring.sum()) < cfg["white_min_ring_pixels"]:
            white_review |= comp
            white_component_rows.append((cid, area, 0.0, "REVIEW_RING_TOO_SMALL", (False,)*4))
            continue

        signatures = recipe_map[ring]
        # Vote on channel signature, but ignore empty signatures in consensus denominator.
        tuples = [tuple(row.tolist()) for row in signatures]
        counts = pd.Series(tuples).value_counts()
        signature = tuple(counts.index[0])
        consistency = float(counts.iloc[0] / len(tuples))
        if consistency < cfg["white_consensus"] or not any(signature):
            white_review |= comp
            white_component_rows.append((cid, area, consistency, "REVIEW_AMBIGUOUS", signature))
            continue

        for ci, ch in enumerate(CHANNELS):
            if signature[ci]:
                white_fill[ch] |= comp
        white_component_rows.append((cid, area, consistency, "FILL", signature))

    # Fill has priority over low-tone removal.
    for ch in CHANNELS:
        low_remove[ch] &= ~white_fill[ch]

    # Proposed corrected CMYK.
    processed = original.copy()
    for ci, ch in enumerate(CHANNELS):
        plane = processed[:, :, ci]
        plane[low_raise[ch]] = threshold_sample
        plane[low_remove[ch]] = 0
        plane[white_fill[ch]] = threshold_sample

    # Black rebuild: K=100% plus exactly one of C or M; Y=0.
    # Only for dark, low-saturation source regions with K + >=2 CMY channels.
    black_labels, nblack = ndi.label(black_mask)
    black_c = np.zeros((h, w), dtype=bool)
    black_m = np.zeros((h, w), dtype=bool)
    black_rows = []
    for lab in range(1, nblack + 1):
        comp = black_labels == lab
        if not comp.any():
            continue
        vals = cov[comp]
        med_c = float(np.median(vals[:, 0]))
        med_m = float(np.median(vals[:, 1]))
        # Choose one support ink by the stronger original C/M component.
        if med_c >= med_m:
            black_c |= comp
            support = "C"
        else:
            black_m |= comp
            support = "M"
        black_rows.append((lab, int(comp.sum()), support, med_c, med_m))

    # Rebuild only the detected source-black mask; all other pixels retain prior proposals.
    processed[:, :, 0][black_mask] = 0
    processed[:, :, 1][black_mask] = 0
    processed[:, :, 2][black_mask] = 0
    processed[:, :, 3][black_mask] = 255
    processed[:, :, 0][black_c] = int(round(cfg["black_support_pct"] * 255 / 100))
    processed[:, :, 1][black_m] = int(round(cfg["black_support_pct"] * 255 / 100))

    return {
        "original": original, "processed": processed, "rgb": rgb,
        "background": background, "foreground": foreground,
        "segments": segments, "recipe_map": recipe_map,
        "low_raise": low_raise, "low_remove": low_remove,
        "white_fill": white_fill, "white_review": white_review,
        "white_rows": white_component_rows,
        "black_mask": black_mask, "black_c": black_c, "black_m": black_m,
        "black_rows": black_rows, "threshold_sample": threshold_sample,
    }


def make_rgb(cmyk: np.ndarray) -> Image.Image:
    return Image.fromarray(cmyk.astype(np.uint8), mode="CMYK").convert("RGB")


def overlay_masks(rgb: np.ndarray, masks: Dict[str, np.ndarray], alpha: float = 0.72) -> Image.Image:
    out = rgb.copy().astype(np.float32)
    for ch, mask in masks.items():
        if mask.any():
            color = np.asarray(NEON[ch], dtype=np.float32)
            out[mask] = alpha * color + (1.0 - alpha) * out[mask]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def tiff_bytes(cmyk: np.ndarray, dpi_x: float, dpi_y: float) -> bytes:
    buf = io.BytesIO()
    tifffile.imwrite(
        buf, cmyk.astype(np.uint8),
        photometric="separated",
        planarconfig="contig",
        resolution=(float(dpi_x), float(dpi_y)),
        resolutionunit="INCH",
        metadata={"axes": "YXS"},
    )
    return buf.getvalue()


def mask_png_bytes(mask: np.ndarray) -> bytes:
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


def report_tables(result: dict) -> Tuple[pd.DataFrame, pd.DataFrame]:
    stats = []
    for ch in CHANNELS:
        raised = result["low_raise"][ch]
        removed = result["low_remove"][ch]
        filled = result["white_fill"][ch]
        ci = CHANNELS.index(ch)
        changed = result["original"][:, :, ci] != result["processed"][:, :, ci]
        stats.append({
            "Kênh": ch,
            "Tram thấp nâng lên ngưỡng": int(raised.sum()),
            "Tram tạp dưới ngưỡng đề xuất xóa": int(removed.sum()),
            "Vùng trắng nội bộ đề xuất phủ": int(filled.sum()),
            "Tổng pixel-kênh thay đổi": int(changed.sum()),
        })
    stats_df = pd.DataFrame(stats)

    white_rows = []
    for cid, area, consistency, status, signature in result["white_rows"]:
        white_rows.append({
            "Cụm": cid, "Diện tích_px": area,
            "Đồng thuận_công_thức": round(consistency, 4),
            "Trạng_thái": status,
            "C": signature[0], "M": signature[1],
            "Y": signature[2], "K": signature[3],
        })
    white_df = pd.DataFrame(white_rows)
    return stats_df, white_df


def build_bundle(src: SourceImage, result: dict, stats_df: pd.DataFrame, white_df: pd.DataFrame) -> bytes:
    files = {}
    files["corrected_CMYK.tif"] = tiff_bytes(result["processed"], src.dpi_x, src.dpi_y)
    preview_buf = io.BytesIO()
    make_rgb(result["original"]).save(preview_buf, format="PNG")
    files["original_preview.png"] = preview_buf.getvalue()
    after_buf = io.BytesIO()
    make_rgb(result["processed"]).save(after_buf, format="PNG")
    files["corrected_preview.png"] = after_buf.getvalue()
    for ch in CHANNELS:
        files[f"raise_{ch}.png"] = mask_png_bytes(result["low_raise"][ch])
        files[f"remove_noise_{ch}.png"] = mask_png_bytes(result["low_remove"][ch])
        files[f"white_fill_{ch}.png"] = mask_png_bytes(result["white_fill"][ch])
    files["white_review_required.png"] = mask_png_bytes(result["white_review"])
    files["background_preserved.png"] = mask_png_bytes(result["background"])
    files["black_rebuild.png"] = mask_png_bytes(result["black_mask"])
    files["black_support_C.png"] = mask_png_bytes(result["black_c"])
    files["black_support_M.png"] = mask_png_bytes(result["black_m"])
    csv_buf = io.StringIO()
    stats_df.to_csv(csv_buf, index=False)
    files["channel_statistics.csv"] = csv_buf.getvalue().encode("utf-8-sig")
    white_buf = io.StringIO()
    white_df.to_csv(white_buf, index=False)
    files["white_components_review.csv"] = white_buf.getvalue().encode("utf-8-sig")

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return zbuf.getvalue()


# ------------------------------- UI -----------------------------------------
st.title("🖨️ FLEXO DOT MASTER")
st.caption(f"V{APP_VERSION} · CMYK Pixel Inspection · Neon Review · Controlled Correction")

with st.sidebar:
    st.header("Thiết lập phân tích")
    threshold_pct = st.number_input("Ngưỡng tram tối thiểu (%)", 0.5, 10.0, 3.0, 0.1)
    st.caption("Giá trị sample 8-bit được làm tròn lên để đạt ít nhất ngưỡng đã chọn.")
    n_segments = st.slider("Số vùng phân tích (superpixels)", 1000, 30000, 12000, 1000)
    compactness = st.slider("Độ bám biên vùng màu", 2.0, 20.0, 8.0, 0.5)
    min_channel_pct = st.number_input("Mức kênh tối thiểu để nhận diện (%)", 1.0, 20.0, 4.0, 0.5)
    min_share_pct = st.number_input("Tỷ trọng CMY tối thiểu (%)", 1.0, 50.0, 8.0, 1.0)
    k_share_pct = st.number_input("Tỷ trọng K tối thiểu trong công thức (%)", 1.0, 80.0, 8.0, 1.0)

    st.divider()
    st.subheader("Nền trắng")
    white_min = st.slider("Ngưỡng trắng RGB", 230, 255, 246)
    white_neutral = st.slider("Sai lệch trung tính RGB tối đa", 0, 40, 12)
    white_ring_px = st.slider("Bán kính lấy mẫu quanh vùng trắng (px)", 1, 12, 3)
    white_consensus = st.slider("Đồng thuận công thức quanh vùng trắng", 0.50, 1.00, 0.78, 0.02)
    white_min_ring_pixels = st.number_input("Số pixel vòng mẫu tối thiểu", 4, 500, 8, 1)

    st.divider()
    st.subheader("BLACK INK CONTROL")
    black_k_min = st.number_input("K tối thiểu để xét vùng đen (%)", 1.0, 100.0, 8.0, 1.0)
    black_chroma_min = st.number_input("CMY tối thiểu để tính kênh chồng (%)", 1.0, 20.0, 3.0, 0.5)
    black_lum_max = st.slider("Độ sáng RGB tối đa", 20, 180, 125)
    black_sat_max = st.slider("Độ bão hòa RGB tối đa", 5, 150, 75)
    black_support_pct = st.number_input("Mực hỗ trợ C hoặc M (%)", 1.0, 30.0, 10.0, 0.5)

    st.divider()
    st.caption("Màu Neon: C=cya​n, M=magenta, Y=yellow, K=red.")


st.subheader("1. Tải file kiểm tra")
uploaded = st.file_uploader(
    "Chọn TIFF CMYK, TIFF, PNG, JPG hoặc PDF",
    type=["tif", "tiff", "png", "jpg", "jpeg", "pdf"],
    help="Khuyến nghị TIFF CMYK 8-bit gốc để kiểm tra đúng từng kênh mực."
)

if uploaded is None:
    st.info("Tải file lên để bắt đầu. Muốn kiểm tra chính xác separations, hãy dùng TIFF CMYK gốc.")
    st.stop()

raw = uploaded.getvalue()
suffix = uploaded.name.lower().rsplit(".", 1)[-1]

pdf_page = 0
pdf_dpi = 180
if suffix == "pdf":
    try:
        import fitz
        pdf_doc = fitz.open(stream=raw, filetype="pdf")
        colp1, colp2 = st.columns(2)
        with colp1:
            pdf_page = st.number_input("Trang PDF", 1, len(pdf_doc), 1) - 1
        with colp2:
            pdf_dpi = st.select_slider("DPI render PDF", options=[100, 150, 180, 240, 300], value=180)
    except Exception as e:
        st.error(f"Không đọc được PDF: {e}")
        st.stop()

try:
    if suffix in ("tif", "tiff"):
        src = read_tiff_cmyk(raw)
    else:
        src = read_raster_or_pdf(uploaded.name, raw, int(pdf_page), int(pdf_dpi))
except Exception as e:
    st.error(f"Không đọc được file: {e}")
    st.stop()

for warning in src.warnings:
    st.warning(warning)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Kích thước", f"{src.width:,} × {src.height:,} px")
m2.metric("Nguồn", src.source_mode)
m3.metric("DPI X / Y", f"{src.dpi_x:.0f} / {src.dpi_y:.0f}")
m4.metric("CMYK gốc xác thực", "Có" if src.exact_cmyk else "Không")

cfg = {
    "threshold_pct": threshold_pct,
    "n_segments": n_segments,
    "compactness": compactness,
    "min_channel_pct": min_channel_pct,
    "min_share_pct": min_share_pct,
    "k_share_pct": k_share_pct,
    "white_min": white_min,
    "white_neutral": white_neutral,
    "white_ring_px": white_ring_px,
    "white_consensus": white_consensus,
    "white_min_ring_pixels": int(white_min_ring_pixels),
    "black_k_min": black_k_min,
    "black_chroma_min": black_chroma_min,
    "black_lum_max": black_lum_max,
    "black_sat_max": black_sat_max,
    "black_support_pct": black_support_pct,
}

run = st.button("🔍 PHÂN TÍCH CMYK", type="primary", use_container_width=True)
if run:
    with st.spinner("Đang phân vùng màu, phân tích 4 kênh và lập bản đồ Neon..."):
        st.session_state["fdm_result"] = analyze_image(src, cfg)
        st.session_state["fdm_src"] = src
        st.session_state["fdm_cfg"] = cfg

if "fdm_result" not in st.session_state:
    st.info("Nhấn **PHÂN TÍCH CMYK** để bắt đầu kiểm tra.")
    st.stop()

result = st.session_state["fdm_result"]
src_saved = st.session_state["fdm_src"]
stats_df, white_df = report_tables(result)

st.divider()
st.subheader("2. Kết quả phân tích")
stats_view = stats_df.copy()
st.dataframe(stats_view, use_container_width=True, hide_index=True)

total_white_fill = sum(int(result["white_fill"][ch].sum()) for ch in CHANNELS)
white_review_pixels = int(result["white_review"].sum())
black_pixels = int(result["black_mask"].sum())

k1, k2, k3, k4 = st.columns(4)
k1.metric("Pixel trắng được đề xuất phủ", f"{total_white_fill:,}")
k2.metric("Pixel trắng cần duyệt", f"{white_review_pixels:,}")
k3.metric("Pixel vùng đen tái cấu trúc", f"{black_pixels:,}")
k4.metric("Ngưỡng sample", f'{result["threshold_sample"]}/255')

st.subheader("3. Neon Review")
review_masks = {}
for ch in CHANNELS:
    review_masks[ch] = (
        result["low_raise"][ch]
        | result["low_remove"][ch]
        | result["white_fill"][ch]
    )
    if ch == "K":
        review_masks[ch] |= result["black_mask"]

tab_all, tab_c, tab_m, tab_y, tab_k, tab_white, tab_black = st.tabs(
    ["Tổng hợp", "C", "M", "Y", "K", "Trắng nội bộ", "Màu đen"]
)

with tab_all:
    all_masks = {ch: review_masks[ch] for ch in CHANNELS}
    st.image(overlay_masks(src_saved.rgb, all_masks), caption="Neon tổng hợp: C / M / Y / K", use_container_width=True)
with tab_c:
    st.image(overlay_masks(src_saved.rgb, {"C": review_masks["C"]}), caption="Cyan – vùng đề xuất xử lý", use_container_width=True)
with tab_m:
    st.image(overlay_masks(src_saved.rgb, {"M": review_masks["M"]}), caption="Magenta – vùng đề xuất xử lý", use_container_width=True)
with tab_y:
    st.image(overlay_masks(src_saved.rgb, {"Y": review_masks["Y"]}), caption="Yellow – vùng đề xuất xử lý", use_container_width=True)
with tab_k:
    st.image(overlay_masks(src_saved.rgb, {"K": review_masks["K"]}), caption="Black – vùng đề xuất xử lý", use_container_width=True)
with tab_white:
    st.image(result["white_review"], caption="Trắng nội bộ chưa đủ chắc chắn – cần duyệt", clamp=True, use_container_width=True)
    st.caption("Vùng trắng được phủ tự động theo đồng thuận công thức màu được đặt ở Sidebar.")
with tab_black:
    st.image(result["black_mask"], caption="Vùng đen nguồn được đề xuất tái cấu trúc", clamp=True, use_container_width=True)
    st.write(f"K + C: {int(result['black_c'].sum()):,} px · K + M: {int(result['black_m'].sum()):,} px")

st.subheader("4. So sánh ảnh gốc và ảnh sau đề xuất")
col1, col2 = st.columns(2)
with col1:
    st.image(make_rgb(result["original"]), caption="Ảnh gốc", use_container_width=True)
with col2:
    st.image(make_rgb(result["processed"]), caption="Ảnh sau đề xuất – preview RGB", use_container_width=True)

st.subheader("5. Kiểm tra vùng trắng chưa tự động phủ")
if len(white_df):
    st.dataframe(white_df, use_container_width=True, hide_index=True)
else:
    st.success("Không có cụm trắng nội bộ cần duyệt theo bộ lọc hiện tại.")

st.warning(
    "Đây là công cụ hỗ trợ kiểm tra pixel và đề xuất xử lý. "
    "Không tự động chứng nhận file đạt chuẩn flexo. Hãy kiểm tra separations, trapping, "
    "minimum dot, plate/press characteristics và RIP proof trước sản xuất."
)

st.subheader("6. Xuất file sau khi duyệt")
if not src_saved.exact_cmyk:
    st.error("File hiện tại không được xác nhận là TIFF CMYK separated. Chỉ xuất báo cáo/preview; không xuất TIFF này làm bản tách mực sản xuất.")
else:
    st.checkbox(
        "Tôi đã xem Neon Review và chấp nhận các đề xuất tự động (các vùng trắng REVIEW vẫn cần kiểm tra riêng).",
        key="fdm_approve_export"
    )
    if st.session_state.get("fdm_approve_export", False):
        corrected_bytes = tiff_bytes(result["processed"], src_saved.dpi_x, src_saved.dpi_y)
        st.download_button(
            "⬇️ TẢI TIFF CMYK ĐÃ XỬ LÝ",
            data=corrected_bytes,
            file_name="FLEXO_DOT_MASTER_V2_8_CORRECTED_CMYK.tif",
            mime="image/tiff",
            use_container_width=True,
        )
        st.download_button(
            "⬇️ TẢI ZIP: TIFF + MẶT NẠ + BÁO CÁO",
            data=build_bundle(src_saved, result, stats_df, white_df),
            file_name="FLEXO_DOT_MASTER_V2_8_REVIEW_PACKAGE.zip",
            mime="application/zip",
            use_container_width=True,
        )

# Always allow report and mask exports for review.
st.download_button(
    "Tải báo cáo kênh CSV",
    data=stats_df.to_csv(index=False).encode("utf-8-sig"),
    file_name="FLEXO_DOT_MASTER_CHANNEL_REPORT.csv",
    mime="text/csv",
)
st.download_button(
    "Tải báo cáo cụm trắng CSV",
    data=white_df.to_csv(index=False).encode("utf-8-sig"),
    file_name="FLEXO_DOT_MASTER_WHITE_REVIEW.csv",
    mime="text/csv",
)

st.caption(
    "FLEXO DOT MASTER V2.8 · Review-first · 3% target is represented by the nearest 8-bit sample "
    "at or above threshold (3% ≈ 8/255 = 3.14%)."
)
