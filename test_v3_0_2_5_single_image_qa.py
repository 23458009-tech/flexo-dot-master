
from pathlib import Path
APP = Path(__file__).with_name("app.py")
SOURCE = APP.read_text(encoding="utf-8")

def test_single_image_quality_audit_exists():
    assert "def quality_audit_single_image(" in SOURCE

def test_qa_uses_processed_image_only():
    assert 'result["processed"], result, tac_limit' in SOURCE
    assert "không cần tải ảnh thứ hai" in SOURCE

def test_qa_has_required_checks():
    for key in ["TAC trung bình (%)", "Vùng gần trắng còn mực (%)",
                "Vùng xanh neon nghi vấn (%)", "Pixel K ≥90% (%)"]:
        assert key in SOURCE

def test_app_compiles():
    compile(SOURCE, str(APP), "exec")
