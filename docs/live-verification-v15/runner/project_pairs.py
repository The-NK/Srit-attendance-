"""Two keys are in different projects for a model if one succeeds after the other hit its daily limit."""
import itertools
import re
import sys
from pathlib import Path

model = sys.argv[1]
runs = sys.argv[2:]
pattern = re.compile(rf"^API (\S+) {re.escape(model)} \S+ (\d+) \S+ (GEMINI_API_KEY(?:_\d)?)$")
pause = re.compile(rf"(\d\d:\d\d:\d\d),\d+ WARNING .*Gemini key (\w{{8}}) paused for {re.escape(model)} for (\d+) s")
labels = {}
events = []
exhausted = {}
fp_label = {}
for run in runs:
    lines = (Path(r"C:\tmp\srit-v15") / run / "run.log").read_text(encoding="utf8", errors="replace").splitlines()
    for line in lines:
        m = pattern.match(line)
        if m:
            events.append((m[1], m[3], m[2]))
for t, label, status in sorted(events):
    if status == "429" and label not in exhausted:
        exhausted[label] = t
keys = sorted({label for _, label, _ in events})
distinct, unknown = [], []
for a, b in itertools.combinations(keys, 2):
    proof = any(
        (label == b and status == "200" and a in exhausted and t > exhausted[a])
        or (label == a and status == "200" and b in exhausted and t > exhausted[b])
        for t, label, status in events
    )
    (distinct if proof else unknown).append(f"{a}/{b}")
print("first daily 429:", exhausted)
print("distinct pairs:", len(distinct), "of", len(distinct) + len(unknown))
print("unproven pairs:", unknown)
