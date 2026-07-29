import json
import logging
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from config import validate_runtime_config
from services.data_store import (
    get_all_weak_topics,
    get_weak_topic,
    mark_weak_topic_completed,
    get_latest_assessment,
    save_concept_score,
    save_weak_topic
)
from services.tutor import (
    generate_weak_topic_details,
    generate_new_practice_question,
    generate_study_recommendations,
    get_concept_metadata
)
from services.pdf_generator import generate_student_report_pdf
from services.evaluator import generate_response # to generate final motivation
from services.json_utils import clean_json_response

router = APIRouter(prefix="", tags=["Tutor & Weak Topics"])
logger = logging.getLogger(__name__)

class TutorRequest(BaseModel):
    weak_topics: List[str]

class ReattemptRequest(BaseModel):
    answer: str
    question_text: str
    correct_answer: str

@router.get("/weak-topics")
def get_weak_topics_endpoint() -> Dict[str, Any]:
    """Return all weak concepts with explanations and improvement suggestions."""
    try:
        # Load from SQLite
        weak_topics = get_all_weak_topics(include_completed=False)
        
        # Ensure details are generated for each
        processed = []
        for wt in weak_topics:
            concept_name = wt["concept_name"]
            # If notes or checklists are missing, generate them
            if not wt.get("notes") or not wt.get("common_mistakes"):
                details = generate_weak_topic_details(concept_name)
            else:
                # Parse JSON fields stored in SQLite
                def safe_parse(f):
                    if not f: return []
                    try: return json.loads(f)
                    except: return [f]
                    
                details = {
                    "concept_name": wt["concept_name"],
                    "weakness_score": wt["weakness_score"],
                    "confidence_score": wt["confidence_score"],
                    "reason": wt["reason"],
                    "common_mistakes": safe_parse(wt["common_mistakes"]),
                    "missing_prerequisites": safe_parse(wt["missing_prerequisites"]),
                    "important_keywords": safe_parse(wt["important_keywords"]),
                    "important_formulas": safe_parse(wt["important_formulas"]),
                    "real_world_examples": safe_parse(wt["real_world_examples"]),
                    "revision_checklist": safe_parse(wt["revision_checklist"]),
                    "estimated_study_time": wt["estimated_study_time"],
                }
            processed.append(details)
            
        return {
            "status": "success",
            "message": "Weak topics retrieved successfully.",
            "total_weak_topics": len(processed),
            "weak_topics": processed
        }
    except Exception as exc:
        logger.exception("Failed to retrieve weak topics")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/weak-topic/{concept_name}")
def get_weak_topic_detail(concept_name: str) -> Dict[str, Any]:
    """Return detailed notes, examples, revision checklist, and practice questions for a selected weak concept."""
    try:
        details = generate_weak_topic_details(concept_name)
        return {
            "status": "success",
            "message": f"Details for weak concept '{concept_name}' retrieved.",
            "data": details
        }
    except Exception as exc:
        logger.exception(f"Failed to retrieve weak topic '{concept_name}' details")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/weak-topic/{concept_name}/complete")
def complete_weak_topic(concept_name: str) -> Dict[str, Any]:
    """Mark a weak topic as completed after studying."""
    try:
        mark_weak_topic_completed(concept_name)
        return {
            "status": "success",
            "message": f"Topic '{concept_name}' marked as completed. Well done! 🎓"
        }
    except Exception as exc:
        logger.exception(f"Failed to mark topic '{concept_name}' as completed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/weak-topic/{concept_name}/reattempt")
def reattempt_concept_question(concept_name: str, request: ReattemptRequest) -> Dict[str, Any]:
    """
    Reattempt the assessment for only that concept.
    Evaluates the student's answer and updates learning progress.
    """
    student_ans = request.answer.strip()
    correct_ans = request.correct_answer.strip()
    
    # 1. Quick programmatic check for short MCQs/TF
    is_correct = False
    marks = 0.0
    confidence = 0.0
    status = "Incorrect"
    explanation = f"Correct answer is: {correct_ans}."
    
    # Simple check if answer is A/B/C/D or True/False
    if student_ans.lower() == correct_ans.lower():
        is_correct = True
        marks = 10.0
        confidence = 100.0
        status = "Correct"
        explanation = "Correct! Re-attempt successful."
        
    if not is_correct and len(student_ans) > 10:
        # Subjective evaluation
        prompt = f"""
You are an AI Tutor grading a re-attempt answer for: "{concept_name}".
Question: {request.question_text}
Reference Answer: {correct_ans}
Student's Answer: {student_ans}

Grade the student's answer. Return ONLY JSON:
{{
  "status": "Correct / Incorrect / Partial",
  "marks": 9.0,
  "confidence_score": 90.0,
  "explanation": "Detailed feedback..."
}}
"""
        try:
            res_text = generate_response(prompt, temperature=0.2)
            res_data = clean_json_response(res_text)
            status = res_data.get("status", "Incorrect")
            marks = float(res_data.get("marks", 0.0))
            confidence = float(res_data.get("confidence_score", 0.0))
            explanation = res_data.get("explanation", explanation)
        except Exception as e:
            logger.error(f"Error grading reattempt: {e}")
            
    # 2. Save result and update database
    # Fetch latest assessment to tie the reattempt to
    latest = get_latest_assessment()
    if latest:
        save_concept_score(
            latest["id"],
            concept_name,
            status,
            marks,
            confidence,
            student_ans,
            correct_ans,
            explanation
        )
        
    # If student scores >= 7.0/10, remove or mark as completed in weak_topics!
    if marks >= 7.0:
        mark_weak_topic_completed(concept_name)
        removed_from_weak = True
    else:
        removed_from_weak = False
        # Update scores in weak_topics table
        save_weak_topic(
            concept_name,
            weakness_score=10.0 - marks,
            confidence_score=confidence,
            details={
                "reason": f"Re-attempt scored {marks}/10. Explanation: {explanation}"
            }
        )
        
    return {
        "status": "success",
        "message": "Re-attempt evaluated successfully.",
        "eval_status": status,
        "marks": marks,
        "confidence_score": confidence,
        "explanation": explanation,
        "topic_completed": removed_from_weak
    }

@router.post("/practice/{concept_name}")
def generate_practice_endpoint(concept_name: str) -> Dict[str, Any]:
    """Generate a new practice question for the selected weak concept."""
    try:
        question = generate_new_practice_question(concept_name)
        return {
            "status": "success",
            "message": f"Practice question for '{concept_name}' generated.",
            "practice_question": question
        }
    except Exception as exc:
        logger.exception(f"Failed to generate practice question for '{concept_name}'")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/tutor")
def tutor(request: TutorRequest) -> Dict[str, Any]:
    """Generate personalized AI notes for the selected weak concepts."""
    try:
        if not request.weak_topics:
            raise ValueError("At least one weak topic is required.")

        all_notes = []
        for topic in request.weak_topics:
            details = generate_weak_topic_details(topic)
            notes_obj = details.get("notes", {})
            
            # Format notes in markdown for visual presentation
            formatted = f"""## 📚 Concept: {topic}
### {notes_obj.get('title', 'Overview')}
* **Beginner-Friendly Explanation:** {notes_obj.get('beginner_explanation', '')}
* **Detailed Breakdown:** {notes_obj.get('detailed_explanation', '')}
* **Key Takeaway Points:**
"""
            for pt in notes_obj.get('key_points', []):
                formatted += f"  - {pt}\n"
                
            formatted += f"\n💡 **Memory Trick:** {notes_obj.get('memory_tricks', '')}\n"
            
            formatted += "\n### 🤝 Revision Checklist\n"
            for item in details.get("revision_checklist", []):
                formatted += f"- [ ] {item}\n"
                
            all_notes.append(formatted)

        return {
            "status": "success",
            "message": "Personalized study notes generated successfully.",
            "personalized_notes": "\n\n---\n\n".join(all_notes),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to generate study notes")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/report")
def download_pdf_report(student_name: str = Query("Default Student")) -> FileResponse:
    """Generate and return a professional multi-page PDF performance report."""
    try:
        latest = get_latest_assessment()
        if not latest:
            raise HTTPException(status_code=404, detail="No assessments taken yet. Complete an assessment first.")

        # Calculate scores
        strong_concepts = []
        weak_concepts = []
        correct_count = 0
        incorrect_count = 0
        partial_count = 0
        
        for sc in latest["concept_scores"]:
            concept_name = sc["concept_name"]
            status = sc["status"]
            marks = sc["marks"]
            
            if marks >= 7.0:
                strong_concepts.append(concept_name)
            else:
                weak_concepts.append(concept_name)
                
            if status == "Correct":
                correct_count += 1
            elif status == "Partial":
                partial_count += 1
            else:
                incorrect_count += 1

        # Fetch detailed notes for weak concepts
        weak_topics_details = []
        for wc in weak_concepts:
            details = generate_weak_topic_details(wc)
            weak_topics_details.append(details)

        # Recommendations
        recommendations = generate_study_recommendations(weak_concepts)

        # Generate a personalized motivational message using Groq
        prompt = f"""
You are an encouraging AI Coach.
The student "{student_name}" just completed an assessment on "{latest['filename']}".
Overall Score: {latest['overall_score']}%
Accuracy: {latest['accuracy_percentage']}%
Weak Concepts: {', '.join(weak_concepts) if weak_concepts else "None! Perfect score!"}

Generate a short, inspiring motivational sign-off message (3-4 sentences) congratulating them, highlighting their strengths, and urging them to study their weak areas.
Do not put quotes around it or wrap in JSON. Return the raw text directly.
"""
        try:
            motivation = generate_response(prompt, temperature=0.7)
        except Exception:
            motivation = f"Great work, {student_name}! You've scored {latest['overall_score']}% on your assessment. Reviewing your weak areas will pave the way for true mastery. Keep pushing boundaries!"

        # Generate PDF
        pdf_path = generate_student_report_pdf(
            student_name=student_name,
            assessment_date=latest["date_taken"][:10],
            filename=latest["filename"],
            overall_score=latest["overall_score"],
            accuracy_percentage=latest["accuracy_percentage"],
            total_questions=len(latest["concept_scores"]),
            correct_answers=correct_count,
            incorrect_answers=incorrect_count,
            partial_answers=partial_count,
            strong_concepts=strong_concepts,
            weak_concepts=weak_concepts,
            weak_topics_details=weak_topics_details,
            study_recommendations=recommendations,
            final_motivation_message=motivation,
            pdf_filename=f"student_report_{latest['id']}.pdf"
        )

        return FileResponse(
            path=pdf_path,
            filename=f"{student_name.replace(' ', '_')}_Personalized_Learning_Report.pdf",
            media_type="application/pdf"
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to generate and download PDF report")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
