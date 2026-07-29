import logging
import os
import re
import fitz

logger = logging.getLogger(__name__)

def clean_text(text: str) -> str:
    """Remove unnecessary whitespace, formatting noise, and clean up the text."""
    if not text:
        return ""
        
    # Replace multiple spaces with a single space
    text = re.sub(r'[ \t]+', ' ', text)
    
    # Standardize newline characters
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    
    # Remove vertical tabs and other rare whitespaces
    text = re.sub(r'[\x0b\x0c\r]', '', text)
    
    # Remove repetitive page boundaries or typical watermark/header-footer remnants
    # (e.g. lines with just dots or lines with just numbers representing page counts)
    lines = text.split('\n')
    cleaned_lines = []
    
    for line in lines:
        line_stripped = line.strip()
        
        # Skip empty lines
        if not line_stripped:
            cleaned_lines.append("")
            continue
            
        # Skip simple page numbers (e.g., "Page 1 of 10" or "1", "12")
        if re.match(r'^(page\s+\d+(\s+of\s+\d+)?|\d+)$', line_stripped, re.IGNORECASE):
            continue
            
        cleaned_lines.append(line_stripped)
        
    # Reassemble and remove excessive consecutive newlines (limit to max 2)
    cleaned_text = '\n'.join(cleaned_lines)
    cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)
    
    return cleaned_text.strip()

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract text content page-by-page from a PDF file.
    Inserts page number tags: '--- Page N ---' to preserve hierarchy.
    """
    if not pdf_path or not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:
        raise ValueError(f"Unable to open PDF file: {pdf_path}") from exc

    try:
        text_parts = []
        for i, page in enumerate(doc, 1):
            # Try to get text with layout to preserve columns and headings
            page_text = page.get_text("text")
            cleaned_page = clean_text(page_text)
            
            if cleaned_page:
                # Insert clear page boundary indicators
                text_parts.append(f"--- Page {i} ---\n{cleaned_page}")

        full_text = "\n\n".join(text_parts).strip()
        if not full_text:
            raise ValueError("The uploaded PDF does not contain any extractable text.")

        return full_text
    finally:
        doc.close()
