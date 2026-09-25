from src.config import HEAVY_KEYWORDS


def choose_role(question: str, has_image: bool = False) -> str:
    if has_image:
        return "vision"
    if any(kw in question.lower() for kw in HEAVY_KEYWORDS):
        return "coder_heavy"
    return "coder_light"


def build_prompt(question: str, context: str) -> str:
    if context.strip():
        return (
            "You are a personal AI assistant with access to the user's memory.\n"
            "Use the retrieved context if relevant. "
            "If not relevant, answer from your own knowledge.\n\n"
            f"Retrieved memory:\n{context}\n\n"
            f"Question: {question}\nAnswer:"
        )
    return f"Question: {question}\nAnswer:"