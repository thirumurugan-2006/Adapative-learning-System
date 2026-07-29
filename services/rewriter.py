from config import validate_runtime_config
from services.groq_client import generate_response
from services.vector_store import VectorStore
from services.embedding import generate_embedding


def rewrite_content(topics: list[str]) -> str:
    """
    Create study notes for a list of weak topics using RAG retrieval.
    """
    validate_runtime_config("groq")
    
    if not topics:
        return "No weak topics provided."

    vector_store = VectorStore()
    try:
        vector_store.load_index()
    except FileNotFoundError:
        return "FAISS index not found. Please upload a PDF first."

    all_notes = []
    for topic in topics:
        query = f"Explain {topic} in detail"
        query_embedding = generate_embedding(query)
        retrieved_chunks = vector_store.search(query_embedding, top_k=3)
        context = "\n\n".join(retrieved_chunks)

        prompt = f"""
You are an expert AI Tutor.

The student is weak in the topic:
{topic}

Reference Study Material:
{context}

Your task is to:
1. Explain the concept in very simple language.
2. Use short paragraphs.
3. Use bullet points wherever possible.
4. Give one real-world example.
5. Highlight important keywords.
6. Mention common mistakes students make.
7. End with a quick revision summary.

Return only the study notes.
"""

        notes = generate_response(prompt, temperature=0.4)
        all_notes.append(f"## {topic}\n\n{notes}")

    return "\n\n---\n\n".join(all_notes)
