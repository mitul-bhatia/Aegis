"""
Config-level checks: the classes of problem a source pattern cannot see.

A Next.js site can be free of every pattern the scanner knows and still ship with
no security headers at all, because headers live in `next.config` rather than in
anything a regex over application code would read. This module reads the project
configuration instead, so a TypeScript target gets findings that are true rather
than a wall of false positives from the rule packs.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

NEXT_CONFIG_CANDIDATES: Tuple[str, ...] = (
    "next.config.ts",
    "next.config.mts",
    "next.config.js",
    "next.config.mjs",
    "next.config.cjs",
)

# Header name as it must appear in the config, and the header as people know it.
SECURITY_HEADERS: Tuple[Tuple[str, str], ...] = (
    ("content-security-policy", "Content-Security-Policy"),
    ("x-content-type-options", "X-Content-Type-Options"),
    ("x-frame-options", "X-Frame-Options"),
    ("referrer-policy", "Referrer-Policy"),
    ("permissions-policy", "Permissions-Policy"),
)

# Hosts that send HSTS for you. A Vercel project that omits it is not a finding,
# because Vercel already answers every request with max-age=63072000.
HOSTS_THAT_SET_HSTS = ("vercel.json",)

# Directives that make a CSP worth having. A CSP without any of them is a stub.
CSP_MEANINGFUL_DIRECTIVES: Tuple[str, ...] = (
    "default-src",
    "script-src",
    "frame-ancestors",
    "object-src",
    "base-uri",
    "form-action",
)


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def _declares_next(repo_dir: str) -> bool:
    """True when package.json lists next as a dependency or devDependency."""
    raw = _read_text(os.path.join(repo_dir, "package.json"))
    if not raw:
        return False
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return False
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        deps = data.get(section)
        if isinstance(deps, dict) and "next" in deps:
            return True
    return False


def _find_next_config(repo_dir: str) -> Optional[str]:
    for name in NEXT_CONFIG_CANDIDATES:
        if os.path.isfile(os.path.join(repo_dir, name)):
            return name
    return None


def _line_of(text: str, pattern: str, default: int = 1) -> int:
    for number, line in enumerate(text.splitlines(), 1):
        if re.search(pattern, line):
            return number
    return default


def _finding(
    file: str,
    line: int,
    vuln_type: str,
    severity: str,
    description: str,
    snippet: str = "",
) -> Dict[str, Any]:
    return {
        "file": file,
        "line_start": line,
        "line_end": line,
        "vuln_type": vuln_type,
        "severity": severity,
        "description": description,
        "code_snippet": snippet.strip(),
    }


def scan_next_config(repo_dir: str) -> List[Dict[str, Any]]:
    """Report the config-level security gaps of a Next.js project."""
    if not _declares_next(repo_dir):
        return []

    config_name = _find_next_config(repo_dir)
    config_text = _read_text(os.path.join(repo_dir, config_name)) if config_name else None

    # A Next app with no config file cannot be setting headers anywhere.
    if config_text is None:
        return [
            _finding(
                "next.config.ts",
                1,
                "Missing Security Headers",
                "MEDIUM",
                "This is a Next.js app with no next.config file, so every response is served "
                "without a Content-Security-Policy, X-Content-Type-Options, X-Frame-Options, "
                "Referrer-Policy, Permissions-Policy or Strict-Transport-Security header.",
            )
        ]

    findings: List[Dict[str, Any]] = []
    lowered = config_text.lower()
    anchor = _line_of(config_text, r"nextConfig\s*[:=]", 1)

    missing = [header for token, header in SECURITY_HEADERS if token not in lowered]
    csp_line = _line_of(config_text, r"content-security-policy", anchor)
    csp_is_stub = "content-security-policy" in lowered and not any(
        directive in lowered for directive in CSP_MEANINGFUL_DIRECTIVES
    )

    if missing:
        findings.append(
            _finding(
                config_name,
                anchor,
                "Missing Security Headers",
                "MEDIUM",
                "Responses from this app carry no " + ", ".join(missing) + ". "
                "A security header that is never sent cannot protect the page: without "
                "X-Content-Type-Options a browser may re-interpret a response as a script, "
                "without frame protection the site can be framed for clickjacking, and "
                "without a CSP there is no backstop if an injection lands.",
            )
        )
    elif csp_is_stub:
        findings.append(
            _finding(
                config_name,
                csp_line,
                "Empty Content-Security-Policy",
                "MEDIUM",
                "A Content-Security-Policy is set but carries none of default-src, script-src, "
                "frame-ancestors, object-src, base-uri or form-action, so it restricts nothing.",
            )
        )

    hsts_is_set_by_host = any(
        os.path.isfile(os.path.join(repo_dir, marker)) for marker in HOSTS_THAT_SET_HSTS
    )
    if "strict-transport-security" not in lowered and not hsts_is_set_by_host:
        findings.append(
            _finding(
                config_name,
                anchor,
                "No HSTS Header",
                "LOW",
                "Nothing in this project sets Strict-Transport-Security, so a browser that "
                "reaches the site over plain HTTP once is not told to stay on HTTPS for this "
                "host. Set it, or confirm the host already sends it.",
            )
        )

    if "poweredbyheader" not in lowered:
        findings.append(
            _finding(
                config_name,
                anchor,
                "Framework Version Disclosure",
                "LOW",
                "next.config does not set poweredByHeader: false, so every response advertises "
                "Next.js and its version. That hands an attacker the framework and version to "
                "match against known advisories before they have probed anything.",
            )
        )

    return findings


def run_config_scan(repo_dir: str) -> List[Dict[str, Any]]:
    """Every config-level check that applies to this repository."""
    findings: List[Dict[str, Any]] = []
    findings.extend(scan_next_config(repo_dir))
    return findings
