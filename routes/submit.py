import json
import logging
import os
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from config import QUESTIONS_FILE, REASSESSMENT_QUESTIONS_FILE, validate_runtime_config
from services.evaluator import evaluate_student_answers
from services.data_store import get_latest_assessment, get_learning_progress

router = APIRouter(prefix="", tags=["Submit & Analytics"])
logger = logging.getLogger(__name__)

class SubmitRequest(BaseModel):
    answers: List[str]

def get_latest_pdf_name() -> str:
    """Find the most recently uploaded PDF file name."""
    from config import UPLOAD_FOLDER
    if not os.path.exists(UPLOAD_FOLDER):
        return "Learning Material.pdf"
    files = [f for f in os.listdir(UPLOAD_FOLDER) if f.lower().endswith(".pdf")]
    if not files:
        return "Learning Material.pdf"
    paths = [os.path.join(UPLOAD_FOLDER, f) for f in files]
    latest_path = max(paths, key=os.path.getmtime)
    return os.path.basename(latest_path)

@router.post("/submit")
def submit_answers(request: SubmitRequest, phase: str = "first") -> Dict[str, Any]:
    """Evaluate student answers and return a structured assessment result."""
    validate_runtime_config("groq")

    try:
        if phase not in {"first", "second"}:
            raise ValueError("phase must be 'first' or 'second'.")
        question_file = REASSESSMENT_QUESTIONS_FILE if phase == "second" else QUESTIONS_FILE
        if not os.path.exists(question_file):
            raise FileNotFoundError("Questions file not found. Generate assessment questions first.")

        with open(question_file, "r", encoding="utf-8") as handle:
            questions = json.load(handle)

        if not isinstance(questions, list):
            raise ValueError("Questions payload is invalid.")

        if len(request.answers) != len(questions):
            raise ValueError(f"The number of answers ({len(request.answers)}) does not match the number of questions ({len(questions)}).")

        filename = get_latest_pdf_name()
        evaluation_result = evaluate_student_answers(questions, request.answers, filename)

        return {
            "status": "success",
            "message": "Answers evaluated successfully and stored.",
            **evaluation_result,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to evaluate answers")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/analytics")
def get_analytics() -> Dict[str, Any]:
    """Retrieve learning dashboard analytics and historical progress."""
    try:
        latest = get_latest_assessment()
        progress = get_learning_progress()
        
        if not latest:
            return {
                "status": "success",
                "message": "No assessments taken yet.",
                "data": {
                    "overall_score": 0.0,
                    "accuracy_percentage": 0.0,
                    "total_questions": 0,
                    "correct_answers": 0,
                    "incorrect_answers": 0,
                    "partial_answers": 0,
                    "strong_concepts": [],
                    "weak_concepts": [],
                    "difficulty_analysis": {
                        "easy": {"total": 0, "correct": 0, "average_score": 0.0},
                        "medium": {"total": 0, "correct": 0, "average_score": 0.0},
                        "hard": {"total": 0, "correct": 0, "average_score": 0.0}
                    },
                    "learning_progress": []
                }
            }
            
        # Parse scores
        strong_concepts = []
        weak_concepts = []
        correct_count = 0
        incorrect_count = 0
        partial_count = 0
        
        difficulty_stats = {
            "easy": {"total": 0, "correct": 0, "marks_sum": 0.0},
            "medium": {"total": 0, "correct": 0, "marks_sum": 0.0},
            "hard": {"total": 0, "correct": 0, "marks_sum": 0.0}
        }
        
        for sc in latest["concept_scores"]:
            concept_name = sc["concept_name"]
            status = sc["status"]
            marks = sc["marks"]
            diff = sc.get("difficulty", "medium").lower()
            if diff not in difficulty_stats:
                diff = "medium"
                
            # Classify strong/weak
            if marks >= 7.0:
                strong_concepts.append(concept_name)
            else:
                weak_concepts.append(concept_name)
                
            # Counts
            if status == "Correct":
                correct_count += 1
            elif status == "Partial":
                partial_count += 1
            else:
                incorrect_count += 1
                
            # Difficulty stats
            difficulty_stats[diff]["total"] += 1
            difficulty_stats[diff]["marks_sum"] += marks
            if status == "Correct":
                difficulty_stats[diff]["correct"] += 1
                
        # Format difficulty analysis
        difficulty_analysis = {}
        for diff, stats in difficulty_stats.items():
            tot = stats["total"]
            difficulty_analysis[diff] = {
                "total": tot,
                "correct": stats["correct"],
                "average_score": round((stats["marks_sum"] / (tot * 10.0)) * 100.0, 1) if tot > 0 else 0.0
            }
            
        # Format history
        history_list = []
        for p in progress:
            history_list.append({
                "date": p["date_taken"],
                "score": p["overall_score"],
                "accuracy": p["accuracy_percentage"],
                "filename": p["filename"]
            })
            
        return {
            "status": "success",
            "message": "Analytics retrieved successfully.",
            "data": {
                "overall_score": latest["overall_score"],
                "accuracy_percentage": latest["accuracy_percentage"],
                "total_questions": len(latest["concept_scores"]),
                "correct_answers": correct_count,
                "incorrect_answers": incorrect_count,
                "partial_answers": partial_count,
                "strong_concepts": strong_concepts,
                "weak_concepts": weak_concepts,
                "difficulty_analysis": difficulty_analysis,
                "learning_progress": history_list
            }
        }
    except Exception as exc:
        logger.exception("Failed to fetch analytics")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
