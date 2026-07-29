import json
import os
import logging
from typing import Any, List, Dict

from config import DATABASE_FOLDER, QUESTIONS_FILE, validate_runtime_config
from services.embedding import generate_embedding
from services.groq_client import generate_response
from services.json_utils import clean_json_response
from services.vector_store import VectorStore
from services.concept_extractor import get_cached_concepts
from services.data_store import get_latest_assessment

logger = logging.getLogger(__name__)

def _select_assessment_concepts(concepts: List[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
    """Prioritize previously weak concepts, then fill the assessment with new topics."""
    latest = get_latest_assessment()
    weak_names = set()
    if latest:
        weak_names = {
            score["concept_name"].strip().lower()
            for score in latest.get("concept_scores", [])
            if float(score.get("marks", 0)) < 7.0
        }

    weak_first = [concept for concept in concepts if concept["name"].strip().lower() in weak_names]
    remaining = [concept for concept in concepts if concept["name"].strip().lower() not in weak_names]
    return (weak_first + remaining)[:limit]


def generate_questions(selected_concept_names: List[str] | None = None, output_file: str | None = None) -> List[Dict[str, Any]]:
    """
    Generate up to 10 questions, prioritizing concepts with weak prior performance.
    Supports Multiple Choice, Short Answer, and True/False.
    Saves the list to database/questions.json.
    """
    try:
        validate_runtime_config("groq")
        ai_available = True
    except ValueError as error:
        logger.warning("AI question generation is unavailable: %s", error)
        ai_available = False
    
    # 1. Load concepts
    try:
        concepts = get_cached_concepts()
    except FileNotFoundError as exc:
        raise FileNotFoundError("Concepts file is missing. Process a PDF first to extract concepts.") from exc

    if not concepts:
        raise ValueError("No concepts found in database/concepts.json.")

    # 2. Load FAISS index
    vector_store = VectorStore()
    try:
        vector_store.load_index()
    except FileNotFoundError as exc:
        raise FileNotFoundError("FAISS index is missing. Please upload a PDF first.") from exc

    questions = []
    
    if selected_concept_names is not None:
        wanted = {name.strip().lower() for name in selected_concept_names}
        selected_concepts = [concept for concept in concepts if concept["name"].strip().lower() in wanted]
        if not selected_concepts:
            raise ValueError("None of the requested weak topics are available in the current learning material.")
    else:
        selected_concepts = _select_assessment_concepts(concepts, limit=10)

    # 3. Generate one question for each selected concept.
    for idx, concept in enumerate(selected_concepts, 1):
        concept_name = concept["name"]
        concept_desc = concept.get("description", "")
        concept_diff = concept.get("difficulty_level", "medium")
        page_numbers = concept.get("page_numbers", [])
        
        # Search vector store for concept context
        query = f"{concept_name} {concept_desc}"
        query_embedding = generate_embedding(query)
        retrieved_chunks = vector_store.search_by_concept(concept_name, query_embedding, top_k=3)
        context = "\n\n".join(retrieved_chunks)
        
        # Fallback to general description if FAISS yielded empty strings
        if not context.strip():
            context = f"Concept: {concept_name}. Description: {concept_desc}"

        logger.info(f"Generating question for concept: '{concept_name}' (Difficulty: {concept_diff})")

        if not ai_available:
            questions.append({
                "id": idx,
                "concept": concept_name,
                "type": "short_answer",
                "question": f"Explain the concept and significance of {concept_name}.",
                "options": None,
                "correct_answer": concept_desc,
                "difficulty": concept_diff,
                "page_numbers": page_numbers,
            })
            continue

        prompt = f"""
You are an expert AI Tutor.
Generate exactly ONE assessment question for the concept: "{concept_name}" (Difficulty: {concept_diff}).

Concept Description:
{concept_desc}

Reference Material:
{context}

Instructions:
1. Generate exactly ONE high-quality question testing the student's knowledge of this concept.
2. Select the most appropriate format for this question: "multiple_choice", "true_false", or "short_answer".
3. Provide the options and the correct answer.
   - For "multiple_choice", provide 4 options. The "correct_answer" must match one of the options exactly.
   - For "true_false", provide options ["True", "False"]. The "correct_answer" must be either "True" or "False".
   - For "short_answer", do not provide options (set options to null). The "correct_answer" should be a concise 1-2 sentence reference explanation.
4. Keep the question text clean.

Return ONLY a valid JSON object. Do not include markdown code blocks, comments, or introductory text.
Format:
{{
  "type": "multiple_choice",
  "question": "Question text here?",
  "options": ["A", "B", "C", "D"],
  "correct_answer": "A"
}}
"""
        try:
            response_text = generate_response(prompt, temperature=0.3)
            result = clean_json_response(response_text)
            
            if isinstance(result, dict) and "question" in result:
                q_type = result.get("type", "multiple_choice")
                options = result.get("options")
                
                # Validation of options and correct answer
                if q_type == "multiple_choice" and (not isinstance(options, list) or len(options) != 4):
                    # Fallback to T/F
                    q_type = "true_false"
                    options = ["True", "False"]
                    
                if q_type == "true_false":
                    options = ["True", "False"]
                    if str(result.get("correct_answer")).strip().capitalize() not in ["True", "False"]:
                        result["correct_answer"] = "True"
                        
                question_obj = {
                    "id": idx,
                    "concept": concept_name,
                    "type": q_type,
                    "question": result.get("question", f"Explain the concept of {concept_name}."),
                    "options": options,
                    "correct_answer": str(result.get("correct_answer", "")).strip(),
                    "difficulty": concept_diff,
                    "page_numbers": page_numbers
                }
                questions.append(question_obj)
            else:
                logger.error(f"Invalid question JSON format returned for concept {concept_name}: {result}")
                # Use a fallback question
                questions.append({
                    "id": idx,
                    "concept": concept_name,
                    "type": "short_answer",
                    "question": f"Explain the concept and significance of {concept_name} in detail.",
                    "options": None,
                    "correct_answer": concept_desc,
                    "difficulty": concept_diff,
                    "page_numbers": page_numbers
                })
        except Exception as e:
            logger.error(f"Error generating question for concept {concept_name}: {e}")
            ai_available = False
            # Fallback
            questions.append({
                "id": idx,
                "concept": concept_name,
                "type": "short_answer",
                "question": f"Explain the concept and significance of {concept_name} in detail.",
                "options": None,
                "correct_answer": concept_desc,
                "difficulty": concept_diff,
                "page_numbers": page_numbers
            })

    # Save to questions.json
    os.makedirs(DATABASE_FOLDER, exist_ok=True)
    destination = output_file or QUESTIONS_FILE
    with open(destination, "w", encoding="utf-8") as handle:
        json.dump(questions, handle, indent=4)

    logger.info(f"Successfully generated {len(questions)} assessment questions. Saved to questions.json.")
    return questions
