"""Section heading synonyms and other presentation vocabulary."""

from __future__ import annotations

HEADINGS: dict[str, list[str]] = {
    "summary": ["Summary", "Professional Summary", "Profile", "About Me", "Career Summary", "About",
                "Professional Profile"],
    "objective": ["Objective", "Career Objective"],
    "experience": ["Experience", "Work Experience", "Professional Experience", "Employment History",
                   "Relevant Experience", "Career History", "Work History", "Employment"],
    "education": ["Education", "Academic Background", "Education & Training", "Academic Qualifications",
                  "Education and Training"],
    "skills": ["Skills", "Technical Skills", "Core Competencies", "Skills & Tools", "Key Skills",
               "Areas of Expertise", "Technologies", "Skills Summary"],
    "projects": ["Projects", "Selected Projects", "Personal Projects", "Key Projects", "Academic Projects"],
    "certifications": ["Certifications", "Licenses & Certifications", "Certificates",
                       "Professional Certifications", "Licenses and Certifications"],
    "languages": ["Languages", "Language Skills", "Spoken Languages"],
    "awards": ["Awards", "Honors & Awards", "Achievements"],
    "interests": ["Interests", "Hobbies & Interests"],
}

INTERESTS = ["Trail running", "Chess", "Bouldering", "Film photography", "Volunteering at a food bank",
             "Cycling", "Jazz piano", "Baking sourdough", "Open-source maintenance", "Board games",
             "Marathon training", "Urban sketching", "Gardening", "Podcasting"]

ACCENTS = ["#1f3a5f", "#2b5876", "#0f766e", "#7c2d12", "#4c1d95", "#1e40af", "#374151", "#065f46",
           "#9d174d", "#334155", "#0e7490", "#854d0e", "#3f3f46", "#b45309"]

SERIF_FONTS = ['Georgia, "Times New Roman", serif', '"Palatino", "Palatino Linotype", serif',
               '"Iowan Old Style", Georgia, serif', '"Charter", Georgia, serif', '"Baskerville", Georgia, serif',
               '"Times New Roman", Times, serif', '"Hoefler Text", Georgia, serif']
SANS_FONTS = ['"Helvetica Neue", Helvetica, Arial, sans-serif', 'Arial, Helvetica, sans-serif',
              '"Avenir Next", Avenir, "Helvetica Neue", sans-serif', '"Gill Sans", "Gill Sans MT", sans-serif',
              'Verdana, Geneva, sans-serif', '"Trebuchet MS", sans-serif', '"Optima", "Segoe UI", sans-serif',
              '-apple-system, "Segoe UI", Roboto, sans-serif']

DOCX_FONTS = ["Calibri", "Arial", "Garamond", "Cambria", "Georgia", "Times New Roman", "Helvetica",
              "Book Antiqua", "Verdana", "Aptos"]
