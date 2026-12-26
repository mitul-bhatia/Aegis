import subprocess
import sys
import os

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import backend.app.rag.tree_indexer as tree_indexer
from backend.app.pipeline import orchestrator


def test_indexer_stops_at_the_file_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_indexer, "MAX_INDEXED_FILES", 3)
    for index in range(6):
        (tmp_path / f"module_{index}.py").write_text("def handler():\n    return 1\n")

    result = tree_indexer.index_repository_structure(str(tmp_path))

    assert result["truncated"] is True
    assert result["indexed_files"] == 3


def test_indexer_skips_files_over_the_size_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_indexer, "MAX_INDEXED_FILE_BYTES", 100)
    (tmp_path / "small.py").write_text("def tiny():\n    return 1\n")
    (tmp_path / "huge.py").write_text("def big():\n    return 1\n" + "#" * 500 + "\n")

    result = tree_indexer.index_repository_structure(str(tmp_path))

    assert "small.py" in result["file_symbols"]
    assert "huge.py" not in result["file_symbols"]
    assert result["skipped_large_files"] == 1


def test_clone_timeout_fails_the_scan_instead_of_scanning_another_tree(tmp_path, monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd="git clone", timeout=1)

    monkeypatch.setattr(orchestrator.subprocess, "run", timeout)

    with pytest.raises(RuntimeError) as error:
        orchestrator.clone_repo_ephemeral("owner/repo", None, str(tmp_path / "clone"))

    assert "did not finish" in str(error.value)


def test_clone_producing_no_files_fails_the_scan(tmp_path, monkeypatch):
    def empty_clone(*_args, **_kwargs):
        return subprocess.CompletedProcess(args=[], returncode=1, stdout=b"", stderr=b"repository not found")

    monkeypatch.setattr(orchestrator.subprocess, "run", empty_clone)
    target = tmp_path / "clone"
    target.mkdir()

    with pytest.raises(RuntimeError) as error:
        orchestrator.clone_repo_ephemeral("owner/missing", None, str(target))

    assert "produced no files" in str(error.value)


def test_reviewer_fails_closed_when_its_model_call_fails(monkeypatch):
    from backend.app.agents import reviewer

    def broken(*_args, **_kwargs):
        raise RuntimeError("LLM request failed: No valid Groq keys available")

    monkeypatch.setattr(reviewer, "get_llm_response", broken)

    verdict = reviewer.review_patch_safety(
        file_path="app.py",
        original_code="def f():\n    return 1\n",
        patched_code="def f():\n    return 2\n",
        vuln_type="SQL Injection",
    )

    assert verdict["is_safe"] is False
