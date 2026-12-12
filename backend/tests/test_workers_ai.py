from unittest.mock import Mock

import pytest
import requests

from app.services.knowledge import get_knowledge
from app.routers.assistant import interpret
from rag_pipeline.llm_service import CloudUnavailable, LLMService
from rag_pipeline.schemas import TicketInput


@pytest.fixture()
def workers(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-only")
    monkeypatch.setenv("LLM_ALLOW_OFFLINE_FALLBACK", "true")
    post = Mock()
    monkeypatch.setattr(requests, "post", post)
    return LLMService(provider="cloudflare"), post


def test_no_credentials_does_not_use_old_groq_key(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "unused")
    monkeypatch.setenv("LLM_ALLOW_OFFLINE_FALLBACK", "true")
    assert LLMService(provider="cloudflare").provider == "offline"


def test_cloudflare_chat(workers):
    llm, post = workers
    post.return_value.json.return_value = {"success": True, "result": {"response": '{"action":"list","scope":"assigned"}'}}
    assert interpret("Which requests need my attention?", None, llm).scope == "assigned"
    assert post.call_args.args[0].endswith("/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast")
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-only"
    assert "test-only" not in str(post.call_args.kwargs["json"])


def test_quota_fallback_is_grounded_and_recovers(workers, monkeypatch, repo):
    llm, post = workers
    post.return_value.raise_for_status.side_effect = requests.HTTPError("429")
    kb = get_knowledge()
    monkeypatch.setattr(kb, "llm", llm)
    result = kb.resolve(TicketInput(ticket_id="check", subject="Account locked",
                                    description="My account is locked after too many password attempts.", category="Access"))
    assert result.provider == "offline-fallback" and result.fallback_used
    assert result.grounding.is_grounded and result.step_by_step_steps
    with pytest.raises(CloudUnavailable):
        llm.generate("test", "test")
    assert post.call_count == 1
    llm.client.retry_after = 0
    post.return_value.raise_for_status.side_effect = None
    post.return_value.json.return_value = {"success": True, "result": {"response": "Recovered"}}
    assert llm.generate("test", "test") == "Recovered"


def test_incomplete_response_is_not_used(workers):
    llm, post = workers
    post.return_value.json.return_value = {"success": True, "result": {"response": "Partial", "finish_reason": "length"}}
    with pytest.raises(CloudUnavailable):
        llm.generate("test", "test")
