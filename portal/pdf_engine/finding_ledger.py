"""Academic findings stay open against the content they were raised on.

A finding is bound to what it concerns: one statement, one block, or a block together with the
content it was compared with. Asking a reviewer again about the same content cannot clear it.
A finding closes only when that content changes or when a separate check supplies evidence
that answers it. Every closure is recorded with its reason.
"""

import copy
import json
import re

from portal.claim_checks import concept_tokens
from . import checkpoints, entailment, review_speed

SAVED = "finding-ledger-v1"
BLOCKING = ("critical", "major")
LIMIT = 200

_OMISSION = re.compile(r"missing|omit|omission|absent|lacks?\b|lacking|incomplete|insufficient|does not (?:address|"
                       r"cover|include|discuss|explain|mention)|fails? to (?:address|cover|include|discuss|explain)|"
                       r"not (?:addressed|covered|discussed)|uncited reference|coverage|depth", re.I)
_RELATION = re.compile(r"inconsisten|contradict|conflict|repeat|repetit|redundan|duplicat|restat|elsewhere|"
                       r"(?:earlier|previous|preceding|another|other|later|above) (?:section|paragraph|chapter|block)|"
                       r"already (?:stated|given|mentioned|discussed|explained|covered)|mismatch with|"
                       r"does not match|incoheren|dangling|coheren|off[- ]?role|disjoint|heading", re.I)
_SOURCE = re.compile(r"citation|source|attribut|reference \[\d|\[\d\]", re.I)
_SUPPORT = re.compile(r"unsupported|not (?:establish|support|mention|state)|does not (?:establish|support)|"
                      r"no (?:cited )?source|overstat|overreach|citation (?:mismatch|misuse)", re.I)
_REF = re.compile(r"(?<![\d.])(\d{1,2}\.\d{1,2})(?![\d.]*\d)(?!\s*%)")
_SUMMARY = re.compile(r"abstract|summary|conclusion|synthesis", re.I)
_DERIVED = re.compile(r"abstract|summary|conclusion|synthesis|results|objectives|discussion", re.I)


def norm(value):
    """Content identity that ignores case, spacing and punctuation."""
    if not isinstance(value, str):
        return checkpoints.digest(json.loads(json.dumps(value, default=str)))
    return " ".join(re.findall(r"\w+(?:[.,]\d+)*|[%<>=+−]|(?<!\w)-(?=\d)", value.casefold()))


def _digest(value):
    return checkpoints.digest(norm(value))[:20]


def _parts(text):
    from .paragraph_repair import sentences

    return [s for s in sentences(text) if s.strip()]


def _plain(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def _numbers(text):
    text = re.sub(r"\[\d+(?:\s*[,–-]\s*\d+)*\]|\b(?:Figure|Table|Section|Chapter|Fig\.)\s*\d+(?:\.\d+)*", " ", text)
    return {n.replace(",", "") for n in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text) if len(n.strip(",")) > 1}


class View:
    def __init__(self, inventory):
        self.inventory = inventory
        self.blocks, self.owner, self.code = {}, {}, set()
        for section in inventory.values():
            self.code |= set(section.get("codeBlocks") or [])
            for key, value in section["blocks"].items():
                self.blocks[key], self.owner[key] = value, section
        self.digests = {k: _digest(v) for k, v in self.blocks.items()}
        self._parts = {}

    def prose(self, key):
        return isinstance(self.blocks.get(key), str) and key not in self.code

    def parts(self, key):
        if key not in self._parts:
            self._parts[key] = [(norm(s), s) for s in _parts(self.blocks[key])] if self.prose(key) else []
        return self._parts[key]

    def find(self, key, digest):
        """Where a block with this content now sits."""
        if self.digests.get(key) == digest:
            return key
        return next((k for k, d in self.digests.items() if d == digest), None)


def kind_of(finding):
    category, message = str(finding.get("category") or ""), str(finding.get("message") or "")
    if _OMISSION.search(category) or (_OMISSION.search(message) and not _SUPPORT.search(category)):
        return "omission"
    if _RELATION.search(category):
        return "relation"
    if _RELATION.search(message) and not _SOURCE.search(category) and not re.search(r"source|cited|citation", message, re.I):
        return "relation"
    return "intrinsic"


def _statements(text, finding):
    from .independent_review import _flagged_sentences

    hit = _flagged_sentences(text, finding)
    if hit:
        return hit
    # A reviewer often quotes loosely; accept one clearly matching sentence.
    proof = set(norm(str(finding.get("evidence") or "")).split())
    if len(proof) < 6:
        return []
    scored = sorted(((len(proof & set(norm(s).split())) / len(proof), s) for s in _parts(text)), reverse=True)
    if scored and scored[0][0] >= 0.8 and (len(scored) == 1 or scored[1][0] < 0.5):
        return [scored[0][1]]
    return []


def _context(view, key, finding, kind):
    """The other blocks whose content bears on a finding."""
    section = view.owner[key]
    named = [r for r in dict.fromkeys(_REF.findall(str(finding.get("message") or ""))) if r in view.blocks and r != key]
    if kind == "omission":
        whole = _DERIVED.search(section["section"]) or re.search(r"report|objective|study|paper", str(finding.get("message")), re.I)
        return sorted(view.blocks) if whole else sorted(set(section["blocks"]) | set(named))
    if named:
        return sorted(named)
    if re.search(r"incoheren|dangling|coheren|off[- ]?role|disjoint|heading", f"{finding.get('category')} {finding.get('message')}", re.I):
        return sorted(section["blocks"])
    return sorted(view.blocks)


def _context_digest(view, keys):
    return checkpoints.digest(sorted(view.digests[k] for k in keys if k in view.digests))[:20]


class Ledger:
    def __init__(self, basis, sources=None, job=None, topic=""):
        self.basis, self.sources, self.job, self.topic = basis, sources or {}, job, topic
        saved = job.get(SAVED) if job is not None else None
        saved = saved if isinstance(saved, dict) and saved.get("basis") == basis else {}
        self.entries = list(saved.get("entries") or [])
        self.settled = set(saved.get("settled") or [])
        self.round = int(saved.get("round") or 0)
        self.reopened = 0

    def save(self):
        if self.job is not None:
            closed = [e for e in self.entries if e["status"] != "open"][-LIMIT:]
            self.entries = closed + [e for e in self.entries if e["status"] == "open"]
            self.job.put(SAVED, dict(basis=self.basis, entries=self.entries, settled=sorted(self.settled),
                                     round=self.round))

    # ------------------------------------------------------------ recording
    def _entry(self, view, finding, origin):
        key = finding.get("block")
        kind = kind_of(finding)
        entry = dict(finding=copy.deepcopy(finding), origin=origin, kind=kind, block=key,
                     content=view.digests[key], heading=view.owner[key]["section"], status="open",
                     opened=self.round, statements=[], context=None)
        if view.prose(key) and kind != "omission":
            hit = _statements(view.blocks[key], finding)
            if hit and len(hit) < len(view.parts(key)):
                entry["statements"] = [norm(s) for s in hit]
                entry["text"] = " ".join(hit)
        if kind != "intrinsic":
            keys = _context(view, key, finding, kind)
            entry["context"] = dict(keys=keys, whole=len(keys) == len(view.blocks),
                                    digest=_context_digest(view, keys))
        entry["id"] = checkpoints.digest([entry["statements"] or entry["content"], kind,
                                          (entry["context"] or {}).get("digest"),
                                          str(finding.get("category")).casefold()])[:16]
        return entry

    def _where(self, view, entry):
        """(block, evidence) where an entry's content still stands, or (None, '')."""
        if entry["statements"]:
            wanted = set(entry["statements"])
            order = [entry["block"]] + [k for k in view.blocks if k != entry["block"]]
            for key in order:
                if key not in view.blocks:
                    continue
                if key != entry["block"] and self._summary(view.owner[key]) != self._summary_name(entry["heading"]):
                    continue
                found = [s for n, s in view.parts(key) if n in wanted]
                if found:
                    return key, " ".join(found)
            return None, ""
        key = view.find(entry["block"], entry["content"])
        return (key, entry["finding"].get("evidence", "")) if key else (None, "")

    @staticmethod
    def _summary_name(name):
        return bool(_SUMMARY.search(str(name)))

    def _summary(self, section):
        return self._summary_name(section["section"])

    def _context_holds(self, view, entry, key):
        context = entry["context"]
        if not context:
            return True
        keys = sorted(view.blocks) if context["whole"] else context["keys"]
        if not context["whole"] and entry["kind"] == "omission":
            keys = sorted(set(keys) | set(view.owner[key]["blocks"]))
        return _context_digest(view, keys) == context["digest"]

    # ------------------------------------------------------------ independent evidence
    def evidence_for(self, view, entry, key):
        """Evidence from a separate check that answers a finding, or ''."""
        from .independent_review import citation_numbers

        finding = entry["finding"]
        if entry["origin"] != "review" or entry["kind"] != "intrinsic" or not view.prose(key):
            return ""
        said = f"{finding.get('category')} {finding.get('message')}"
        if not _SUPPORT.search(said) or re.search(r"incorrect|wrong|false|technical|arithmet|calculat", str(finding.get("category")), re.I):
            return ""
        text = entry.get("text") or view.blocks[key]
        quotes = []
        for part in _parts(text):
            cited = list(dict.fromkeys(citation_numbers(part, self.sources)))
            if not cited:
                return ""
            for n in cited:
                verdict = entailment.verdict(part, self.sources.get(n)) or {}
                quote = str(verdict.get("quote") or "")
                if not verdict.get("ok") or len(quote) < 20 or not entailment._numbers_present(part, quote):
                    return ""
                quotes.append(f"[{n}] {quote}")
        return " ".join(quotes)[:600]

    # ------------------------------------------------------------ reconciliation
    def _close(self, entry, status, why, proof=""):
        entry.update(status=status, closed=self.round, resolution=why)
        if proof:
            entry["proof"] = proof

    def _covers(self, view, entry, key, finding):
        if finding.get("block") != key:
            return False
        if not entry["statements"]:
            return kind_of(finding) == entry["kind"] or entry["kind"] == "intrinsic"
        hit = {norm(s) for s in _statements(view.blocks[key], finding)}
        return not hit or bool(hit & set(entry["statements"]))

    def _settled_key(self, view, key):
        return _digest([view.owner[key]["section"], view.digests[key]])

    def reconcile(self, inventory, found, protected=(), fresh=None):
        """Fold this round's model findings into the ledger.

        ``found`` maps an origin to its findings. ``fresh`` names the sections a reviewer read in
        this round. Returns (findings to add, ids of new findings to set aside).
        """
        from .independent_review import _finding

        view = View(inventory)
        self.round += 1
        current = [(o, f) for o, rows in found.items() for f in rows
                   if f.get("severity") in BLOCKING and f.get("block") in view.blocks]
        aside, kept = set(), []
        for origin, f in current:
            key = f["block"]
            if origin == "review" and self._settled_key(view, key) in self.settled and kind_of(f) == "intrinsic" \
                    and not str(f.get("message", "")).startswith("The cited source passage does not establish") \
                    and not any(e["status"] == "open" and self._where(view, e)[0] == key for e in self.entries):
                # This exact text already passed review; a second reading does not reopen it.
                aside.add(id(f))
                self.reopened += 1
                continue
            kept.append((origin, f))

        added, matched = [], set()
        for entry in self.entries:
            if entry["status"] != "open":
                continue
            key, proof = self._where(view, entry)
            if key is None:
                self._close(entry, "resolved", "content changed")
                continue
            if key in protected:
                self._close(entry, "resolved", "verified content")
                continue
            again = [f for _, f in kept if self._covers(view, entry, key, f)]
            if again:
                matched |= {id(f) for f in again}
                entry["block"] = key
                continue
            if not self._context_holds(view, entry, key):
                self._close(entry, "resolved", "related content changed")
                continue
            answer = self.evidence_for(view, entry, key)
            if answer:
                self._close(entry, "resolved", "independent evidence", answer)
                continue
            f = entry["finding"]
            entry["block"] = key
            added.append(_finding(view.owner[key], key, f["category"], f["severity"], f["message"], proof))

        answered = {(tuple(e["statements"]) or e["content"]) for e in self.entries
                    if e.get("resolution") == "independent evidence"}
        for origin, f in kept:
            if id(f) in matched or f["block"] in protected:
                continue
            entry = self._entry(view, f, origin)
            if (tuple(entry["statements"]) or entry["content"]) in answered and self.evidence_for(view, entry, f["block"]):
                aside.add(id(f))
                continue
            if not any(e["id"] == entry["id"] and e["status"] == "open" for e in self.entries):
                self.entries.append(entry)

        flagged = {f["block"] for _, f in kept} | {f["block"] for f in added}
        for key in view.blocks:
            mark = self._settled_key(view, key)
            if key in flagged:
                self.settled.discard(mark)
            elif fresh is None or view.owner[key]["id"] in fresh:
                self.settled.add(mark)
        self.save()
        return added, aside

    def apply(self, inventory, reviews, checks, protected=(), fresh=None):
        """Return (reviews, checks) with every open finding present."""
        from .independent_review import _combine

        found = dict(review=[f for r in reviews.values() for f in r.get("findings") or []], check=list(checks))
        added, aside = self.reconcile(inventory, found, protected, fresh)
        if not added and not aside:
            return reviews, checks
        out = {}
        for sid, r in reviews.items():
            rows = [f for f in r.get("findings") or [] if id(f) not in aside]
            extra = [f for f in added if f["sectionId"] == sid]
            if extra or len(rows) != len(r.get("findings") or []):
                rows = _combine(rows, extra)
                r = dict(r, findings=rows, verdict="fail" if any(f["severity"] in BLOCKING for f in rows) else "pass")
            out[sid] = r
        return out, [f for f in checks if id(f) not in aside]

    def open_entries(self):
        return [e for e in self.entries if e["status"] == "open"]

    def needs_review(self, inventory, sid):
        """Whether reading an unchanged section again could change its outcome."""
        view = View(inventory)
        for entry in self.open_entries():
            key, _ = self._where(view, entry)
            if key is None or view.owner[key]["id"] != sid:
                continue
            if not self._context_holds(view, entry, key) or self.evidence_for(view, entry, key):
                return True
        return False

    def summary(self):
        closed = {}
        for e in self.entries:
            if e["status"] != "open":
                closed[e["resolution"]] = closed.get(e["resolution"], 0) + 1
        return dict(opened=len(self.entries), open=len(self.open_entries()), resolved=closed,
                    settledNotReopened=self.reopened,
                    evidence=[dict(block=e["block"], message=e["finding"]["message"], proof=e["proof"])
                              for e in self.entries if e.get("proof")][:20])


# ---------------------------------------------------------------- dependencies

def awaiting_reread(job, inventory):
    """Unchanged sections whose open findings depend on context that has since changed."""
    saved = job.get(SAVED) if job is not None else None
    if not isinstance(saved, dict) or not saved.get("basis"):
        return set()
    ledger = Ledger(saved["basis"], None, job)
    view = View(inventory)
    out = set()
    for entry in ledger.open_entries():
        key, _ = ledger._where(view, entry)
        if key is not None and not ledger._context_holds(view, entry, key):
            out.add(view.owner[key]["id"])
    return out


def removed_material(before, after):
    """Statements that left the report between two inventories."""
    old, new = View(before), View(after)
    now = {n for k in new.blocks for n, _ in new.parts(k)}
    held = set(new.digests.values())
    gone = []
    for key, value in old.blocks.items():
        if old.digests[key] in held:
            continue
        if old.prose(key):
            gone += [s for n, s in old.parts(key) if n not in now]
        else:
            gone.append(_plain(value))
    return gone, " ".join(_plain(v) for v in new.blocks.values())


def depends(section, gone, remaining, common=frozenset()):
    """Whether an unchanged summary rests on material that was removed or rewritten."""
    if not gone:
        return False
    text = " ".join(_plain(v) for v in section["blocks"].values())
    lost_numbers = set().union(*(_numbers(g) for g in gone)) - _numbers(remaining)
    if _numbers(text) & lost_numbers:
        return True
    left = [set(concept_tokens(s)) - common for s in _parts(remaining)]
    for statement in _parts(text):
        mine = set(concept_tokens(statement)) - common
        if len(mine) < 3:
            continue
        for g in gone:
            shared = mine & (set(concept_tokens(g)) - common)
            if len(shared) >= 3 and len(shared) / len(mine) >= 0.4 \
                    and not any(len(mine & other) >= len(shared) for other in left):
                return True
    return False


def dependents(before, after, candidates):
    """Unchanged summary sections that a change elsewhere could have undermined."""
    gone, _ = removed_material(before, after)
    if not gone:
        return set()
    counts = {}
    for s in after.values():
        for t in set(concept_tokens(" ".join(_plain(v) for v in s["blocks"].values()))):
            counts[t] = counts.get(t, 0) + 1
    common = frozenset(t for t, c in counts.items() if c > max(3, len(after) // 2))
    out = set()
    for sid in candidates:
        rest = " ".join(_plain(v) for o, s in after.items() if o != sid and not _SUMMARY.search(s["section"])
                        for v in s["blocks"].values())
        if depends(after[sid], gone, rest, common):
            out.add(sid)
    return out


def basis(d, sources, analysis, criteria):
    return review_speed.key("ledger", content=[d.get("input"), d.get("kind"), d.get("notes")],
                            source=sources, criterion=criteria, analysis=analysis)
