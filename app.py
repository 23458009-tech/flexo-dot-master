import io, hashlib
import numpy as np
import pandas as pd
import streamlit as st
import tifffile
from PIL import Image
from scipy.ndimage import binary_fill_holes, label, uniform_filter

st.set_page_config(page_title="FLEXO DOT MASTER V2.5", page_icon="🖨️", layout="wide")
CH = ("C", "M", "Y", "K")
NEON = {"C":(0,235,255), "M":(255,0,220), "Y":(255,238,0), "K":(255,45,45)}

def digest(b): return hashlib.sha256(b).hexdigest()

def read_cmyk(raw):
    with tifffile.TiffFile(io.BytesIO(raw)) as tf:
        p = tf.pages[0]
        photo = p.photometric
        try: pn = int(photo)
        except Exception: pn = -1
        if pn != 5 and "separated" not in getattr(photo, "name", str(photo)).lower():
            raise ValueError("File không được nhận diện là TIFF CMYK Photometric Separated.")
        a = p.asarray()
        if a.dtype not in (np.uint8, np.uint16) or a.ndim != 3:
            raise ValueError("Chỉ hỗ trợ TIFF CMYK uint8/uint16, 3 chiều.")
        axes = getattr(tf.series[0], "axes", "").upper()
        if len(axes)==3 and "Y" in axes and "X" in axes:
            si = next((i for i,x in enumerate(axes) if x in ("S","C")), None)
            if si is not None: a = np.moveaxis(a, (axes.index("Y"), axes.index("X"), si), (0,1,2))
        elif a.shape[0]==4 and a.shape[-1]!=4:
            a = np.moveaxis(a,0,-1)
        if a.ndim!=3 or a.shape[-1]!=4:
            raise ValueError(f"Cần đúng 4 kênh CMYK dạng H×W×4; nhận được {a.shape}.")
        dpi = None
        tag=p.tags.get("XResolution")
        if tag:
            try:
                v=tag.value; dpi=float(v[0])/float(v[1]) if isinstance(v,tuple) else float(v)
            except Exception: pass
        return a.copy(), {"width":a.shape[1],"height":a.shape[0],"bits":a.dtype.itemsize*8,
                          "dpi":dpi,"axes":axes,"pages":len(tf.pages)}

def pct(a): return a.astype(np.float32)*(100.0/np.iinfo(a.dtype).max)
def cutoff(dtype,p): return int(np.ceil(float(p)*np.iinfo(dtype).max/100)-1)
def target_sample(dtype,p): return int(np.rint(float(p)*np.iinfo(dtype).max/100))

def preview(a):
    u=np.rint(a.astype(np.float64)*255/np.iinfo(a.dtype).max).clip(0,255).astype(np.uint8)
    return Image.fromarray(u, "CMYK").convert("RGB")

def detect_white_inside(a, tolerance, min_area):
    cov=pct(a)
    white=np.all(cov<=tolerance,axis=2)
    # Only white holes fully enclosed by non-white content are auto-classified as inside-object.
    enclosed=binary_fill_holes(~white)&white
    labs,n=label(enclosed)
    keep=np.zeros(enclosed.shape,bool); count=0
    for k in range(1,n+1):
        comp=(labs==k)
        if int(comp.sum())>=int(min_area):
            keep|=comp; count+=1
    return keep,white,count

def infer_channels(a, white_mask, radius, min_local, min_share):
    cov=pct(a); size=max(3,2*int(radius)+1)
    if size%2==0: size+=1
    nonwhite=(~white_mask).astype(np.float32)
    means=[]
    for i in range(4):
        num=uniform_filter(cov[:,:,i]*nonwhite,size=size,mode="reflect")
        den=uniform_filter(nonwhite,size=size,mode="reflect")
        means.append(np.divide(num,den,out=np.zeros_like(num),where=den>1e-8))
    local=np.stack(means,axis=2)
    total=local.sum(axis=2,keepdims=True)
    share=np.divide(local,total,out=np.zeros_like(local),where=total>1e-8)
    masks={}
    for i,ch in enumerate(CH):
        eligible=(local[:,:,i]>=min_local)&(share[:,:,i]>=min_share/100)
        masks[ch]=white_mask&eligible
    return masks,local,share

def low_masks(a, threshold):
    cut=cutoff(a.dtype,threshold)
    return {ch:((a[:,:,i]>0)&(a[:,:,i]<=cut)) for i,ch in enumerate(CH)},cut

def make_overlay(img, low, white, selected, opacity):
    out=np.asarray(img.convert("RGB")).copy()
    for ch in selected:
        col=np.array(NEON[ch],dtype=np.float32)
        m=low[ch]|white[ch]
        out[m]=(col*opacity+out[m]*(1-opacity)).astype(np.uint8)
    return Image.fromarray(out)

def fill(a, low, white, channels, target, do_low, do_white):
    out=a.copy(); rows=[]
    for i,ch in enumerate(CH):
        if ch not in channels: continue
        m=np.zeros(a.shape[:2],bool)
        if do_low: m|=low[ch]
        if do_white: m|=white[ch]
        before=out[:,:,i].copy()
        out[:,:,i][m]=target
        rows.append({"Kênh":ch,"Pixel-kênh được phủ":int(m.sum()),
                     "Pixel-kênh thay đổi":int(np.count_nonzero(before!=out[:,:,i]))})
    return out,pd.DataFrame(rows)

def verify(before,after,low,white,channels,target,do_low,do_white):
    rows=[]
    for i,ch in enumerate(CH):
        b=before[:,:,i]; a=after[:,:,i]
        if ch not in channels:
            ok=np.array_equal(a,b)
            rows.append({"Kênh":ch,"Pixel được chọn đạt mục tiêu":"Không xử lý",
                         "Ngoài vùng chọn giữ nguyên":ok,"Kiểm chứng":ok})
            continue
        m=np.zeros(b.shape,bool)
        if do_low: m|=low[ch]
        if do_white: m|=white[ch]
        target_ok=bool(np.all(a[m]==target))
        outside_ok=bool(np.array_equal(a[~m],b[~m]))
        rows.append({"Kênh":ch,"Pixel được chọn đạt mục tiêu":target_ok,
                     "Ngoài vùng chọn giữ nguyên":outside_ok,
                     "Số pixel-kênh thay đổi":int(np.count_nonzero(a!=b)),
                     "Kiểm chứng":target_ok and outside_ok})
    return pd.DataFrame(rows)

def export_tiff(a,dpi):
    bio=io.BytesIO()
    kw={"photometric":"separated","planarconfig":"contig","metadata":{"axes":"YXS"}}
    if dpi: kw.update(resolution=(float(dpi),float(dpi)),resolutionunit="INCH")
    tifffile.imwrite(bio,a,**kw)
    return bio.getvalue()

st.title("🖨️ FLEXO DOT MASTER V2.5")
st.caption("WHITE OBJECT FILL · DOMINANT CMYK CHANNEL · TARGET 3% · REVIEW")
with st.sidebar:
    st.header("Thiết lập")
    threshold=st.number_input("Ngưỡng tram thấp (%)",0.01,20.0,3.0,0.1)
    target_pct=st.number_input("Mức phủ mục tiêu (%)",0.1,20.0,3.0,0.1)
    show=st.multiselect("Kênh Neon",list(CH),default=list(CH))
    opacity=st.slider("Độ đậm Neon",0.15,0.95,0.72,0.05)
    st.divider()
    st.subheader("Vùng trắng bên trong đối tượng")
    white_tol=st.number_input("Ngưỡng nhận diện trắng CMYK (%)",0.0,10.0,0.5,0.1)
    min_area=st.number_input("Diện tích vùng trắng tối thiểu (pixel)",1,100000,4,1)
    radius=st.slider("Phạm vi lấy màu chủ đạo (pixel)",1,30,5)
    min_local=st.number_input("Lượng mực lân cận tối thiểu (%)",0.0,30.0,0.5,0.1)
    min_share=st.number_input("Tỷ trọng kênh màu tối thiểu (%)",0.0,100.0,5.0,1.0)
    st.caption("Nhận diện trắng khép kín bằng cấu trúc ảnh; đây là heuristic, chưa phải AI segmentation.")

up=st.file_uploader("Tải TIFF CMYK gốc",type=["tif","tiff"])
if up is None:
    st.info("Yêu cầu TIFF CMYK 4 kênh Photometric Separated, 8-bit hoặc 16-bit.")
    st.stop()
if not show:
    st.warning("Chọn ít nhất một kênh Neon."); st.stop()
raw=up.getvalue()
try: original,info=read_cmyk(raw)
except Exception as e: st.error(str(e)); st.stop()

img=preview(original)
low,cut=low_masks(original,threshold)
white_region,white_pixels,ncomp=detect_white_inside(original,white_tol,min_area)
white,inferred_local,inferred_share=infer_channels(original,white_region,radius,min_local,min_share)
unassigned=white_region.copy()
for ch in CH: unassigned &= ~white[ch]
low_n=sum(int(x.sum()) for x in low.values())
white_n=sum(int(x.sum()) for x in white.values())

st.subheader("1 · Thông tin file")
a,b,c,d=st.columns(4)
a.metric("Kích thước",f"{info['width']:,} × {info['height']:,} px")
b.metric("Bit depth",f"{info['bits']}-bit")
c.metric("Pixel tram thấp",f"{low_n:,}")
d.metric("Pixel trắng bên trong nhận diện",f"{int(white_region.sum()):,}")
st.caption(f"Axes: {info['axes']} · DPI: {info['dpi'] or 'không rõ'} · Trang TIFF: {info['pages']} · SHA-256: {digest(raw)[:20]}…")

st.subheader("2 · Thống kê theo kênh")
rows=[]
for i,ch in enumerate(CH):
    rows.append({"Kênh":ch,"Pixel dương dưới ngưỡng":int(low[ch].sum()),
                 "Pixel trắng đề xuất phủ":int(white[ch].sum()),
                 "Pixel trắng chưa suy ra được kênh":int(unassigned.sum())})
st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
st.info(f"Nhận diện {int(white_region.sum()):,} pixel trắng khép kín trong {ncomp} vùng. Vùng trắng chạm biên ảnh được xem là nền và không tự phủ.")

st.subheader("3 · Neon Review")
ov=make_overlay(img,low,white,show,opacity)
x,y=st.columns(2)
x.image(img,caption="Ảnh gốc",use_container_width=True)
y.image(ov,caption="Neon theo kênh: tram thấp + vùng trắng bên trong",use_container_width=True)
with st.expander("Xem mặt nạ trắng từng kênh"):
    cols=st.columns(5)
    for i,ch in enumerate(CH):
        cols[i].image(Image.fromarray(white[ch].astype(np.uint8)*255),caption=f"Trắng → {ch}",use_container_width=True)
    cols[4].image(Image.fromarray(unassigned.astype(np.uint8)*255),caption="Chưa xác định",use_container_width=True)

st.subheader("4 · Review và phủ màu")
do_low=st.checkbox(f"A. Phủ pixel dương dưới {threshold:g}% lên {target_pct:g}%",value=True)
do_white=st.checkbox("B. Phủ toàn bộ vùng trắng bên trong đối tượng lên mức mục tiêu theo màu chủ đạo",value=True)
st.warning("Vùng trắng mở thông ra nền hoặc cánh hoa trắng sát nền trắng có thể bị bỏ sót bởi heuristic. Kiểm tra Neon trước khi xử lý.")
channels=st.multiselect("Kênh được duyệt phủ",list(CH),default=list(CH))
all_pixels=st.checkbox("Chọn tất cả pixel-kênh được đề xuất")
confirm=st.checkbox("Tôi đã kiểm tra Neon và xác nhận tạo bản sao; file gốc không bị ghi đè.")
target=target_sample(original.dtype,target_pct)
if st.button(f"Phủ vùng đã duyệt lên {target_pct:g}%",type="primary",
             disabled=(not channels or not all_pixels or not confirm or not (do_low or do_white))):
    result,changed=fill(original,low,white,channels,target,do_low,do_white)
    check=verify(original,result,low,white,channels,target,do_low,do_white)
    st.session_state["v25_result"]=result
    st.session_state["v25_hash"]=digest(raw)
    st.session_state["v25_check"]=check
    st.success("Đã tạo bản sao; file gốc không bị ghi đè.")

result=st.session_state.get("v25_result")
if result is not None and st.session_state.get("v25_hash")==digest(raw):
    st.subheader("5 · Kiểm chứng trước / sau")
    x,y=st.columns(2)
    x.image(img,caption="Trước xử lý",use_container_width=True)
    y.image(preview(result),caption="Sau xử lý",use_container_width=True)
    check=st.session_state["v25_check"]
    st.dataframe(check,use_container_width=True,hide_index=True)
    ok=all(bool(v) for v in check["Kiểm chứng"].tolist())
    if ok: st.success("Kiểm chứng đạt: pixel đã chọn đạt mức phủ mục tiêu; ngoài vùng chọn giữ nguyên.")
    else: st.error("Kiểm chứng không đạt. Không xuất TIFF.")
    st.download_button("Tải TIFF CMYK V2.5",export_tiff(result,info["dpi"]),
        "FLEXO_DOT_MASTER_V2_5_WHITE_OBJECT_FILL.tif","image/tiff",disabled=not ok)
    report=pd.DataFrame(rows).to_csv(index=False)+"\n\n"+check.to_csv(index=False)
    st.download_button("Tải báo cáo CSV",report.encode("utf-8-sig"),
        "FLEXO_DOT_MASTER_V2_5_REPORT.csv","text/csv")

with st.expander("Giới hạn kỹ thuật"):
    st.markdown("""
- V2.5 nhận diện tự động các vùng trắng khép kín được bao quanh bởi vùng không trắng. Đây là heuristic hình thái, chưa phải AI segmentation.
- Vùng trắng mở ra nền, cánh hoa trắng sát nền trắng hoặc vật thể trắng trên nền trắng có thể bị bỏ sót; cần AI segmentation hoặc mặt nạ người dùng xác nhận.
- Kênh màu chủ đạo được suy ra từ CMYK lân cận; cần kiểm tra Neon tại ranh giới hai đối tượng.
- Pixel trắng bên trong được phủ theo kênh được suy ra, không tự động phủ cả bốn kênh.
- TIFF xuất chưa bảo toàn ICC profile, spot colors, overprint, multipage structure hoặc metadata RIP.
- Tonal coverage không tương đương trực tiếp với điểm tram vật lý của RIP. Phải kiểm tra trên RIP/proof trước sản xuất.
""")
