from unittest.mock import Mock

import pytest
import requests
from rag_pipeline.llm_service import CloudUnavailable, LLMService


def test_gemini_environment(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_ALLOW_OFFLINE_FALLBACK", "true")
    monkeypatch.setenv("GEMINI_MODEL_NAME", "gemini-3.1-flash-lite")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert LLMService().provider == "offline"
    monkeypatch.setenv("GEMINI_API_KEY", "private-test-key")
    service = LLMService()
    post = Mock()
    monkeypatch.setattr(requests, "post", post)
    candidate = {"finishReason": "STOP", "content": {"parts": [{"thought": True, "text": "ignored"}, {"text": "OK"}]}}
    post.return_value.json.return_value = {"candidates": [candidate]}
    assert service.generate("instructions", "test") == "OK"
    assert post.call_args.args[0].endswith("/gemini-3.1-flash-lite:generateContent")
    assert post.call_args.kwargs["headers"]["x-goog-api-key"] == "private-test-key"
    candidate["finishReason"] = "MAX_TOKENS"
    with pytest.raises(CloudUnavailable):
        service.generate("instructions", "test")
    post.side_effect = requests.Timeout()
    with pytest.raises(CloudUnavailable):
        service.generate("instructions", "test")
