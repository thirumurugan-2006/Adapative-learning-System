from groq import Groq
from config import GROQ_API_KEY, LLM_MODEL

# Create Groq client
client = Groq(api_key=GROQ_API_KEY)


def generate_response(prompt: str, temperature: float = 0.3) -> str:
    """
    Generate a response from the Groq LLM.

    Args:
        prompt (str): User prompt.
        temperature (float): Controls creativity.

    Returns:
        str: Generated response.
    """

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an intelligent AI tutor that helps students "
                        "learn concepts, generate assessments, evaluate answers, "
                        "and create personalized study notes."
                    )
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=temperature,
            max_tokens=2048,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        raise RuntimeError(f"Groq API Error: {e}")