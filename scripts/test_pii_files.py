"""내려받은 파일(xlsx·csv·pdf·docx)까지 개인정보를 검사하는 detect_pii_in_files 시험 (SAFE-001).

DIR-003 그룹웨어 시험에서 「출입국 변동신고 대상자 명단.xlsx」를 내려받고도 PII 경고가 없었다(F8).
detect_pii 는 수집 표의 행만 봤기 때문이다. 이 시험은 파일 안의 글자까지 같은 판정에 태우는지 본다.
ML 의존성(onnxruntime·magika)은 끌어오지 않는다(markitdown 전체 대신 가벼운 추출기).
"""
import csv
import sys

import pytest

from utils import detect_pii_in_files


def _write_xlsx(path, headers, rows):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    wb.save(path)


def _write_docx(path, lines):
    from docx import Document

    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(path)


def _make_pdf(text):
    """Helvetica 한 줄짜리 최소 PDF 바이트. xref 오프셋을 계산해 pdfminer 가 그대로 읽는다."""
    objs = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R>>",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
        b"<</Length %d>>\nstream\nBT /F1 12 Tf 72 700 Td (%s) Tj ET\nendstream"
        % (len(text) + 31, text.encode("latin-1")),
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj" % i + body + b"\nendobj\n"
    xref_pos = len(out)
    out += b"xref\n0 %d\n" % (len(objs) + 1)
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref_pos)
    return out


def test_xlsx_name_and_registration_columns_are_flagged(tmp_path):
    p = tmp_path / "출입국_명단.xlsx"
    _write_xlsx(p, ["이름", "주민번호", "비고"], [["홍길동", "900101-1234567", "유학생"]])
    warns = detect_pii_in_files([str(p)])
    joined = "\n".join(warns)
    assert warns, "파일 안의 개인정보가 경고돼야 한다"
    assert "출입국_명단.xlsx" in joined, "경고가 어느 파일인지 가리켜야 한다"
    assert "이름" in joined or "주민" in joined


def test_csv_value_patterns_are_flagged(tmp_path):
    p = tmp_path / "연락처.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["note"])
        w.writerow(["문의: hong@example.com"])
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns)


def test_docx_text_is_flagged(tmp_path):
    p = tmp_path / "공문.docx"
    _write_docx(p, ["담당자 연락처 010-1234-5678 로 회신 바랍니다."])
    warns = detect_pii_in_files([str(p)])
    assert any("전화" in w for w in warns), warns


def test_pdf_text_is_really_extracted_and_flagged(tmp_path):
    p = tmp_path / "doc.pdf"
    p.write_bytes(_make_pdf("Contact hong@example.com please"))
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns


def test_clean_file_has_no_warning(tmp_path):
    p = tmp_path / "가격표.xlsx"
    _write_xlsx(p, ["상품", "가격"], [["연필", "500"], ["공책", "1200"]])
    assert detect_pii_in_files([str(p)]) == []


def test_unreadable_file_is_reported_not_silently_passed(tmp_path):
    p = tmp_path / "깨진.xlsx"
    p.write_bytes(b"this is not a real xlsx")
    warns = detect_pii_in_files([str(p)])
    assert any("검사 못 함" in w and "깨진.xlsx" in w for w in warns), warns


def test_roster_with_weak_header_is_flagged(tmp_path):
    # 헤더가 모호해도(비고) 한 열에 한국 이름이 여러 행 쌓이면 명단으로 본다.
    p = tmp_path / "참가자.xlsx"
    _write_xlsx(p, ["순번", "비고"], [[str(i), n] for i, n in
               enumerate(["김민준", "이서연", "박도윤", "최지우", "정하준", "강시우"], 1)])
    warns = detect_pii_in_files([str(p)])
    assert any("명단" in w for w in warns), warns


def test_no_ml_dependency_is_imported(tmp_path):
    p = tmp_path / "x.xlsx"
    _write_xlsx(p, ["이름"], [["홍길동"]])
    detect_pii_in_files([str(p)])
    assert "onnxruntime" not in sys.modules
    assert "magika" not in sys.modules


def test_missing_file_is_reported(tmp_path):
    warns = detect_pii_in_files([str(tmp_path / "없는파일.pdf")])
    assert any("검사 못 함" in w for w in warns)


# ── 독립 리뷰(Codex gpt-6.1-sol) 지적 5건 재발 방지 ──

def test_docx_table_cell_pii_is_flagged(tmp_path):
    # 본문은 깨끗하고 표 셀에만 이메일이 있으면 조용히 통과했다(Codex #1).
    from docx import Document

    p = tmp_path / "표.docx"
    doc = Document()
    doc.add_paragraph("일반 본문입니다. 개인정보 없음.")
    t = doc.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "담당자"
    t.rows[0].cells[1].text = "hong@example.com"
    doc.save(p)
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns


def test_utf16_csv_is_decoded_and_flagged(tmp_path):
    # UTF-16 파일은 utf-8 강제·errors=replace 로 깨져 패턴이 안 맞고 경고도 없었다(Codex #3).
    p = tmp_path / "u16.csv"
    p.write_text("note\n문의 hong@example.com\n", encoding="utf-16")
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns


def test_headerless_single_row_xlsx_is_flagged(tmp_path):
    # 첫 행을 무조건 헤더로 소비해 한 행짜리 연락처 파일이 통과했다(Codex #2).
    from openpyxl import Workbook

    p = tmp_path / "noheader.xlsx"
    wb = Workbook()
    wb.active.append(["hong@example.com", "010-1234-5678"])
    wb.save(p)
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns
    assert any("전화" in w for w in warns), warns


def test_pii_value_never_leaks_into_field_name(tmp_path):
    # 헤더 없는 파일의 첫 행 값이 dict 키가 되어 경고에 그대로 노출됐다(Codex #5).
    from openpyxl import Workbook

    p = tmp_path / "leak.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["hong@example.com", "비고"])
    ws.append(["010-9999-8888", "x"])
    wb.save(p)
    warns = detect_pii_in_files([str(p)])
    joined = "\n".join(warns)
    assert "hong@example.com" not in joined, f"개인정보 값이 경고에 노출됨: {warns}"
    assert any("전화" in w for w in warns), warns


def test_csv_fields_beyond_header_are_flagged(tmp_path):
    # 헤더보다 많은 필드는 DictReader 가 리스트로 묶어 문자열 검사에서 빠졌다(Codex #2).
    p = tmp_path / "extra.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["a"])
        w.writerow(["x", "hong@example.com"])
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns


def test_docx_header_table_pii_is_flagged(tmp_path):
    # 머리말 '표' 안의 개인정보도 검사해야 한다(Codex 재확인 1 잔여).
    from docx import Document
    from docx.shared import Inches

    p = tmp_path / "머리말표.docx"
    doc = Document()
    doc.add_paragraph("본문에는 개인정보가 없다.")
    header = doc.sections[0].header
    tbl = header.add_table(rows=1, cols=1, width=Inches(6))
    tbl.rows[0].cells[0].text = "hong@example.com"
    doc.save(p)
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns


def test_docx_first_page_header_pii_is_flagged(tmp_path):
    # 첫 페이지 전용 머리말의 개인정보도 검사해야 한다(Codex 재확인 1 잔여).
    from docx import Document

    p = tmp_path / "첫페이지머리말.docx"
    doc = Document()
    doc.add_paragraph("본문에는 개인정보가 없다.")
    section = doc.sections[0]
    section.different_first_page_header_footer = True
    section.first_page_header.add_paragraph("담당자 hong@example.com")
    doc.save(p)
    warns = detect_pii_in_files([str(p)])
    assert any("이메일" in w for w in warns), warns


def test_pii_value_in_header_cell_is_not_echoed(tmp_path):
    # 헤더 없는 파일의 첫 셀이 이메일이면, 컬럼 힌트 경로로도 값이 새면 안 된다(Codex 재확인 5 잔여).
    p = tmp_path / "noheader_email.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["member@example.com", "비고"])
        w.writerow(["x", "y"])
    warns = detect_pii_in_files([str(p)])
    joined = "\n".join(warns)
    assert "member@example.com" not in joined, f"개인정보 값이 경고에 노출됨: {warns}"
    assert any("이메일" in w for w in warns), warns


def test_extraction_exception_does_not_echo_file_content(tmp_path, monkeypatch):
    # 추출 예외의 str(e) 에 파일 내용이 섞이면 경고로 새어 나갔다(Codex #4).
    import utils

    def _boom(path):
        raise ValueError("셀 원문 유출 010-1234-5678 hong@example.com")

    monkeypatch.setitem(utils._FILE_EXTRACTORS, ".docx", _boom)
    p = tmp_path / "x.docx"
    p.write_bytes(b"dummy")
    warns = detect_pii_in_files([str(p)])
    joined = "\n".join(warns)
    assert any("검사 못 함" in w for w in warns), warns
    assert "010-1234-5678" not in joined and "hong@example.com" not in joined, joined
