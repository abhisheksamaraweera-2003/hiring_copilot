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
        words = len(" ".join(hidden).split())
        # the hidden text itself is NOT shown: it can contain personal details (this page is anonymous)
        warnings.append(f"Contains hidden text (white on white, or a tiny font): about {words} word(s), removed before screening.")
    return warnings, hidden


def _hidden_text_in_pdf(cv_file):
    """Find PDF text that a person can't see: tiny text, or white text with no dark shape behind it.

    Many CV templates have a dark sidebar with white text on it. That text is visible, so we
    remember every dark filled shape on the page and only count white text as hidden if it
    is NOT on top of one.
    """
    state = {"fill": (0.0, 0.0, 0.0), "paths": []}
    dark_areas = []    # (x1, y1, x2, y2) of dark filled shapes
    white_text = []    # (text, x, y) of white text, checked at the end
    hidden = []

    def before(operator, operands, cm, tm):
        op = operator.decode() if isinstance(operator, bytes) else operator
        try:
            values = [float(v) for v in operands]
        except (TypeError, ValueError):
            values = []
        # PDF colour commands: "g" = grey, "rg" = RGB, "k" = CMYK
        if op == "g" and len(values) == 1:
            state["fill"] = (values[0],) * 3
        elif op == "rg" and len(values) == 3:
            state["fill"] = tuple(values)
        elif op == "k" and len(values) == 4:
            c, m, y, k = values
            state["fill"] = ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
        elif op == "re" and len(values) == 4:          # a rectangle is added to the current shape
            x, y, w, h = values
            corners = [_apply(cm, x + dx, y + dy) for dx in (0, w) for dy in (0, h)]
            xs, ys = zip(*corners)
            state["paths"].append((min(xs), min(ys), max(xs), max(ys)))
        elif op in ("f", "F", "f*", "B", "B*", "b", "b*"):   # the shape is filled with the current colour
            if _brightness(state["fill"]) < 0.5:
                dark_areas.extend(state["paths"])
            state["paths"] = []
        elif op == "n":                                      # shape used only for clipping, not drawn
            state["paths"] = []

    def on_text(text, cm, tm, font_dict, font_size):
        if not text.strip() or text.count("\n") > 3:
            return  # empty, or pypdf's summary of the whole page (not a real piece of text)
        size = abs(font_size * tm[0]) or font_size  # real size = font size x text scale
        if size < TINY_FONT:
            hidden.append(text.strip())               # too small to read, whatever the colour
        elif _brightness(state["fill"]) >= 0.95:
            x, y = _apply(_multiply(tm, cm), 0, 0)    # where the text starts on the page
            white_text.append((text.strip(), x, y))

    for page in PdfReader(cv_file).pages:
        dark_areas.clear(); white_text.clear()
        page.extract_text(visitor_operand_before=before, visitor_text=on_text)
        for text, x, y in white_text:
            on_dark = any(x1 <= x <= x2 and y1 <= y <= y2 for x1, y1, x2, y2 in dark_areas)
            if not on_dark:
                hidden.append(text)                   # white on white: hidden
    return hidden


def _brightness(rgb):
    """0 = black, 1 = white (how bright a colour looks to people)."""
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _multiply(m, n):
    """Combine two PDF position matrices [a b c d e f]."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return [a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F]


def _apply(m, x, y):
    """Turn a point inside a shape or text into a position on the page."""
    return (x * m[0] + y * m[2] + m[4], x * m[1] + y * m[3] + m[5])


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

def remove_hidden(text, hidden):
    """Cut hidden text out of the CV text without damaging visible words.

    A hidden piece is only removed where it makes up a WHOLE line (or, if it is long, where it
    appears as a complete phrase). Short pieces like "com" are never cut out of words like
    "communication".
    """
    pieces = {p.strip() for p in hidden if p.strip()}
    lines = []
    for line in text.splitlines():
        if line.strip() in pieces:
            lines.append("[hidden text removed]")
        else:
            lines.append(line)
    text = "\n".join(lines)
    for piece in pieces:
        if len(piece) >= 20:   # long hidden sentences, e.g. an injection hidden mid-line
            text = re.sub(rf"(?<!\w){re.escape(piece)}(?!\w)", "[hidden text removed]", text)
    return text
