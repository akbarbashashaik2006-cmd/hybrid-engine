# Code Review Copilot

An agentic PR reviewer: on every pull request, it fetches the diff, retrieves
relevant context from a local vector index of the codebase, asks a local LLM
(Ollama) to find bugs, security issues, performance problems, and style
violations, then posts the findings back to GitHub as a single inline review.

Two entry points share one pipeline:

- `review_pr.py` — CLI, point it at any PR URL, get a report in your terminal. Dry-run by default.
- `app.py` — Flask webhook receiver, fully automated, triggers on every PR open/update.

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com) installed and running locally
- A GitHub personal access token with `repo` scope

```bash
ollama pull llama3.2          # reasoning model — used for the actual review
ollama pull nomic-embed-text  # embedding model — used for codebase RAG
```

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then fill in GITHUB_TOKEN
```

## Try it (CLI — easiest path)

```bash
python review_pr.py https://github.com/owner/repo/pull/123
```

Prints a scannable report grouped by file and severity. Add `--post` once
you're happy with the output to actually submit the review to GitHub.

## Run it for real (webhook — fully automated)

```bash
python app.py
ngrok http 5000   # or any tunnel — GitHub needs a public URL to reach you
```

Then on the target repo: **Settings → Webhooks → Add webhook**

- Payload URL: `https://<your-ngrok-url>/webhook`
- Content type: `application/json`
- Secret: same value as `GITHUB_WEBHOOK_SECRET` in `.env`
- Events: "Pull requests"

Every PR opened or updated on that repo now gets reviewed automatically.

## Architecture

```
PR event (webhook or CLI)
        |
        v
Fetch PR diff & files        <- GitHub REST API
        |
        v
Retrieve codebase context    <- RAG over a ChromaDB index of the repo
        |
        v
LLM reviews each file        <- Ollama, one call per changed file
        |
        v
Post review to GitHub        <- one atomic review: inline comments + verdict
```

Verdict logic (`models.py: ReviewResult.github_event`): any critical finding
→ `REQUEST_CHANGES`; any finding at all → `COMMENT`; nothing found →
`APPROVE`. If `APPROVE` is rejected by GitHub (some repos block self-review),
it automatically falls back to `COMMENT` rather than losing the review.

## Project layout

| File | Responsibility |
|---|---|
| `config.py` | All settings, loaded from `.env` |
| `models.py` | `FileDiff`, `Finding`, `ReviewResult` dataclasses |
| `diff_utils.py` | Parses unified diffs, computes which line numbers GitHub will accept a comment on |
| `prompts.py` | The review system prompt and prompt builder |
| `github_client.py` | GitHub REST API calls + webhook signature verification |
| `codebase_indexer.py` | Clones repos, builds/queries the ChromaDB vector index |
| `review_agent.py` | Calls Ollama, parses its JSON output into `Finding` objects |
| `webhook_handler.py` | Orchestrates the full pipeline; shared by both entry points |
| `app.py` | Flask webhook receiver |
| `review_pr.py` | CLI |

## What's actually been tested here

Two pieces of pure logic with zero external dependencies were written and
verified to actually pass, not just written and assumed correct:

```bash
python -m pytest tests/ -v
```

- `tests/test_diff_utils.py` — the line-number math that decides which
  findings GitHub will accept. This is the part most likely to silently
  break the whole pipeline (a wrong line number → GitHub rejects the entire
  review with a 422), so it's verified against a real hand-checked diff
  using the actual `unidiff` library, not a mock.
- `tests/test_github_client.py` — webhook signature verification (HMAC) and
  PR URL parsing.

What's **not** verified end-to-end in this build: the Ollama/LlamaIndex/
ChromaDB indexing and review calls, since that needs a running Ollama
server and pulled models. The LlamaIndex API usage follows the standard
documented patterns, but smoke-test it on your machine first:

```bash
python -c "from codebase_indexer import build_or_load_index, clone_or_update_repo; \
p = clone_or_update_repo('octocat', 'Hello-World', 'https://github.com/octocat/Hello-World.git'); \
print(build_or_load_index('octocat', 'Hello-World', p))"
```

## Known limitations / what a production version adds

- **Auth**: uses a personal access token. A real GitHub App with
  short-lived installation tokens (JWT-signed) is the production-correct
  approach — avoids one long-lived token with broad repo access.
- **Synchronous webhook handling**: `app.py` processes the review inline,
  which risks GitHub's ~10s webhook timeout on large PRs. Production fix:
  enqueue to Celery/RQ + Redis, return `202` immediately, post the review
  when the worker finishes.
- **Model size**: `llama3.2` (3B) is the default for review quality. The 1B
  variant runs faster but reasons noticeably worse about real bugs — fine
  for fast iteration, not for the quality bar you'd want in front of judges
  or an interviewer. `qwen2.5-coder` is worth trying if you want
  code-specialized reasoning instead of a general model.
- **Rate limits**: no backoff/retry on GitHub API calls yet — fine for a
  single PR, would need handling for high-volume repos.
