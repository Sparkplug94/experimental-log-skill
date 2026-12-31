"""Install a project-local experiment log using only the bundled templates."""
import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ASSETS = Path(__file__).resolve().parents[1] / "assets"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ASSETS))
import worklog
import worklog_hooks


def read_file(root, name):
    """Check each path component before reading or planning a write."""
    path = root
    for part in Path(name).parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f"Refusing to follow symlink {path}")
        if path != root / name and path.exists() and not path.is_dir():
            raise ValueError(f"Expected a directory at {path}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")
    return path.read_bytes()


def append(data, text):
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    prefix = b"" if not data or data.endswith(b"\n") else newline
    return prefix + (newline if data else b"") + text.encode().replace(b"\n", newline)


def plan(root, hooks):
    # Validate destinations before writing anything, including the optional hooks.
    changes = {}
    agents = read_file(root, "AGENTS.md")
    index = read_file(root, "log/INDEX.md")
    if index is not None and not index.startswith(b"# Work log\n"):
        raise ValueError("Existing log/INDEX.md has a different format. Left unchanged.")
    has_guidance = b"worklog.py" in (agents or b"")
    established = has_guidance and index is not None

    for name in ("worklog.py", "worklog_hooks.py", "tests/test_worklog.py"):
        data = (ASSETS / name).read_bytes()
        current = read_file(root, name)
        if current is None:
            changes[name] = ("create", data)
        elif current != data:
            if not established:
                raise ValueError(f"Existing {name} differs. Left unchanged.")
            print(f"keep    {name} (project version)")

    if index is None:
        changes["log/INDEX.md"] = ("create", worklog.render_index(root / "log"))
    if not has_guidance:
        guidance = (ASSETS / "instructions.md").read_text(encoding="utf-8")
        changes["AGENTS.md"] = ("append", append(agents or b"", guidance))

    ignore = read_file(root, ".gitignore") or b""
    rules = {line.strip().lstrip(b"/") for line in ignore.splitlines()}
    missing = []
    if b"log/.pending-*" not in rules:
        missing.append("/log/.pending-*")
    if not rules.intersection({b".codex/", b".codex", b".codex/hooks.json"}):
        missing.append("/.codex/hooks.json")
    if missing:
        changes[".gitignore"] = ("append", append(ignore, "\n".join(missing) + "\n"))

    if hooks:
        name = ".codex/hooks.json"
        current = read_file(root, name)
        script = root / "worklog_hooks.py"
        config = worklog_hooks.configuration(script)
        if current is not None:
            if json.loads(current) != config:
                raise ValueError(f"Existing {name} differs. Retry without --hooks.")
        elif script.exists() and script.read_bytes() != (ASSETS / script.name).read_bytes():
            raise ValueError("Custom worklog_hooks.py. Review it and retry without --hooks.")
        else:
            changes[name] = ("create", (json.dumps(config, indent=2) + "\n").encode())
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd(),
                        help="existing project root (default: current directory)")
    parser.add_argument("--dry-run", action="store_true", help="preview changes without writing")
    parser.add_argument("--hooks", action="store_true", help="also configure local Codex reminders")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f"Missing project directory {root}")

    print(f"{'Preview' if args.dry_run else 'Project'} {root}")
    changes = plan(root, args.hooks)
    if not changes:
        print("Already set up. No changes.")
    for name, (action, data) in changes.items():
        print(f"{action:7} {name}")
        if args.dry_run:
            continue
        path = root / name
        path.parent.mkdir(exist_ok=True)
        with path.open("xb" if action == "create" else "ab") as out:
            out.write(data)
    if args.hooks and not args.dry_run:
        print("Review the local Codex commands in /hooks.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ET.ParseError) as error:
        sys.exit(str(error))
