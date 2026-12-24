"""Each townsperson's own AGENTS.md: numbered instructions they live by and may edit every night.

The saved town is the master copy. The files are written from it, so a replayed day cannot leave them out of step.
An agent never touches the disk: it asks for one edit, and this code changes only that agent's lines.
"""
import re
from pathlib import Path

MOST_LINES, LONGEST_LINE = 10, 200
EDITS = ("none", "add", "change", "remove")


def folder_name(name: str) -> str:
    return "-".join("".join(c if c.isalnum() else " " for c in name).split()) or "unnamed"


def numbered(lines: tuple) -> str:
    return "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))


def edit_lines(lines: tuple, edit: str, number: int, text: str) -> tuple:
    """Apply one edit. Returns (new lines, what changed). An edit that makes no sense changes nothing."""
    clean, i = re.sub(r"^(\d+[.)]\s*)+", "", " ".join(text.split()))[:LONGEST_LINE], number - 1
    exists = 0 <= i < len(lines)
    if edit == "add" and clean and clean not in lines and len(lines) < MOST_LINES:
        return (*lines, clean), f'Added: "{clean}"'
    if edit == "change" and exists and clean and clean not in lines:
        return (*lines[:i], clean, *lines[i + 1:]), f'Changed "{lines[i]}" to "{clean}"'
    if edit == "remove" and exists and len(lines) > 1:
        return (*lines[:i], *lines[i + 1:]), f'Removed: "{lines[i]}"'
    return lines, ""


def as_markdown(person, note: str = "") -> str:
    return (f"# AGENTS.md for {person.name}\n\n{person.name} is a {person.job} who came to the town on day "
            f"{person.arrived}.{note}\n\n## My instructions\n\n{numbered(person.instructions)}\n\n"
            "<!-- Written by the town. Only its owner can change it; edits made here by hand are replaced. -->\n")


def write_files(folder: Path, people, died=()):
    """`died` is [(person, day, cause)]: their last version is kept, with a note."""
    notes = [(p, "") for p in people] + [(p, f" Died on day {day} of {cause}.") for p, day, cause in died]
    for person, note in notes:
        path = folder / folder_name(person.name) / "AGENTS.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(as_markdown(person, note), encoding="utf-8")
