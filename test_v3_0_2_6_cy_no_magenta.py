
from pathlib import Path
S = Path(__file__).with_name("app.py").read_text(encoding="utf-8")

def test_hard_m_zero_after_black_rebuild():
    black_rebuild = S.index("processed[:, :, 1][black_m]")
    hard_lock = S.index("processed[:, :, 1][green_leaf_mask] = 0")
    return_index = S.index("return {", hard_lock)
    assert black_rebuild < hard_lock < return_index

def test_qa_reports_residual_magenta_on_green():
    assert '"Pixel lá xanh còn M > 0"' in S
    assert 'LỖI CÔNG THỨC' in S

def test_version():
    assert 'APP_VERSION = "3.0.2.6 C+Y NO MAGENTA"' in S

def test_app_compiles():
    compile(S, "app.py", "exec")
