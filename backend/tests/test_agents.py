import json
import sys
import os

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.app.agents import reviewer
from backend.app.rag.call_site import build_call_site_context, contract_warning, defined_symbols
from backend.app.pipeline import orchestrator


def test_reviewer_reports_unavailable_when_the_model_returns_nothing(monkeypatch):
    calls = {"n": 0}

    def empty(*_args, **_kwargs):
        calls["n"] += 1
        return ""

    monkeypatch.setattr(reviewer, "get_llm_response", empty)

    verdict = reviewer.review_patch_safety(
        file_path="uploads.service.ts",
        original_code="const a = 1;\n",
        patched_code="const a = 2;\n",
        vuln_type="Insecure Cryptographic Algorithm",
    )

    assert verdict["is_safe"] is False
    assert verdict["verdict"] == "unavailable"
    assert calls["n"] == reviewer.REVIEW_ATTEMPTS


def test_reviewer_accepts_a_real_verdict(monkeypatch):
    monkeypatch.setattr(
        reviewer,
        "get_llm_response",
        lambda **_kwargs: '{"is_safe": true, "feedback": "Parameterised query, behaviour preserved."}',
    )

    verdict = reviewer.review_patch_safety(
        file_path="app.py",
        original_code="def f():\n    return 1\n",
        patched_code="def f():\n    return 2\n",
        vuln_type="SQL Injection",
    )

    assert verdict["verdict"] == "safe"
    assert verdict["is_safe"] is True


def test_reviewer_rejects_an_unchanged_patch_without_calling_the_model(monkeypatch):
    def explode(**_kwargs):
        raise AssertionError("the model must not be called for a no-op patch")

    monkeypatch.setattr(reviewer, "get_llm_response", explode)

    verdict = reviewer.review_patch_safety(
        file_path="app.py",
        original_code="def f():\n    return 1\n",
        patched_code="def f():\n    return 1\n",
        vuln_type="SQL Injection",
    )

    assert verdict["verdict"] == "unsafe"
    assert "identical" in verdict["feedback"]


def test_reviewer_rejects_unbalanced_typescript():
    verdict = reviewer.review_patch_safety(
        file_path="service.ts",
        original_code="export function f() { return 1; }\n",
        patched_code="export function f() { return 2;\n",
        vuln_type="Insecure Cryptographic Algorithm",
    )

    assert verdict["verdict"] == "unsafe"
    assert "brackets" in verdict["feedback"]


def test_call_site_context_finds_how_the_function_is_used(tmp_path):
    (tmp_path / "uploads.service.ts").write_text(
        "export function createCloudinarySignature(parameters, apiSecret) {\n  return 1;\n}\n"
    )
    (tmp_path / "uploads.controller.ts").write_text(
        "import { createCloudinarySignature } from './uploads.service';\n"
        "const signature = createCloudinarySignature(params, secret);\n"
    )

    context = build_call_site_context(
        str(tmp_path),
        "uploads.service.ts",
        "export function createCloudinarySignature(parameters, apiSecret) {\n  return 1;\n}\n",
    )

    assert "uploads.controller.ts" in context
    assert "createCloudinarySignature(params, secret)" in context


def test_contract_warning_fires_on_signing_code():
    warning = contract_warning("crypto.createHash('sha1').update(base + secret)")
    assert "external contract" in warning


def test_contract_warning_is_quiet_on_plain_code():
    assert contract_warning("const total = items.length;") == ""


def test_defined_symbols_reads_python_and_typescript():
    python_names = defined_symbols("def alpha():\n    pass\n\nclass B:\n    def beta(self):\n        pass\n")
    assert "alpha" in python_names and "beta" in python_names

    ts_names = defined_symbols("export async function gamma() {}\nconst delta = () => 1;\n")
    assert "gamma" in ts_names and "delta" in ts_names


class _FakeScan:
    def __init__(self, findings_json):
        self.findings_json = findings_json
        self.vulnerability_type = "Fallback Type"


def test_primary_finding_description_uses_the_finding_not_the_status_line():
    scan = _FakeScan(
        json.dumps(
            [
                {
                    "vuln_type": "Insecure Cryptographic Algorithm",
                    "severity": "MEDIUM",
                    "file": "backend/src/modules/uploads/uploads.service.ts",
                    "line_start": 71,
                    "description": "SHA1 is a weak hash.",
                    "relevant_code": "crypto.createHash('sha1')",
                }
            ]
        )
    )

    description = orchestrator._primary_finding_description(scan)

    assert "SHA1 is a weak hash." in description
    assert "uploads.service.ts:71" in description
    assert "synthesizing" not in description
