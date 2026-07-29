"""Adaptive Learning System API and terminal PDF-processing pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import shutil
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from config import API_DESCRIPTION, API_TITLE, API_VERSION, QUESTIONS_FILE, UPLOAD_FOLDER
from routes.assessment import router as assessment_router
from routes.concepts import router as concepts_router
from routes.submit import router as submit_router
from routes.tutor import router as tutor_router
from routes.upload import router as upload_router
from services.chunker import split_into_concept_chunks
from services.concept_extractor import extract_concepts_from_pdf
from services.embedding import generate_embeddings
from services.evaluator import evaluate_student_answers
from services.question_generator import generate_questions
from services.vector_store import VectorStore


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title=API_TITLE, version=API_VERSION, description=API_DESCRIPTION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8080", "http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(upload_router)
app.include_router(assessment_router)
app.include_router(submit_router)
app.include_router(tutor_router)
app.include_router(concepts_router)
app.mount("/app", StaticFiles(directory="static", html=True), name="frontend")


@app.get("/", tags=["Home"])
def api_home():
    """Open the student-facing frontend by default."""
    return RedirectResponse(url="/app/", status_code=307)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "api": API_TITLE, "version": API_VERSION}


def _latest_pdf() -> Path:
    uploads = Path(UPLOAD_FOLDER)
    pdfs = list(uploads.glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"No PDF found in {uploads}. Add a PDF there or pass --pdf <path>.")
    return max(pdfs, key=lambda file: file.stat().st_mtime)


def _store_pdf(pdf_path: Path) -> Path:
    if not pdf_path.is_file() or pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"PDF file not found or invalid: {pdf_path}")
    destination = Path(UPLOAD_FOLDER) / pdf_path.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.resolve() != destination.resolve():
        shutil.copy2(pdf_path, destination)
    return destination


def run_learning_pipeline(pdf_path: str | None = None) -> dict[str, int | str]:
    """Run the complete PDF-to-assessment flow and save every generated artifact."""
    source = _store_pdf(Path(pdf_path).expanduser()) if pdf_path else _latest_pdf()
    print(f"\nProcessing: {source.name}")

    # New material must never reuse questions from an earlier document.
    if Path(QUESTIONS_FILE).exists():
        Path(QUESTIONS_FILE).unlink()

    print("1/5 Extracting concepts...")
    concepts = extract_concepts_from_pdf(str(source))
    print(f"    Saved {len(concepts)} concepts to database/concepts.json")

    print("2/5 Creating concept-based chunks...")
    chunks = split_into_concept_chunks(str(source), concepts)
    if not chunks:
        raise ValueError("No chunks were created from the PDF.")
    print(f"    Saved {len(chunks)} chunks to vector_db/chunks.pkl")

    print("3/5 Generating embeddings and FAISS index...")
    embeddings = generate_embeddings([chunk["content"] for chunk in chunks])
    vector_store = VectorStore()
    vector_store.create_index(embeddings, chunks)
    vector_store.save_index()
    print("    Saved FAISS index to vector_db/faiss_index.index")

    print("4/5 Generating one assessment question per concept...")
    questions = generate_questions()
    print(f"    Saved {len(questions)} questions to database/questions.json")

    print("5/5 Complete. Use --assessment to take the generated assessment in this terminal.")
    return {"pdf": source.name, "concepts": len(concepts), "chunks": len(chunks), "questions": len(questions)}


def take_assessment() -> None:
    """Run the saved concept assessment interactively in the terminal."""
    questions_path = Path(QUESTIONS_FILE)
    if not questions_path.exists():
        raise FileNotFoundError("No assessment exists. Process a PDF first with: python app.py --pdf <file.pdf>")

    with questions_path.open(encoding="utf-8") as handle:
        questions = json.load(handle)
    if not questions:
        raise ValueError("The saved assessment is empty. Process the PDF again.")

    print(f"\nAssessment: {len(questions)} questions\n")
    answers: list[str] = []
    for number, question in enumerate(questions, start=1):
        print(f"{number}. {question['question']}")
        if question.get("options"):
            for option in question["options"]:
                print(f"   - {option}")
        answers.append(input("Your answer: ").strip())
        print()

    result = evaluate_student_answers(questions, answers, "terminal_assessment.pdf")
    print("Assessment complete")
    print(f"Score: {result['overall_score']}%")
    print(f"Accuracy: {result['accuracy_percentage']}%")
    print(f"Correct: {result['correct_answers']}/{result['total_questions']}")
    if result["weak_concepts"]:
        print("Review: " + ", ".join(result["weak_concepts"]))


def main() -> None:
    parser = argparse.ArgumentParser(description="Process a PDF through the adaptive learning pipeline.")
    parser.add_argument("--pdf", help="Path to a PDF. It will be copied into uploads/ before processing.")
    parser.add_argument("--serve", action="store_true", help="Run the FastAPI server instead of the terminal pipeline.")
    parser.add_argument("--assessment", action="store_true", help="Take the saved assessment interactively in the terminal.")
    args = parser.parse_args()

    if args.serve:
        import uvicorn
        uvicorn.run("app:app", host="127.0.0.1", port=8002, reload=False)
        return

    try:
        if args.pdf or not args.assessment:
            run_learning_pipeline(args.pdf)
        if args.assessment:
            take_assessment()
    except Exception as error:
        logger.error("Pipeline failed: %s", error)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
