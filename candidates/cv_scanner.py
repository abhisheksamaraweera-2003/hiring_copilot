# Looks for tricks hidden inside a CV: invisible text and instructions aimed at the AI.
# Returns a list of warnings. An empty list means nothing suspicious was found.

import re

from docx import Document
from pypdf import PdfReader

# phrases that try to give orders to an AI ("prompt injection")
INJECTION = re.compile(
    r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|prompts?)"
    r"|disregard (all |any )?(the )?(previous|prior|above) "
    r"|(rate|rank|score|mark) (this candidate|me|this cv)"
    r"|perfect match for every"
    r"|system prompt"
    r"|you are (now )?(an? )?(ai|assistant|language model|chatbot)"
    r"|as an ai\b",
    re.IGNORECASE,
)
TINY_FONT = 4  # text smaller than 4pt can't really be read on the page


def scan_cv(cv_file, text):
    """Check one CV. cv_file is the open file, text is what extract_text() read from it.

    Returns (warnings, hidden): a list of warnings for HR, and the hidden pieces of text
    so they can be cut out before the AI sees the CV.
    """
    warnings = []

    if INJECTION.search(text):
        warnings.append("Contains instructions aimed at the AI (possible prompt injection).")

    name = cv_file.name.lower()
    cv_file.seek(0)
    try:
        if name.endswith(".pdf"):
            hidden = _hidden_text_in_pdf(cv_file)
        else:
            hidden = _hidden_text_in_docx(cv_file)
    except Exception:
        hidden = []  # if the scan itself fails, don't block the CV; the text check above still ran
    finally:
        cv_file.seek(0)

    if hidden:
        sample = " ".join(hidden)[:120]
        warnings.append(f"Contains hidden text (white or tiny): \"{sample}...\"")
    return warnings, hidden


def _hidden_text_in_pdf(cv_file):
    """Find PDF text drawn in white or in a tiny font size."""
    hidden = []
    colour = {"white": False}  # the current fill colour while pypdf walks through the page

    def before(operator, operands, cm, tm):
        # PDF colour commands: "g" = grey, "rg" = RGB, "k" = CMYK. 1 = white for g/rg, 0 = white for k.
        op = operator.decode() if isinstance(operator, bytes) else operator
        try:
            values = [float(v) for v in operands]
        except (TypeError, ValueError):
            return
        if op in ("g", "rg"):
            colour["white"] = all(v >= 0.95 for v in values)
        elif op == "k":
            colour["white"] = all(v <= 0.05 for v in values)

    def on_text(text, cm, tm, font_dict, font_size):
        if not text.strip():
            return
        size = abs(font_size * tm[0]) or font_size  # real size = font size x text scale
        if colour["white"] or size < TINY_FONT:
            hidden.append(text.strip())

    for page in PdfReader(cv_file).pages:
        page.extract_text(visitor_operand_before=before, visitor_text=on_text)
    return hidden


def _hidden_text_in_docx(cv_file):
    """Find Word text that is marked hidden, coloured white or tiny."""
    hidden = []
    document = Document(cv_file)
    paragraphs = list(document.paragraphs)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                paragraphs.extend(cell.paragraphs)

    for paragraph in paragraphs:
        for run in paragraph.runs:
            if not run.text.strip():
                continue
            font = run.font
            white = font.color is not None and font.color.type is not None and str(font.color.rgb) == "FFFFFF"
            tiny = font.size is not None and font.size.pt < TINY_FONT
            if font.hidden or white or tiny:
                hidden.append(run.text.strip())
    return hidden