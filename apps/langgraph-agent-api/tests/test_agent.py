import json

import httpx
import pytest
from langchain_core.messages import HumanMessage

from langgraph_agent.agent import (
    DEFAULT_MODEL,
    _create_chat_model,
    _resolve_model_name,
    plan_node,
    route_node,
    tool_node,
)


def test_langgraph_agent_defaults_to_gpt_5_mini(monkeypatch) -> None:
    monkeypatch.delenv("LANGGRAPH_AGENT_MODEL", raising=False)
    monkeypatch.setenv("AI_GATEWAY_CHAT_MODEL", "openai/gpt-4.1-mini")

    assert DEFAULT_MODEL == "openai/gpt-5-mini"
    assert _resolve_model_name() == "openai/gpt-5-mini"


def test_langgraph_agent_model_can_be_overridden(monkeypatch) -> None:
    monkeypatch.setenv("LANGGRAPH_AGENT_MODEL", "openai/gpt-5")

    assert _resolve_model_name() == "openai/gpt-5"


def test_openai_model_uses_platform_client_without_retries(monkeypatch) -> None:
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "platform-test-key")
    monkeypatch.setenv("LANGGRAPH_AGENT_MODEL", "openai/gpt-5-mini")

    model = _create_chat_model()

    assert model.model_name == "gpt-5-mini"
    assert model.openai_api_base == "https://api.openai.com/v1"
    assert model.max_retries == 0
    assert model.temperature is None


def test_openai_models_require_platform_credentials_even_with_gateway(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "gateway-test-key")
    for model_id in ("openai/gpt-5-mini", "gpt-5-mini"):
        monkeypatch.setenv("LANGGRAPH_AGENT_MODEL", model_id)
        with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
            _create_chat_model()


def test_platform_http_hook_records_only_safe_response_metadata(monkeypatch, capsys) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-secret")
    monkeypatch.setenv("LANGGRAPH_AGENT_MODEL", "openai/gpt-5-mini")
    model = _create_chat_model()
    transport = httpx.MockTransport(
        lambda _: httpx.Response(429, headers={"x-request-id": "req_fixture123"})
    )
    with httpx.Client(event_hooks=model.http_client.event_hooks, transport=transport) as client:
        body = {"model": "gpt-5-mini", "messages": ["private input"]}
        response = client.post("https://api.openai.com/v1/chat/completions", json=body)
        client.post("https://ai-gateway.vercel.sh/v1/chat/completions", json=body)

    assert response.status_code == 429
    record = json.loads(capsys.readouterr().out)
    assert record.pop("timestamp")
    assert record == {
        "endpoint": "/v1/chat/completions",
        "event": "openai.platform_response",
        "http_status": 429,
        "model": "gpt-5-mini",
        "openai_request_id": "req_fixture123",
        "service": "agent_demos_langgraph",
    }


def test_other_models_keep_the_gateway_route(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "platform-test-key")
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "gateway-test-key")
    monkeypatch.setenv("AI_GATEWAY_BASE_URL", "https://gateway.example/v1")
    monkeypatch.setenv("LANGGRAPH_AGENT_MODEL", "google/gemini-3.1-flash-lite")
    model = _create_chat_model()
    assert model.model_name == "google/gemini-3.1-flash-lite"
    assert model.openai_api_base == "https://gateway.example/v1"


def test_plan_node_summarizes_latest_human_request() -> None:
    result = plan_node(
        {
            "messages": [
                HumanMessage(
                    content="Validate a Next.js frontend against a Python LangGraph agent."
                )
            ]
        }
    )

    assert "Next.js frontend" in result["plan"]
    assert result["route"] == "general"


def test_greeting_stays_general_without_frontend_contract() -> None:
    routed = route_node({"messages": [HumanMessage(content="你好")]})
    result = tool_node(
        {
            "messages": [HumanMessage(content="你好")],
            "plan": "Reply naturally.",
            "route": routed["route"],
        }
    )

    assert routed["route"] == "general"
    assert result["observations"] == []


def test_integration_request_returns_frontend_contract_observations() -> None:
    routed = route_node(
        {
            "messages": [
                HumanMessage(content="How should the frontend call LangGraph?")
            ]
        }
    )
    result = tool_node(
        {
            "messages": [
                HumanMessage(content="How should the frontend call LangGraph?")
            ],
            "plan": "Use official thread-scoped streaming.",
            "route": routed["route"],
        }
    )

    assert routed["route"] == "integration"
    assert result["observations"]
    assert "threads/{thread_id}/runs/stream" in result["observations"][0]
    assert "does not provide durable checkpoints" in result["observations"][0]
    assert "LANGGRAPH_AGENT_API_URL" in result["observations"][0]
    assert "AI_GATEWAY_API_KEY" in result["observations"][0]
    assert "LANGGRAPH_AGENT_MODEL defaults to openai/gpt-5-mini" in result[
        "observations"
    ][0]
    assert "x-api-key" in result["observations"][0]
    assert "Next.js server route" in result["observations"][0]
    assert "Do not expose them as NEXT_PUBLIC" in result["observations"][0]


def test_local_setup_request_returns_repo_contract_observations() -> None:
    routed = route_node(
        {
            "messages": [
                HumanMessage(
                    content=(
                        "Validate the minimum environment setup for running "
                        "this LangGraph demo locally."
                    )
                )
            ]
        }
    )
    result = tool_node(
        {
            "messages": [
                HumanMessage(
                    content=(
                        "Validate the minimum environment setup for running "
                        "this LangGraph demo locally."
                    )
                )
            ],
            "plan": "Use the repository-local setup contract.",
            "route": routed["route"],
        }
    )

    assert routed["route"] == "integration"
    assert result["observations"]
    assert "pnpm dev:langgraph-agent" in result["observations"][0]
    assert "LANGGRAPH_AGENT_API_URL=http://localhost:2024" in result[
        "observations"
    ][0]
    assert "LANGGRAPH_AGENT_ASSISTANT_ID=agent" in result["observations"][0]
    assert "apps/langgraph-agent-api/langgraph.json" in result["observations"][0]


def test_contextual_follow_up_keeps_langgraph_integration_route() -> None:
    routed = route_node(
        {
            "messages": [
                HumanMessage(
                    content=(
                        "Validate the minimum environment setup for running "
                        "this LangGraph demo locally."
                    )
                ),
                HumanMessage(content="continue with one implementation gotcha"),
            ]
        }
    )

    assert routed["route"] == "integration"


def test_contextual_follow_up_plan_carries_prior_langgraph_context() -> None:
    messages = [
        HumanMessage(
            content=(
                "Validate the minimum environment setup for running "
                "this LangGraph demo locally."
            )
        ),
        HumanMessage(content="continue with one implementation gotcha"),
    ]
    routed = route_node({"messages": messages})
    result = plan_node(
        {
            "messages": messages,
            "route": routed["route"],
        }
    )

    assert result["route"] == "integration"
    assert "continue with one implementation gotcha" in result["plan"]
    assert "Validate the minimum environment setup" in result["plan"]
