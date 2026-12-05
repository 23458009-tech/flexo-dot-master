import io
import cv2
import fitz
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

st.set_page_config(
    page_title="FLEXO DOT MASTER",
    page_icon="🖨️",
    layout="wide",
    initial_sidebar_state="expanded",
)

NEON = {
    "remove": (255, 23, 68),
    "floor": (255, 234, 0),
    "review": (213, 0, 249),
}

def load_upload(uploaded, pdf_page=0, pdf_dpi=200):
    name = uploaded.name.lower()
    raw = uploaded.getvalue()
    if name.endswith(".pdf"):
        doc = fitz.open(stream=raw, filetype="pdf")
        if not len(doc):
            raise ValueError("PDF không có trang.")
        if pdf_page < 0 or pdf_page >= len(doc):
            raise ValueError("Số trang PDF không hợp lệ.")
        page = doc.load_page(pdf_page)
        pix = page.get_pixmap(matrix=fitz.Matrix(pdf_dpi / 72, pdf_dpi / 72), alpha=False)
        return Image.frombytes("RGB", [pix.width, pix.height], pix.samples), "PDF_RENDERED_RGB", len(doc)
    image = Image.open(io.BytesIO(raw))
    image.seek(0)
    mode = image.mode
    if mode not in ("RGB", "RGBA", "CMYK", "L"):
        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
    return image.copy(), mode, 1

def image_to_coverage(image):
    if image.mode == "CMYK":
        cmyk = np.asarray(image, dtype=np.uint8)
        preview = image.convert("RGB")
        method = "CMYK gốc – đọc trực tiếp từng kênh."
    else:
        preview = image.convert("RGB")
        cmyk = np.asarray(preview.convert("CMYK"), dtype=np.uint8)
        method = "Chuyển đổi CMYK ước tính từ RGB bằng Pillow; chưa thay thế chuyển đổi ICC."
    return cmyk.astype(np.float32) / 255.0 * 100.0, preview, method

def connected_regions(mask, min_area):
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    found = []
    for label in range(1, count):
        x, y, w, h, area = stats[label]
        if area >= min_area:
            found.append({"id": int(label), "x": int(x), "y": int(y), "w": int(w),
                          "h": int(h), "area_px": int(area)})
    return labels, found

def analyze(coverage, threshold, channels, min_area):
    regions, masks = [], {}
    for ci, ch in enumerate(("C", "M", "Y", "K")):
        if ch not in channels:
            continue
        mask = (coverage[:, :, ci] > 0) & (coverage[:, :, ci] < threshold)
        labels, found = connected_regions(mask, min_area)
        masks[ch] = labels
        for r in found:
            x, y, w, h = r["x"], r["y"], r["w"], r["h"]
            component = labels[y:y+h, x:x+w] == r["id"]
            vals = coverage[y:y+h, x:x+w, ci][component]
            r.update(channel=ch, channel_index=ci, component_mask=component,
                     mean_pct=float(vals.mean()), min_pct=float(vals.min()),
                     max_pct=float(vals.max()))
            regions.append(r)
    regions.sort(key=lambda x: (x["channel"], -x["area_px"]))
    for i, r in enumerate(regions, 1):
        r["id_global"] = i
    return regions

def render_overlay(preview, regions, selected_ids=None, mode_by_id=None, opacity=0.62, outline=False):
    arr = np.asarray(preview.convert("RGB")).copy()
    selected = None if selected_ids is None else set(selected_ids)
    for r in regions:
        rid = r["id_global"]
        if selected is not None and rid not in selected:
            continue
        color = NEON.get((mode_by_id or {}).get(rid, "review"), NEON["review"])
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]
        roi = arr[y:y+h, x:x+w]
        mask = r["component_mask"]
        if outline:
            contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(roi, contours, -1, color, 2)
        else:
            roi[mask] = (np.array(color) * opacity + roi[mask] * (1-opacity)).astype(np.uint8)
    return Image.fromarray(arr)

def apply_edits(coverage, regions, selected_ids, action, threshold, all_channels):
    out = coverage.copy()
    selected = set(selected_ids)
    for r in regions:
        if r["id_global"] not in selected:
            continue
        indices = range(4) if all_channels else [r["channel_index"]]
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]
        mask = r["component_mask"]
        for ci in indices:
            roi = out[y:y+h, x:x+w, ci]
            if action == "remove":
                roi[mask] = 0
            else:
                lift = mask & (roi > 0) & (roi < threshold)
                roi[lift] = threshold
    return np.clip(out, 0, 100)

def to_cmyk(coverage):
    values = np.clip(np.rint(coverage / 100 * 255), 0, 255).astype(np.uint8)
    return Image.fromarray(values, mode="CMYK")

st.title("🖨️ FLEXO DOT MASTER")
st.caption("Flexographic Prepress · Low-Tone Dot Inspection · Neon Warning · Controlled Correction")

with st.sidebar:
    st.header("Thiết lập kiểm tra")
    threshold = st.number_input("Ngưỡng tram (%)", 0.1, 20.0, 3.0, 0.5)
    channels = st.multiselect("Kênh màu", ["C", "M", "Y", "K"], ["C", "M", "Y", "K"])
    min_area = st.number_input("Diện tích vùng tối thiểu (pixel)", 1, 100000, 1)
    view = st.radio("Kiểu cảnh báo", ["Tô neon", "Viền neon"])
    opacity = st.slider("Độ đậm màu neon", 0.15, 0.95, 0.62, 0.05)
    st.divider()
    st.markdown("🔴 Đỏ: vùng chọn để xóa")
    st.markdown("🟡 Vàng: vùng chọn để phủ ngưỡng")
    st.markdown("🟣 Tím: vùng phát hiện, chưa gán thao tác")

uploaded = st.file_uploader("Tải file để kiểm tra", type=["pdf", "tif", "tiff", "png", "jpg", "jpeg"])
if uploaded is None:
    st.info("Tải PDF, TIFF, PNG hoặc JPG để bắt đầu kiểm tra.")
    st.stop()

page, dpi = 0, 300
if uploaded.name.lower().endswith(".pdf"):
    c1, c2 = st.columns(2)
    with c1:
        page = int(st.number_input("Trang PDF (bắt đầu từ 1)", min_value=1, value=1)) - 1
    with c2:
        dpi = st.selectbox("DPI raster hóa PDF", [150, 200, 300, 400, 600], index=2)

try:
    original, source_mode, page_count = load_upload(uploaded, page, dpi)
except Exception as exc:
    st.error(f"Không đọc được file: {exc}")
    st.stop()

coverage, preview, conversion_note = image_to_coverage(original)
if not channels:
    st.warning("Chọn ít nhất một kênh màu ở thanh bên.")
    st.stop()

regions = analyze(coverage, float(threshold), channels, int(min_area))
st.subheader("1 · Tổng quan kiểm tra")
a, b, c, d = st.columns(4)
a.metric("Kích thước", f"{original.width:,} × {original.height:,} px")
b.metric("Số vùng phát hiện", f"{len(regions):,}")
c.metric("Ngưỡng tram", f"{threshold:g}%")
d.metric("Kênh", ", ".join(channels))
st.caption(f"Định dạng nguồn: {source_mode}. {conversion_note}")
if source_mode != "CMYK":
    st.warning("Nguồn không phải CMYK gốc: giá trị kênh là ước tính. Cần quy trình ICC được nhà in phê duyệt để đánh giá màu sản xuất.")
if source_mode == "PDF_RENDERED_RGB":
    st.warning("PDF được raster hóa để kiểm tra. Không bảo toàn vector, font, spot color, overprint hoặc cấu trúc separation gốc.")

st.subheader("2 · Bản đồ cảnh báo Neon")
st.caption("Các vùng phát hiện được tô neon tím. Bạn có thể chọn từng vùng hoặc chọn tất cả vùng phát hiện để xử lý đồng loạt.")
overlay = render_overlay(preview, regions, opacity=opacity, outline=(view == "Viền neon"))
x, y = st.columns([1.6, 1])
with x:
    st.image(overlay, caption="Ảnh gốc + Neon Overlay", use_container_width=True)
with y:
    st.image(preview, caption="Ảnh gốc", use_container_width=True)

if regions:
    rows = [{
        "Vùng": f"R{r['id_global']:04d}", "Kênh": r["channel"],
        "X": r["x"], "Y": r["y"], "Rộng": r["w"], "Cao": r["h"],
        "Diện tích (px)": r["area_px"], "Tram TB (%)": round(r["mean_pct"], 3),
        "Min (%)": round(r["min_pct"], 3), "Max (%)": round(r["max_pct"], 3)
    } for r in regions]
    st.subheader("3 · Danh sách vùng cảnh báo")
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    choices = {f"R{r['id_global']:04d} · {r['channel']} · {r['area_px']} px · TB {r['mean_pct']:.2f}% · X{r['x']} Y{r['y']}": r["id_global"] for r in regions}
    select_all = st.checkbox(f"Chọn tất cả {len(regions)} vùng phát hiện để xử lý")
    if select_all:
        selected = [r["id_global"] for r in regions]
        st.success(f"Đã chọn toàn bộ {len(selected)} vùng cảnh báo.")
    else:
        labels = st.multiselect("Chọn một hoặc nhiều vùng cần xử lý", list(choices.keys()))
        selected = [choices[v] for v in labels]
    action_label = st.radio("Thao tác áp dụng cho vùng đã chọn", ["Xóa tram", f"Phủ lên {threshold:g}%"], horizontal=True)
    action = "remove" if action_label == "Xóa tram" else "floor"
    all_channels = st.radio("Phạm vi kênh", ["Chỉ kênh được phát hiện", "Tất cả CMYK tại vị trí vùng chọn"], horizontal=True).startswith("Tất cả")
    if selected:
        modes = {rid: action for rid in selected}
        st.image(render_overlay(preview, regions, selected, modes, opacity, view == "Viền neon"),
                 caption="Đỏ = xóa · Vàng = phủ ngưỡng", use_container_width=True)
    confirmed = st.checkbox("Tôi xác nhận xử lý các vùng đã chọn; file gốc không bị ghi đè.")
    if st.button("Áp dụng xử lý", type="primary", disabled=(not selected or not confirmed)):
        st.session_state["fdm_processed"] = apply_edits(coverage, regions, selected, action, float(threshold), all_channels)
        st.session_state["fdm_filename"] = uploaded.name
        st.success(f"Đã xử lý {len(selected)} vùng.")
else:
    st.success("Không phát hiện vùng tram dương thấp hơn ngưỡng ở các kênh đã chọn.")

st.subheader("4 · Kiểm tra và xuất file")
processed = st.session_state.get("fdm_processed")
if processed is not None and st.session_state.get("fdm_filename") == uploaded.name:
    output = to_cmyk(processed)
    before, after = st.columns(2)
    before.image(preview, caption="Trước xử lý", use_container_width=True)
    after.image(output.convert("RGB"), caption="Sau xử lý", use_container_width=True)
    tif = io.BytesIO()
    output.save(tif, format="TIFF", compression="tiff_lzw")
    st.download_button("Tải TIFF CMYK đã xử lý", tif.getvalue(), "flexo_dot_master_processed.tif", "image/tiff")
    png = io.BytesIO()
    output.convert("RGB").save(png, format="PNG")
    st.download_button("Tải PNG xem trước", png.getvalue(), "flexo_dot_master_preview.png", "image/png")
    report = pd.DataFrame(rows if regions else [])
    st.download_button("Tải báo cáo CSV", report.to_csv(index=False).encode("utf-8-sig"),
                       "flexo_dot_master_report.csv", "text/csv")
elif regions:
    report = pd.DataFrame(rows)
    st.download_button("Tải báo cáo vùng cảnh báo CSV", report.to_csv(index=False).encode("utf-8-sig"),
                       "flexo_dot_master_report.csv", "text/csv")

with st.expander("Thông tin kỹ thuật và giới hạn"):
    st.markdown("""
- Ngưỡng được áp dụng trên ink coverage của từng kênh CMYK, không phải độ sáng RGB.
- Với ảnh RGB, ứng dụng chuyển đổi CMYK ước tính; cần ICC profile sản xuất để có kết quả màu đáng tin cậy.
- PDF được raster hóa ở DPI chọn trước; bản xuất là TIFF raster, chưa chỉnh sửa PDF vector gốc.
- Bản MVP phát hiện các pixel có giá trị dương dưới ngưỡng rồi gom vùng liên thông 8 hướng. Nó chưa phân tích cấu trúc screening AM/FM/Hybrid thực tế do RIP tạo ra.
- Cần xác nhận ngưỡng với proof, bản polymer, vật liệu và điều kiện máy Flexo trước khi áp dụng sản xuất.
""")
