# FLEXO DOT MASTER V3.0.2.7 - CMYK TIFF Processing Engine
# Review-first Streamlit application.
# TIFF CMYK separated is required for production-oriented CMYK channel analysis.
# RGB/JPG/PNG and rendered PDF are preview-only; their CMYK values are estimates.

from __future__ import annotations

import io
import math
import zipfile
from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import tifffile
from PIL import Image
from scipy import ndimage as ndi
from skimage.segmentation import slic

APP_VERSION = "3.0.2.9 AUTO REPAIR – BRIGHT TRAM GUARD"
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
    .main .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
    div[data-testid="stMetric"] {background: rgba(120,120,120,.06); padding: 12px; border-radius: 10px;}
    </style>
    """,
    unsafe_allow_html=True,
)


# Floating Back-to-Top control. The script attaches to the parent Streamlit page,
# so the button stays fixed while the user scrolls the main app. It does not rerun
# Streamlit and does not touch session_state, uploaded files, or analysis results.
components.html(
    """
    <script>
    (() => {
      try {
        const doc = window.parent.document;
        const win = window.parent;
        const buttonId = 'fdm-back-to-top-button';
        let button = doc.getElementById(buttonId);
        if (!button) {
          button = doc.createElement('button');
          button.id = buttonId;
          button.type = 'button';
          button.setAttribute('aria-label', 'Trở lên đầu trang');
          button.title = 'Trở lên đầu trang';
          button.textContent = '↑';
          Object.assign(button.style, {
            position: 'fixed', right: '26px', bottom: '26px',
            width: '48px', height: '48px', border: '0',
            borderRadius: '50%', background: '#c43d50', color: '#fff',
            fontSize: '27px', fontWeight: '700', lineHeight: '48px',
            textAlign: 'center', cursor: 'pointer',
            boxShadow: '0 3px 12px rgba(0,0,0,.24)',
            zIndex: '2147483000', opacity: '0',
            visibility: 'hidden', pointerEvents: 'none',
            transition: 'opacity .2s ease, visibility .2s ease'
          });
          button.addEventListener('mouseenter', () => { button.style.background = '#a92f42'; });
          button.addEventListener('mouseleave', () => { button.style.background = '#c43d50'; });
          button.addEventListener('click', () => {
            const selectors = [
              '[data-testid="stAppViewContainer"]', '.stAppViewContainer',
              'section.main', '.main', 'main'
            ];
            selectors.forEach(selector => {
              doc.querySelectorAll(selector).forEach(el => {
                try { el.scrollTo({top: 0, behavior: 'smooth'}); }
                catch (_) { el.scrollTop = 0; }
              });
            });
            try { win.scrollTo({top: 0, behavior: 'smooth'}); } catch (_) {}
            try { doc.documentElement.scrollTo({top: 0, behavior: 'smooth'}); } catch (_) {}
          });
          doc.body.appendChild(button);
        }

        const scrollTargets = () => {
          const selectors = [
            '[data-testid="stAppViewContainer"]', '.stAppViewContainer',
            'section.main', '.main', 'main', doc.scrollingElement, doc.documentElement
          ];
          const found = [];
          selectors.forEach(item => {
            if (typeof item === 'string') doc.querySelectorAll(item).forEach(el => { if (!found.includes(el)) found.push(el); });
            else if (item && !found.includes(item)) found.push(item);
          });
          return found;
        };
        const updateButton = () => {
          const targets = scrollTargets();
          const scrollY = Math.max(0, win.scrollY || 0, doc.documentElement.scrollTop || 0,
            ...targets.map(el => el.scrollTop || 0));
          const visible = scrollY > 280;
          button.style.opacity = visible ? '1' : '0';
          button.style.visibility = visible ? 'visible' : 'hidden';
          button.style.pointerEvents = visible ? 'auto' : 'none';
        };
        if (!win.__fdmBackToTopBound) {
          win.__fdmBackToTopBound = true;
          win.addEventListener('scroll', updateButton, true);
          doc.addEventListener('scroll', updateButton, true);
          win.addEventListener('resize', updateButton);
        }
        scrollTargets().forEach(el => {
          if (!el.__fdmBackToTopListener) {
            el.addEventListener('scroll', updateButton, {passive: true});
            el.__fdmBackToTopListener = true;
          }
        });
        updateButton();
        win.setTimeout(updateButton, 250);
      } catch (error) {
        // Keep the Streamlit app usable if a browser blocks parent-document access.
      }
    })();
    </script>
    """,
    height=0,
    scrolling=False,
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
    export_safe: bool
    warnings: list[str]


def pil_rgb_array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"), dtype=np.uint8)


def _rational_to_float(value, fallback=72.0):
    try:
        if hasattr(value, "numerator") and hasattr(value, "denominator"):
            return float(value.numerator / value.denominator)
        if isinstance(value, tuple) and len(value) == 2:
            return float(value[0] / value[1])
        return float(value)
    except Exception:
        return fallback


def read_tiff_cmyk(raw: bytes, page_index: int = 0) -> SourceImage:
    """Read first selected TIFF page; support planar/contiguous 4-sample CMYK."""
    warnings = []
    # UploadedFile is already a seekable file object; read it directly to avoid
    # making another 100–300 MB BytesIO copy. Bytes are still accepted for tests.
    tiff_source = raw if hasattr(raw, "read") and hasattr(raw, "seek") else io.BytesIO(raw)
    with tifffile.TiffFile(tiff_source) as tf:
        if not tf.pages:
            raise ValueError("TIFF không có trang dữ liệu.")
        if page_index < 0 or page_index >= len(tf.pages):
            raise ValueError(f"Trang TIFF không hợp lệ: {page_index + 1}.")
        page = tf.pages[page_index]
        arr = page.asarray()
        photometric = int(page.photometric) if page.photometric is not None else -1
        samples = int(getattr(page, "samplesperpixel", 1) or 1)
        planar = int(getattr(page, "planarconfig", 1) or 1)
        bits = getattr(page, "bitspersample", None)
        bits_text = str(bits)
        xres_tag = page.tags.get("XResolution")
        yres_tag = page.tags.get("YResolution")
        unit_tag = page.tags.get("ResolutionUnit")
        dpi_x = _rational_to_float(xres_tag.value) if xres_tag else 72.0
        dpi_y = _rational_to_float(yres_tag.value) if yres_tag else dpi_x
        unit = int(unit_tag.value) if unit_tag else 2
        if unit == 3:  # pixels per centimeter
            dpi_x *= 2.54
            dpi_y *= 2.54
        elif unit == 1:  # no absolute unit
            dpi_x = dpi_y = 72.0
        page_count = len(tf.pages)

    if page_count > 1:
        warnings.append(
            f"TIFF có {page_count} trang; hiện đang đọc trang {page_index + 1}. "
            "Các trang còn lại chưa được xử lý."
        )
    if samples != 4:
        raise ValueError(
            f"TIFF có {samples} sample/pixel, không phải 4 kênh CMYK. "
            f"Photometric={photometric}, shape={arr.shape}."
        )
    if photometric != 5:
        raise ValueError(
            f"TIFF không được gắn PhotometricInterpretation=Separated (5). "
            f"Photometric hiện tại={photometric}. Không thể xác nhận đây là CMYK separated."
        )

    # TIFF separated may be (H,W,4) contiguous or (4,H,W) planar.
    if arr.ndim == 3 and arr.shape[-1] == 4:
        cmyk = arr
    elif arr.ndim == 3 and arr.shape[0] == 4:
        cmyk = np.moveaxis(arr, 0, -1)
    else:
        raise ValueError(
            f"Không nhận diện được bố cục 4 kênh TIFF. Shape={arr.shape}; planarconfig={planar}."
        )

    if not np.issubdtype(cmyk.dtype, np.integer):
        raise ValueError(f"Kiểu dữ liệu TIFF không hỗ trợ: {cmyk.dtype}.")
    if cmyk.dtype == np.uint8:
        cmyk8 = np.ascontiguousarray(cmyk)
        export_safe = True
    elif cmyk.dtype == np.uint16:
        # Analysis is normalized to 8-bit. Disable production TIFF export to avoid silently
        # reducing source bit depth. The original 16-bit file remains unchanged.
        cmyk8 = np.rint(cmyk.astype(np.float32) / 257.0).clip(0, 255).astype(np.uint8)
        export_safe = False
        warnings.append(
            "Nguồn TIFF 16-bit: đã chuẩn hóa về 8-bit để phân tích. "
            "Đã khóa xuất TIFF sản xuất để tránh làm giảm độ sâu bit."
        )
    else:
        maxv = np.iinfo(cmyk.dtype).max
        cmyk8 = np.rint(cmyk.astype(np.float32) * 255.0 / maxv).clip(0, 255).astype(np.uint8)
        export_safe = False
        warnings.append("Nguồn TIFF có độ sâu khác 8-bit; đã chuẩn hóa về 8-bit chỉ để REVIEW.")

    pil = Image.fromarray(cmyk8, mode="CMYK")
    h, w = cmyk8.shape[:2]
    preview = pil.copy()
    preview.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    rgb = pil_rgb_array(preview)
    del preview, pil
    return SourceImage(
        cmyk8, rgb, w, h, dpi_x, dpi_y, "TIFF CMYK Separated",
        True, export_safe, warnings
    )


def read_raster_or_pdf(name: str, raw: bytes, pdf_page: int = 0, pdf_dpi: int = 180) -> SourceImage:
    suffix = name.lower().rsplit(".", 1)[-1]
    warnings = [
        "Nguồn RGB/PDF không bảo đảm giữ được bốn bản tách mực CMYK gốc.",
        "CMYK được ước lượng từ RGB chỉ để REVIEW; không dùng làm bản tách mực sản xuất."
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
            f"PDF đã render trang {page_index + 1}/{len(doc)} ở {pdf_dpi} DPI. "
            "Chưa đọc trực tiếp PDF separations."
        )
    else:
        image = Image.open(io.BytesIO(raw))
        if image.mode == "CMYK":
            cmyk = np.asarray(image, dtype=np.uint8)
            preview = image.copy()
            preview.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            rgb = pil_rgb_array(preview)
            del preview
            h, w = cmyk.shape[:2]
            warnings.append("Ảnh raster CMYK không có xác nhận TIFF separated; chỉ cho phép REVIEW.")
            return SourceImage(
                cmyk, rgb, cmyk.shape[1], h, 72.0, 72.0,
                "Raster CMYK (unverified)", False, False, warnings
            )
        image = image.convert("RGB")
        dpi = image.info.get("dpi", (72, 72))
        dpi_x, dpi_y = float(dpi[0]), float(dpi[1])

    cmyk = np.asarray(image.convert("CMYK"), dtype=np.uint8)
    preview = image.copy()
    preview.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    rgb = pil_rgb_array(preview)
    del preview
    h, w = cmyk.shape[:2]
    return SourceImage(
        cmyk, rgb, w, h, dpi_x, dpi_y,
        "RGB/PDF → estimated CMYK", False, False, warnings
    )


def connected_white_background(rgb: np.ndarray, white_min: int, neutral_range: int):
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


def build_black_mask(rgb, cmyk, foreground, k_min, chroma_min, lum_max, sat_max):
    cov = cmyk.astype(np.float32) * (100.0 / 255.0)
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    sat = rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2).astype(np.int16)
    # A zero threshold means "any positive ink", not zero-coverage channels.
    cmy_present = (cov[:, :, :3] > 0) & (cov[:, :, :3] >= chroma_min)
    chroma_count = cmy_present.sum(axis=2)
    candidate = (
        (cov[:, :, 3] > 0)
        & (cov[:, :, 3] >= k_min)
        & (lum <= lum_max)
        & (sat <= sat_max)
        & (chroma_count >= 2)
        & foreground
    )
    closed = ndi.binary_closing(candidate, structure=np.ones((3, 3), dtype=bool))
    return candidate & ndi.binary_dilation(closed, structure=np.ones((3, 3), dtype=bool))


def connected_white_background_cmyk(cmyk: np.ndarray, white_min: int, neutral_range: int):
    """Detect edge-connected near-white using device-CMYK arithmetic, without full RGB allocation."""
    c, m, y, k = (cmyk[:, :, i].astype(np.uint16) for i in range(4))
    mn = np.full(c.shape, 255, dtype=np.uint8)
    mx = np.zeros(c.shape, dtype=np.uint8)
    for ink in (c, m, y):
        plane = (((255 - ink) * (255 - k) + 127) // 255).astype(np.uint8)
        np.minimum(mn, plane, out=mn)
        np.maximum(mx, plane, out=mx)
        del plane
    nearwhite = (mn >= int(white_min)) & ((mx - mn) <= int(neutral_range))
    edge = np.zeros(nearwhite.shape, dtype=bool)
    edge[0, :] = nearwhite[0, :]
    edge[-1, :] = nearwhite[-1, :]
    edge[:, 0] = nearwhite[:, 0]
    edge[:, -1] = nearwhite[:, -1]
    background = ndi.binary_propagation(edge, mask=nearwhite)
    return nearwhite, background


def build_black_mask_cmyk(cmyk, foreground, k_min, chroma_min, lum_max, sat_max):
    """Approximate neutral-black detection directly from device-CMYK, avoiding full RGB."""
    c = cmyk[:, :, 0].astype(np.uint16)
    m = cmyk[:, :, 1].astype(np.uint16)
    y = cmyk[:, :, 2].astype(np.uint16)
    k = cmyk[:, :, 3].astype(np.uint16)
    c_on = (c > 0) & (c.astype(np.float32) * (100.0 / 255.0) >= chroma_min)
    m_on = (m > 0) & (m.astype(np.float32) * (100.0 / 255.0) >= chroma_min)
    y_on = (y > 0) & (y.astype(np.float32) * (100.0 / 255.0) >= chroma_min)
    chroma_count = c_on.astype(np.uint8) + m_on.astype(np.uint8) + y_on.astype(np.uint8)

    lum = np.zeros(c.shape, dtype=np.float32)
    rgb_min = np.full(c.shape, 255, dtype=np.uint8)
    rgb_max = np.zeros(c.shape, dtype=np.uint8)
    for weight, ink in ((0.2126, c), (0.7152, m), (0.0722, y)):
        plane = (((255 - ink) * (255 - k) + 127) // 255).astype(np.uint8)
        lum += weight * plane
        np.minimum(rgb_min, plane, out=rgb_min)
        np.maximum(rgb_max, plane, out=rgb_max)
        del plane
    saturation = rgb_max.astype(np.int16) - rgb_min.astype(np.int16)
    candidate = (
        (k > 0)
        & (k.astype(np.float32) * (100.0 / 255.0) >= k_min)
        & (lum <= lum_max)
        & (saturation <= sat_max)
        & (chroma_count >= 2)
        & foreground
    )
    del c, m, y, k, c_on, m_on, y_on, chroma_count, lum, rgb_min, rgb_max, saturation
    closed = ndi.binary_closing(candidate, structure=np.ones((3, 3), dtype=bool))
    result = candidate & ndi.binary_dilation(closed, structure=np.ones((3, 3), dtype=bool))
    del candidate, closed
    return result


def local_recipes(rgb, cmyk, foreground, black_mask, n_segments, compactness,
                  min_channel_pct, min_share_pct, k_share_pct):
    h, w = cmyk.shape[:2]
    # rgb is a bounded preview generated by the file reader.
    ph, pw = rgb.shape[:2]
    # CMYK source pixels remain untouched; only analysis inputs are downsampled.
    cmyk_small = np.asarray(Image.fromarray(cmyk, mode="CMYK").resize((pw, ph), Image.Resampling.BOX))
    rgb_small = rgb
    fg_small = np.asarray(Image.fromarray(foreground.astype(np.uint8)).resize((pw, ph), Image.Resampling.NEAREST)) > 0
    black_small = np.asarray(Image.fromarray(black_mask.astype(np.uint8)).resize((pw, ph), Image.Resampling.NEAREST)) > 0

    pixel_count = ph * pw
    adaptive_segments = min(int(n_segments), max(100, pixel_count // 64))
    adaptive_segments = min(adaptive_segments, max(1, pixel_count // 4))
    segments = slic(
        rgb_small, n_segments=adaptive_segments, compactness=float(compactness),
        sigma=0.5, start_label=0, channel_axis=-1, convert2lab=True
    ).astype(np.int32, copy=False)

    nseg = int(segments.max()) + 1
    ids = segments.ravel()
    vals4 = cmyk_small.reshape(-1, 4)
    valid = fg_small.ravel() & ~black_small.ravel()
    stable = valid & (vals4.max(axis=1) >= 5)
    if stable.sum() < 4:
        stable = valid

    # Vectorized per-segment 80th percentile from 256-bin histograms.
    q80 = np.zeros((nseg, 4), dtype=np.float32)
    sid = ids[stable]
    for ci in range(4):
        v = vals4[stable, ci].astype(np.uint8)
        hist = np.bincount(sid * 256 + v, minlength=nseg * 256).reshape(nseg, 256)
        total = hist.sum(axis=1)
        target = np.maximum(1, np.ceil(total * 0.80).astype(np.int64))
        q80[:, ci] = np.argmax(np.cumsum(hist, axis=1) >= target[:, None], axis=1)

    cmy_total = q80[:, :3].sum(axis=1)
    shares = np.divide(q80[:, :3], cmy_total[:, None],
                       out=np.zeros_like(q80[:, :3]), where=cmy_total[:, None] > 1e-8)
    active = np.zeros((nseg, 4), dtype=bool)
    active[:, :3] = ((q80[:, :3] >= min_channel_pct) &
                     (shares >= min_share_pct / 100.0))
    k_share = q80[:, 3] / np.maximum(q80.sum(axis=1), 1e-8)
    active[:, 3] = ((q80[:, 3] >= min_channel_pct) &
                    (k_share >= k_share_pct / 100.0))

    active_code = (active[:, 0].astype(np.uint8)
                   | (active[:, 1].astype(np.uint8) << 1)
                   | (active[:, 2].astype(np.uint8) << 2)
                   | (active[:, 3].astype(np.uint8) << 3))
    code_small = active_code[segments]
    code_full = np.asarray(
        Image.fromarray(code_small, mode="L").resize((w, h), Image.Resampling.NEAREST),
        dtype=np.uint8
    )
    recipe_map = np.stack([(code_full & (1 << i)) != 0 for i in range(4)], axis=2)
    return segments, recipe_map

def detect_sparse_channel_dots(original, recipe_map, foreground, background,
                               black_mask, threshold_pct, max_component_px,
                               max_component_pct):
    h, w = original.shape[:2]
    sparse_review = {ch: np.zeros((h, w), dtype=bool) for ch in CHANNELS}
    sparse_remove = {ch: np.zeros((h, w), dtype=bool) for ch in CHANNELS}
    component_rows = []
    auto_remove = st.session_state.get("fdm_auto_remove_sparse", False)

    for ci, ch in enumerate(CHANNELS):
        threshold_8bit = int(math.ceil(float(threshold_pct) * 255.0 / 100.0))
        candidate = ((original[:, :, ci] >= threshold_8bit)
                    & ~recipe_map[:, :, ci]
                    & foreground & ~background & ~black_mask)
        labels, count = ndi.label(candidate)
        if count == 0:
            continue
        flat = labels.ravel()
        sizes = np.bincount(flat, minlength=count + 1)
        sums = np.bincount(flat, weights=original[:, :, ci].ravel().astype(np.float32), minlength=count + 1)
        means = np.divide(sums, sizes, out=np.zeros_like(sums), where=sizes > 0) * (100.0 / 255.0)
        ids = np.arange(1, count + 1)
        small = (sizes[1:] <= max_component_px) & (means[1:] <= max_component_pct)
        borderline = (sizes[1:] <= max_component_px * 3) & ~small
        review_lookup = np.zeros(count + 1, dtype=bool)
        review_lookup[ids[small | borderline]] = True
        remove_lookup = np.zeros(count + 1, dtype=bool)
        if auto_remove:
            remove_lookup[ids[small]] = True
        sparse_review[ch] = review_lookup[labels]
        sparse_remove[ch] = remove_lookup[labels]

        for lab in ids[small | borderline][:10000]:
            status = "REVIEW_SPARSE" if small[lab - 1] else "REVIEW_BORDERLINE"
            component_rows.append((ch, int(lab), int(sizes[lab]), round(float(means[lab]), 2), status))
        del labels, flat, sizes, sums, means, candidate

    return sparse_review, sparse_remove, component_rows


def detect_green_leaf_mask_cmyk(cmyk: np.ndarray, foreground: np.ndarray, black_mask: np.ndarray) -> np.ndarray:
    """Detect green foliage from device-CMYK-derived RGB, without converting the full image to RGB."""
    c = cmyk[:, :, 0].astype(np.uint16)
    m = cmyk[:, :, 1].astype(np.uint16)
    y = cmyk[:, :, 2].astype(np.uint16)
    k = cmyk[:, :, 3].astype(np.uint16)
    r = (((255 - c) * (255 - k) + 127) // 255).astype(np.uint8)
    g = (((255 - m) * (255 - k) + 127) // 255).astype(np.uint8)
    b = (((255 - y) * (255 - k) + 127) // 255).astype(np.uint8)
    rgb_min = np.minimum(np.minimum(r, g), b)
    rgb_max = np.maximum(np.maximum(r, g), b)
    # Conservative foliage gate: a green-looking RGB pixel alone is not enough.
    # Require meaningful device-C and Y ink, limited M, and exclude near-neutral
    # pale pixels so white/ivory petals are not reclassified as foliage.
    chroma = rgb_max.astype(np.int16) - rgb_min.astype(np.int16)
    mask = (
        (g >= 55)
        & (g.astype(np.uint16) * 100 >= r.astype(np.uint16) * 112)
        & (g.astype(np.uint16) * 100 >= b.astype(np.uint16) * 108)
        & (chroma >= 42)
        & (c >= 24)                 # meaningful cyan support
        & (y >= 24)                 # meaningful yellow support
        & (m <= np.minimum(c, y))   # M must not dominate the green recipe
        & foreground
        & ~black_mask
    )
    # Remove isolated green-like flecks on white petals; retain connected leaf tissue.
    labels, count = ndi.label(mask)
    if count:
        sizes = np.bincount(labels.ravel(), minlength=count + 1)
        keep = sizes >= 12
        keep[0] = False
        mask = keep[labels]
    return mask


def analyze_image(src: SourceImage, cfg: dict):
    # Share the immutable source array; only the processed output is duplicated.
    original = src.cmyk
    rgb = src.rgb
    h, w = original.shape[:2]

    nearwhite, background = connected_white_background_cmyk(
        original, cfg["white_min"], cfg["white_neutral"]
    )
    foreground = ~background

    black_mask = build_black_mask_cmyk(
        original, foreground,
        cfg["black_k_min"], cfg["black_chroma_min"],
        cfg["black_lum_max"], cfg["black_sat_max"]
    )

    segments, recipe_map = local_recipes(
        rgb, original, foreground, black_mask,
        cfg["n_segments"], cfg["compactness"],
        cfg["min_channel_pct"], cfg["min_share_pct"], cfg["k_share_pct"]
    )

    green_leaf_mask = np.zeros((h, w), dtype=bool)
    if cfg.get("green_leaf_control", True):
        green_leaf_mask = detect_green_leaf_mask_cmyk(original, foreground, black_mask)
        # Green foliage uses C + Y as the base recipe. K is preserved only
        # when genuinely present; it is not automatically raised on every leaf pixel.
        recipe_map[green_leaf_mask, 0] = True
        recipe_map[green_leaf_mask, 1] = False
        recipe_map[green_leaf_mask, 2] = True
        recipe_map[green_leaf_mask, 3] = False

    threshold_sample = max(1, int(math.ceil(cfg["threshold_pct"] * 255.0 / 100.0)))
    low_raise, low_remove = {}, {}
    for ci, ch in enumerate(CHANNELS):
        low = (original[:, :, ci] > 0) & (original[:, :, ci] < threshold_sample)
        low_raise[ch] = low & recipe_map[:, :, ci] & foreground & ~black_mask
        low_remove[ch] = low & ~low_raise[ch] & foreground & ~black_mask

    if cfg.get("green_leaf_control", True):
        # Remove M even when it is above the general 3% threshold, but only on green foliage.
        low_remove["M"] |= green_leaf_mask
        low_raise["M"] &= ~green_leaf_mask

    # White internal regions: label once, vote by component in row strips.
    # This replaces one full-image dilation/scan per white component.
    white_candidate = nearwhite & ~background
    labels, nlab = ndi.label(white_candidate)
    # Diagnostic classification only. This mask must never clear interior tram:
    # bright interior regions follow the locally supported surrounding recipe.
    neutral_white = np.zeros((h, w), dtype=bool)
    if nlab:
        comp_size = np.bincount(labels.ravel(), minlength=nlab + 1)
        total_ink = original.astype(np.uint16).sum(axis=2).astype(np.float32)
        comp_ink_sum = np.bincount(labels.ravel(), weights=total_ink.ravel(), minlength=nlab + 1)
        comp_ink_mean = comp_ink_sum / np.maximum(comp_size, 1)
        comp_max = np.zeros((nlab + 1, 4), dtype=np.float32)
        for ci in range(4):
            sums_ci = np.bincount(labels.ravel(), weights=original[:, :, ci].ravel().astype(np.float32), minlength=nlab + 1)
            comp_max[:, ci] = sums_ci / np.maximum(comp_size, 1)
        neutral_ids = (comp_size >= 2) & (comp_ink_mean <= 30.0) & (comp_max[:, 3] <= 8.0)
        neutral_ids[0] = False
        neutral_white = neutral_ids[labels]
        del comp_size, total_ink, comp_ink_sum, comp_ink_mean, comp_max
    white_fill = {ch: np.zeros((h, w), dtype=bool) for ch in CHANNELS}
    white_review = np.zeros((h, w), dtype=bool)
    white_rows = []

    if nlab:
        component_sizes = np.bincount(labels.ravel(), minlength=nlab + 1)
        ring_votes = np.zeros((nlab + 1, 16), dtype=np.int32)
        ring_ink_votes = np.zeros((nlab + 1, 4), dtype=np.int32)
        radius = int(cfg["white_ring_px"])
        strip_rows = max(64, min(512, 8_000_000 // max(1, w)))

        for y0 in range(0, h, strip_rows):
            y1 = min(h, y0 + strip_rows)
            e0, e1 = max(0, y0 - radius), min(h, y1 + radius)
            white_ext = white_candidate[e0:e1]
            if not white_ext.any():
                continue

            dilated = ndi.binary_dilation(white_ext, iterations=radius)
            local0, local1 = y0 - e0, y1 - e0
            ring = (
                dilated[local0:local1]
                & ~white_candidate[y0:y1]
                & foreground[y0:y1]
                & ~black_mask[y0:y1]
                & ~green_leaf_mask[y0:y1]
            )
            if not ring.any():
                continue

            # The nearest white component supplies the local ring's recipe vote.
            _, nearest = ndi.distance_transform_edt(
                ~white_ext, return_distances=True, return_indices=True
            )
            ry, rx = np.nonzero(ring)
            near_y = nearest[0, local0 + ry, rx] + e0
            near_x = nearest[1, local0 + ry, rx]
            component_ids = labels[near_y, near_x]

            signature_code = (
                recipe_map[y0 + ry, rx, 0].astype(np.uint8)
                | (recipe_map[y0 + ry, rx, 1].astype(np.uint8) << 1)
                | (recipe_map[y0 + ry, rx, 2].astype(np.uint8) << 2)
                | (recipe_map[y0 + ry, rx, 3].astype(np.uint8) << 3)
            )
            vote_bins = component_ids.astype(np.int64) * 16 + signature_code.astype(np.int64)
            ring_votes += np.bincount(
                vote_bins, minlength=(nlab + 1) * 16
            ).reshape(nlab + 1, 16).astype(np.int32)

            # A recipe bit is eligible for white fill only when the corresponding
            # physical ink is actually present in enough neighboring source pixels.
            # This prevents a segmentation vote alone from inventing cyan/magenta
            # on neutral white/ivory flower areas.
            donor_values = original[y0 + ry, rx, :]
            ink_present = donor_values >= threshold_sample
            for ci in range(4):
                ring_ink_votes[:, ci] += np.bincount(
                    component_ids[ink_present[:, ci]],
                    minlength=nlab + 1
                ).astype(np.int32)

            del donor_values, ink_present
            del dilated, ring, nearest, ry, rx, near_y, near_x, component_ids, signature_code, vote_bins

        ring_totals = ring_votes.sum(axis=1)
        winning_codes = ring_votes.argmax(axis=1)
        winning_counts = ring_votes[np.arange(nlab + 1), winning_codes]
        consistency = np.divide(
            winning_counts, ring_totals,
            out=np.zeros(nlab + 1, dtype=np.float32),
            where=ring_totals > 0
        )
        valid_fill = (
            (component_sizes >= 2)
            & (ring_totals >= int(cfg["white_min_ring_pixels"]))
            & (consistency >= float(cfg["white_consensus"]))
            & (winning_codes > 0)
        )
        fill_code = np.where(valid_fill, winning_codes, 0).astype(np.uint8)
        # BRIGHT-TRAM GUARD:
        # Do not suppress a white/bright interior merely because its average
        # source ink is low. If a local surrounding recipe is sufficiently
        # supported, the interior receives that recipe at the minimum-dot level.
        # If support is insufficient, it remains REVIEW and must not be silently
        # converted to unprinted white.
        fill_code[~valid_fill] = 0
        # Require real local support for each ink channel before filling the
        # interior. The fraction threshold avoids activating channels represented
        # only by isolated edge pixels. K is treated identically to CMY.
        min_ink_support = max(2, int(cfg["white_min_ring_pixels"] * 0.10))
        for ci in range(4):
            bit = (fill_code & (1 << ci)) != 0
            supported = ring_ink_votes[:, ci] >= min_ink_support
            fill_code[bit & ~supported] &= np.uint8(~(1 << ci) & 0xFF)
        # AUTO-REPAIR FALLBACK:
        # If the dominant recipe vote is ambiguous, infer the minimum-dot
        # recipe from actual CMYK ink physically present in the local ring.
        # This does NOT use RGB appearance and does NOT invent a channel:
        # a channel is eligible only when enough neighboring source pixels
        # contain that ink at/above the minimum-dot threshold.
        fallback_components = np.flatnonzero(
            (component_sizes >= 2) & ~valid_fill & (ring_totals > 0)
        )
        fallback_count = 0
        for cid in fallback_components:
            local_total = int(ring_totals[cid])
            min_votes = max(2, int(math.ceil(local_total * 0.03)))
            supported_channels = [
                ci for ci in range(4)
                if int(ring_ink_votes[cid, ci]) >= min_votes
            ]
            if supported_channels:
                fallback_code = 0
                for ci in supported_channels:
                    fallback_code |= (1 << ci)
                fill_code[cid] = np.uint8(fallback_code)
                valid_fill[cid] = True
                fallback_count += 1

        fill_code[~valid_fill] = 0
        review_component = (component_sizes >= 2) & ~valid_fill
        white_review = review_component[labels] & white_candidate

        for ci, ch in enumerate(CHANNELS):
            white_fill[ch] = white_candidate & ((fill_code[labels] & (1 << ci)) != 0)

        # Keep report size bounded; masks still cover all pixels/components.
        for cid in np.flatnonzero(component_sizes >= 2)[:10000]:
            code = int(winning_codes[cid]) if ring_totals[cid] else 0
            signature = tuple(bool(code & (1 << ci)) for ci in range(4))
            status = (
                "AUTO_REPAIR_LOCAL_INK" if valid_fill[cid] and
                (int(ring_votes[cid].max()) / max(1, int(ring_totals[cid])) < float(cfg["white_consensus"]))
                else ("FILL" if valid_fill[cid] else (
                    "REVIEW_AMBIGUOUS" if ring_totals[cid] else "REVIEW_RING_TOO_SMALL"
                ))
            )
            white_rows.append((
                int(cid), int(component_sizes[cid]), float(consistency[cid]), status, signature
            ))
        del component_sizes, ring_votes, ring_totals, winning_codes, winning_counts
        del consistency, valid_fill, fill_code, review_component

    for ch in CHANNELS:
        low_remove[ch] &= ~white_fill[ch]
    if cfg.get("green_leaf_control", True):
        low_remove["M"] |= green_leaf_mask
        white_fill["M"] &= ~green_leaf_mask

    sparse_review, sparse_remove, sparse_rows = detect_sparse_channel_dots(
        original, recipe_map, foreground, background, black_mask,
        cfg["threshold_pct"], cfg["sparse_max_component_px"],
        cfg["sparse_max_component_pct"]
    )

    processed = original.copy()
    for ci, ch in enumerate(CHANNELS):
        plane = processed[:, :, ci]
        plane[low_raise[ch]] = threshold_sample
        plane[low_remove[ch]] = 0
        plane[white_fill[ch]] = threshold_sample
        # No neutral-white clearing: bright interior pixels must retain or
        # recover the locally supported ink recipe at the configured minimum.
        # Only apply sparse cleanup when the user explicitly chooses auto-remove.
        plane[sparse_remove[ch]] = 0

    # Keep foliage green rather than near-black: retain C+Y, suppress M,
    # and cap K to the user-selected foliage ceiling.
    if cfg.get("green_leaf_control", True) and green_leaf_mask.any():
        k_cap = int(round(float(cfg["green_k_cap_pct"]) * 255.0 / 100.0))
        processed[:, :, 3][green_leaf_mask] = np.minimum(
            processed[:, :, 3][green_leaf_mask], k_cap
        ).astype(np.uint8)

    # Black handling: preserve source CMYK by default.
    # Optional approved rebuild is strictly K + C, with M=0 and Y=0.
    black_c = np.zeros((h, w), dtype=bool)
    black_m = np.zeros((h, w), dtype=bool)  # retained as an empty QA mask for compatibility
    black_rows = []
    if cfg.get("rebuild_black", False) and black_mask.any():
        black_c = black_mask.copy()
        support_c = int(round(cfg["black_support_pct"] * 255 / 100))
        processed[:, :, 0][black_mask] = support_c
        processed[:, :, 1][black_mask] = 0
        processed[:, :, 2][black_mask] = 0
        processed[:, :, 3][black_mask] = 255
        black_rows.append(("BLACK_REBUILD", int(black_mask.sum()), "K+C", support_c, 255))

    # HARD RECIPE GUARANTEE: green foliage is C+Y, with NO M.
    # Apply after black rebuild because black support can otherwise re-introduce M
    # on pixels where the black mask overlaps the detected foliage mask.
    if cfg.get("green_leaf_control", True) and green_leaf_mask.any():
        processed[:, :, 1][green_leaf_mask] = 0
        # Keep the selected K ceiling consistent even if black rebuild touched a leaf pixel.
        k_cap = int(round(float(cfg["green_k_cap_pct"]) * 255.0 / 100.0))
        processed[:, :, 3][green_leaf_mask] = np.minimum(
            processed[:, :, 3][green_leaf_mask], k_cap
        ).astype(np.uint8)

    return {
        "original": original, "processed": processed, "rgb": rgb,
        "background": background, "foreground": foreground,
        "segments": segments, "recipe_map": recipe_map,
        "low_raise": low_raise, "low_remove": low_remove,
        "white_fill": white_fill, "white_review": white_review,
        "white_rows": white_rows,
        "sparse_review": sparse_review, "sparse_remove": sparse_remove,
        "sparse_rows": sparse_rows,
        "black_mask": black_mask, "black_c": black_c, "black_m": black_m,
        "black_rows": black_rows, "threshold_sample": threshold_sample,
        "green_leaf_mask": green_leaf_mask,
    }


def make_rgb(cmyk: np.ndarray) -> Image.Image:
    im = Image.fromarray(cmyk.astype(np.uint8), mode="CMYK")
    im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    return im.convert("RGB")


def resize_mask_preview(mask: np.ndarray, size) -> np.ndarray:
    return np.asarray(
        Image.fromarray(mask.astype(np.uint8)).resize(size, Image.Resampling.NEAREST),
        dtype=np.uint8
    ).astype(bool)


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
        photometric="separated", planarconfig="contig",
        resolution=(float(dpi_x), float(dpi_y)),
        resolutionunit="INCH", metadata={"axes": "YXS"},
    )
    return buf.getvalue()


def mask_png_bytes(mask: np.ndarray) -> bytes:
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()



def quality_audit_single_image(cmyk: np.ndarray, result: dict, tac_limit_pct: float = 300.0):
    """Kiểm tra một ảnh CMYK sau xử lý; không cần ảnh thứ hai."""
    arr = np.asarray(cmyk)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError(f"Ảnh phải có 4 kênh CMYK; shape={arr.shape}.")
    if arr.dtype != np.uint8:
        raise ValueError(f"Ảnh phải là uint8; dtype={arr.dtype}.")

    f = arr.astype(np.float32)
    tac = f.sum(axis=2) * (100.0 / 255.0)
    rows = []
    for ci, ch in enumerate(CHANNELS):
        plane = f[:, :, ci]
        rows.append({
            "Kênh": ch,
            "Trung bình (%)": round(float(plane.mean() / 255 * 100), 2),
            "Pixel ≥3% (%)": round(float((plane >= 8).mean() * 100), 3),
            "Pixel ≥50% (%)": round(float((plane >= 128).mean() * 100), 3),
            "Pixel ≥90% (%)": round(float((plane >= 230).mean() * 100), 3),
        })

    rgb = np.asarray(make_rgb(arr), dtype=np.uint8).astype(np.int16)
    spread = rgb.max(axis=2) - rgb.min(axis=2)
    near_white = (rgb.min(axis=2) >= 238) & (spread <= 18)
    ink_present = f.max(axis=2) >= 8
    white_ink_pct = float((near_white & ink_present).sum() / max(1, near_white.sum()) * 100)

    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    neon_green = (g >= 170) & ((g-r) >= 45) & ((g-b) >= 25) & ((g-np.minimum(r,b)) >= 55)
    neon_pct = float(neon_green.mean() * 100)
    k_heavy_pct = float((f[:, :, 3] >= 230).mean() * 100)
    tac_over_pct = float((tac > tac_limit_pct).mean() * 100)

    metrics = {
        "TAC trung bình (%)": round(float(tac.mean()), 2),
        "TAC P95 (%)": round(float(np.percentile(tac, 95)), 2),
        "TAC tối đa (%)": round(float(tac.max()), 2),
        f"Pixel vượt TAC {tac_limit_pct:.0f}% (%)": round(tac_over_pct, 4),
        "Vùng gần trắng còn mực (%)": round(white_ink_pct, 3),
        "Vùng xanh neon nghi vấn (%)": round(neon_pct, 3),
        "Pixel K ≥90% (%)": round(k_heavy_pct, 3),
        "Pixel tram rải rác REVIEW": sum(int(result["sparse_review"][ch].sum()) for ch in CHANNELS),
        "Pixel trắng cần REVIEW": int(result["white_review"].sum()),
        "Pixel lá xanh nhận diện": int(result["green_leaf_mask"].sum()),
        "Pixel lá xanh còn M > 0": int(((result["processed"][:, :, 1] > 0) & result["green_leaf_mask"]).sum()),
    }

    findings = []
    if tac_over_pct > 0:
        findings.append(("warning", f"Có {tac_over_pct:.4f}% pixel vượt TAC {tac_limit_pct:.0f}%. Cần đối chiếu giới hạn mực theo điều kiện in."))
    if near_white.any() and white_ink_pct > 2:
        findings.append(("warning", f"Vùng gần trắng có {white_ink_pct:.2f}% pixel còn mực CMYK; cần duyệt mặt nạ, không tự động xóa màu ngà có chủ ý."))
    if neon_pct > 0.5:
        findings.append(("warning", f"Phát hiện {neon_pct:.2f}% vùng có biểu hiện xanh neon trên preview; cần kiểm tra bằng mắt."))
    if k_heavy_pct > 0.25:
        findings.append(("warning", f"Có {k_heavy_pct:.2f}% pixel K ≥90%; kiểm tra vùng tối và nguy cơ bết mực."))
    if metrics["Pixel lá xanh còn M > 0"] > 0:
        findings.append(("warning", f"LỖI CÔNG THỨC: còn {metrics['Pixel lá xanh còn M > 0']} pixel lá xanh có M > 0."))
    if metrics["Pixel tram rải rác REVIEW"]:
        findings.append(("review", f"Còn {metrics['Pixel tram rải rác REVIEW']:,} pixel-kênh tram rải rác chờ REVIEW."))
    if metrics["Pixel trắng cần REVIEW"]:
        findings.append(("review", f"Còn {metrics['Pixel trắng cần REVIEW']:,} pixel vùng trắng cần REVIEW."))
    if not findings:
        findings.append(("success", "Không có cảnh báo vượt ngưỡng sàng lọc hiện tại; vẫn cần duyệt hình và RIP proof."))
    return pd.DataFrame(rows), metrics, findings, near_white, neon_green


def report_tables(result: dict):
    stats = []
    for ch in CHANNELS:
        ci = CHANNELS.index(ch)
        stats.append({
            "Kênh": ch,
            "Tram thấp nâng lên ngưỡng": int(result["low_raise"][ch].sum()),
            "Tram tạp dưới ngưỡng đề xuất xóa": int(result["low_remove"][ch].sum()),
            "Vùng trắng nội bộ đề xuất phủ": int(result["white_fill"][ch].sum()),
            "Tram rải rác cần REVIEW": int(result["sparse_review"][ch].sum()),
            "Tram rải rác tự động xóa": int(result["sparse_remove"][ch].sum()),
            "Tổng pixel-kênh thay đổi": int((result["original"][:, :, ci] != result["processed"][:, :, ci]).sum()),
        })
    stats_df = pd.DataFrame(stats)

    white_df = pd.DataFrame([
        {
            "Cụm": cid, "Diện_tích_px": area,
            "Đồng_thuận_công_thức": round(consistency, 4),
            "Trạng_thái": status,
            "C": sig[0], "M": sig[1], "Y": sig[2], "K": sig[3],
        }
        for cid, area, consistency, status, sig in result["white_rows"]
    ])

    sparse_df = pd.DataFrame([
        {"Kênh": ch, "Cụm": lab, "Diện_tích_px": area,
         "Tram_trung_bình_pct": mean_pct, "Trạng_thái": status}
        for ch, lab, area, mean_pct, status in result["sparse_rows"]
    ])
    return stats_df, white_df, sparse_df


def build_bundle(src, result, stats_df, white_df, sparse_df):
    files = {"corrected_CMYK.tif": tiff_bytes(result["processed"], src.dpi_x, src.dpi_y)}
    for ch in CHANNELS:
        files[f"raise_{ch}.png"] = mask_png_bytes(result["low_raise"][ch])
        files[f"remove_low_{ch}.png"] = mask_png_bytes(result["low_remove"][ch])
        files[f"white_fill_{ch}.png"] = mask_png_bytes(result["white_fill"][ch])
        files[f"sparse_review_{ch}.png"] = mask_png_bytes(result["sparse_review"][ch])
        files[f"sparse_remove_{ch}.png"] = mask_png_bytes(result["sparse_remove"][ch])
    files["white_review_required.png"] = mask_png_bytes(result["white_review"])
    files["background_preserved.png"] = mask_png_bytes(result["background"])
    files["black_rebuild.png"] = mask_png_bytes(result["black_mask"])
    files["black_support_C.png"] = mask_png_bytes(result["black_c"])
    files["black_support_M.png"] = mask_png_bytes(result["black_m"])

    for name, df in [
        ("channel_statistics.csv", stats_df),
        ("white_components_review.csv", white_df),
        ("sparse_dot_review.csv", sparse_df),
    ]:
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        files[name] = buf.getvalue().encode("utf-8-sig")

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return zbuf.getvalue()


# ------------------------------- USER INTERFACE ------------------------------
st.title("🖨️ FLEXO DOT MASTER")
st.caption(f"V{APP_VERSION} · CMYK Pixel Inspection · Internal White Fill · Adaptive Dot Cleanup · Neon Review")
st.warning(
    "BRIGHT-TRAM GUARD: vùng sáng/trắng nằm bên trong đối tượng không bị xóa tram vì lý do trung tính. "
    "Chỉ phủ tối thiểu 3% trên kênh có bằng chứng công thức mực lân cận; vùng không đủ bằng chứng được REVIEW và khóa xuất TIFF."
)

with st.sidebar:
    st.header("Thiết lập phân tích")
    threshold_pct = st.number_input("Ngưỡng tram tối thiểu (%)", 0.1, 20.0, 3.0, 0.1)
    st.caption("Pixel 8-bit được làm tròn lên để đạt ít nhất ngưỡng đã chọn.")
    n_segments = st.slider("Số vùng phân tích (superpixels)", 500, 12000, 5000, 500)
    st.caption("Fast Engine phân vùng trên preview tối đa 1600 px; hiệu chỉnh vẫn áp dụng lên CMYK gốc.")
    compactness = st.slider("Độ bám biên vùng màu", 2.0, 20.0, 8.0, 0.5)
    min_channel_pct = st.number_input("Mức kênh tối thiểu để nhận diện (%)", 0.0, 100.0, 3.0, 0.5)
    min_share_pct = st.number_input("Tỷ trọng CMY tối thiểu (%)", 0.0, 100.0, 9.0, 1.0)
    k_share_pct = st.number_input("Tỷ trọng K tối thiểu trong công thức (%)", 0.0, 100.0, 3.0, 1.0)

    st.divider()
    st.subheader("Nền trắng")
    white_min = st.slider("Ngưỡng trắng RGB", 230, 255, 245)
    white_neutral = st.slider("Sai lệch trung tính RGB tối đa", 0, 40, 20)
    white_ring_px = st.slider("Bán kính lấy mẫu quanh vùng trắng (px)", 1, 20, 10)
    white_consensus = st.slider("Đồng thuận công thức quanh vùng trắng", 0.50, 1.00, 0.80, 0.02)
    white_min_ring_pixels = st.number_input("Số pixel vòng mẫu tối thiểu", 1, 1000, 15, 1)

    st.divider()
    st.subheader("BLACK INK CONTROL")
    black_k_min = st.number_input("K tối thiểu để xét vùng đen (%)", 0.0, 100.0, 75.0, 1.0)
    # FIX: range expanded to 0–100% (was capped at 20%).
    black_chroma_min = st.number_input(
        "CMY tối thiểu để tính kênh chồng (%)",
        min_value=0.0, max_value=100.0, value=75.0, step=1.0
    )
    black_lum_max = st.slider("Độ sáng RGB tối đa", 0, 255, 100)
    black_sat_max = st.slider("Độ bão hòa RGB tối đa", 0, 255, 100)
    black_support_pct = st.number_input("Mực hỗ trợ C (%) khi tái tạo đen", 0.0, 100.0, 10.0, 0.5)
    rebuild_black = st.checkbox(
        "Tái tạo vùng đen theo K + C (M=0, Y=0)",
        value=False,
        help="Mặc định giữ nguyên công thức CMYK đen gốc. Chỉ bật khi đã duyệt vùng đen và muốn tái tạo K+C."
    )

    st.divider()
    st.subheader("GREEN LEAF COLOR CONTROL")
    green_leaf_control = st.checkbox(
        "Ưu tiên lá xanh theo C + Y, hạn chế M và K",
        value=True,
        help="C+Y là công thức nền; không tự nâng K. K chỉ được giữ trong giới hạn để lá không bị đen."
    )
    green_k_cap_pct = st.slider(
        "Giới hạn K tối đa trên vùng lá xanh (%)",
        min_value=0, max_value=60, value=22, step=1,
        help="K được giới hạn sau xử lý để giữ sắc xanh. Có thể tăng nhẹ nếu lá cần đậm hơn."
    )

    st.divider()
    st.subheader("ADAPTIVE DOT CLEANUP")
    st.caption("Phát hiện tram nhỏ/rải rác không thuộc công thức màu cục bộ. Mặc định chỉ đánh dấu REVIEW.")
    sparse_max_component_px = st.number_input("Kích thước cụm tối đa (pixel)", 1, 5000, 8, 1)
    sparse_max_component_pct = st.number_input("Tram trung bình tối đa để xem là lẻ tẻ (%)", 0.0, 100.0, 15.0, 0.5)
    sparse_mode = st.radio(
        "Cách xử lý tram rải rác",
        ["Chỉ đánh dấu REVIEW", "Tự động xóa cụm nhỏ (cần kiểm tra kỹ)"],
        index=0
    )
    st.session_state["fdm_auto_remove_sparse"] = (sparse_mode != "Chỉ đánh dấu REVIEW")

    st.divider()
    st.caption("Neon: C = cyan, M = magenta, Y = yellow, K = đỏ.")


st.subheader("1. Tải file kiểm tra")
uploaded = st.file_uploader(
    "Chọn TIFF CMYK, TIFF, PNG, JPG hoặc PDF",
    type=["tif", "tiff", "png", "jpg", "jpeg", "pdf"],
    max_upload_size=500,
    help="Giới hạn upload 500 MB/file. Khuyến nghị TIFF CMYK Separated 8-bit.",
)

if uploaded is None:
    st.info("Tải file lên để bắt đầu. TIFF CMYK Separated 8-bit là định dạng ưu tiên.")
    st.stop()

file_size = int(getattr(uploaded, "size", 0) or 0)
if file_size > 500 * 1024 * 1024:
    st.error("File vượt quá giới hạn 500 MB.")
    st.stop()

suffix = uploaded.name.lower().rsplit(".", 1)[-1]
upload_signature = (uploaded.name, file_size, getattr(uploaded, "file_id", None))
if st.session_state.get("fdm_upload_signature") != upload_signature:
    st.session_state.pop("fdm_result", None)
    st.session_state.pop("fdm_src", None)
    st.session_state.pop("fdm_cfg", None)
    st.session_state.pop("fdm_approve_export", None)
    st.session_state.pop("fdm_tiff_export", None)
    st.session_state.pop("fdm_zip_export", None)
    st.session_state["fdm_upload_signature"] = upload_signature

pdf_page, pdf_dpi = 0, 180
if suffix == "pdf":
    try:
        import fitz
        raw = uploaded.getvalue()
        pdf_doc = fitz.open(stream=raw, filetype="pdf")
        c1, c2 = st.columns(2)
        with c1:
            pdf_page = st.number_input("Trang PDF", 1, len(pdf_doc), 1) - 1
        with c2:
            pdf_dpi = st.select_slider("DPI render PDF", options=[100, 150, 180, 240, 300], value=180)
    except Exception as e:
        st.error(f"Không đọc được PDF: {e}")
        st.stop()

try:
    if suffix in ("tif", "tiff"):
        uploaded.seek(0)
        src = read_tiff_cmyk(uploaded, page_index=0)
        uploaded.seek(0)
    else:
        raw = uploaded.getvalue()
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
m4.metric("CMYK separated", "Có" if src.exact_cmyk else "Không")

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
    "rebuild_black": rebuild_black,
    "green_leaf_control": green_leaf_control,
    "green_k_cap_pct": green_k_cap_pct,
    "sparse_max_component_px": int(sparse_max_component_px),
    "sparse_max_component_pct": sparse_max_component_pct,
}

if st.button("🔍 PHÂN TÍCH CMYK", type="primary", use_container_width=True):
    with st.spinner("Đang phân vùng ảnh, kiểm tra CMYK và tìm tram rải rác..."):
        try:
            st.session_state["fdm_result"] = analyze_image(src, cfg)
            st.session_state["fdm_src"] = src
            st.session_state["fdm_cfg"] = cfg
            st.session_state["fdm_filename"] = uploaded.name
        except Exception as e:
            st.error(f"Lỗi trong quá trình phân tích: {e}")
            st.stop()

if "fdm_result" not in st.session_state:
    st.info("Nhấn **PHÂN TÍCH CMYK** để bắt đầu.")
    st.stop()

result = st.session_state["fdm_result"]
src_saved = st.session_state["fdm_src"]
stats_df, white_df, sparse_df = report_tables(result)

st.divider()
st.subheader("2. KIỂM TRA CHẤT LƯỢNG ẢNH SAU XỬ LÝ")
st.caption("Kiểm tra một ảnh hiện tại בלבד; không cần tải ảnh thứ hai và không so sánh hai file.")
tac_limit = st.slider(
    "Ngưỡng tổng lượng mực TAC để cảnh báo (%)",
    min_value=200, max_value=400, value=300, step=5,
    help="Ngưỡng sàng lọc có thể điều chỉnh theo giấy, mực, bản và điều kiện in."
)
try:
    qa_channels, qa_metrics, qa_findings, qa_white_mask, qa_green_mask = quality_audit_single_image(
        result["processed"], result, tac_limit
    )
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("TAC trung bình", f'{qa_metrics["TAC trung bình (%)"]:.1f}%')
    q2.metric("TAC P95", f'{qa_metrics["TAC P95 (%)"]:.1f}%')
    q3.metric("Gần trắng còn mực", f'{qa_metrics["Vùng gần trắng còn mực (%)"]:.2f}%')
    q4.metric("Xanh neon nghi vấn", f'{qa_metrics["Vùng xanh neon nghi vấn (%)"]:.2f}%')

    qa_left, qa_right = st.columns(2)
    with qa_left:
        st.markdown("**Thống kê CMYK của ảnh sau xử lý**")
        st.dataframe(qa_channels, use_container_width=True, hide_index=True)
    with qa_right:
        st.markdown("**Chỉ số kiểm tra bổ sung**")
        st.dataframe(pd.DataFrame([{"Chỉ số": k, "Kết quả": v} for k, v in qa_metrics.items()]),
                     use_container_width=True, hide_index=True)

    st.markdown("**Kết luận sàng lọc**")
    for level, message in qa_findings:
        if level == "warning":
            st.warning(message)
        elif level == "review":
            st.info(message)
        else:
            st.success(message)

    with st.expander("Bản đồ vùng cần kiểm tra trên ảnh hiện tại", expanded=False):
        ql, qr = st.columns(2)
        with ql:
            st.image(qa_white_mask.astype(np.uint8) * 255, caption="Vùng gần trắng – heuristic", clamp=True, use_container_width=True)
        with qr:
            st.image(qa_green_mask.astype(np.uint8) * 255, caption="Vùng xanh neon nghi vấn – heuristic", clamp=True, use_container_width=True)

    csv_buffer = io.StringIO()
    qa_channels.to_csv(csv_buffer, index=False)
    st.download_button("Tải báo cáo kiểm tra CMYK (CSV)", csv_buffer.getvalue().encode("utf-8-sig"),
                       file_name="FLEXO_DOT_MASTER_SINGLE_IMAGE_QA.csv", mime="text/csv",
                       use_container_width=True)
except Exception as qa_error:
    st.error(f"Không thể hoàn tất kiểm tra chất lượng: {qa_error}")

st.subheader("3. Kết quả phân tích")
st.dataframe(stats_df, use_container_width=True, hide_index=True)
total_white_fill = sum(int(result["white_fill"][ch].sum()) for ch in CHANNELS)
white_review_pixels = int(result["white_review"].sum())
sparse_review_pixels = sum(int(result["sparse_review"][ch].sum()) for ch in CHANNELS)
sparse_removed_pixels = sum(int(result["sparse_remove"][ch].sum()) for ch in CHANNELS)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Pixel trắng đề xuất phủ", f"{total_white_fill:,}")
k2.metric("Pixel trắng cần REVIEW", f"{white_review_pixels:,}")
k3.metric("Pixel tram rải rác REVIEW", f"{sparse_review_pixels:,}")
k4.metric("Pixel tram rải rác đã xóa", f"{sparse_removed_pixels:,}")

st.subheader("4. Neon Review")
review_masks_full = {}
for ch in CHANNELS:
    review_masks_full[ch] = (
        result["low_raise"][ch]
        | result["low_remove"][ch]
        | result["white_fill"][ch]
        | result["sparse_review"][ch]
    )
    if ch == "K":
        review_masks_full[ch] |= result["black_mask"]

preview_base = Image.fromarray(src_saved.rgb)
preview_base.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
preview_base_arr = np.asarray(preview_base)
preview_size = preview_base.size
review_masks = {
    ch: resize_mask_preview(review_masks_full[ch], preview_size)
    for ch in CHANNELS
}

tabs = st.tabs(["Tổng hợp", "C", "M", "Y", "K", "Lá xanh", "Trắng nội bộ", "Tram rải rác", "Màu đen"])
with tabs[0]:
    st.image(overlay_masks(preview_base_arr, review_masks), caption="Neon tổng hợp C/M/Y/K", use_container_width=True)
for idx, ch in enumerate(CHANNELS, start=1):
    with tabs[idx]:
        st.image(overlay_masks(preview_base_arr, {ch: review_masks[ch]}), caption=f"Kênh {ch} – vùng đề xuất xử lý", use_container_width=True)
with tabs[5]:
    green_preview = resize_mask_preview(result["green_leaf_mask"], preview_size)
    st.image(
        overlay_masks(preview_base_arr, {"M": green_preview}),
        caption="Vùng lá xanh: công thức C + Y + K, loại M",
        use_container_width=True
    )
    st.caption(f"Pixel lá xanh được nhận diện: {int(result['green_leaf_mask'].sum()):,}")
with tabs[6]:
    white_review_preview = resize_mask_preview(result["white_review"], preview_size)
    st.image(white_review_preview.astype(np.uint8) * 255, caption="Vùng trắng nội bộ chưa đủ chắc chắn – cần REVIEW", clamp=True, use_container_width=True)
    st.caption("Chỉ phủ khi công thức lân cận đồng thuận và từng kênh có đủ pixel mực thực tế hỗ trợ; vùng thiếu bằng chứng được giữ nguyên để REVIEW.")
with tabs[7]:
    sparse_preview_masks = {
        ch: resize_mask_preview(result["sparse_review"][ch], preview_size)
        for ch in CHANNELS
    }
    st.image(
        overlay_masks(preview_base_arr, sparse_preview_masks),
        caption="Neon tram rải rác không thuộc công thức cục bộ",
        use_container_width=True
    )
    if len(sparse_df):
        st.dataframe(sparse_df, use_container_width=True, hide_index=True)
    else:
        st.success("Không phát hiện cụm tram rải rác theo tiêu chí hiện tại.")
with tabs[8]:
    black_preview = resize_mask_preview(result["black_mask"], preview_size)
    st.image(black_preview.astype(np.uint8) * 255, caption="Vùng đen nguồn được đề xuất tái cấu trúc", clamp=True, use_container_width=True)
    st.write(f"K + C: {int(result['black_c'].sum()):,} px · K + M: {int(result['black_m'].sum()):,} px")

st.subheader("5. Xem trước ảnh gốc và ảnh sau đề xuất")
col1, col2 = st.columns(2)
with col1:
    original_preview = Image.fromarray(src_saved.rgb)
    original_preview.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    st.image(original_preview, caption="Ảnh gốc – preview", use_container_width=True)
with col2:
    st.image(make_rgb(result["processed"]), caption="Ảnh sau đề xuất – preview RGB", use_container_width=True)

st.subheader("6. Kiểm tra vùng trắng nội bộ")
if len(white_df):
    st.dataframe(white_df, use_container_width=True, hide_index=True)
else:
    st.success("Không có cụm trắng nội bộ cần REVIEW theo bộ lọc hiện tại.")

st.info(
    "Fast Engine: phân vùng công thức màu trên ảnh thu nhỏ để giảm thời gian; các phép kiểm tra ngưỡng và chỉnh sửa CMYK vẫn chạy trên lưới pixel gốc. "
    "Ranh giới công thức ở chi tiết rất nhỏ có thể cần REVIEW."
)
st.warning(
    "Đây là công cụ phân tích pixel và heuristic theo công thức màu cục bộ, chưa phải AI hiểu ngữ nghĩa đối tượng. "
    "Không tự động chứng nhận file đạt chuẩn flexo. Cần duyệt Neon Review, separations và RIP proof trước sản xuất."
)

st.subheader("7. Xuất kết quả sau khi duyệt")
bright_review_count = int(result["white_review"].sum())
if not src_saved.exact_cmyk:
    st.error("Nguồn không được xác nhận là TIFF CMYK Separated. Chỉ xuất preview/báo cáo; không xuất làm bản tách mực sản xuất.")
elif not src_saved.export_safe:
    st.error("Nguồn không phải CMYK 8-bit. Để bảo toàn độ sâu bit, V2.9 khóa xuất TIFF sản xuất từ bản phân tích 8-bit.")
elif bright_review_count > 0:
    st.error(
        f"CHƯA ĐƯỢC XUẤT TIFF: sau tự sửa vẫn còn {bright_review_count:,} pixel vùng sáng nội bộ không có đủ bằng chứng mực CMYK lân cận. "
        "Cần xử lý/duyệt các vùng REVIEW trước; không được xuất file có vùng sáng nội bộ bị mất tram."
    )
else:
    approved = st.checkbox(
        "Tôi đã duyệt Neon Review. Vùng sáng nội bộ đã có công thức mực được hỗ trợ; tram rải rác mặc định chỉ được đánh dấu.",
        key="fdm_approve_export"
    )
    if approved:
        if st.button("Tạo TIFF CMYK để tải", key="fdm_make_tiff"):
            with st.spinner("Đang tạo TIFF CMYK..."):
                st.session_state["fdm_tiff_export"] = tiff_bytes(result["processed"], src_saved.dpi_x, src_saved.dpi_y)
        if "fdm_tiff_export" in st.session_state:
            st.download_button(
                "⬇️ TẢI TIFF CMYK ĐÃ XỬ LÝ",
                data=st.session_state["fdm_tiff_export"],
                file_name="FLEXO_DOT_MASTER_V3_0_CORRECTED_CMYK.tif",
                mime="image/tiff",
                use_container_width=True,
            )


st.caption(
    "V3.0 FAST ENGINE · Upload limit 500 MB/file (máy chủ cần đủ RAM). "
    "3% trên TIFF 8-bit được làm tròn lên 8/255 ≈ 3,14%. "
    "Với PDF/RGB, CMYK chỉ là ước lượng để REVIEW."
)
