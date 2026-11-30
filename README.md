# Aegis

Security scanners tell you something is wrong and leave the fixing to you. Aegis tries to finish the job: it finds a vulnerability in a pull request, reproduces the exploit inside a locked-down container, writes a minimal patch with a regression test, checks the patch, and opens a PR with the result.

Four agents handle it in order: Finder (triages Semgrep and OWASP signals), Engineer (writes the patch and test), Reviewer (checks syntax and that nothing new opens up), PR Creator (branches, commits, opens the pull request). Exploit verification runs with no network, all capabilities dropped, a non-root user and read-only mounts.

Stack: FastAPI, Next.js, Docker, Semgrep, Groq for the model calls. Live backend: https://aegis-wpeu.onrender.com/health

[Screenshot or short GIF of one scan to PR run goes here]

Measured so far: codebase mapping under 50 ms. [Latency and injection-recall figures from the resume go here once the benchmark script and result file are linked.]

I built this with teammates. My part: [Mitul to confirm].

---

## How it works

1. **AST-Aware Structural Codebase RAG:** Lightweight, sub-50ms architectural mapping of repository trees, API route decorators, and class structures.
2. **Autonomous Multi-Agent Loop:**
   - 🔍 **Finder Agent:** Triage SAST signals (Semgrep / OWASP) with Groq LLM reasoning.
   - 🛠️ **Engineer Agent:** Synthesize surgical, minimal code patches with companion regression tests.
   - 🛡️ **Reviewer Agent:** Validate AST syntax and ensure zero regressions or new attack surfaces.
   - 🚀 **PR Creator Agent:** Branch, commit, and open verified GitHub Pull Requests.
3. **Local Docker Sandbox CLI (`aegis_cli.py`):**
   - True zero-trust local verification (`--network none`, `--cap-drop ALL`, non-root user, read-only volume mounts).
   - Real-time terminal output with proof-of-concept exploit verification.

---

## Quick start (Local Development)

### 1. Run with Docker Compose (Recommended)
```bash
docker compose up -d
```
- **Aegis Web Dashboard:** [http://localhost:3000](http://localhost:3000)
- **FastAPI Interactive Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

### 2. Run Manually
```bash
# Start Backend
cd <repo root>
.venv/bin/uvicorn backend.app.main:app --reload --port 8000

# Start Frontend (in a separate terminal)
cd aegis-frontend
npm run dev
```

---

## Local sandbox CLI (DevOps Runner)

Developers can reproduce and verify exploits locally inside an isolated Docker Desktop container:

```bash
# Verify a specific scan finding locally
python backend/runner/aegis_cli.py verify 1 --api-url http://localhost:8000
```

---

## Tests Testing

Run the full end-to-end multi-agent pipeline test suite:
```bash
./test-pipeline.sh
./pipeline-test-api.sh
./pipeline-test-webhooks.sh
./pipeline-test-adversarial.sh
./pipeline-test-sandbox.sh
.venv/bin/python -m pytest backend/tests/test_auth.py
```

---

## Deployment Deployment

See **[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)** for the v1 deploy runbook and **[`docs/DEPLOYMENT_NEEDS_FROM_USER.md`](docs/DEPLOYMENT_NEEDS_FROM_USER.md)** for the credential checklist.

Quick prod smoke:
```bash
curl -s https://aegis-wpeu.onrender.com/health
curl -s -o /dev/null -w '%{http_code}\n' https://aegis-wpeu.onrender.com/api/v1/auth/me
# Expect: 200 health, 401 auth/me
```
