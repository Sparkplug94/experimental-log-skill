"""Append a short XML entry and refresh the Markdown index (Linux)."""
import argparse
import fcntl
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(__file__).resolve().parent / "log"


def publish(path, data):
    with tempfile.NamedTemporaryFile(dir=LOG, delete=False) as tmp:
        tmp.write(data)
    try:
        if path.suffix == ".xml":
            os.link(tmp.name, path)  # Never overwrite a previous entry.
        else:
            os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def render_index(directory):
    rows = ["# Work log", "", "Newest first. Rebuild with `python3 worklog.py index`.", ""]
    for path in sorted(directory.glob("*.xml"), reverse=True):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular XML file at {path}")
        entry = ET.parse(path).getroot()
        if entry.tag != "entry" or entry.get("id") != path.stem:
            raise ValueError(f"Unexpected log entry at {path}")
        rows.append(f"- [{path.stem}]({path.name}) {entry.get('title')} · {entry.get('tags')}")
    return ("\n".join(rows) + "\n").encode()


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index")
    add = commands.add_parser("add")
    for field in ("slug", "title", "tags", "result", "evidence"):
        add.add_argument(field)
    add.add_argument("--next")
    args = parser.parse_args()
    if LOG.is_symlink():
        parser.error("Expected a local log directory")
    LOG.mkdir(exist_ok=True)
    directory = os.open(LOG, os.O_DIRECTORY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        if args.command == "add":
            if not re.fullmatch("[a-z0-9-]+", args.slug):
                parser.error("Use lowercase letters, digits and hyphens for the slug")
            if any(not value.strip() or not value.isprintable()
                   for value in vars(args).values() if value is not None):
                parser.error("Use nonempty single-line fields")
            key = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ-") + args.slug
            entry = ET.Element("entry", id=key, title=args.title, tags=args.tags,
                               session=os.getenv("CODEX_THREAD_ID", "local"))
            for field in ("result", "evidence", "next"):
                if value := getattr(args, field):
                    ET.SubElement(entry, field).text = value
            ET.indent(entry)
            publish(LOG / (key + ".xml"), ET.tostring(entry, encoding="utf-8") + b"\n")
            print(key)
        publish(LOG / "INDEX.md", render_index(LOG))
    finally:
        os.close(directory)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ET.ParseError) as error:
        raise SystemExit(f"{error}\nCheck log/ for a saved entry before retrying.") from None
