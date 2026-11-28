import html
import unicodedata
import re
from typing import List


def _html_table_to_markdown(match: re.Match) -> str:
    """Convert an HTML <table>...</table> block from LlamaCloud into a clean GFM Markdown table."""
    table_html = match.group(0)
    # Strip false <sub>/<sup> tags inserted by PDF OCR around Vietnamese diacritics
    table_html = re.sub(r'</?(?:sub|sup|span|font|b|i|u|strong|em)\b[^>]*>', '', table_html, flags=re.IGNORECASE)
    # Replace <br> inside cells with spaces
    table_html = re.sub(r'<br\s*/?>', ' ', table_html, flags=re.IGNORECASE)

    row_matches = re.findall(r'<tr\b[^>]*>([\s\S]*?)</tr>', table_html, flags=re.IGNORECASE)
    if not row_matches:
        return table_html

    parsed_rows: List[List[str]] = []
    for row_html in row_matches:
        cells = re.findall(r'<t[hd]\b[^>]*>([\s\S]*?)</t[hd]>', row_html, flags=re.IGNORECASE)
        if not cells:
            continue
        cleaned_cells = []
        for cell in cells:
            # Strip remaining HTML tags inside cell
            c_text = re.sub(r'<[^>]+>', ' ', cell)
            c_text = html.unescape(c_text)
            c_text = re.sub(r'\s+', ' ', c_text).strip()
            c_text = c_text.replace('|', '\\|')
            cleaned_cells.append(c_text)
        parsed_rows.append(cleaned_cells)

    if not parsed_rows:
        return ""

    max_cols = max(len(r) for r in parsed_rows)
    if max_cols == 0:
        return ""

    # Pad rows to uniform column count
    norm_rows = [r + [""] * (max_cols - len(r)) for r in parsed_rows]
    header = norm_rows[0]
    separator = ["---"] * max_cols
    md_lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    for r in norm_rows[1:]:
        md_lines.append("| " + " | ".join(r) + " |")

    return "\n\n" + "\n".join(md_lines) + "\n\n"


class VietnameseTextNormalizer:
    """Normalizes Vietnamese text and HTML table/subscript artifacts from extracted documents."""
    
    @staticmethod
    def normalize(text: str) -> str:
        if not text:
            return ""
            
        # 1. Unicode Normalization (NFC)
        # Prevents issues where "đ" is represented as "d" + combining diacritic
        text = unicodedata.normalize("NFC", text)
        
        # 2. Clean false <sub> / <sup> tags splitting Vietnamese syllables (e.g. "<sub>Loại ch</sub>ố<sub>i</sub>" -> "Loại chồi")
        text = re.sub(r'</?(?:sub|sup)\b[^>]*>', '', text, flags=re.IGNORECASE)

        # 3. Convert raw HTML <table>...</table> blocks emitted by LlamaCloud v2 into standard Markdown tables
        if "<table" in text.lower():
            text = re.sub(r'<table\b[^>]*>[\s\S]*?</table>', _html_table_to_markdown, text, flags=re.IGNORECASE)

        # 4. Basic Whitespace cleanup
        # Replace non-breaking spaces
        text = text.replace("\xa0", " ")
        text = text.replace("\u200b", "") # zero-width space
        
        # 3. PDF Artifacts (broken hyphenation at line breaks)
        # e.g., "nông-\nnghiệp" -> "nông nghiệp"
        # Only do this if it's followed by a lowercase letter to avoid messing up structural hyphens
        text = re.sub(r'(\w+)-\n(\w+)', r'\1 \2', text)
        
        # 4. Remove excessive empty lines (more than 2 -> exactly 2)
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # 5. Fix broken line wrapping within a paragraph.
        # If a line ends with a lower case letter and the next line starts with a lower case letter,
        # it's highly likely a broken paragraph.
        # But we must be careful not to break tables or lists.
        # For this specific implementation, we will trust the caller's structure or do a very conservative merge.
        # A conservative merge: 
        # text = re.sub(r'(?<=[a-zđáàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ])\n(?=[a-zđáàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ])', ' ', text)
        
        # We will keep it safe: just trim leading/trailing spaces on each line
        lines = [line.strip() for line in text.split('\n')]
        
        # Rejoin
        text = '\n'.join(lines)
        
        # Trim overall
        return text.strip()
