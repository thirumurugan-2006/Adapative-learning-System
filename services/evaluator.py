import json
import logging
import re
from typing import Any, Dict, List

from config import validate_runtime_config
from services.groq_client import generate_response
from services.json_utils import clean_json_response
from services.data_store import (
    get_default_student_id,
    add_assessment,
    save_concept_score,
    save_weak_topic,
    write_progress_snapshot,
)

logger = logging.getLogger(__name__)


def _local_subjective_grade(student_answer: str, correct_answer: str) -> tuple[str, float, float, str]:
    """Provide a transparent offline grade when the AI grader is unavailable."""
    student_words = {word.lower() for word in student_answer.split() if len(word) > 2}
    reference_words = {word.lower() for word in correct_answer.split() if len(word) > 2}
    if not student_words:
        return "Incorrect", 0.0, 100.0, f"No answer was provided. Reference answer: {correct_answer}"
    overlap = len(student_words & reference_words) / max(1, len(reference_words))
    if overlap >= 0.55:
        return "Correct", 10.0, 70.0, "Your answer covers the key ideas in the reference answer."
    if overlap >= 0.15:
        return "Partial", 5.0, 60.0, f"Your answer has some relevant ideas. Reference answer: {correct_answer}"
    return "Incorrect", 0.0, 65.0, f"Your answer does not yet match the key ideas. Reference answer: {correct_answer}"

def evaluate_student_answers(questions: List[Dict[str, Any]], answers: List[str], filename: str = "document.pdf") -> Dict[str, Any]:
    """
    Evaluate student answers using programmatic checks for objective questions 
    and Groq LLM for subjective short answers. Saves results to the database.
    """
    try:
        validate_runtime_config("groq")
        ai_available = True
    except ValueError as error:
        logger.warning("AI grading is unavailable: %s", error)
        ai_available = False

    if len(answers) != len(questions):
        raise ValueError(f"Number of answers ({len(answers)}) does not match number of questions ({len(questions)}).")

    results = []
    total_marks = 0.0
    correct_count = 0
    incorrect_count = 0
    partial_count = 0
    
    # We will identify subjective questions that need Groq evaluation
    subjective_indices = []
    subjective_payloads = []
    
    for idx, q in enumerate(questions):
        student_ans = answers[idx].strip()
        correct_ans = q["correct_answer"].strip()
        q_type = q["type"]
        concept_name = q["concept"]
        difficulty = q.get("difficulty", "medium")
        
        # Initialize default evaluation structure
        eval_result = {
            "id": q["id"],
            "concept": concept_name,
            "question": q["question"],
            "student_answer": student_ans,
            "correct_answer": correct_ans,
            "type": q_type,
            "difficulty": difficulty,
            "status": "Incorrect",
            "marks": 0.0,
            "confidence_score": 0.0,
            "explanation": f"The correct answer is: {correct_ans}"
        }
        
        results.append(eval_result)
        
        # 1. Programmatic evaluation for objective question types
        if q_type in ["multiple_choice", "true_false"]:
            # Check if correct
            # Standardize comparisons
            is_correct = student_ans.lower() == correct_ans.lower()
            if not is_correct:
                # Sometimes MCQs are labeled A, B, C, D but the student answered the full text or vice versa.
                # Let's clean the string and check if it matches partially
                is_correct = (student_ans.lower() in correct_ans.lower()) or (correct_ans.lower() in student_ans.lower())
                
            if is_correct and student_ans != "":
                eval_result["status"] = "Correct"
                eval_result["marks"] = 10.0
                eval_result["confidence_score"] = 100.0
                eval_result["explanation"] = f"Correct! The correct option is: {correct_ans}."
                correct_count += 1
                total_marks += 10.0
            else:
                eval_result["status"] = "Incorrect"
                eval_result["marks"] = 0.0
                eval_result["confidence_score"] = 100.0
                eval_result["explanation"] = f"Incorrect. The correct answer is: {correct_ans}."
                incorrect_count += 1
                
        # 2. Collect subjective questions for AI evaluation
        else:
            normalized_student = re.sub(r"\s+", " ", student_ans).strip().lower()
            normalized_reference = re.sub(r"\s+", " ", correct_ans).strip().lower()
            if normalized_student and normalized_student == normalized_reference:
                eval_result["status"] = "Correct"
                eval_result["marks"] = 10.0
                eval_result["confidence_score"] = 100.0
                eval_result["explanation"] = "Correct! Your answer matches the reference answer."
                correct_count += 1
                total_marks += 10.0
                continue
            subjective_indices.append(idx)
            subjective_payloads.append({
                "concept": concept_name,
                "question": q["question"],
                "correct_answer": correct_ans,
                "student_answer": student_ans
            })

    # Grade subjective answers in a batch if there are any
    if subjective_payloads and ai_available:
        prompt = f"""
You are an expert educational grader. Grade the following short answer responses.
For each response, compare the student's answer with the reference correct answer and provide:
1. Status: "Correct" (highly accurate), "Incorrect" (wrong or blank), or "Partial" (partially correct, missing details).
2. Marks: A float score out of 10 (e.g. 5.0, 10.0, 0.0).
3. Confidence Score: A percentage float (0.0 to 100.0) reflecting the precision and clarity of their answer.
4. Explanation: A clear explanation of the correct answer and a friendly explanation of why the student received this grade.

Responses to evaluate:
{json.dumps(subjective_payloads, indent=2)}

Return ONLY a valid JSON object. Do not include markdown headers or code fences.
Format:
{{
  "evaluations": [
    {{
      "concept": "Concept Name",
      "status": "Correct",
      "marks": 9.0,
      "confidence_score": 90.0,
      "explanation": "Explanation..."
    }}
  ]
}}
"""
        try:
            response_text = generate_response(prompt, temperature=0.1)
            evals_data = clean_json_response(response_text)
            
            # Map evaluations back
            evals_list = evals_data.get("evaluations", []) if isinstance(evals_data, dict) else evals_data
            
            # Create a lookup mapping concept name -> evaluation dict
            eval_lookup = {}
            for ev in evals_list:
                if isinstance(ev, dict) and "concept" in ev:
                    eval_lookup[ev["concept"]] = ev
            
            for idx in subjective_indices:
                eval_item = results[idx]
                concept = eval_item["concept"]
                
                # Fetch AI evaluation from lookup
                ai_ev = eval_lookup.get(concept)
                if ai_ev:
                    status = ai_ev.get("status", "Incorrect")
                    if status not in ["Correct", "Incorrect", "Partial"]:
                        status = "Incorrect"
                        
                    marks = float(ai_ev.get("marks", 0.0))
                    confidence = float(ai_ev.get("confidence_score", 0.0))
                    explanation = ai_ev.get("explanation", f"Correct answer reference: {eval_item['correct_answer']}")
                    
                    eval_item["status"] = status
                    eval_item["marks"] = marks
                    eval_item["confidence_score"] = confidence
                    eval_item["explanation"] = explanation
                    
                    # Update counts
                    if status == "Correct":
                        correct_count += 1
                    elif status == "Partial":
                        partial_count += 1
                    else:
                        incorrect_count += 1
                    total_marks += marks
                else:
                    # A malformed or incomplete AI response should not mark a valid answer wrong.
                    status, marks, confidence, explanation = _local_subjective_grade(
                        eval_item["student_answer"], eval_item["correct_answer"]
                    )
                    eval_item.update(status=status, marks=marks, confidence_score=confidence, explanation=explanation)
                    total_marks += marks
                    if status == "Correct":
                        correct_count += 1
                    elif status == "Partial":
                        partial_count += 1
                    else:
                        incorrect_count += 1
                    
        except Exception as e:
            logger.error(f"Error grading subjective questions in batch: {e}")
            # Fall back to an overlap-based grade when the AI service is offline.
            for idx in subjective_indices:
                eval_item = results[idx]
                status, marks, confidence, explanation = _local_subjective_grade(
                    eval_item["student_answer"], eval_item["correct_answer"]
                )
                eval_item.update(status=status, marks=marks, confidence_score=confidence, explanation=explanation)
                total_marks += marks
                if status == "Correct":
                    correct_count += 1
                elif status == "Partial":
                    partial_count += 1
                else:
                    incorrect_count += 1

    elif subjective_payloads:
        for idx in subjective_indices:
            eval_item = results[idx]
            status, marks, confidence, explanation = _local_subjective_grade(
                eval_item["student_answer"], eval_item["correct_answer"]
            )
            eval_item.update(status=status, marks=marks, confidence_score=confidence, explanation=explanation)
            total_marks += marks
            if status == "Correct":
                correct_count += 1
            elif status == "Partial":
                partial_count += 1
            else:
                incorrect_count += 1

    # 3. Calculate Overall Analytics
    total_questions = len(questions)
    overall_score = (total_marks / (total_questions * 10.0)) * 100.0 if total_questions > 0 else 0.0
    
    # Accuracy: (Correct + 0.5 * Partial) / Total
    accuracy_percentage = ((correct_count + (0.5 * partial_count)) / total_questions) * 100.0 if total_questions > 0 else 0.0

    # Strong concepts vs Weak concepts
    strong_concepts = []
    weak_concepts = []
    
    for r in results:
        # If score is >= 7.0, it is a strong concept. Otherwise, it is weak.
        if r["marks"] >= 7.0:
            strong_concepts.append(r["concept"])
        else:
            weak_concepts.append(r["concept"])

    # Difficulty analysis
    difficulty_stats = {
        "easy": {"total": 0, "correct": 0, "marks_sum": 0.0},
        "medium": {"total": 0, "correct": 0, "marks_sum": 0.0},
        "hard": {"total": 0, "correct": 0, "marks_sum": 0.0}
    }
    
    for r in results:
        diff = r["difficulty"].lower()
        if diff not in difficulty_stats:
            diff = "medium"
        difficulty_stats[diff]["total"] += 1
        difficulty_stats[diff]["marks_sum"] += r["marks"]
        if r["status"] == "Correct":
            difficulty_stats[diff]["correct"] += 1
            
    difficulty_analysis = {}
    for diff, stats in difficulty_stats.items():
        total = stats["total"]
        difficulty_analysis[diff] = {
            "total": total,
            "correct": stats["correct"],
            "average_score": (stats["marks_sum"] / (total * 10.0)) * 100.0 if total > 0 else 0.0
        }

    # 4. Save to Database
    student_id = get_default_student_id()
    assessment_id = add_assessment(student_id, filename, overall_score, accuracy_percentage)
    
    for r in results:
        save_concept_score(
            assessment_id,
            r["concept"],
            r["status"],
            r["marks"],
            r["confidence_score"],
            r["student_answer"],
            r["correct_answer"],
            r["explanation"]
        )
        
        # If it is a weak concept, register/update it in the weak_topics table
        if r["concept"] in weak_concepts:
            # We save basic details. Full personalized notes and checklist will be generated on-demand
            # (or we can initialize them as empty/none)
            save_weak_topic(
                concept_name=r["concept"],
                weakness_score=10.0 - r["marks"],
                confidence_score=r["confidence_score"],
                details={
                    "reason": f"Scored {r['marks']}/10. Explanation: {r['explanation']}",
                    "notes": None # Will be generated when clicked
                }
            )

    write_progress_snapshot()

    return {
        "assessment_id": assessment_id,
        "overall_score": round(overall_score, 1),
        "accuracy_percentage": round(accuracy_percentage, 1),
        "total_questions": total_questions,
        "correct_answers": correct_count,
        "incorrect_answers": incorrect_count,
        "partial_answers": partial_count,
        "strong_concepts": strong_concepts,
        "weak_concepts": weak_concepts,
        "difficulty_analysis": difficulty_analysis,
        "results": results
    }
