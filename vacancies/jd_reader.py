# Reads the text out of an uploaded job description (PDF or DOCX),
# so the AI can extract skills from it in the next part.

from docx import Document  # from the python-docx package
from pypdf import PdfReader  # from the pypdf package


class JDReadError(Exception):
    """Our own error type, used when a job description can't be read."""


def extract_text(jd_file):
    """Return the text of a PDF or DOCX file, or raise JDReadError."""
    name = jd_file.name.lower()  # e.g. "Python_Dev.PDF" -> "python_dev.pdf"

    jd_file.seek(0)  # make sure we read from the start of the file
    try:
        if name.endswith(".pdf"):
            text = _read_pdf(jd_file)
        elif name.endswith(".docx"):
            text = _read_docx(jd_file)
        else:
            raise JDReadError("Only PDF and DOCX files are supported.")
    except JDReadError:
        raise  # our own error: pass it on unchanged
    except Exception:
        # any other problem (damaged file, wrong format inside, etc.)
        raise JDReadError("The file could not be read. Please check it isn't damaged.")
    finally:
        jd_file.seek(0)  # rewind again, so Django can still save the file afterwards

    text = text.strip()  # remove empty space at the start and end
    if not text:
        raise JDReadError("No text was found. The file may be a scanned image.")
    return text


def _read_pdf(jd_file):
    """Read every page of a PDF and join the text together."""
    reader = PdfReader(jd_file)
    pages = []
    for page in reader.pages:
        # two-column CVs (e.g. a dark sidebar) are read column by column, so sections stay in order
        pages.append(_two_column_text(page) or page.extract_text() or "")  # "" if a page has no text
    return "\n".join(pages)  # one page after another, separated by new lines


def _two_column_text(page):
    """If the page has two columns, return its text read left column first, then right. Otherwise None.

    pypdf tells us where each piece of text is. If there is a clear vertical gap that no text
    crosses, with plenty of text on both sides, the page has two columns.
    """
    pieces = []

    def on_text(text, cm, tm, font_dict, font_size):
        if not text.strip() or text.count("\n") > 3:
            return  # empty, or pypdf's summary of the whole page (not a real piece of text)
        m = _multiply(tm, cm)
        width = len(text.strip()) * abs(font_size * m[0]) * 0.5   # rough width of the text
        pieces.append({"text": text.strip(), "x": m[4], "x2": m[4] + width, "y": m[5], "d": m[3],
                       "size": abs(font_size * (m[3] or 1)) or font_size})

    page.extract_text(visitor_text=on_text)
    if len(pieces) < 10:
        return None

    # some PDFs measure y downwards: decide once per page from most of the text
    down = -1 if sum(1 for p in pieces if p["d"] < 0) > len(pieces) / 2 else 1
    for p in pieces:
        p["top"] = -p["y"] * down

    # look for a gap: try a split just before each piece of text, in the middle 60% of the page
    lo, hi = min(p["x"] for p in pieces), max(p["x2"] for p in pieces)
    best = None
    for p0 in pieces:
        split = p0["x"] - 0.5
        if not lo + (hi - lo) * 0.2 <= split <= lo + (hi - lo) * 0.8:
            continue
        if any(p["x"] < split < p["x2"] for p in pieces):
            continue  # some text crosses this line, so it isn't a gap between columns
        left = sum(1 for p in pieces if p["x2"] <= split)
        right = len(pieces) - left
        if min(left, right) >= 0.25 * len(pieces) and (not best or min(left, right) > best[0]):
            best = (min(left, right), split)
    if not best:
        return None

    lines = []
    split = best[1]
    for column in ([p for p in pieces if p["x2"] <= split], [p for p in pieces if p["x2"] > split]):
        column.sort(key=lambda p: (round(p["top"] / 3), p["x"]))   # top to bottom, then left to right
        current, last_top = [], None
        for p in column:
            if last_top is not None and abs(p["top"] - last_top) > max(p["size"], 1) * 0.5:
                lines.append(" ".join(current))
                current = []
            current.append(p["text"])
            last_top = p["top"]
        if current:
            lines.append(" ".join(current))
    return "\n".join(lines)


def _multiply(m, n):
    """Combine two PDF position matrices [a b c d e f]."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return [a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F]


def _read_docx(jd_file):
    """Read every paragraph and table of a Word document."""
    document = Document(jd_file)
    lines = [paragraph.text for paragraph in document.paragraphs]

    # many JDs put skills in tables, so read those too
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text for cell in row.cells))

    # CV templates often put skills or contact details in text boxes, which
    # document.paragraphs skips. Word saves each text box twice (a modern version
    # and an old "Fallback" copy), so we skip the copies inside <mc:Fallback>.
    lines.extend(_text_box_lines(document))

    return "\n".join(lines)

TEXT_BOX = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}txbxContent"
PARAGRAPH = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
TEXT = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def _text_box_lines(document):
    """Return the text of every text box in a Word document, one line per paragraph."""
    lines = []
    for box in document.element.body.iter(TEXT_BOX):
        if any(parent.tag == FALLBACK for parent in box.iterancestors()):
            continue  # the old duplicate copy of a box we already read
        for paragraph in box.iter(PARAGRAPH):
            lines.append("".join(t.text or "" for t in paragraph.iter(TEXT)))
    return lines