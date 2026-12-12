"""Check the configured model without submitting any ticket data."""
from rag_pipeline.llm_service import LLMService


def main():
    service = LLMService(provider="cloudflare")
    if service.provider != "cloudflare":
        raise SystemExit("Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in the backend environment.")
    try:
        service.generate("Reply with OK only.", "Connection test.")
    except RuntimeError:
        raise SystemExit("No valid response. Check account ID, token permissions, network and quota.") from None
    print("Received a live response from", service.model_name)


if __name__ == "__main__":
    main()
