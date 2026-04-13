#!/usr/bin/env python3
"""
claude_review_trigger.py

Scans all open PRs in the infinitusai GitHub org authored by the current user.
- If no neo-claude[bot] review exists: posts @claude review
- If a review exists and new commits landed after it: posts @claude re-review
- Skips if already up to date or trigger already posted

Auth and username are pulled from gh CLI — no hardcoding required.
"""

import subprocess
import sys
from github import Github, Auth, GithubException

ORG = "infinitusai"
BOT_LOGIN = "neo-claude[bot]"
INITIAL_TRIGGER = "@claude review"
REREVIEW_TRIGGER = "@claude re-review"
RATE_LIMIT_FLOOR = 100  # abort if fewer than this many API calls remain


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error running {' '.join(cmd)}: {result.stderr.strip()}")
        sys.exit(1)
    return result.stdout.strip()


def main():
    token = run(["gh", "auth", "token"])
    username = run(["gh", "api", "user", "--jq", ".login"])

    g = Github(auth=Auth.Token(token))

    rate = g.get_rate_limit()
    if rate.rate.remaining < RATE_LIMIT_FLOOR:
        print(f"Rate limit too low ({rate.core.remaining} remaining). Aborting.")
        sys.exit(1)

    query = f"is:pr is:open org:{ORG} author:{username}"
    issues = g.search_issues(query)

    found_any = False
    for issue in issues:
        found_any = True
        try:
            pr = issue.as_pull_request()
            repo_name = pr.base.repo.full_name
            pr_ref = f"{repo_name}#{pr.number}"

            comments = list(issue.get_comments())
            bot_comments = [c for c in comments if c.user and c.user.login == BOT_LOGIN]

            if not bot_comments:
                # No Claude review yet — post initial trigger (dedup: check if we already asked)
                already_asked = any(
                    c.user and c.user.login == username and INITIAL_TRIGGER in c.body
                    for c in comments
                )
                if already_asked:
                    print(f"[SKIP]     {pr_ref} — @claude review already requested, awaiting response")
                else:
                    issue.create_comment(INITIAL_TRIGGER)
                    print(f"[TRIGGER]  {pr_ref} — posted @claude review (no prior review)")

            else:
                last_bot_comment = max(bot_comments, key=lambda c: c.created_at)
                last_review_time = last_bot_comment.created_at

                commits = list(pr.get_commits())
                new_commits = [
                    c for c in commits
                    if c.commit.committer.date > last_review_time
                ]

                if not new_commits:
                    print(f"[SKIP]     {pr_ref} — already up to date")
                else:
                    n = len(new_commits)
                    already_triggered = any(
                        c.user and c.user.login == username and
                        REREVIEW_TRIGGER in c.body and
                        c.created_at > last_review_time
                        for c in comments
                    )
                    if already_triggered:
                        print(f"[SKIP]     {pr_ref} — re-review already requested ({n} new commit{'s' if n != 1 else ''}, already triggered)")
                    else:
                        issue.create_comment(REREVIEW_TRIGGER)
                        print(f"[TRIGGER]  {pr_ref} — posted @claude re-review ({n} new commit{'s' if n != 1 else ''} since last review)")

        except GithubException as e:
            print(f"[ERROR]    {issue.html_url} — {e.status}: {e.data.get('message', str(e))}")
            continue

    if not found_any:
        print(f"No open PRs found in {ORG} authored by {username}.")


if __name__ == "__main__":
    main()
