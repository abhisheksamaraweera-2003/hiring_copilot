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
    pages = [page.extract_text() or "" for page in reader.pages]  # "" if a page has no text
    return "\n".join(pages)  # one page after another, separated by new lines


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