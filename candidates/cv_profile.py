# Turns the anonymised CV text into a structured profile (US20):
# the text is split into sections such as Skills, Experience and Education,
# and a fingerprint is made so the same CV sent from two accounts can be spotted.

import hashlib
import re

# Section name -> headings that start it. Checked in this order, so "Projects and certificates"
# goes to projects (its first word), and "Technical skills" goes to skills.
SECTIONS = {
    "summary": ("profile", "summary", "professional summary", "about me", "objective", "career objective"),
    "skills": ("skills", "technical skills", "key skills", "core skills", "competencies", "technologies", "tools"),
    "experience": ("experience", "work experience", "professional experience", "employment",
                   "employment history", "work history", "internship", "internships"),
    "education": ("education", "academic qualifications", "academic background", "qualifications"),
    "projects": ("projects", "personal projects", "academic projects"),
    "certifications": ("certifications", "certificates", "courses", "training", "licenses"),
    "languages": ("languages", "language"),
    "other": ("contact", "contact details", "personal details", "interests", "interest", "hobbies", "references"),
}
# bullet symbols at the start of a line, and invisible control characters some PDFs contain
BULLETS = re.compile(r"^[\s•▪◦·*\-–]+|[\x00-\x08\x0b-\x1f\x7f]")

TITLES = {
    "summary": "Summary", "skills": "Skills", "experience": "Experience", "education": "Education",
    "projects": "Projects", "certifications": "Certifications", "languages": "Languages", "other": "Other details",
}


def build_profile(text):
    """Return a dict like {"skills": "...", "experience": "...", ...}. Text before any heading goes to "other"."""
    profile = {}
    current = "other"
    for line in text.splitlines():
        line = BULLETS.sub("", line).strip()  # drop bullet symbols and invisible characters
        section, rest = _heading(line)
        if section:
            current = section
            line = rest  # "Skills: Python, Java" -> keep "Python, Java" as content
        if line.strip():
            profile.setdefault(current, []).append(line.strip())
    return {name: "\n".join(lines) for name, lines in profile.items()}


def profile_sections(profile):
    """The profile as a list of (title, text) in a fixed, readable order (used by the templates)."""
    order = ["summary", "skills", "experience", "education", "projects", "certifications", "languages", "other"]
    return [(TITLES[name], profile[name]) for name in order if profile.get(name)]


def fingerprint(text):
    """A short code that is the same for two CVs with the same content.

    It is made from the ANONYMISED text, so the same CV still matches after the name is swapped,
    and spaces and capital letters are ignored.
    """
    simple = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.sha256(simple.encode("utf-8")).hexdigest()


def _heading(line):
    """If the line is a section heading, return (section, text after the heading). Otherwise (None, line)."""
    label, colon, rest = line.partition(":")
    if re.fullmatch(r"(?:[A-Za-z] ){2,}[A-Za-z]", label.strip()):
        label = label.replace(" ", "")   # letter-spaced design headings: "S K I L L S" -> "SKILLS"
    words = re.sub(r"[^a-z ]", " ", label.lower()).split()
    if not words or len(words) > 4:
        return None, line          # empty, or too long to be a heading
    if not colon and len(line.strip()) > 40:
        return None, line
    label_text = " ".join(words)
    for section, headings in SECTIONS.items():
        for heading in headings:
            if label_text == heading or label_text.startswith(heading + " "):
                return section, rest if colon else ""
    return None, line