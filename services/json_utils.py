import json
import re
from typing import Any


def clean_json_response(response_text: str) -> Any:
    """Extract JSON from a model response and return a Python object."""
    if not isinstance(response_text, str):
        return response_text

    text = response_text.strip()
    if not text:
        return []

    # Try to find JSON array
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    # Try to find JSON object
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    # Try regex for JSON array
    match = re.search(r"\[(.*?)\]", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # Try regex for JSON object
    match = re.search(r"\{(.*?)\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # If all else fails, try to parse the whole text
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    return text
