from fpdf import FPDF

from app.sources.linkedin_pdf import pdf_text


def make_pdf(text=None):
    pdf = FPDF()
    pdf.add_page()
    if text:
        pdf.set_font("Helvetica", size=12)
        pdf.multi_cell(0, 10, text)
    else:
        pdf.rect(20, 20, 100, 100)
    return bytes(pdf.output())


def test_pdf_text_reads_generated_pdf():
    text = pdf_text(make_pdf("Experience Software Engineer at Infosys. " * 3))
    assert "Infosys" in text


def test_pdf_text_scanned_returns_none():
    assert pdf_text(make_pdf()) is None


def test_pdf_text_short_text_returns_none():
    assert pdf_text(make_pdf("Hi")) is None


def test_pdf_text_garbage_returns_none():
    assert pdf_text(b"not a pdf") is None


def test_pdf_text_includes_hidden_link_addresses():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 10, "Ada Lovelace. Software engineer at Infosys building data tools for analysts.")
    pdf.cell(text="GitHub", link="https://github.com/ada-codes")
    text = pdf_text(bytes(pdf.output()))
    assert "https://github.com/ada-codes" in text
