import os
import logging
from typing import Any, Dict
from fastapi import APIRouter, File, HTTPException, UploadFile

from config import ALLOWED_EXTENSIONS, MAX_FILE_SIZE, QUESTIONS_FILE, REASSESSMENT_QUESTIONS_FILE, UPLOAD_FOLDER
from services.chunker import split_into_concept_chunks
from services.embedding import generate_embeddings
from services.question_generator import generate_questions
from services.pdf_reader import extract_text_from_pdf
from services.concept_extractor import extract_concepts_from_pdf
from services.vector_store import VectorStore

router = APIRouter(prefix="", tags=["Upload"])
logger = logging.getLogger(__name__)

@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Validate, store, extract concepts, chunk, embed, and index an uploaded PDF document."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file name provided.")

    if not file.filename.lower().endswith(tuple(ALLOWED_EXTENSIONS)):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the 20MB limit.")
    if not contents.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid PDF.")

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    file_path = os.path.join(UPLOAD_FOLDER, file.filename)
    with open(file_path, "wb") as handle:
        handle.write(contents)

    logger.info(f"Saved uploaded PDF: {file.filename}")

    # A new document requires a fresh assessment; never reuse old questions.
    if os.path.exists(QUESTIONS_FILE):
        os.remove(QUESTIONS_FILE)
    if os.path.exists(REASSESSMENT_QUESTIONS_FILE):
        os.remove(REASSESSMENT_QUESTIONS_FILE)

    # 1. Concept Extraction
    try:
        concepts = extract_concepts_from_pdf(file_path)
    except Exception as exc:
        logger.exception("Failed during concept extraction")
        raise HTTPException(status_code=500, detail=f"Failed to extract concepts from PDF: {exc}") from exc

    # 2. Concept-wise Chunking
    try:
        chunks = split_into_concept_chunks(file_path, concepts)
    except Exception as exc:
        logger.exception("Failed during text chunking")
        raise HTTPException(status_code=500, detail=f"Failed to split text into semantic chunks: {exc}") from exc

    # 3. Embedding Generation
    try:
        chunk_texts = [c["content"] for c in chunks]
        embeddings = generate_embeddings(chunk_texts)
    except Exception as exc:
        logger.exception("Failed during embedding generation")
        raise HTTPException(status_code=500, detail=f"Failed to generate embeddings: {exc}") from exc

    # 4. FAISS Index building
    try:
        vector_store = VectorStore()
        vector_store.create_index(embeddings, chunks)
        vector_store.save_index()
    except Exception as exc:
        logger.exception("Failed to build FAISS index")
        raise HTTPException(status_code=500, detail=f"Failed to build FAISS index: {exc}") from exc

    # 5. Generate a fresh, one-question-per-concept assessment for this PDF.
    try:
        questions = generate_questions()
    except Exception as exc:
        logger.exception("Failed to generate assessment questions")
        raise HTTPException(status_code=500, detail=f"Failed to generate assessment: {exc}") from exc

    # Store uploaded filename in temporary state or DB session metadata
    # (Streamlit can retrieve this from `/analytics` or `/concepts` details)
    return {
        "status": "success",
        "message": "PDF uploaded, analyzed, and indexed successfully.",
        "filename": file.filename,
        "concept_count": len(concepts),
        "chunk_count": len(chunks),
        "question_count": len(questions),
    }
