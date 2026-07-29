import logging
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.concept_extractor import get_cached_concepts

router = APIRouter(prefix="", tags=["Concepts"])
logger = logging.getLogger(__name__)

class ConceptsResponse(BaseModel):
    status: str
    message: str
    concepts: List[Dict[str, Any]]

@router.get("/concepts", response_model=ConceptsResponse)
def get_concepts() -> Dict[str, Any]:
    """Retrieve all previously extracted concepts from the uploaded PDF."""
    try:
        concepts = get_cached_concepts()
        return {
            "status": "success",
            "message": "Concepts retrieved successfully.",
            "concepts": concepts
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error(f"Error retrieving concepts: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve concepts: {str(exc)}") from exc
