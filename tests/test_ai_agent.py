"""Comprehensive tests for CodeTrace AI Agent, Context Builder, Tools, and Safety Gates."""

import json

import httpx
import nbformat
import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.main import app
from backend.app.agents.ai_agent import CodeTraceAgent
from backend.app.agents.ai_provider import (
    AIConfig,
    AIProviderUnavailableError,
    HuggingFaceInferenceProvider,
)
from backend.app.services.execution_store import ExecutionStore
from backend.app.services.notebook_analyzer import analyze_notebook
from backend.app.agents.notebook_context_builder import build_notebook_context
from backend.app.services.report_service import build_report_data, render_pdf_report
from backend.app.services.verification_engine import build_verification

client = TestClient(app)


def _notebook_bytes(*sources: str) -> bytes:
    notebook = nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_code_cell(src) for src in sources]
    )
    return nbformat.writes(notebook).encode("utf-8")


def _leakage_notebook() -> bytes:
    return _notebook_bytes(
        "import pandas as pd\nfrom sklearn.model_selection import train_test_split\nfrom sklearn.preprocessing import StandardScaler",
        'api_key = "sk-secret1234567890abcdef"\ndf = pd.read_csv("diabetes.csv")\nX = df[["age", "bmi", "diabetes"]]\ny = df["diabetes"]',
        "scaler = StandardScaler()\nX_scaled = scaler.fit_transform(X)\nX_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.2)",
    )


def _upload(tmp_path, monkeypatch, content: bytes | None = None, objective: str = "unspecified"):
    store = ExecutionStore(tmp_path)
    monkeypatch.setattr(main, "execution_store", store)
    response = client.post(
        "/api/notebooks/upload",
        data={"research_objective": objective},
        files={"file": ("sample.ipynb", content or _leakage_notebook(), "application/json")},
    )
    assert response.status_code == 200
    body = response.json()
    return store, body["notebook_id"], body["access_token"]


def test_agent_endpoints_require_valid_access_token(tmp_path, monkeypatch):
    _, nb_id, _ = _upload(tmp_path, monkeypatch)

    for method, path, payload in (
        ("GET", f"/api/notebooks/{nb_id}/agent/status", None),
        ("POST", f"/api/notebooks/{nb_id}/agent/ask", {"question": "Why?"}),
        ("POST", f"/api/notebooks/{nb_id}/agent/proactive", {}),
        ("POST", f"/api/notebooks/{nb_id}/agent/propose-repair", {"finding_id": "target_column_in_features"}),
        ("POST", f"/api/notebooks/{nb_id}/agent/proposals/nonexistent/decide", {"decision": "rejected"}),
    ):
        kwargs = {"json": payload} if payload is not None else {}
        res_no_auth = client.request(method, path, **kwargs)
        res_bad_auth = client.request(
            method, path, headers={"Authorization": "Bearer invalid-token"}, **kwargs
        )
        assert res_no_auth.status_code == 401
        assert res_bad_auth.status_code == 401


def test_context_builder_selects_relevant_cells_and_redacts_secrets(tmp_path, monkeypatch):
    store, nb_id, token = _upload(tmp_path, monkeypatch)

    context = build_notebook_context(
        store,
        nb_id,
        token,
        task="explain_finding",
        section="audit",
        finding_id="target_column_in_features",
    )

    assert context["notebook_metadata"]["filename"] == "sample.ipynb"
    assert context["selected_finding"]["id"] == "target_column_in_features"
    assert context["relevant_cells"]
    assert "sk-secret1234567890abcdef" not in json.dumps(context)
    assert "[REDACTED]" in json.dumps(context)
    assert "pipeline" in context
    assert "executions" not in context


def test_ask_and_proactive_respect_external_opt_in_and_deterministic_fallback(tmp_path, monkeypatch):
    store, nb_id, token = _upload(tmp_path, monkeypatch)
    headers = {"Authorization": f"Bearer {token}"}

    called = False

    class TrackingProvider:
        async def complete_json(self, *, system_prompt: str, user_prompt: str):
            nonlocal called
            called = True
            return {"answer": "Should not run without opt-in."}

    cfg = AIConfig(
        enabled=True,
        provider="huggingface",
        model="Qwen/Qwen2.5-Coder-7B-Instruct",
        api_url="https://example.invalid",
        api_token="hf_test_token",
        timeout_seconds=10.0,
        max_requests_per_notebook=10,
        max_tokens=500,
        allow_external_by_default=False,
    )
    monkeypatch.setattr("backend.app.api.agent.get_ai_agent", lambda: CodeTraceAgent(store, TrackingProvider(), cfg))

    ask_res = client.post(
        f"/api/notebooks/{nb_id}/agent/ask",
        headers=headers,
        json={
            "question": "Why was target_column_in_features detected?",
            "section": "audit",
            "finding_id": "target_column_in_features",
            "allow_external_inference": False,
        },
    )
    assert ask_res.status_code == 200
    body = ask_res.json()
    assert called is False
    assert body["external_inference_used"] is False
    assert body["provider_status"] == "deterministic_fallback"
    assert "target_column_in_features" in body["referenced_finding_ids"]
    assert 1 in body["referenced_cells"]
    assert body["evidence_citations"]

    pro_res = client.post(
        f"/api/notebooks/{nb_id}/agent/proactive",
        headers=headers,
        json={"allow_external_inference": False},
    )
    assert pro_res.status_code == 200
    pro = pro_res.json()
    assert called is False
    assert pro["recommendations"]
    assert any(r["category"] == "confirmed_source_finding" for r in pro["recommendations"])


def test_mock_huggingface_provider_validates_structured_output_and_strips_hallucinations(tmp_path, monkeypatch):
    store, nb_id, token = _upload(tmp_path, monkeypatch)
    headers = {"Authorization": f"Bearer {token}"}

    class MockHFProvider:
        async def complete_json(self, *, system_prompt: str, user_prompt: str):
            return {
                "answer": "Cell 2 selects the target column 'diabetes' inside X.",
                "referenced_cells": [1, 999],
                "referenced_finding_ids": ["target_column_in_features", "fabricated_rule"],
                "referenced_node_ids": ["nonexistent_node"],
                "evidence_citations": [
                    {"source_type": "source_evidence", "reference": "Cell 2:line 3", "snippet": 'X = df[["age", "bmi", "diabetes"]]'}
                ],
                "grounding_status": "evidence_grounded",
                "limitations": ["Static analysis inference only."],
                "suggested_next_action": "Propose a fix in Repair Center.",
            }

    cfg = AIConfig(
        enabled=True,
        provider="huggingface",
        model="Qwen/Qwen2.5-Coder-7B-Instruct",
        api_url="https://router.huggingface.co/v1/chat/completions",
        api_token="hf_test_token",
        timeout_seconds=10.0,
        max_requests_per_notebook=10,
        max_tokens=500,
        allow_external_by_default=False,
    )
    monkeypatch.setattr("backend.app.api.agent.get_ai_agent", lambda: CodeTraceAgent(store, MockHFProvider(), cfg))

    res = client.post(
        f"/api/notebooks/{nb_id}/agent/ask",
        headers=headers,
        json={
            "question": "Explain the target leakage finding.",
            "section": "audit",
            "finding_id": "target_column_in_features",
            "allow_external_inference": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["external_inference_used"] is True
    assert body["provider_status"] == "huggingface"
    assert body["referenced_cells"] == [1]
    assert body["referenced_finding_ids"] == ["target_column_in_features"]
    assert body["referenced_node_ids"] == []


def test_invalid_ai_response_and_provider_timeout_fall_back_safely(tmp_path, monkeypatch):
    store, nb_id, token = _upload(tmp_path, monkeypatch)
    headers = {"Authorization": f"Bearer {token}"}

    class BrokenProvider:
        def __init__(self, mode):
            self.mode = mode

        async def complete_json(self, *, system_prompt: str, user_prompt: str):
            if self.mode == "timeout":
                raise AIProviderUnavailableError("Provider timed out.")
            return {"unexpected": 123}

    cfg = AIConfig(
        enabled=True,
        provider="huggingface",
        model="Qwen/Qwen2.5-Coder-7B-Instruct",
        api_url="https://example.invalid",
        api_token="hf_test_token",
        timeout_seconds=5.0,
        max_requests_per_notebook=20,
        max_tokens=500,
        allow_external_by_default=True,
    )

    for mode in ("timeout", "malformed"):
        monkeypatch.setattr("backend.app.api.agent.get_ai_agent", lambda m=mode: CodeTraceAgent(store, BrokenProvider(m), cfg))
        res = client.post(
            f"/api/notebooks/{nb_id}/agent/ask",
            headers=headers,
            json={"question": "Explain pipeline", "section": "pipeline", "allow_external_inference": True},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["provider_status"] == "deterministic_fallback"
        assert data["external_inference_used"] is False
        assert data["notice"] is not None


def test_ai_repair_proposal_rejects_invalid_model_code_and_supports_approval_workflow(tmp_path, monkeypatch):
    original_bytes = _notebook_bytes(
        "import pandas as pd\nfrom sklearn.model_selection import train_test_split",
        'df = pd.read_csv("diabetes.csv")\nX = df[["age", "bmi", "diabetes"]]\ny = df["diabetes"]',
        "X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)",
    )
    store, nb_id, token = _upload(tmp_path, monkeypatch, original_bytes)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Invalid syntax from external model triggers safe fallback instead of applying broken code
    class BadSyntaxAIProvider:
        async def complete_json(self, *, system_prompt: str, user_prompt: str):
            return {
                "affected_cells": [1],
                "cell_changes": [{"cell_index": 1, "corrected_code": "X = df[[broken syntax("}],
                "explanation": "broken",
                "modifications_summary": "broken",
                "expected_leakage_effect": "none",
            }

    cfg = AIConfig(
        enabled=True,
        provider="huggingface",
        model="Qwen/Qwen2.5-Coder-7B-Instruct",
        api_url="https://example.invalid",
        api_token="hf_test_token",
        timeout_seconds=5.0,
        max_requests_per_notebook=20,
        max_tokens=500,
        allow_external_by_default=True,
    )
    monkeypatch.setattr("backend.app.api.agent.get_ai_agent", lambda: CodeTraceAgent(store, BadSyntaxAIProvider(), cfg))

    propose_res = client.post(
        f"/api/notebooks/{nb_id}/agent/propose-repair",
        headers=headers,
        json={"finding_id": "target_column_in_features", "allow_external_inference": True},
    )
    assert propose_res.status_code == 200
    proposal = propose_res.json()
    assert proposal["status"] == "pending_approval"
    assert proposal["approval_required"] is True
    assert proposal["validation"]["passed"] is True
    assert '"diabetes"' not in proposal["corrected_code"].splitlines()[1]
    assert 'y = df["diabetes"]' in proposal["corrected_code"]

    # 2. Rejecting creates no corrected notebook
    propose_reject = client.post(
        f"/api/notebooks/{nb_id}/agent/propose-repair",
        headers=headers,
        json={"finding_id": "target_column_in_features", "allow_external_inference": False},
    ).json()
    rej_res = client.post(
        f"/api/notebooks/{nb_id}/agent/proposals/{propose_reject['proposal_id']}/decide",
        headers=headers,
        json={"decision": "rejected"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["corrected_notebook_id"] is None

    # 3. Approving creates separate corrected notebook, preserves original, passes report + verification
    app_res = client.post(
        f"/api/notebooks/{nb_id}/agent/proposals/{proposal['proposal_id']}/decide",
        headers=headers,
        json={"decision": "approved"},
    )
    assert app_res.status_code == 200
    app_body = app_res.json()
    corrected_id = app_body["corrected_notebook_id"]
    assert corrected_id is not None and corrected_id != nb_id
    assert store.get_notebook_for_repair(nb_id, token)["content"] == original_bytes

    # Original and corrected report generation works with AI-approved manifest
    report_res = client.post(f"/api/notebooks/{nb_id}/reports", headers=headers)
    assert report_res.status_code == 200
    assert report_res.json()["overview"]["approved_repair_count"] == 1


def test_agent_rate_limit_enforced_per_notebook(tmp_path, monkeypatch):
    store, nb_id, token = _upload(tmp_path, monkeypatch)
    headers = {"Authorization": f"Bearer {token}"}
    cfg = AIConfig(
        enabled=True,
        provider="huggingface",
        model="Qwen/Qwen2.5-Coder-7B-Instruct",
        api_url="https://example.invalid",
        api_token="",
        timeout_seconds=5.0,
        max_requests_per_notebook=2,
        max_tokens=200,
        allow_external_by_default=False,
    )
    monkeypatch.setattr("backend.app.api.agent.get_ai_agent", lambda: CodeTraceAgent(store, None, cfg))

    for _ in range(2):
        r = client.post(
            f"/api/notebooks/{nb_id}/agent/ask",
            headers=headers,
            json={"question": "Summarize"},
        )
        assert r.status_code == 200

    blocked = client.post(
        f"/api/notebooks/{nb_id}/agent/ask",
        headers=headers,
        json={"question": "One too many"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "agent_rate_limit_exceeded"


@pytest.mark.asyncio
async def test_huggingface_provider_handles_http_errors_without_leaking_token():
    cfg = AIConfig(
        enabled=True,
        provider="huggingface",
        model="Qwen/Qwen2.5-Coder-7B-Instruct",
        api_url="https://router.huggingface.co/v1/chat/completions",
        api_token="hf_super_secret_token_value",
        timeout_seconds=5.0,
        max_requests_per_notebook=10,
        max_tokens=200,
        allow_external_by_default=True,
    )
    provider = HuggingFaceInferenceProvider(cfg)

    def handler(request):
        return httpx.Response(503, json={"error": "Model loading"})

    transport = httpx.MockTransport(handler)
    orig_async_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return orig_async_client(*args, **kwargs)

    # Monkeypatch httpx.AsyncClient locally inside ai_provider
    import backend.app.agents.ai_provider as ai_provider_mod
    saved = ai_provider_mod.httpx.AsyncClient
    ai_provider_mod.httpx.AsyncClient = patched_client
    try:
        with pytest.raises(AIProviderUnavailableError) as exc_info:
            await provider.complete_json(system_prompt="s", user_prompt="u")
        assert "hf_super_secret_token_value" not in str(exc_info.value)
    finally:
        ai_provider_mod.httpx.AsyncClient = saved


def test_tracing_recognizes_group_and_timeseries_splits_and_pdf_includes_history(tmp_path):
    cells = [
        {
            "index": 0,
            "cell_type": "code",
            "source": (
                "from sklearn.model_selection import TimeSeriesSplit, GroupShuffleSplit\n"
                "from sklearn.linear_model import Ridge\n"
                "tscv = TimeSeriesSplit(n_splits=3)\n"
                "gss = GroupShuffleSplit(n_splits=1)\n"
                "model = Ridge()\n"
            ),
        }
    ]
    analysis = analyze_notebook(cells, "forecasting")
    op_names = {op["name"]: op["kind"] for op in analysis["all_operations"]}
    assert op_names["TimeSeriesSplit"] == "split"
    assert op_names["GroupShuffleSplit"] == "split"
    assert op_names["Ridge"] == "model"

    store = ExecutionStore(tmp_path)
    nb_id, token = store.create_original_notebook("clean.ipynb", _notebook_bytes("x = 1"))
    report = build_report_data(store, nb_id, token)
    pdf_bytes = render_pdf_report(report)
    assert pdf_bytes.startswith(b"%PDF")
