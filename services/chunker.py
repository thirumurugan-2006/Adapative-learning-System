import json
import os
import re
import logging
from typing import List, Dict, Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from config import CHUNK_SIZE, CHUNK_OVERLAP, CHUNKS_PATH
from services.pdf_reader import extract_text_from_pdf

logger = logging.getLogger(__name__)

def split_into_concept_chunks(pdf_path: str, concepts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Split the PDF text into semantic chunks grouped by concept.
    Only chunks from pages where a concept is present are associated with it.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found at {pdf_path}")
        
    # 1. Parse text page-by-page
    full_text = extract_text_from_pdf(pdf_path)
    pages = {}
    parts = re.split(r'--- Page (\d+) ---\n', full_text)
    
    if len(parts) > 1:
        for i in range(1, len(parts), 2):
            page_num = int(parts[i])
            page_text = parts[i+1].strip() if i+1 < len(parts) else ""
            pages[page_num] = page_text
    else:
        pages[1] = full_text

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ".", " ", ""],
    )

    all_concept_chunks = []
    chunk_global_id = 0

    for concept in concepts:
        concept_name = concept["name"]
        page_numbers = concept.get("page_numbers", [])
        
        # Combine text from relevant pages
        concept_text = ""
        for p_num in page_numbers:
            if p_num in pages:
                concept_text += f"\n\n[Page {p_num}]\n" + pages[p_num]
                
        # If no page match, fallback to the entire document text
        if not concept_text.strip():
            logger.warning(f"No pages found for concept '{concept_name}'. Falling back to full text.")
            concept_text = full_text

        # Split into character chunks
        chunks = splitter.split_text(concept_text)
        
        # Add metadata
        for chunk in chunks:
            if not chunk.strip():
                continue
            all_concept_chunks.append({
                "id": chunk_global_id,
                "concept": concept_name,
                "content": chunk.strip(),
                "length": len(chunk),
                "page_numbers": page_numbers
            })
            chunk_global_id += 1

    # Save chunks to file (stored as JSON despite the .pkl extension in config)
    os.makedirs(os.path.dirname(CHUNKS_PATH), exist_ok=True)
    with open(CHUNKS_PATH, "w", encoding="utf-8") as f:
        json.dump(all_concept_chunks, f, indent=2, ensure_ascii=False)

    logger.info(f"Generated {len(all_concept_chunks)} concept-wise semantic chunks. Saved to {CHUNKS_PATH}.")
    return all_concept_chunks
