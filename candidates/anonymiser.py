# Removes personal details from CV text before the AI or HR sees it.
# Rule-based (regular expressions), so it is fast, free and works offline.
# Built to cope with different CV layouts: "Label: value", "Label - value",
# Word tables ("Label | value"), two-column PDFs and ALL-CAPS text.

import re

# Separator between a label and its value: ":", "-", "–", "|", a tab or 2+ spaces.
# A single space is NOT enough, so "Address book app built with React" is kept.
SEP = r"(?:[ \t]*[:\-–|][ \t]*|\t+|[ ]{2,})"

# --- labelled personal details: the whole value up to the end of the line is removed ---
PERSONAL_LABELS = (
    r"full name|first name|last name|surname|given name|name|gender|sex|date of birth|d\.?o\.?b\.?|born|age|marital status|civil status"
    r"|nationality|religion|ethnicity|race|nic(?: no\.?| number)?|national id(?:entity)?(?: card)?(?: no\.?| number)?"
    r"|passport(?: no\.?| number)?|address|permanent address|father'?s name|mother'?s name"
)
PERSONAL = re.compile(rf"^[ \t]*(?:{PERSONAL_LABELS}){SEP}.*$", re.IGNORECASE | re.MULTILINE)

# Some PDF readers glue two lines together: "Dinesh JayawardenaGender: Male".
# A lower-case letter followed straight away by a capitalised label means a line break went missing.
# Case-sensitive on purpose, so words like "Language:" or "Usage:" are never split.
GLUED_LABEL = re.compile(
    r"(?<=[a-z])(?=(?:Gender|Sex|Date of [Bb]irth|DOB|D\.O\.B|Age|Full [Nn]ame|Name|Email|E-mail|Phone|Mobile"
    r"|Tel|Nationality|Religion|Address|NIC|Marital [Ss]tatus|Civil [Ss]tatus)[ \t]*[:\-–|])"
)

# --- things that identify a person wherever they appear ---
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.(?:[ \t]*\n[ \t]*)?[\w.-]+")  # also "name@gmail." + "com" on the next line                                   # name@example.com
LINK = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com\S*", re.IGNORECASE)
NIC = re.compile(r"\b\d{9}[VvXx]\b|\b(?:19|20)\d{10}\b")                          # Sri Lankan NIC (it encodes birth year and gender)
PHONE = re.compile(r"\+?\d[\d \t()-]{7,}\d")                                       # 077 000 0101, +94 77 123 4567
AGE = re.compile(r"\b(?:aged?[ \t]*\d{1,2}|\d{1,2}[ \t]*(?:years?|yrs?)[ \t]*old)\b", re.IGNORECASE)
# Titles reveal gender. Case-sensitive and must come before a capitalised name,
# so "MS Office", "MS SQL Server" and "never miss a deadline" are kept.
TITLE = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Mx)\b\.?[ \t]+(?=[A-Z])")
PRONOUN = re.compile(r"\b(?:he|she|him|his|hers?|himself|herself)\b", re.IGNORECASE)
PRONOUN_SWAP = {"he": "they", "she": "they", "him": "them", "his": "their", "her": "their",
                "hers": "theirs", "himself": "themselves", "herself": "themselves"}
DOB_INLINE = re.compile(  # "D.O.B - 2001.03.14", "date of birth 14 March 2001" in the middle of a line
    r"\b(?:d\.?o\.?b\.?|date of birth|born on|born in)[ \t]*[:\-–|]?[ \t]*"
    r"(?:\d{1,4}[./ -]+\w{1,9}[./ -]+\d{2,4}|[A-Za-z]{3,9}[ \t]+\d{1,2},?[ \t]+\d{4}|\d{4})",
    re.IGNORECASE)
GENDER_WORD = re.compile(r"\b(?:male|female|man|woman|boy|girl|boys'?|girls'?)\b", re.IGNORECASE)
ADDRESS = re.compile(  # "No. 12, Galle Road", "37/ Gnarathna Mawatha/", "45, Temple Lane"
    # a number, then 1-3 Capitalised street-name words, then a road word.
    # The capitals matter: "Worked 3, years on Road safety" is not an address.
    r"^.*(?:\b[Nn]o\.?[ \t]*\d+|\b\d+)[ \t]*[,/]?[ \t]*(?:[A-Z][\w'-]*[ \t]+){1,3}"
    r"(?i:road|rd|street|st|lane|mawatha|mw|avenue|ave|place|gardens?|drive|terrace)\b.*$",
    re.MULTILINE,
)
PHOTO = re.compile(r"\[?\bphoto(?:graph)?\b\]?", re.IGNORECASE)

# --- universities and schools ---
# Words that describe a degree subject. They are never swallowed as part of a university name,
# so "Computer Science University of Colombo" keeps "Computer Science".
SUBJECT = r"(?!(?:Computer|Science|Software|Engineering|Information|Technology|Data|Business|Management|Arts|Bachelor|Master|BSc|MSc)\b)"
CAP_WORD = rf"{SUBJECT}[A-Z][\w&'.-]*"
UNIVERSITY = re.compile(
    rf"(?:{CAP_WORD}[ \t]+){{0,3}}(?:University|Institute|College|Campus|Academy|School)"
    rf"(?:[ \t]+of(?:[ \t]+[A-Z][\w&'.-]*)+)?",                                    # [ \t] = never jump to the next line
)
UNIVERSITY_CAPS = re.compile(                                                      # "UNIVERSITY OF MORATUWA"
    r"\b(?:[A-Z][A-Z'’.]*[ \t]+){0,3}(?:UNIVERSITY|INSTITUTE|COLLEGE|CAMPUS|ACADEMY)(?:[ \t]+OF(?:[ \t]+[A-Z]+)+)?\b"
)
# Short names that are just as revealing as the full name. Add any your candidates use.
KNOWN_INSTITUTIONS = re.compile(
    r"\b(?:SLIIT|NSBM|IIT|APIIT|UCSC|KDU|ICBT|NIBM|CINEC|ESOFT|SLTC|IIC|BCAS|UoM|UoC|UoK|UoP|UoJ|OUSL|USJ)\b"
)

# A line that looks like a name: 2–4 capitalised words or initials, e.g. "Kasun Perera", "K. T. PERERA"
# Initials need a dot ("K."), so skill lines like "SQL" or "AWS" are not mistaken for initials.
NAME_LINE = re.compile(r"^(?:[A-Z]\.[ \t]*|[A-Z][a-zA-Z'-]+[ \t]*){2,4}$")
# A section heading on its own line. The name always comes before the first heading,
# so we stop looking there (otherwise skills like "Apache Kafka" could be taken for a name).
HEADING = re.compile(
    r"^(?:skills|technical skills|key skills|experience|work experience|education|profile|summary"
    r"|projects|certifications|languages|contact|personal details|about me|objective)\b",
    re.IGNORECASE,
)
# After the known name parts are replaced: "[name] Gunasekara" or "KASUN [name]" on a line of its own
NAME_LEFTOVER = re.compile(
    r"^[ \t]*(?:\[name\](?:[ \t]+[A-Z][\w'-]+){1,2}|(?:[A-Z][\w'-]+[ \t]+){1,2}\[name\])[ \t]*$",
    re.MULTILINE,
)
# Lines near the top that look like names but aren't (headings and job titles)
NOT_A_NAME = re.compile(
    r"\b(?:curriculum|vitae|resume|profile|summary|contact|skills|education|experience|engineer|developer"
    r"|analyst|designer|manager|intern|student|consultant|scientist|architect|tester|administrator|officer"
    r"|details|personal|objective|references|projects|languages|certifications|achievements|declaration)\b",
    re.IGNORECASE,
)


def anonymise(text, candidate):
    """Return a copy of the CV text with personal details replaced by [tags]."""
    text = GLUED_LABEL.sub("\n", text)         # put back line breaks the PDF reader lost
    name_parts = _name_parts(text, candidate)  # collect the name BEFORE the "Name:" line is removed
    name_parts |= _name_from_email(text)       # e.g. "Abhishek Samaraweera" + abhisheksamaraweera9@...

    text = PERSONAL.sub("[personal detail removed]", text)
    text = EMAIL.sub("[email]", text)
    text = LINK.sub("[link]", text)
    text = NIC.sub("[id number]", text)
    text = PHONE.sub(_phone_or_keep, text)
    text = _remove_addresses(text)
    text = DOB_INLINE.sub("[personal detail removed]", text)
    text = AGE.sub("[age]", text)
    text = TITLE.sub("", text)
    text = PRONOUN.sub(lambda m: _same_case(m.group(), PRONOUN_SWAP[m.group().lower()]), text)
    text = GENDER_WORD.sub("[removed]", text)
    text = PHOTO.sub("[photo removed]", text)
    text = UNIVERSITY.sub("[university]", text)
    text = UNIVERSITY_CAPS.sub("[university]", text)
    text = KNOWN_INSTITUTIONS.sub("[university]", text)

    # a name on its own line near the top. Checked BEFORE the account names are replaced,
    # otherwise "Ruwan Gunasekara" becomes "[name] Gunasekara" and no longer looks like a name line
    lines = text.splitlines()
    for i, line in enumerate(lines[:8]):  # 8, not 4: two-column PDFs often put the sidebar first
        line = line.strip()
        if re.fullmatch(r"(?:[A-Za-z] ){2,}[A-Za-z]", line):
            line = line.replace(" ", "")   # letter-spaced design headings: "S K I L L S" -> "SKILLS"
        if HEADING.match(line):
            break                      # reached a section such as "Skills": the name isn't below this
        if NAME_LINE.match(line) and not NOT_A_NAME.search(line):
            lines[i] = "[name]"
            break                      # a CV has one name line; stop after the first
    text = "\n".join(lines)

    # every part of the name, wherever it appears (also catches "kasun-perera" in links)
    for part in sorted(name_parts, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(part)}\b", "[name]", text, flags=re.IGNORECASE)

    text = re.sub(r"(?:\b[A-Z]\.[ \t]*)+\[name\]", "[name]", text)  # "K. T. [name]" -> "[name]"
    # a line that is only "[name]" plus one or two capitalised words is the rest of the name:
    # "[name] Gunasekara" or "KASUN [name]" -> "[name]"
    text = NAME_LEFTOVER.sub("[name]", text)

    return re.sub(r"\n\s*\n+", "\n", text)  # PDFs often have empty lines between items; tidy them up


def find_leaks(text, candidate):
    """Last check before the AI sees the CV. Returns a list of warnings (empty = looks clean)."""
    leaks = []
    for part in {candidate.first_name, candidate.last_name}:
        if part and len(part) > 2 and re.search(rf"\b{re.escape(part)}\b", text, re.IGNORECASE):
            leaks.append(f"the name '{part}'")
    if EMAIL.search(text):
        leaks.append("an email address")
    if GENDER_WORD.search(text) or PRONOUN.search(text):
        leaks.append("a gender word")
    # capitalised only: a name like "Kandy University", not "university modules" or "university events"
    if re.search(r"\b(?:University|Institute|UNIVERSITY|INSTITUTE)\b", text):
        leaks.append("a university name")
    return [f"Anonymisation may be incomplete: still contains {leak}." for leak in leaks]


def _name_parts(text, candidate):
    """Every word of the candidate's name: from their account AND from a 'Name:' line in the CV."""
    parts = {candidate.first_name, candidate.last_name, candidate.username}
    match = re.search(rf"^[ \t]*(?:full name|name){SEP}(.+)$", text, re.IGNORECASE | re.MULTILINE)
    if match:
        parts.update(match.group(1).split())  # "Kasun Thilina Perera" -> also catches "Thilina"
    return {p.strip(".,") for p in parts if p and len(p.strip(".,")) > 2}


def _remove_addresses(text):
    """Replace address lines. If the line ends with "/" or "," the town is on the next line, so remove that too."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if ADDRESS.match(line):
            lines[i] = "[address]"
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if line.rstrip().endswith(("/", ",")) and nxt and len(nxt.split()) <= 3 and not any(ch.isdigit() for ch in nxt):
                lines[i + 1] = "[address]"
    return "\n".join(lines)


def _name_from_email(text):
    """A line near the top whose words are inside the email address is the person's name.

    Works even when the name isn't the first line (two-column templates often start with a heading):
    "ABHISHEK SAMARAWEERA" + abhisheksamaraweera9@gmail.com -> {"ABHISHEK", "SAMARAWEERA"}
    """
    local_parts = [m.group().split("@")[0].lower() for m in EMAIL.finditer(text)]
    local_parts = [re.sub(r"[^a-z]", "", p) for p in local_parts]
    parts = set()
    for line in text.splitlines()[:30]:
        line = line.strip()
        if NOT_A_NAME.search(line):
            continue
        if re.fullmatch(r"[A-Z][A-Za-z'-]{3,}", line):    # one name word on its own line (design templates)
            if any(line.lower() in lp for lp in local_parts):
                parts.add(line)
        elif NAME_LINE.match(line):                       # "Abhishek Samaraweera" on one line
            words = [w.strip(".,").lower() for w in line.split() if len(w.strip(".,")) > 2]
            if len(words) >= 2 and any(all(w in lp for w in words) for lp in local_parts):
                parts.update(w.strip(".,") for w in line.split() if len(w.strip(".,")) > 2)
    return parts


def _same_case(original, new):
    """Keep a capital letter at the start of a sentence: 'He' -> 'They'."""
    return new.capitalize() if original[0].isupper() else new


def _phone_or_keep(match):
    """Only treat it as a phone number if it has 9+ digits (so '2020-2024' is kept)."""
    digits = sum(ch.isdigit() for ch in match.group())
    return "[phone]" if digits >= 9 else match.group()