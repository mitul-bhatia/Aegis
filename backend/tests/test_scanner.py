import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.app.scanner.config import scan_next_config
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


def test_test_directories_are_not_scanned(tmp_path):
    """A fixture under tests/ is not attack surface, even when it calls eval."""
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "harness.ts").write_text("const out = eval(snippet);\n")
    assert run_fallback_pattern_scanner(str(tmp_path)) == []


def test_the_word_eval_inside_a_typescript_template_literal_is_not_a_finding(tmp_path):
    """`notebook eval (${mode})` in a test title is a string, not code execution."""
    sample = '''describe(`notebook eval (${mode})`, { timeout: 600_000 }, () => {
  run(mode);
});
'''
    (tmp_path / "titles.ts").write_text(sample)
    assert run_fallback_pattern_scanner(str(tmp_path)) == []


def test_real_typescript_eval_is_still_reported(tmp_path):
    sample = "export function run(input: string) {\n  return eval(input);\n}\n"
    (tmp_path / "real_eval.ts").write_text(sample)
    findings = run_fallback_pattern_scanner(str(tmp_path))
    assert len(findings) == 1
    assert findings[0]["vuln_type"] == "Dynamic Code Execution"
    assert findings[0]["line_start"] == 2


def test_hardcoded_secret_inside_a_string_is_still_reported(tmp_path):
    """String suppression must not hide the value of a secret assignment."""
    sample = "export const config = {\n  password: 'supersecret123456',\n};\n"
    (tmp_path / "config.ts").write_text(sample)
    findings = run_fallback_pattern_scanner(str(tmp_path))
    assert [f["vuln_type"] for f in findings] == ["Hardcoded Secret / API Key"]


def test_next_app_without_security_headers_is_reported(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies": {"next": "16.5.3"}}')
    (tmp_path / "next.config.ts").write_text(
        "import type { NextConfig } from 'next';\n"
        "const nextConfig: NextConfig = { devIndicators: false };\n"
        "export default nextConfig;\n"
    )
    findings = scan_next_config(str(tmp_path))
    types = {f["vuln_type"] for f in findings}
    assert "Missing Security Headers" in types
    assert "Framework Version Disclosure" in types
    header_finding = next(f for f in findings if f["vuln_type"] == "Missing Security Headers")
    assert header_finding["file"] == "next.config.ts"
    assert header_finding["severity"] == "MEDIUM"
    assert "Content-Security-Policy" in header_finding["description"]


def test_next_app_with_headers_and_no_version_banner_is_clean(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies": {"next": "16.5.3"}}')
    (tmp_path / "next.config.ts").write_text(
        "const securityHeaders = [\n"
        "  { key: 'Content-Security-Policy', value: \"frame-ancestors 'none'\" },\n"
        "  { key: 'X-Content-Type-Options', value: 'nosniff' },\n"
        "  { key: 'X-Frame-Options', value: 'DENY' },\n"
        "  { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },\n"
        "  { key: 'Permissions-Policy', value: 'camera=()' },\n"
        "  { key: 'Strict-Transport-Security', value: 'max-age=63072000' },\n"
        "];\n"
        "const nextConfig = { poweredByHeader: false, async headers() { return []; } };\n"
        "export default nextConfig;\n"
    )
    assert scan_next_config(str(tmp_path)) == []


def test_a_stub_csp_is_reported(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies": {"next": "16.5.3"}}')
    (tmp_path / "next.config.js").write_text(
        "module.exports = {\n"
        "  poweredByHeader: false,\n"
        "  headers: [{ source: '/:path*', headers: [\n"
        "    { key: 'Content-Security-Policy', value: 'upgrade-insecure-requests' },\n"
        "    { key: 'X-Content-Type-Options', value: 'nosniff' },\n"
        "    { key: 'X-Frame-Options', value: 'DENY' },\n"
        "    { key: 'Referrer-Policy', value: 'no-referrer' },\n"
        "    { key: 'Permissions-Policy', value: 'camera=()' },\n"
        "    { key: 'Strict-Transport-Security', value: 'max-age=1' },\n"
        "  ] }],\n"
        "};\n"
    )
    findings = scan_next_config(str(tmp_path))
    assert [f["vuln_type"] for f in findings] == ["Empty Content-Security-Policy"]


def test_a_project_that_is_not_next_gets_no_config_findings(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies": {"react": "19.2.8"}}')
    assert scan_next_config(str(tmp_path)) == []


def test_missing_hsts_is_a_low_finding_but_not_when_vercel_sets_it(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies": {"next": "16.5.3"}}')
    (tmp_path / "next.config.ts").write_text(
        "const nextConfig = { poweredByHeader: false, headers: [{ source: '/:path*', headers: [\n"
        "  { key: 'Content-Security-Policy', value: \"frame-ancestors 'none'\" },\n"
        "  { key: 'X-Content-Type-Options', value: 'nosniff' },\n"
        "  { key: 'X-Frame-Options', value: 'DENY' },\n"
        "  { key: 'Referrer-Policy', value: 'no-referrer' },\n"
        "  { key: 'Permissions-Policy', value: 'camera=()' },\n"
        "] }] };\n"
        "export default nextConfig;\n"
    )
    assert [f["vuln_type"] for f in scan_next_config(str(tmp_path))] == ["No HSTS Header"]
    (tmp_path / "vercel.json").write_text('{"crons": []}')
    assert scan_next_config(str(tmp_path)) == []
