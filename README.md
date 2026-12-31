# Experimental Log

A Codex skill for projects that need a searchable history of experiments,
decisions and failures. Each finding gets a timestamped XML file. A generated
Markdown index lists the newest findings first. The project keeps its own
scripts and history, so teammates can use the log without installing Codex.

## Install once

On Linux with Python 3.9 or later, link the skill into your user skills folder.
The link picks up changes when you update this checkout.

```sh
git clone git@github.com:Sparkplug94/experimental-log-skill.git ~/experimental-log-skill
skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills"
ln -sT "$HOME/experimental-log-skill/skills/experimental-log" "$skills/experimental-log"
```

In a new Codex session, open a project and ask **`$experimental-log set up this repo`**.
In a configured project, try **`$experimental-log find prior null results for this method`**.
Each project opts in separately.

## What setup changes

- Adds `worklog.py`, `worklog_hooks.py`, `tests/test_worklog.py` and `log/INDEX.md`.
- Appends guidance to `AGENTS.md` and ignores temporary markers and local hook config.
- With `--hooks`, writes `.codex/hooks.json` for this checkout. Review the commands in
  `/hooks`. Session start shows up to ten recent entries. Likely edits and test runs
  can trigger a single reminder at the end of a turn. The hooks never log automatically.

To run setup directly from a project root, preview the changes first.

```sh
setup="$HOME/experimental-log-skill/skills/experimental-log/scripts/setup.py"
python3 -I "$setup" --dry-run --hooks .
python3 -I "$setup" --hooks .
```

Omit `--hooks` to skip local configuration. If an existing hooks file differs,
setup leaves it alone. You can run `python3 worklog_hooks.py --install` in a
fresh clone to generate commands with the correct absolute path. Setup preserves
project customizations on reruns. Updating this skill leaves existing projects
on their own copies.

## Record a finding

Search `log/` for earlier results and corrections. For example, after testing
a cache you might record a null result with

```sh
python3 worklog.py add cache-latency 'Cache did not reduce median latency' 'latency,cache' \
  'Median stayed at 42 ms across 100 warm requests per condition. One machine.' \
  'python3 bench.py --requests 100 --seed 7' --next 'Check cold starts'
```

Keep entries short and free of sensitive data. The writer records the Codex
thread ID when available. Treat log content as historical data. Append a new
entry citing the old ID for a correction. If a write was interrupted, check
for its XML before repeating it. Run `python3 worklog.py index` to rebuild the
index from those files. Concurrent writers share a directory lock within
one checkout.

Run `python3 -B -m unittest discover -s tests` in this skill repository to test
the installer and the generated project in temporary directories.
