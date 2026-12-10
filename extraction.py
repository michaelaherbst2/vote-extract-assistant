
import fitz
import pytesseract
from PIL import Image
import io


def render_pdf(pdf_bytes, page_number=0, zoom=2):
    with fitz.open(
        stream=pdf_bytes,
        filetype="pdf"
    ) as document:

        page = document[page_number]

        pixmap = page.get_pixmap(
            matrix=fitz.Matrix(zoom, zoom)
        )

        return pixmap.tobytes("png")


def get_page_count(pdf_bytes):
    with fitz.open(
        stream=pdf_bytes,
        filetype="pdf"
    ) as document:

        return len(document)


def extract_document(pdf_bytes, use_ocr=True):
    extracted_pages = []

    with fitz.open(
        stream=pdf_bytes,
        filetype="pdf"
    ) as document:

        for index, page in enumerate(document):

            native_text = page.get_text().strip()
            ocr_text = ""

            if use_ocr:
                try:
                    pixmap = page.get_pixmap(
                        matrix=fitz.Matrix(3, 3)
                    )

                    image = Image.open(
                        io.BytesIO(
                            pixmap.tobytes("png")
                        )
                    )

                    ocr_text = pytesseract.image_to_string(
                        image,
                        config="--psm 11"
                    )

                except pytesseract.TesseractNotFoundError:
                    ocr_text = (
                        "OCR unavailable: "
                        "Tesseract is not installed."
                    )

            extracted_pages.append(
                f"--- PAGE {index + 1} ---\n\n"
                f"PDF TEXT:\n{native_text}\n\n"
                f"OCR TEXT:\n{ocr_text}"
            )

    return "\n\n".join(extracted_pages)


import re


def structure_results(extracted_text):

    results = []
    current_race = None
    current_page = 1
    municipality = None
    reading_native_text = False

    race_pattern = re.compile(
        r"^(UNITED STATES SENATOR|"
        r"U\.S\. SENATE|"
        r"REPRESENTATIVE TO CONGRESS|"
        r"U\.S\. HOUSE|"
        r"GOVERNOR|"
        r"STATE SENATOR|"
        r"STATE SENATE|"
        r"STATE REPRESENTATIVE|"
        r"STATE HOUSE|"
        r"REPRESENTATIVE TO THE LEGISLATURE|"
        r"COUNTY TREASURER|"
        r"COUNTY COMMISSIONER|"
        r"REGISTER OF DEEDS|"
        r"REGISTER OF PROBATE|"
        r"JUDGE OF PROBATE|"
        r"DISTRICT ATTORNEY|"
        r"COUNTY SHERIFF|"
        r"SHERIFF|"
        r"REFERENDUM)\b",
        re.IGNORECASE
    )

    for raw_line in extracted_text.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        page_match = re.match(
            r"--- PAGE (\d+) ---",
            line
        )

        if page_match:
            current_page = int(page_match.group(1))
            current_race = None
            municipality = None
            reading_native_text = False
            continue

        if line == "PDF TEXT:":
            reading_native_text = True
            continue

        if line == "OCR TEXT:":
            reading_native_text = False
            continue

        # Avoid duplicating native PDF text
        # with a second OCR reading.
        if not reading_native_text:
            continue

        if line.upper().startswith("MUNICIPALITY:"):
            municipality = line.split(":", 1)[1].strip()
            current_race = None
            continue

        if race_pattern.match(line):
            current_race = line
            continue

        match = re.match(
            r"^(\d[\d,]*)\s+(.+)$",
            line
        )

        if match and current_race:

            votes = int(
                match.group(1).replace(",", "")
            )

            candidate = match.group(2).strip()

            if not re.search(r"[A-Za-z]", candidate):
                continue

            results.append({
                "Page": current_page,
                "Municipality": municipality or "Unknown",
                "Race": current_race,
                "Candidate": candidate,
                "Votes": votes,
                "Category": (
                    "Blank"
                    if candidate.upper() == "BLANK"
                    else "Candidate"
                )
            })

        elif re.match(r"^[A-Z][A-Z\s]{4,}$", line):
            # Do not carry an earlier race across
            # an unrecognized section heading.
            current_race = None

    return results

import pymupdf


def detect_document_type(pdf_bytes):

    pages = []

    with pymupdf.open(
        stream=pdf_bytes,
        filetype="pdf"
    ) as document:

        for index, page in enumerate(document):

            text = page.get_text().strip()
            has_images = bool(page.get_images())

            if len(text) < 100 or has_images:
                method = "local_ai"
            else:
                method = "digital_pdf"

            pages.append({
                "page": index + 1,
                "method": method
            })

    return pages