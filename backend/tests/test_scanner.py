import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.app.scanner.semgrep import (
    _dedupe,
    run_fallback_pattern_scanner,
)


def test_sample_code_inside_a_python_string_is_not_a_finding(tmp_path):
    """A prompt or docstring that quotes vulnerable sample code is documentation."""
    sample = '''FINDER_PROMPT = """
Return JSON. Example vulnerable line:
    cursor.execute(f"SELECT * FROM users WHERE name={username}")
"""


def safe():
    return 1
'''
    (tmp_path / "prompt_only.py").write_text(sample)
    assert run_fallback_pattern_scanner(str(tmp_path)) == []


def test_real_python_sql_injection_is_still_reported(tmp_path):
    sample = '''def lookup(cursor, username):
    cursor.execute(f"SELECT * FROM users WHERE name={username}")
'''
    (tmp_path / "real_sqli.py").write_text(sample)
    findings = run_fallback_pattern_scanner(str(tmp_path))
    assert len(findings) == 1
    assert findings[0]["vuln_type"] == "SQL Injection"
    assert findings[0]["file"] == "real_sqli.py"
    assert findings[0]["line_start"] == 2


def test_typescript_auth_findings_are_detected(tmp_path):
    sample = '''import { z } from 'zod';
import jwt from 'jsonwebtoken';

const envSchema = z.object({
  JWT_REFRESH_SECRET: z.string().min(16).default('default_refresh_secret'),
});

export function readToken(token: string) {
  return jwt.verify(token, process.env.JWT_ACCESS_SECRET as string);
}

export function readTokenPinned(token: string) {
  return jwt.verify(token, process.env.JWT_ACCESS_SECRET as string, { algorithms: ['HS256'] });
}
'''
    (tmp_path / "auth.ts").write_text(sample)
    findings = run_fallback_pattern_scanner(str(tmp_path))
    types = sorted(f["vuln_type"] for f in findings)

    assert "Insecure Default Secret" in types
    assert "JWT Verification Without Algorithm Pinning" in types
    # Only the unpinned call is a finding.
    unpinned = [f for f in findings if f["vuln_type"] == "JWT Verification Without Algorithm Pinning"]
    assert len(unpinned) == 1
    assert unpinned[0]["line_start"] == 9


def test_jwt_options_on_the_next_line_are_not_a_false_positive(tmp_path):
    sample = '''function read(token) {
  return jwt.verify(token, secret, {
    algorithms: ['HS256'],
  });
}
'''
    (tmp_path / "pinned.js").write_text(sample)
    findings = run_fallback_pattern_scanner(str(tmp_path))
    assert [f for f in findings if f["vuln_type"] == "JWT Verification Without Algorithm Pinning"] == []


def test_test_files_are_not_scanned(tmp_path):
    sample = 'export const x = <div dangerouslySetInnerHTML={{ __html: body }} />;\n'
    (tmp_path / "component.test.tsx").write_text(sample)
    (tmp_path / "component.spec.ts").write_text("eval(input);\n")
    assert run_fallback_pattern_scanner(str(tmp_path)) == []


def test_dedupe_keeps_one_row_per_file_line_and_type():
    findings = [
        {"file": "a.ts", "line_start": 3, "vuln_type": "SQL Injection"},
        {"file": "a.ts", "line_start": 3, "vuln_type": "sql injection"},
        {"file": "a.ts", "line_start": 4, "vuln_type": "SQL Injection"},
    ]
    assert len(_dedupe(findings)) == 2


def test_sample_code_in_a_python_comment_is_not_a_finding(tmp_path):
    sample = '''# Example of the bug we fixed: z.string().default('default_refresh_secret')
def healthy():
    return True
'''
    (tmp_path / "notes.py").write_text(sample)
    assert run_fallback_pattern_scanner(str(tmp_path)) == []


def test_sample_code_in_a_javascript_block_comment_is_not_a_finding(tmp_path):
    sample = '''/*
  const before = jwt.verify(token, secret);
*/
export const after = 1;
'''
    (tmp_path / "notes.ts").write_text(sample)
    assert run_fallback_pattern_scanner(str(tmp_path)) == []


def test_test_support_files_are_skipped(tmp_path):
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "setup.ts").write_text(
        "process.env.JWT_ACCESS_SECRET = 'dummy_secret_1234567890';\n"
    )
    assert run_fallback_pattern_scanner(str(tmp_path)) == []
