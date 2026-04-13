# Claude Review Trigger — Design Spec

**Date:** 2026-04-13
**Status:** Approved

## Overview

A Python script that scans all open pull requests in the `infinitusai` GitHub org authored by the current user and automatically posts comments to trigger Claude code review. It is designed to run unattended as an hourly cron job.

## Goals

- Ensure every open PR authored by the current user gets an initial Claude review.
- Ensure Claude re-reviews a PR whenever new commits have been pushed since the last review.
- Avoid duplicate trigger comments.
- Be shareable: no hardcoded usernames or tokens.

## Non-Goals

- Does not support multiple orgs (single org: `infinitusai`).
- Does not handle PRs authored by other users.
- Does not manage Claude review labels or status checks.

## Auth & Identity

- **GitHub token:** Retrieved at runtime via `gh auth token` (subprocess call). Requires `gh` CLI to be installed and authenticated. No separate env var needed.
- **GitHub username:** Retrieved at runtime via `gh api user --jq .login` (subprocess call). The subprocess output must be `.strip()`-ed before use — the raw output includes a trailing newline which would corrupt the GitHub search query and silently return zero results.
- No hardcoding — teammates get their own username automatically when they run the script.

## Dependencies

- Python 3.x (standard on macOS/Linux)
- `PyGithub` — `pip install PyGithub`
- `gh` CLI — must be authenticated (`gh auth login`)

**Rate limits:** The script uses the authenticated GitHub REST API (5,000 req/hr limit). For orgs with many open PRs, comment + commit fetching consumes multiple requests per PR. If you have a large number of open PRs, check `github.get_rate_limit()` before the main loop and abort gracefully if remaining requests are low.

## Script: `claude_review_trigger.py`

### Inputs

None. All configuration is derived at runtime.

### Constants

| Name | Value | Purpose |
|---|---|---|
| `ORG` | `"infinitusai"` | GitHub org to search |
| `BOT_LOGIN` | `"neo-claude[bot]"` | Login of the Claude bot as returned by `comment.user.login`. GitHub App bot accounts include the `[bot]` suffix in their login — the comparison must include it exactly. |
| `INITIAL_TRIGGER` | `"@claude review"` | Comment posted for first-time review request |
| `REREVIEW_TRIGGER` | `"@claude re-review"` | Comment posted when new commits exist after last review |

### PR Retrieval

Use the GitHub Search Issues API to fetch all open PRs in the org authored by the current user in a single paginated call:

```
github.search_issues("is:pr is:open org:infinitusai author:{username}")
```

This is preferred over iterating `org.get_repos()` + per-repo `repo.get_pulls()`, which would be expensive at org scale and consume many more API calls.

### Per-PR Logic

For each open PR returned by the search:

1. **Fetch all issue comments** on the PR via `pull.as_issue().get_comments()`.
2. **Filter to bot comments** — keep only comments where `comment.user.login == BOT_LOGIN`.
3. **No bot comment found:**
   - Check if an `@claude review` comment **authored by the current user** already exists in the PR's comments (dedup guard — prevents duplicate posts if the script ran before but the bot hasn't responded yet).
   - Note: if such a trigger comment was previously posted but later deleted, the guard will not fire and a new trigger comment will be posted. This is acceptable behavior.
   - If no such comment exists → post `@claude review`.
4. **Bot comment found:**
   - Record `last_review_time` = the `created_at` timestamp of the most recent bot comment.
   - Fetch all commits on the PR via `pull.get_commits()`.
   - Use each commit's `committer.date` as the "when this commit landed" timestamp. This is the most reliable proxy for push time available via PyGithub (note: `author.date` can predate the push for rebased or amended commits and should not be used).
   - If **any** commit has `committer.date > last_review_time`:
     - Count such commits (`new_commit_count`).
     - Check if an `@claude re-review` comment **authored by the current user** already exists with `created_at > last_review_time` (dedup guard).
     - If no such comment exists → post `@claude re-review`.
   - If no commits after `last_review_time` → skip.

### Output

One summary line per PR printed to stdout:

```
[SKIP]     owner/repo#42 — already up to date
[TRIGGER]  owner/repo#43 — posted @claude review (no prior review)
[TRIGGER]  owner/repo#44 — posted @claude re-review (2 new commits since last review)
[SKIP]     owner/repo#45 — re-review already requested (3 new commits, already triggered)
```

### Error Handling

- If `gh auth token` or `gh api user` fails, print a clear error and exit with code 1.
- If the GitHub API returns an error for a specific PR, print the error and continue to the next PR (don't abort the whole run).
- On rate limit exhaustion, print a warning and exit gracefully (do not retry in a tight loop).

## File: `CRON_SETUP.md`

Created alongside the script. Documents:
- How to find the full path to the script and Python interpreter (including virtualenv).
- The exact `crontab -e` entry for hourly execution, using the **full path** to the Python interpreter where `PyGithub` is installed (e.g. `/usr/local/bin/python3` or `/Users/user/.venv/bin/python3`) — cron does not inherit the user's shell environment, so a bare `python3` will fail if `PyGithub` is in a virtualenv.
- How to redirect stdout/stderr to a log file for debugging.
- How to verify the cron job is registered (`crontab -l`).

## File Structure

```
review_script_and_cron/
├── claude_review_trigger.py
└── CRON_SETUP.md
```

## Testing Approach

Manual testing against real open PRs in the org. Edge cases to verify:
- PR with no bot comments → `@claude review` posted once.
- PR with no bot comments, script re-run → `@claude review` not duplicated.
- PR with bot comment and no new commits → skipped.
- PR with bot comment and new commits → `@claude re-review` posted once.
- PR with bot comment, new commits, script re-run → `@claude re-review` not duplicated.
