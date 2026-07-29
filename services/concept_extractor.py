import json
import logging
import os
import re
from typing import List, Dict, Any

from config import DATABASE_FOLDER, validate_runtime_config
from services.groq_client import generate_response
from services.json_utils import clean_json_response
from services.pdf_reader import extract_text_from_pdf

logger = logging.getLogger(__name__)
CONCEPTS_FILE = os.path.join(DATABASE_FOLDER, "concepts.json")


def _local_concepts(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build usable concepts from headings and page text when AI is unavailable."""
    stop_words = {"the", "and", "for", "with", "from", "that", "this", "are", "was", "into", "your", "page"}
    concepts: List[Dict[str, Any]] = []
    seen = set()

    for page in pages:
        text = page["text"]
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        headings = []
        for line in lines:
            words = re.findall(r"[A-Za-z][A-Za-z0-9-]*", line)
            if 2 <= len(words) <= 10 and len(line) <= 90 and not line.endswith((".", "?", "!", ";")):
                headings.append(" ".join(words).title())
        if not headings:
            headings = [f"Study Material Page {page['page']}"]

        keyword_candidates = re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", text.lower())
        keywords = []
        for word in keyword_candidates:
            if word not in stop_words and word not in keywords:
                keywords.append(word)
            if len(keywords) == 5:
                break
        description = re.sub(r"\s+", " ", text).strip()[:300]

        for heading in headings[:4]:
            normalized = re.sub(r"[^a-z0-9]", "", heading.lower())
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            concepts.append({
                "name": heading,
                "description": description or f"Study content from page {page['page']}.",
                "keywords": keywords,
                "difficulty_level": "medium",
                "page_numbers": [page["page"]],
                "related_concepts": [],
            })
            if len(concepts) >= 20:
                return concepts
    return concepts

def extract_concepts_from_pdf(pdf_path: str) -> List[Dict[str, Any]]:
    """
    Extract key concepts from a PDF file using sequentially batched pages.
    Deduplicates and saves to database/concepts.json.
    """
    try:
        validate_runtime_config("groq")
        ai_available = True
    except ValueError as error:
        logger.warning("AI concept extraction is unavailable: %s", error)
        ai_available = False
    
    # 1. Extract text with page markers
    full_text = extract_text_from_pdf(pdf_path)
    
    # 2. Parse pages
    pages = []
    # Split text into pages based on the --- Page N --- marker
    parts = re.split(r'--- Page (\d+) ---\n', full_text)
    
    if len(parts) > 1:
        # parts[0] might be text before the first page marker (usually empty)
        for i in range(1, len(parts), 2):
            page_num = int(parts[i])
            page_text = parts[i+1].strip() if i+1 < len(parts) else ""
            if page_text:
                pages.append({"page": page_num, "text": page_text})
    else:
        # Fallback if no page markers are found
        pages.append({"page": 1, "text": full_text})
        
    logger.info(f"Extracted {len(pages)} pages from PDF for concept extraction.")
    
    # 3. Batch pages to feed into Groq (around 5 pages per batch)
    batch_size = 5
    batches = [pages[i:i + batch_size] for i in range(0, len(pages), batch_size)]
    
    extracted_concepts_raw = []
    
    for b_idx, batch in enumerate(batches):
        batch_text = ""
        batch_pages = []
        for p in batch:
            batch_text += f"\n\n--- Page {p['page']} ---\n{p['text']}"
            batch_pages.append(p['page'])
            
        logger.info(f"Processing concept extraction for batch {b_idx + 1}/{len(batches)} (Pages {batch_pages})")
        
        prompt = f"""
You are an expert curriculum designer and educational content analyzer.
Your job is to identify all core concepts, topics, or definitions discussed in the provided study material.

Study Material (Pages {batch_pages}):
{batch_text}

Instructions:
1. Extract all key concepts/topics discussed in this text.
2. For each concept, extract:
   - "name": A concise, distinct title (2-4 words, in Title Case, e.g. "Neural Network Backpropagation").
   - "description": A clear 1-2 sentence explanation of the concept based on the text.
   - "keywords": 3-5 important terms or keywords related to this concept.
   - "difficulty_level": Assess difficulty relative to the text content ("easy" for basic definitions, "medium" for applications/processes, "hard" for mathematical formulas or complex analysis).
   - "page_numbers": A JSON array of page numbers where this concept is mentioned in this batch.
   - "related_concepts": A list of names of other concepts mentioned in this text that are connected to this concept.

Return ONLY a valid JSON object. Do not include any markdown styling (like ```json), explanations, or text outside the JSON structure.
Format:
{{
  "concepts": [
    {{
      "name": "Concept Name",
      "description": "Concept description",
      "keywords": ["key1", "key2", "key3"],
      "difficulty_level": "easy",
      "page_numbers": [1, 2],
      "related_concepts": ["Other Concept"]
    }}
  ]
}}
"""
        if not ai_available:
            continue
        try:
            response_text = generate_response(prompt, temperature=0.2)
            result = clean_json_response(response_text)
            
            if isinstance(result, dict) and "concepts" in result:
                extracted_concepts_raw.extend(result["concepts"])
            elif isinstance(result, list):
                extracted_concepts_raw.extend(result)
        except Exception as e:
            logger.error(f"Error extracting concepts in batch {b_idx + 1}: {e}")
            ai_available = False
            continue

    # 4. Consolidate and Deduplicate Concepts
    consolidated = {}
    for item in extracted_concepts_raw:
        if not isinstance(item, dict) or "name" not in item:
            continue
            
        name = item["name"].strip()
        if not name:
            continue
            
        # Clean difficulty level
        diff = item.get("difficulty_level", "medium").lower()
        if diff not in ["easy", "medium", "hard"]:
            diff = "medium"
            
        # Find if we already have a similar concept in our list
        normalized_name = re.sub(r'[^a-zA-Z0-9]', '', name.lower())
        
        # Simple similarity: check if normalized names match
        matched_key = None
        for key in consolidated.keys():
            if key == normalized_name:
                matched_key = key
                break
                
        if matched_key:
            # Merge
            existing = consolidated[matched_key]
            # Merge page numbers
            existing_pages = set(existing.get("page_numbers", []))
            new_pages = item.get("page_numbers", [])
            existing_pages.update(new_pages)
            existing["page_numbers"] = sorted(list(existing_pages))
            
            # Merge keywords
            existing_kw = set(existing.get("keywords", []))
            new_kw = item.get("keywords", [])
            existing_kw.update(new_kw)
            existing["keywords"] = list(existing_kw)[:6]
            
            # Merge related concepts
            existing_rel = set(existing.get("related_concepts", []))
            new_rel = item.get("related_concepts", [])
            existing_rel.update(new_rel)
            existing["related_concepts"] = list(existing_rel)
            
            # Keep the longer description
            if len(item.get("description", "")) > len(existing.get("description", "")):
                existing["description"] = item["description"]
        else:
            # Add new
            consolidated[normalized_name] = {
                "name": name,
                "description": item.get("description", ""),
                "keywords": item.get("keywords", []),
                "difficulty_level": diff,
                "page_numbers": item.get("page_numbers", []),
                "related_concepts": item.get("related_concepts", [])
            }

    final_concepts = list(consolidated.values())
    
    # When AI extraction is unavailable or malformed, retain a useful local result.
    if not final_concepts:
        final_concepts = _local_concepts(pages)
        logger.warning("Using local PDF concept fallback; AI concepts were unavailable.")
    if not final_concepts:
        raise ValueError("Could not identify usable text concepts in the uploaded PDF document.")

    # 5. Save concepts to concepts.json
    os.makedirs(DATABASE_FOLDER, exist_ok=True)
    with open(CONCEPTS_FILE, "w", encoding="utf-8") as f:
        json.dump(final_concepts, f, indent=4)
        
    logger.info(f"Successfully extracted and consolidated {len(final_concepts)} concepts. Saved to concepts.json.")
    return final_concepts

def get_cached_concepts() -> List[Dict[str, Any]]:
    """Retrieve already extracted concepts from database/concepts.json."""
    if not os.path.exists(CONCEPTS_FILE):
        raise FileNotFoundError("Concepts file concepts.json does not exist. Please upload and process a PDF first.")
        
    with open(CONCEPTS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)
