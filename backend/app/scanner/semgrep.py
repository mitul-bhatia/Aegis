import os
import re
import json
import shutil
import logging
import subprocess
import tokenize
from io import StringIO
from typing import Dict, List, Any, Optional, Tuple

from backend.app.config import settings
from backend.app.scanner.config import run_config_scan

logger = logging.getLogger("aegis.scanner.semgrep")

# Rule packs that actually exist in the Semgrep registry.
#
# `p/owasp-top-10` was retired upstream: semgrep.dev/c/p/owasp-top-10 answers 404,
# which makes semgrep exit with "invalid configuration file found" and zero results.
# The old code passed that pack first, so every scan silently fell through to the
# four regex patterns at the bottom of this module. `p/owasp-top-ten` is the
# current name, and the JS/TS packs are what a TypeScript codebase actually needs.
SEMGREP_CONFIGS: Tuple[str, ...] = (
    "p/owasp-top-ten",
    "p/security-audit",
    "p/typescript",
    "p/javascript",
    "p/nodejsscan",
)

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".next",
    ".nuxt",
    "venv",
    ".venv",
    "__pycache__",
    ".turbo",
    ".cache",
    "vendor",
    # Test trees are not attack surface. A fixture that calls eval, or a test title
    # that happens to contain the word, is not a vulnerability in the product.
    "tests",
    "test",
    "__tests__",
    "__mocks__",
    "spec",
    "e2e",
    "fixtures",
}

# Test files are not attack surface: a hardcoded "password" fixture in a test is
# not a finding, and reporting it trains people to ignore the scanner.
SKIP_FILE_PATTERNS = (
    re.compile(r"(^|/)test_.*\.py$"),
    re.compile(r"_test\.py$"),
    re.compile(r"(^|/)conftest\.py$"),
    re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx)$"),
    # Test support files (fixtures, setup, factories) carry dummy credentials by
    # design. Reporting them buries the real findings.
    re.compile(r"(^|/)(test|tests|__tests__|spec|fixtures)/"),
)

SCANNABLE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx"}

# njsscan ships "good.*" rules that fire when a security header is *present*.
# They are informational positives, never vulnerabilities.
IGNORED_RULE_FRAGMENTS = (".good.",)

SEMGREP_SEVERITY = {"ERROR": "HIGH", "WARNING": "MEDIUM", "INFO": "LOW"}

# Filled in by run_static_scan so callers can report which engine really ran.
LAST_SCAN_STATUS: Dict[str, Any] = {}


def get_last_scan_status() -> Dict[str, Any]:
    """Return what the most recent static analysis actually did."""
    return dict(LAST_SCAN_STATUS)


def _record_status(**values: Any) -> None:
    LAST_SCAN_STATUS.clear()
    LAST_SCAN_STATUS.update(values)


def semgrep_available() -> bool:
    return shutil.which("semgrep") is not None


# Semgrep over a million-line repository does not finish inside any sane budget.
# Scanning an explicit, capped file list keeps the run bounded, and the cap is
# reported rather than hidden.
# Measured throughput on one core: about 4 source files per second, roughly
# 34 KB/s. These caps hold a scan to about two minutes of semgrep work; the
# fallback scanner then covers the rest of the tree.
SEMGREP_MAX_FILES = int(os.getenv("AEGIS_SEMGREP_MAX_FILES", "400"))
SEMGREP_MAX_BYTES = int(os.getenv("AEGIS_SEMGREP_MAX_BYTES", "2500000"))


def _select_files_for_semgrep(files: List[str]) -> List[str]:
    selected: List[str] = []
    total_bytes = 0
    for path in files:
        if len(selected) >= SEMGREP_MAX_FILES:
            break
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if total_bytes + size > SEMGREP_MAX_BYTES and selected:
            break
        selected.append(path)
        total_bytes += size
    return selected


def _collect_scannable_files(repo_dir: str) -> List[str]:
    collected: List[str] = []
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if os.path.splitext(name)[1].lower() not in SCANNABLE_EXTENSIONS:
                continue
            full_path = os.path.join(root, name)
            rel_path = os.path.relpath(full_path, repo_dir)
            if _should_skip(rel_path):
                continue
            collected.append(full_path)
    collected.sort()
    return collected


def _should_skip(rel_path: str) -> bool:
    parts = rel_path.split(os.sep)
    if any(part in SKIP_DIRS for part in parts[:-1]):
        return True
    return any(pattern.search(rel_path) for pattern in SKIP_FILE_PATTERNS)


def run_semgrep_scan(repo_dir: str) -> List[Dict[str, Any]]:
    """
    Run the Semgrep CLI with registry rule packs and return normalised findings.
    Returns an empty list (and records why) when semgrep is missing or fails.
    """
    if not semgrep_available():
        logger.warning("Semgrep CLI is not installed; using the built-in pattern scanner only.")
        return []

    scannable_files = _collect_scannable_files(repo_dir)
    if not scannable_files:
        return []

    files_for_semgrep = _select_files_for_semgrep(scannable_files)
    if len(files_for_semgrep) < len(scannable_files):
        logger.warning(
            "Semgrep will scan %s of %s source files (file/byte budget); the pattern "
            "scanner covers the whole tree.",
            len(files_for_semgrep),
            len(scannable_files),
        )

    cmd: List[str] = ["semgrep", "scan"]
    for config in SEMGREP_CONFIGS:
        cmd.extend(["--config", config])
    cmd.extend(
        [
            "--json",
            "--quiet",
            "--metrics=off",
            "--disable-version-check",
            # Bound the work per file and per rule so one huge or minified file
            # cannot stall a scan of a large repository.
            "--max-target-bytes",
            "1000000",
            "--timeout",
            "20",
            "--jobs",
            "2",
        ]
    )
    cmd.extend(files_for_semgrep)

    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=settings.SEMGREP_TIMEOUT,
            check=False,
        )
    except (subprocess.SubprocessError, FileNotFoundError) as e:
        logger.warning(f"Semgrep CLI unavailable or timed out ({e}). Running AST pattern fallback...")
        return []

    if not res.stdout.strip():
        logger.warning(
            "Semgrep produced no JSON (exit %s): %s",
            res.returncode,
            (res.stderr or "").strip()[:500],
        )
        return []

    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError as e:
        logger.warning(f"Could not parse semgrep output ({e}). Running AST pattern fallback...")
        return []

    for err in data.get("errors", [])[:5]:
        logger.warning("Semgrep reported an error: %s", str(err.get("message", ""))[:300])

    findings: List[Dict[str, Any]] = []
    for result in data.get("results", []):
        check_id = result.get("check_id", "security-audit")
        if any(fragment in check_id for fragment in IGNORED_RULE_FRAGMENTS):
            continue

        rel_path = os.path.relpath(result.get("path", ""), repo_dir)
        if _should_skip(rel_path):
            continue

        raw_severity = str(result.get("extra", {}).get("severity", "")).upper()
        findings.append(
            {
                "file": rel_path,
                "line_start": result.get("start", {}).get("line", 1),
                "line_end": result.get("end", {}).get("line", 1),
                "vuln_type": check_id,
                "severity": SEMGREP_SEVERITY.get(raw_severity, "MEDIUM"),
                "description": result.get("extra", {}).get("message", ""),
                "code_snippet": result.get("extra", {}).get("lines", ""),
            }
        )

    if findings:
        logger.info(f"Semgrep found {len(findings)} issues.")
    return findings


def _python_ignored_spans(source: str) -> Dict[int, List[Tuple[int, int]]]:
    """
    Map 1-based line number -> list of (start_col, end_col) spans that are string
    literals or comments. Used to stop the regex scanner from reporting sample
    code quoted in a prompt, docstring or comment as a live vulnerability.
    """
    spans: Dict[int, List[Tuple[int, int]]] = {}
    token_types = {tokenize.STRING, tokenize.COMMENT}
    if hasattr(tokenize, "FSTRING_MIDDLE"):
        token_types.add(tokenize.FSTRING_MIDDLE)

    try:
        for tok in tokenize.generate_tokens(StringIO(source).readline):
            if tok.type not in token_types:
                continue
            (start_row, start_col), (end_row, end_col) = tok.start, tok.end
            for row in range(start_row, end_row + 1):
                col_start = start_col if row == start_row else 0
                col_end = end_col if row == end_row else 10 ** 6
                spans.setdefault(row, []).append((col_start, col_end))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return {}
    return spans


def _inside_span(spans: List[Tuple[int, int]], column: int) -> bool:
    return any(start <= column < end for start, end in spans)


def _js_non_code_spans(
    line: str, in_block_comment: bool, in_template: bool
) -> Tuple[List[Tuple[int, int]], bool, bool]:
    """
    Return the character spans on this line that are not executable code: string
    literals, template literals and comments. Also returns the block-comment and
    template state carried to the next line.

    This is what stops the word "eval" inside a test title, or `eval(` quoted in a
    template string, from being reported as code execution. Only the match's start
    position is tested against these spans, so a rule that keys on real code such as
    `password: 'value'` still fires, because that match starts at the identifier.
    """
    spans: List[Tuple[int, int]] = []
    index = 0
    length = len(line)
    quote: Optional[str] = "`" if in_template else None
    start = 0

    while index < length:
        char = line[index]

        if in_block_comment:
            end = line.find("*/", index)
            if end == -1:
                spans.append((0, length))
                return spans, True, False
            spans.append((index, end + 2))
            index = end + 2
            in_block_comment = False
            continue

        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                spans.append((start, index + 1))
                quote = None
                index += 1
                continue
            index += 1
            continue

        if char in "'\"`":
            quote = char
            start = index
            index += 1
            continue

        if char == "/" and index + 1 < length:
            next_char = line[index + 1]
            if next_char == "/":
                spans.append((index, length))
                return spans, False, False
            if next_char == "*":
                in_block_comment = True
                index += 2
                continue

        index += 1

    if quote == "`":
        # An unterminated backtick continues onto the next line.
        spans.append((start, length))
        return spans, False, True
    if quote:
        # A single- or double-quoted string cannot span lines; treat the rest of the
        # line as string content rather than guessing.
        spans.append((start, length))

    return spans, in_block_comment, False


FALLBACK_PATTERNS: List[Dict[str, Any]] = [
    {
        "id": "python.sqli.raw-query-string-format",
        "type": "SQL Injection",
        "severity": "CRITICAL",
        "extensions": {".py"},
        "regex": re.compile(
            r"(cursor\.execute|execute_query|db\.execute)\s*\(\s*(f[\"'].*SELECT.*\{|[\"'].*SELECT.*%|\s*[\"'].*SELECT.*\+\s*\w+)",
            re.IGNORECASE,
        ),
        "description": "Unsanitized dynamic parameter concatenation detected inside raw SQL query execution.",
    },
    {
        "id": "python.rce.os-system-command",
        "type": "Command Injection (RCE)",
        "severity": "CRITICAL",
        "extensions": {".py"},
        "regex": re.compile(
            r"(os\.system|subprocess\.Popen|subprocess\.run|eval|exec)\s*\(\s*(f[\"']|.*format\(|.*\+\s*\w+)",
            re.IGNORECASE,
        ),
        "description": "User-controllable input passed directly to an OS shell command or dynamic code evaluator.",
    },
    {
        # The rule above only catches a command built inline. `os.system(cmd)` with
        # cmd assembled elsewhere is the far more common shape, and a million-line
        # test repository full of it produced zero findings.
        "id": "python.rce.shell-command-from-variable",
        "type": "Command Injection (RCE)",
        "severity": "HIGH",
        "extensions": {".py"},
        "regex": re.compile(
            r"(os\.system|os\.popen)\s*\(\s*[A-Za-z_]\w*\s*\)|subprocess\.\w+\s*\([^)]*shell\s*=\s*True",
        ),
        "description": "A shell command is executed from a variable or with shell=True, so request data reaching it runs as a shell command.",
    },
    {
        "id": "generic.secret.hardcoded-assignment",
        "type": "Hardcoded Secret / API Key",
        "severity": "HIGH",
        "extensions": {".py", ".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(
            r"\b(?:api[_-]?key|secret[_-]?key|jwt[_-]?secret|access[_-]?token|refresh[_-]?token|"
            r"private[_-]?key|client[_-]?secret|password)\b\s*[:=]\s*['\"][A-Za-z0-9_\-./+]{12,}['\"]",
            re.IGNORECASE,
        ),
        "description": "High-entropy API key or plaintext credential embedded directly in source code.",
    },
    {
        # Catches the class of bug that ships a working default credential with the
        # repository: z.string().default('default_refresh_secret') signs real tokens
        # with a value anyone can read in the source.
        "id": "generic.secret.insecure-default-fallback",
        "type": "Insecure Default Secret",
        "severity": "HIGH",
        "extensions": {".py", ".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(
            r"\.default\(\s*['\"][^'\"]*(?:secret|token|password|api[_-]?key)[^'\"]*['\"]\s*\)",
            re.IGNORECASE,
        ),
        "description": "A credential falls back to a hardcoded default, so a missing environment variable silently authenticates with a value that is public in the repository.",
    },
    {
        "id": "generic.jwt.verify-without-algorithms",
        "type": "JWT Verification Without Algorithm Pinning",
        "severity": "MEDIUM",
        "extensions": {".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(r"jwt\.verify\s*\("),
        "absent": re.compile(r"algorithms", re.IGNORECASE),
        "absent_window": 2,
        "description": "jwt.verify is called without an explicit algorithms allow-list, which leaves the accepted algorithm up to the token's own header.",
    },
    {
        "id": "generic.xss.dangerously-set-inner-html",
        "type": "Cross-Site Scripting (XSS)",
        "severity": "HIGH",
        "extensions": {".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(r"dangerouslySetInnerHTML"),
        "description": "Raw HTML is injected into the DOM. Any user-controlled value reaching this prop is a script injection sink.",
    },
    {
        "id": "generic.rce.dynamic-code-evaluation",
        "type": "Dynamic Code Execution",
        "severity": "HIGH",
        "extensions": {".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(r"(?<![\w.])(?:eval|new\s+Function)\s*\("),
        "description": "String-to-code evaluation executes whatever reaches it as JavaScript.",
    },
    {
        "id": "generic.rce.shell-exec-with-dynamic-command",
        "type": "Command Injection (RCE)",
        "severity": "HIGH",
        "extensions": {".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(r"\b(?:exec|execSync)\s*\(\s*(?:`[^`]*\$\{|[^)]*\+\s*)"),
        "description": "A shell command is built from a template or concatenation, so request data reaching it runs as a shell command.",
    },
    {
        "id": "generic.tls.verification-disabled",
        "type": "TLS Verification Disabled",
        "severity": "HIGH",
        "extensions": {".py", ".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(
            r"rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED\s*[:=]\s*['\"]?0|verify\s*=\s*False",
            re.IGNORECASE,
        ),
        "description": "TLS certificate validation is turned off, so any network attacker can impersonate the remote service.",
    },
    {
        "id": "generic.nosql.where-operator",
        "type": "NoSQL Injection",
        "severity": "MEDIUM",
        "extensions": {".js", ".jsx", ".ts", ".tsx"},
        "regex": re.compile(r"\$where\s*:"),
        "description": "MongoDB $where evaluates JavaScript inside the database; request data reaching it can execute server-side code.",
    },
    {
        "id": "python.ssrf.requests-unvalidated-url",
        "type": "Server-Side Request Forgery (SSRF)",
        "severity": "MEDIUM",
        "extensions": {".py"},
        "regex": re.compile(
            r"requests\.(get|post|put|delete)\s*\(\s*(request\.(args|json|GET|POST)|url\s*=\s*\w+)",
            re.IGNORECASE,
        ),
        "description": "Outbound HTTP request initiated directly to an unvalidated, user-supplied URL.",
    },
]


def run_fallback_pattern_scanner(repo_dir: str) -> List[Dict[str, Any]]:
    """
    Regex scanner used when semgrep cannot run. It skips test files and, for
    Python, ignores matches that sit inside a string literal (a prompt or docstring
    containing sample SQL is documentation, not a vulnerability).
    """
    findings: List[Dict[str, Any]] = []

    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for file_name in files:
            extension = os.path.splitext(file_name)[1].lower()
            if extension not in SCANNABLE_EXTENSIONS:
                continue

            full_path = os.path.join(root, file_name)
            rel_path = os.path.relpath(full_path, repo_dir)
            if _should_skip(rel_path):
                continue

            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as handle:
                    lines = handle.readlines()
            except OSError as e:
                logger.debug(f"Could not scan file {full_path}: {e}")
                continue

            ignored_spans = _python_ignored_spans("".join(lines)) if extension == ".py" else {}
            in_block_comment = False
            in_template = False

            for line_number, line in enumerate(lines, 1):
                line_spans: List[Tuple[int, int]] = []
                if extension != ".py":
                    line_spans, in_block_comment, in_template = _js_non_code_spans(
                        line, in_block_comment, in_template
                    )

                for pattern in FALLBACK_PATTERNS:
                    extensions = pattern.get("extensions")
                    if extensions and extension not in extensions:
                        continue

                    match = pattern["regex"].search(line)
                    if not match:
                        continue

                    if extension == ".py" and _inside_span(
                        ignored_spans.get(line_number, []), match.start()
                    ):
                        continue

                    if extension != ".py" and _inside_span(line_spans, match.start()):
                        continue

                    absent = pattern.get("absent")
                    if absent is not None:
                        window = pattern.get("absent_window", 1)
                        context = "".join(lines[line_number - 1 : line_number - 1 + window])
                        if absent.search(context):
                            continue

                    findings.append(
                        {
                            "file": rel_path,
                            "line_start": line_number,
                            "line_end": line_number,
                            "vuln_type": pattern["type"],
                            "severity": pattern["severity"],
                            "description": pattern["description"],
                            "code_snippet": line.strip(),
                        }
                    )

    return findings


def _dedupe(findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    unique: List[Dict[str, Any]] = []
    for finding in findings:
        key = (finding["file"], finding["line_start"], finding["vuln_type"].lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique


def _collect_scannable_files_count(repo_dir: str) -> int:
    return len(_collect_scannable_files(repo_dir))


def run_static_scan(repo_dir: str) -> List[Dict[str, Any]]:
    """
    Full static pass: semgrep rule packs first, built-in patterns on top.
    Records which engine produced results so the pipeline can say so out loud.
    """
    semgrep_findings = run_semgrep_scan(repo_dir)
    fallback_findings = run_fallback_pattern_scanner(repo_dir)
    config_findings = run_config_scan(repo_dir)
    merged = _dedupe(semgrep_findings + fallback_findings + config_findings)

    _record_status(
        semgrep_available=semgrep_available(),
        semgrep_ok=bool(semgrep_findings),
        semgrep_findings=len(semgrep_findings),
        fallback_findings=len(fallback_findings),
        config_findings=len(config_findings),
        total=len(merged),
        files_scanned_by_semgrep=len(_select_files_for_semgrep(_collect_scannable_files(repo_dir))),
        files_total=_collect_scannable_files_count(repo_dir),
    )
    logger.info(
        "Static scan: semgrep=%s findings, built-in patterns=%s findings, config=%s findings, total=%s",
        len(semgrep_findings),
        len(fallback_findings),
        len(config_findings),
        len(merged),
    )
    return merged
