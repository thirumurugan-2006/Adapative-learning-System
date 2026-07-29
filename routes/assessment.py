import json
import logging
import os
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException

from config import QUESTIONS_FILE, REASSESSMENT_QUESTIONS_FILE
from services.question_generator import generate_questions
from services.data_store import get_all_weak_topics

router = APIRouter(prefix="", tags=["Assessment"])
logger = logging.getLogger(__name__)

@router.get("/assessment")
def get_assessment(phase: str = "first") -> Dict[str, Any]:
    """Return saved assessment questions or generate them once if missing."""
    try:
        question_file = REASSESSMENT_QUESTIONS_FILE if phase == "second" else QUESTIONS_FILE
        if phase not in {"first", "second"}:
            raise ValueError("phase must be 'first' or 'second'.")
        if not os.path.exists(question_file):
            if phase == "second":
                raise FileNotFoundError("No second assessment exists. Generate it after reviewing weak topics.")
            logger.info("Questions file not found. Generating questions...")
            questions = generate_questions()
        else:
            logger.info("Loading existing questions from disk.")
            with open(question_file, "r", encoding="utf-8") as handle:
                questions = json.load(handle)

        return {
            "status": "success",
            "message": "Assessment questions retrieved successfully.",
            "total_questions": len(questions),
            "questions": questions,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail="Questions file is corrupted.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/assessment/weak-topics")
def create_weak_topic_assessment() -> Dict[str, Any]:
    """Create the second assessment using only currently weak, studied topics."""
    try:
        weak_topics = get_all_weak_topics(include_completed=True)
        names = [topic["concept_name"] for topic in weak_topics]
        if not names:
            raise ValueError("No weak topics are available. Complete the first assessment first.")
        questions = generate_questions(names, output_file=REASSESSMENT_QUESTIONS_FILE)
        return {"status": "success", "message": "Second assessment generated for weak topics.", "total_questions": len(questions), "questions": questions}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to generate weak-topic assessment")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to retrieve assessment questions")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/assessment/regenerate")
def regenerate_assessment() -> Dict[str, Any]:
    """Delete the existing questions file and generate a fresh assessment."""
    try:
        if os.path.exists(QUESTIONS_FILE):
            os.remove(QUESTIONS_FILE)

        questions = generate_questions()
        return {
            "status": "success",
            "message": "Assessment regenerated successfully.",
            "total_questions": len(questions),
            "questions": questions,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to regenerate assessment questions")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
