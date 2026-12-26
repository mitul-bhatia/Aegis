import os
import time
import logging
from typing import Dict, Any, Optional
from backend.app.github.client import GitHubClient

logger = logging.getLogger("aegis.agents.pr_creator")


def create_security_pull_request(
    installation_id: Optional[int],
    repo_full_name: str,
    vulnerability_type: str,
    severity: str,
    file_path: str,
    patched_file_content: str,
    patch_diff: str,
    explanation: str,
    base_branch: str = "main",
    review_feedback: str = "",
) -> str:
    """
    Format a clean security Pull Request body and publish to GitHub.

    Raises RuntimeError when the PR cannot be opened. It must never return a
    URL it did not get back from GitHub: the old fallback built
    `https://github.com/<repo>/pull/aegis-fix-<timestamp>`, which 404s but let the
    scan report itself as "fixed" with a link that looks real.
    """
    if not installation_id:
        raise RuntimeError(
            f"No GitHub App installation is linked to {repo_full_name}, so Aegis cannot push a branch."
        )

    timestamp = int(time.time())
    branch_name = f"aegis/fix-{vulnerability_type.lower().replace(' ', '-')}-{timestamp}"

    pr_title = f"🛡️ [Aegis Security Fix]: Fix {vulnerability_type} in `{file_path}`"

    verification_lines = [
        "- [x] Patch reviewed by the **Reviewer Agent** before this PR was opened.",
        "- [ ] Project test suite not run by Aegis - run CI before merging.",
    ]
    if review_feedback:
        verification_lines.insert(1, f"- Reviewer verdict: {review_feedback}")

    pr_body = f"""## 🛡️ Aegis Autonomous Security Remediation

### 🚨 Vulnerability Summary
- **Type:** `{vulnerability_type}`
- **Severity:** **{severity}**
- **Target File:** `{file_path}`

---

### 🔍 Technical Diagnosis & Fix
{explanation}

---

### 📝 Patch Diff
```diff
{patch_diff}
```

---

### 🤖 Verification Assurance
{chr(10).join(verification_lines)}

*Generated autonomously by [Aegis Security Platform](https://aegis-ecru-eta.vercel.app)*
"""

    client = GitHubClient(installation_id=installation_id)
    pr_url = client.create_pull_request(
        repo_full_name=repo_full_name,
        title=pr_title,
        body=pr_body,
        branch_name=branch_name,
        files_to_update={file_path: patched_file_content},
        base_branch=base_branch,
    )
    logger.info(f"Opened Pull Request on GitHub: {pr_url}")
    return pr_url
