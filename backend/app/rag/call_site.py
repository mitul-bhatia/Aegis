import os
import re
import logging
from typing import List

logger = logging.getLogger("aegis.rag.call_site")

# Files larger than this are unlikely to be useful call-site evidence and are
# expensive to read on a big repository.
MAX_FILE_BYTES = 262144

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".next",
    "venv",
    ".venv",
    "__pycache__",
}

# Names of external mechanisms whose semantics must not be changed by a security
# patch without a human deciding. Cloudinary's upload signature is the case that
# produced a breaking patch on 26 Dec 2026: the engineer swapped a hex hash of
# `signatureBase + apiSecret` for an HMAC, which the provider does not accept.
CONTRACT_MARKERS = (
    "createHash",
    "createHmac",
    "signature",
    "sign(",
    "webhook",
    "encrypt",
    "decrypt",
    "base64",
)

FUNCTION_PATTERNS = (
    re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(", re.MULTILINE),
    re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)\s*\(", re.MULTILINE),
    re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?\(", re.MULTILINE),
    re.compile(r"^\s*(?:public|private|protected)\s+(?:async\s+)?([A-Za-z_]\w*)\s*\(", re.MULTILINE),
)


def defined_symbols(source: str) -> List[str]:
    """Names of the functions defined in this file, in source order, deduplicated."""
    names: List[str] = []
    for pattern in FUNCTION_PATTERNS:
        for match in pattern.finditer(source):
            name = match.group(1)
            if name not in names and name not in {"constructor"}:
                names.append(name)
    return names


def build_call_site_context(
    repo_dir: str,
    file_path: str,
    original_code: str,
    max_matches: int = 8,
) -> str:
    """
    Find where the functions defined in `file_path` are called elsewhere in the
    repository, so the patch agent sees the contract it has to keep rather than
    just the one function body.
    """
    names = defined_symbols(original_code)
    if not names or not repo_dir or not os.path.isdir(repo_dir):
        return ""

    call_pattern = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\s*\(")
    matches: List[str] = []
    seen = set()

    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            full_path = os.path.join(root, name)
            rel_path = os.path.relpath(full_path, repo_dir)
            if rel_path == file_path:
                continue
            if os.path.splitext(name)[1].lower() not in {".py", ".ts", ".tsx", ".js", ".jsx"}:
                continue
            try:
                if os.path.getsize(full_path) > MAX_FILE_BYTES:
                    continue
                with open(full_path, "r", encoding="utf-8", errors="replace") as handle:
                    for line_number, line in enumerate(handle, 1):
                        found = call_pattern.search(line)
                        if not found:
                            continue
                        key = (rel_path, line_number)
                        if key in seen:
                            continue
                        seen.add(key)
                        matches.append(f"{rel_path}:{line_number}: {line.strip()[:180]}")
                        if len(matches) >= max_matches:
                            return "\n".join(matches)
            except OSError:
                continue

    return "\n".join(matches)


def contract_warning(*texts: str) -> str:
    """
    Return a warning when the code touches an external signing/encoding contract,
    because changing those breaks a provider rather than fixing a vulnerability.
    """
    haystack = "\n".join(t for t in texts if t)
    lowered = haystack.lower()
    hits = [marker for marker in CONTRACT_MARKERS if marker.lower() in lowered]
    if not hits:
        return ""
    return (
        "This code participates in an external contract (" + ", ".join(sorted(set(hits))) + "). "
        "Do not change the wire format, hash algorithm or signature scheme unless the "
        "vulnerability is in that scheme itself; a provider or client verifies it."
    )
