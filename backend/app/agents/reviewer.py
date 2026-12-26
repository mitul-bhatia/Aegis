import ast
import logging
import re
from typing import Dict, Any, Optional

from backend.app.core.llm_client import get_llm_response
from backend.app.core.utils import extract_json_from_response
from backend.app.config import settings

logger = logging.getLogger("aegis.agents.reviewer")

# The reviewer used to ask for 300 tokens from a reasoning model. Its whole budget
# went into the model's hidden reasoning and the visible answer came back empty,
# which is exactly the "Could not extract valid JSON ... Raw text: ''" failure seen
# on the Cloudinary patch. 900 leaves room for the reasoning plus the verdict.
REVIEW_MAX_TOKENS = 900
REVIEW_ATTEMPTS = 2

REVIEW_SYSTEM_PROMPT = """You are the Aegis Reviewer Agent. You decide whether a proposed security patch is safe to merge into a customer's repository.

Judge these, in this order:
1. Does the patch actually remove the reported vulnerability?
2. Does it preserve the behaviour callers depend on? In particular, does it change a wire format, hash algorithm, signature scheme or API contract that an outside party verifies?
3. Is it syntactically valid in the file's language?

A patch that "hardens" something by changing an external contract is UNSAFE: the provider will reject it and the feature breaks. Say so.

Reply with exactly one JSON object and nothing else:
{"is_safe": true, "feedback": "one or two sentences naming what you checked"}
or
{"is_safe": false, "feedback": "one or two sentences naming the concrete problem"}"""


def _brackets_balanced(code: str) -> bool:
    """Cheap structural check for JS/TS, which has no stdlib parser here."""
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    in_string: Optional[str] = None
    escaped = False

    for char in code:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in "\"'`":
            in_string = char
            continue
        if char in "([{":
            stack.append(char)
        elif char in ")]}":
            if not stack or stack.pop() != pairs[char]:
                return False
    return not stack


def review_patch_safety(
    file_path: str,
    original_code: str,
    patched_code: str,
    vuln_type: str,
) -> Dict[str, Any]:
    """
    Review a proposed patch.

    Returns a verdict of "safe", "unsafe" or "unavailable". "unavailable" means
    the reviewer could not produce a verdict at all, which is different from a
    rejection: the caller should report it as a reviewer failure rather than as
    a patch that failed review.
    """
    if patched_code.strip() == original_code.strip():
        return {
            "is_safe": False,
            "verdict": "unsafe",
            "feedback": "The patch is identical to the original file, so it fixes nothing.",
        }

    if file_path.endswith(".py"):
        try:
            ast.parse(patched_code, filename=file_path)
        except SyntaxError as e:
            return {
                "is_safe": False,
                "verdict": "unsafe",
                "feedback": f"Syntax error in generated patch: {e.msg} at line {e.lineno}",
            }
    elif file_path.endswith((".js", ".jsx", ".ts", ".tsx")):
        if not _brackets_balanced(patched_code):
            return {
                "is_safe": False,
                "verdict": "unsafe",
                "feedback": "Generated patch has unbalanced brackets, so it will not parse.",
            }

    last_error: Optional[Exception] = None
    for attempt in range(1, REVIEW_ATTEMPTS + 1):
        prompt = f"""Target File: `{file_path}`
Remediated Vulnerability: `{vuln_type}`

Original Code:
```
{original_code[:6000]}
```

Patched Code:
```
{patched_code[:6000]}
```

Decide whether the patched code is safe to merge. JSON only."""
        try:
            response_text = get_llm_response(
                system_prompt=REVIEW_SYSTEM_PROMPT,
                user_prompt=prompt,
                model=settings.GROQ_MODEL,
                temperature=0.0,
                max_tokens=REVIEW_MAX_TOKENS,
            )
        except Exception as e:
            last_error = e
            logger.warning("Reviewer LLM call failed on attempt %s: %s", attempt, e)
            continue

        try:
            data = extract_json_from_response(response_text)
        except Exception as e:
            last_error = e
            logger.warning(
                "Reviewer returned no usable JSON on attempt %s (raw length %s).",
                attempt,
                len(response_text or ""),
            )
            continue

        if not isinstance(data, dict) or "is_safe" not in data:
            last_error = ValueError(f"Reviewer JSON had no is_safe field: {str(data)[:200]}")
            continue

        is_safe = bool(data.get("is_safe"))
        return {
            "is_safe": is_safe,
            "verdict": "safe" if is_safe else "unsafe",
            "feedback": str(data.get("feedback", "Review completed by the Reviewer Agent.")),
        }

    # Fail closed, but say plainly that this was a reviewer failure and not a verdict.
    return {
        "is_safe": False,
        "verdict": "unavailable",
        "feedback": f"Reviewer Agent could not produce a verdict after {REVIEW_ATTEMPTS} attempts: {last_error}",
    }
