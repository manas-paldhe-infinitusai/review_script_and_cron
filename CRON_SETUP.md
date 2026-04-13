# Setting Up the Hourly Cron Job

## Prerequisites

- `gh` CLI installed and authenticated (`gh auth status` should show your account)
- `PyGithub` installed: `pip install PyGithub`

## Step 1 — Find your Python interpreter path

The cron job must use the **full path** to the Python interpreter where PyGithub is installed. A bare `python3` won't work in cron because cron doesn't inherit your shell's PATH or virtual environments.

```bash
which python3
```

Example output: `/Users/yourname/.pyenv-arm/shims/python3`

Also find the full path to the script:

```bash
realpath ~/review_script_and_cron/claude_review_trigger.py
```

Example output: `/Users/yourname/review_script_and_cron/claude_review_trigger.py`

## Step 2 — Edit your crontab

```bash
crontab -e
```

Add this line (replacing paths with your actual values from Step 1):

```
0 * * * * /Users/yourname/.pyenv-arm/shims/python3 /Users/yourname/review_script_and_cron/claude_review_trigger.py >> /Users/yourname/review_script_and_cron/cron.log 2>&1
```

Breaking it down:
- `0 * * * *` — runs at minute 0 of every hour
- `>> .../cron.log` — appends stdout to a log file
- `2>&1` — stderr goes to the same log file

## Step 3 — Verify it was saved

```bash
crontab -l
```

You should see your new entry listed.

## Step 4 — Check the log after the first run

```bash
tail -f ~/review_script_and_cron/cron.log
```

Each line will show either `[SKIP]`, `[TRIGGER]`, or `[ERROR]` per PR.

## Troubleshooting

**`gh auth token` fails in cron** — cron runs with a minimal environment. If `gh` isn't found, use its full path:

```bash
which gh
# e.g. /opt/homebrew/bin/gh
```

Then in your crontab, set PATH at the top:

```
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
0 * * * * /Users/yourname/.pyenv-arm/shims/python3 ...
```

**No output in log** — make sure the script is executable or that you're invoking it via `python3 /path/to/script.py` (not just `./script.py`).
