import json
import logging
import os
from typing import List, Dict, Any, Optional

from config import validate_runtime_config, DATABASE_FOLDER
from services.embedding import generate_embedding
from services.groq_client import generate_response
from services.json_utils import clean_json_response
from services.vector_store import VectorStore
from services.concept_extractor import get_cached_concepts
from services.data_store import get_weak_topic, save_weak_topic

logger = logging.getLogger(__name__)

def get_concept_metadata(concept_name: str) -> Dict[str, Any]:
    """Retrieve concept description and difficulty level from concepts.json."""
    try:
        concepts = get_cached_concepts()
        for c in concepts:
            if c["name"].strip().lower() == concept_name.strip().lower():
                return c
    except Exception as e:
        logger.error(f"Error loading concepts file: {e}")
    return {"name": concept_name, "description": "", "difficulty_level": "medium", "page_numbers": []}

def generate_weak_topic_details(concept_name: str) -> Dict[str, Any]:
    """
    Generate rich revision notes, real-world examples, checklist, and a practice question
    for a weak concept using Groq and RAG. Caches the result in the SQLite DB.
    """
    # 1. Check SQLite Cache first
    cached = get_weak_topic(concept_name)
    if cached and cached.get("notes") is not None:
        logger.info(f"Retrieved weak topic details for '{concept_name}' from database cache.")
        # Re-construct JSON structures from database fields if necessary
        try:
            # Check if notes field is a serialized JSON or just plain string
            notes_data = json.loads(cached["notes"])
        except Exception:
            notes_data = cached["notes"]

        # Parse lists if stored as JSON strings
        def parse_field(field_val):
            if not field_val:
                return []
            try:
                return json.loads(field_val)
            except Exception:
                return [field_val]

        return {
            "concept_name": cached["concept_name"],
            "is_completed": cached["is_completed"],
            "weakness_score": cached["weakness_score"],
            "confidence_score": cached["confidence_score"],
            "reason": cached["reason"],
            "common_mistakes": parse_field(cached["common_mistakes"]),
            "missing_prerequisites": parse_field(cached["missing_prerequisites"]),
            "important_keywords": parse_field(cached["important_keywords"]),
            "important_formulas": parse_field(cached["important_formulas"]),
            "real_world_examples": parse_field(cached["real_world_examples"]),
            "revision_checklist": parse_field(cached["revision_checklist"]),
            "estimated_study_time": cached["estimated_study_time"],
            "notes": notes_data
        }

    # 2. If not cached, fetch PDF context and generate
    concept_meta = get_concept_metadata(concept_name)
    desc = concept_meta.get("description", "")
    diff = concept_meta.get("difficulty_level", "medium")
    page_numbers = concept_meta.get("page_numbers", [])

    vector_store = VectorStore()
    try:
        vector_store.load_index()
        query = f"Explain {concept_name} in detail. {desc}"
        query_embedding = generate_embedding(query)
        retrieved_chunks = vector_store.search_by_concept(concept_name, query_embedding, top_k=3)
        context = "\n\n".join(retrieved_chunks)
    except Exception as e:
        logger.error(f"Error reading vector database: {e}")
        context = f"Concept: {concept_name}. Description: {desc}"

    logger.info(f"Generating tutor notes and revision items for '{concept_name}'...")

    prompt = f"""
You are an expert AI personalized tutor. Create comprehensive, beginner-friendly revision material for:
Concept: "{concept_name}"
Difficulty Level: {diff}

Description:
{desc}

Context from PDF:
{context}

Provide a deep-dive, premium revision package. Your output must be a single valid JSON object.
Do not wrap it in markdown code blocks. Do not add introductory or concluding text.

JSON Schema:
{{
  "reason": "Identify the primary reason why this concept is challenging",
  "common_mistakes": [
    "Identify a common student mistake or misconception",
    "Identify another common mistake"
  ],
  "missing_prerequisites": [
    "Underlying prerequisite topic 1",
    "Underlying prerequisite topic 2"
  ],
  "important_keywords": ["keyword1", "keyword2", "keyword3"],
  "important_formulas": ["Any mathematical equation, formula, or code block if applicable, else empty list"],
  "real_world_examples": [
    "A detailed, clear real-world analogy or practical application of the concept",
    "Another real-world example"
  ],
  "revision_checklist": [
    "Understand the core definition",
    "Master the core equation/flow",
    "Solve at least one practice problem"
  ],
  "estimated_study_time": "Estimated study time (e.g. 15-20 minutes)",
  "notes": {{
    "title": "Mastering {concept_name}",
    "beginner_explanation": "A very simple, friendly, analogies-filled, layperson explanation.",
    "detailed_explanation": "A detailed, advanced academic explanation expanding on details, components, and concepts.",
    "key_points": [
      "Crucial takeaway point 1",
      "Crucial takeaway point 2",
      "Crucial takeaway point 3"
    ],
    "memory_tricks": "A mnemonic device, analogy, or mental trick to memorize this concept easily.",
    "interview_questions": [
      "Typical interview question? (Detailed sample answer outline)",
      "Another typical question? (Sample answer outline)"
    ],
    "revision_summary": "A concise bulleted checklist/summary of the entire concept for quick scanning."
  }},
  "practice_question": {{
    "type": "multiple_choice",
    "question": "A fresh practice question testing this concept.",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": "Option A"
  }}
}}
"""
    try:
        response_text = generate_response(prompt, temperature=0.3)
        result = clean_json_response(response_text)
        
        # Save to database cache
        notes_str = json.dumps(result.get("notes"))
        
        db_details = {
            "reason": result.get("reason", "Needs further review."),
            "common_mistakes": json.dumps(result.get("common_mistakes", [])),
            "missing_prerequisites": json.dumps(result.get("missing_prerequisites", [])),
            "important_keywords": json.dumps(result.get("important_keywords", [])),
            "important_formulas": json.dumps(result.get("important_formulas", [])),
            "real_world_examples": json.dumps(result.get("real_world_examples", [])),
            "revision_checklist": json.dumps(result.get("revision_checklist", [])),
            "estimated_study_time": result.get("estimated_study_time", "20 minutes"),
            "notes": notes_str
        }
        
        # Calculate scores to update DB entry (weakness score default 5.0, confidence 50.0 if not found)
        # Note: save_weak_topic merges/updates values
        save_weak_topic(concept_name, weakness_score=5.0, confidence_score=50.0, details=db_details)
        
        # Add practice question and names back to return payload
        result["concept_name"] = concept_name
        result["is_completed"] = 0
        result["weakness_score"] = 5.0
        result["confidence_score"] = 50.0
        return result
        
    except Exception as e:
        logger.error(f"Error generating weak topic details for '{concept_name}': {e}")
        # Return a fallback structure
        fallback = {
            "concept_name": concept_name,
            "is_completed": 0,
            "weakness_score": 5.0,
            "confidence_score": 50.0,
            "reason": "Scored low on the concept question.",
            "common_mistakes": ["Not reading details carefully."],
            "missing_prerequisites": ["Basic background concepts."],
            "important_keywords": [concept_name],
            "important_formulas": [],
            "real_world_examples": ["No examples cached."],
            "revision_checklist": ["Review the core definitions."],
            "estimated_study_time": "15 minutes",
            "notes": {
                "title": f"Reviewing {concept_name}",
                "beginner_explanation": f"This topic covers {concept_name}. {desc}",
                "detailed_explanation": f"{concept_name} is defined as: {desc}",
                "key_points": [desc],
                "memory_tricks": "None available",
                "interview_questions": [f"What is {concept_name}? ({desc})"],
                "revision_summary": desc
            },
            "practice_question": {
                "type": "true_false",
                "question": f"Is {concept_name} characterized by: {desc}?",
                "options": ["True", "False"],
                "correct_answer": "True"
            }
        }
        save_weak_topic(
            concept_name,
            weakness_score=float(cached.get("weakness_score", 5.0)) if cached else 5.0,
            confidence_score=float(cached.get("confidence_score", 50.0)) if cached else 50.0,
            details={
                "reason": fallback["reason"],
                "common_mistakes": json.dumps(fallback["common_mistakes"]),
                "missing_prerequisites": json.dumps(fallback["missing_prerequisites"]),
                "important_keywords": json.dumps(fallback["important_keywords"]),
                "important_formulas": json.dumps(fallback["important_formulas"]),
                "real_world_examples": json.dumps(fallback["real_world_examples"]),
                "revision_checklist": json.dumps(fallback["revision_checklist"]),
                "estimated_study_time": fallback["estimated_study_time"],
                "notes": json.dumps(fallback["notes"]),
            },
        )
        return fallback

def generate_new_practice_question(concept_name: str) -> Dict[str, Any]:
    """Generate a single fresh practice question for a selected concept."""
    meta = get_concept_metadata(concept_name)
    desc = meta.get("description", "")
    
    prompt = f"""
You are an expert AI Tutor. Generate a fresh, single practice question for the concept: "{concept_name}".
Description: {desc}

You can select "multiple_choice", "true_false", or "short_answer".
Return ONLY valid JSON:
{{
  "type": "multiple_choice / true_false / short_answer",
  "question": "The question text?",
  "options": ["A", "B", "C", "D"],
  "correct_answer": "A"
}}
"""
    try:
        response_text = generate_response(prompt, temperature=0.4)
        result = clean_json_response(response_text)
        return result
    except Exception as e:
        logger.error(f"Error generating practice question for {concept_name}: {e}")
        return {
            "type": "true_false",
            "question": f"Is {concept_name} a key concept in this study content?",
            "options": ["True", "False"],
            "correct_answer": "True"
        }

def generate_study_recommendations(weak_concepts: List[str]) -> Dict[str, Any]:
    """
    Generate personalized study priority recommendations based on the student's weak concepts.
    """
    if not weak_concepts:
        return {
            "priority_order": [],
            "learning_path": ["Excellent! You have no weak topics. Continue maintaining your current progress."],
            "estimated_completion_time": "0 minutes",
            "suggested_revision_schedule": "Weekly review",
            "suggested_practice_questions": [],
            "recommend_first": ""
        }
        
    prompt = f"""
You are an expert student advisor and AI Tutor.
The student has been identified as weak in the following topics:
{json.dumps(weak_concepts, indent=2)}

Create a personalized study recommendations plan. Your output must be a single valid JSON object.
Do not wrap it in markdown code blocks. Do not add extra text.

JSON Schema:
{{
  "priority_order": ["Topic name 1", "Topic name 2"],
  "learning_path": [
    "Step 1: Focus on prerequisite concepts of X",
    "Step 2: Study detailed notes of X",
    "Step 3: Attempt practice questions..."
  ],
  "estimated_completion_time": "Estimated total study time (e.g. 1.5 hours)",
  "suggested_revision_schedule": "E.g., 20 mins study, 5 mins revision cycle",
  "suggested_practice_questions": [
    "A recommended review concept or challenge question concept"
  ],
  "recommend_first": "The single topic they should revise FIRST"
}}
"""
    try:
        response_text = generate_response(prompt, temperature=0.3)
        result = clean_json_response(response_text)
        return result
    except Exception as e:
        logger.error(f"Error generating study recommendations: {e}")
        return {
            "priority_order": weak_concepts,
            "learning_path": [f"Study each of the {len(weak_concepts)} weak concepts one-by-one."],
            "estimated_completion_time": f"{len(weak_concepts) * 20} minutes",
            "suggested_revision_schedule": "Spend 20 minutes on each weak concept.",
            "suggested_practice_questions": [],
            "recommend_first": weak_concepts[0] if weak_concepts else ""
        }
