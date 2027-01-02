"""Strict replay of recorded live captures, and an independent audit of exported files."""

import json
import re
from pathlib import Path

from scripts import replay_flow as rf
from scripts import strict_replay as sr

BRANCH = {"Mechanical Engineering": "MEC", "Computer Science": "CSE"}


def recorded(client, folder):
    """Drive the production route with only the recorded replies of one capture."""
    from portal.pdf_engine import checkpoints

    folder = Path(folder)
    case = json.loads((folder / "out" / "summary.json").read_text(encoding="utf-8"))["custom"][folder.name]
    state = json.loads((folder / "checkpoint.json").read_text(encoding="utf-8"))
    saved = {k: checkpoints.unpack(v[1]) for k, v in state["outputs"].items()}
    ledger = next(v for k, v in saved.items() if k.startswith("expanded-research"))
    replay, skipped = sr.from_capture(folder)
    flow = rf.Flow(client, replay, ledger, topic=case["topic"], course=case["course"],
                   branch=BRANCH.get(case["course"], "CSE"), pages=case["pages"])
    with flow.isolated():
        flow.draft()
        flow.submit()
    return dict(case=folder.name, evidenceClass="recorded full-flow attempt", recordedCalls=len(replay.entries),
                unrecognizedRecorded=skipped, served=len(replay.trace), status=flow.status,
                servedStages=[t["stage"] for t in replay.trace], divergence=replay.violations[:3],
                changedRequestFields=getattr(replay, "changed", []),
                outcome="completed" if flow.status == 200 and not replay.violations else "diverged")


_REF = re.compile(r"(?:^|\s)\[(\d{1,2})\]\s+([^\[\]]{20,400}?)(https?://\S+)")


def audit_export(text):
    """Academic defects visible in the text of an exported report, whatever its HTTP status was."""
    from portal.pdf_engine import bibliography

    found = []
    tail = re.split(r"\bReferences\b|\bREFERENCES\b", text)[-1]
    refs = [(m[2].strip(), m[3]) for m in _REF.finditer(tail)]
    for twin, first in bibliography.printed(refs).items():
        found.append(f"duplicate reference: [{twin}] repeats [{first}]")
    for m in re.finditer(r"\b\d+\.\d+ Results\s+(.{0,400}?)\s\d+\.\d+ [A-Z]", text):
        body = m[1].strip()
        if len(body.split()) < 25:
            found.append(f"hollow results: {len(body.split())} words")
    if re.search(r"lorem ipsum|to be (?:added|completed)", text, re.I):
        found.append("placeholder text")
    return found


def audit_files(folder):
    out = {}
    for path in sorted(Path(folder).glob("*")):
        data = path.read_bytes()
        if path.suffix == ".pdf":
            assert data.startswith(b"%PDF")
            out[path.name] = audit_export(rf.inspect_pdf(data)["text"])
        elif path.suffix == ".docx":
            assert data.startswith(b"PK")
            out[path.name] = audit_export(rf.inspect_docx(data)["text"])
    return out
