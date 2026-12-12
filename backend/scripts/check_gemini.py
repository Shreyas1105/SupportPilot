"""Test the configured Gemini connection without submitting tickets."""
import os
from rag_pipeline.llm_service import LLMService

if __name__ == "__main__":
    if os.getenv("LLM_PROVIDER", "").strip().lower() != "gemini":
        raise SystemExit("Set LLM_PROVIDER=gemini in backend/.env first.")
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise SystemExit("Add GEMINI_API_KEY to backend/.env first.")
    service = LLMService()
    try:
        service.generate("Reply only with OK.", "Connection test.")
    except RuntimeError as exc:
        raise SystemExit(f"{exc} Check your key, model access and quota.") from None
    print("Gemini connection successful:", service.model_name)
