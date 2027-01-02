"""Snapshot binding, stable claim identifiers and item-level retries for section review."""

import copy
import hashlib
import json
import re

STALE = "review refers to a different candidate snapshot"
UNBOUND = "statement ID is not bound to this candidate snapshot"
UNRESOLVED = "unresolved review items were not corrected"
CONFLICT = "failed review has no critical or major finding"

_TAGGED = re.compile(r"(\d+\.\d+#\d+)\s*@\s*([0-9A-Za-z]+)")
_POSITIONAL = re.compile(r"\d+\.\d+")


def _digest(value, size=12):
    raw = json.dumps(value, sort_keys=True, default=str, ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()[:size]


def _norm(text):
    return " ".join(str(text or "").casefold().split())


def snapshot_id(**parts):
    """A short identifier of the exact candidate and evidence a reviewer is shown."""
    return _digest(parts, 8)


def bind_index(index, snapshot):
    return {f"{key}@{snapshot}": entry for key, entry in index.items()}


def _references(row):
    for claim in row.get("claims") if isinstance(row.get("claims"), list) else []:
        if isinstance(claim, dict):
            for field in ("statement", "claim"):
                if isinstance(claim.get(field), str) and len(claim[field]) <= 60:
                    yield claim, field
                elif field == "statement" and isinstance(claim.get(field), str):
                    yield claim, field
    for finding in row.get("findings") if isinstance(row.get("findings"), list) else []:
        if isinstance(finding, dict) and isinstance(finding.get("evidence"), str) and len(finding["evidence"]) <= 60:
            yield finding, "evidence"


def _positional(value):
    return len(value.split()) <= 3 and bool(_POSITIONAL.search(value))


def unbind(answer, snapshot, strict=False):
    """Strip this snapshot's tags from a response. Returns (answer, {sid: error}).

    A response naming another snapshot is refused whole. With ``strict``, a positional
    reference without a tag needs the response to carry this snapshot somewhere.
    """
    if not isinstance(answer, dict) or not isinstance(answer.get("reviews"), dict):
        return answer, {}
    answer = json.loads(json.dumps(answer, default=str))
    top = answer.pop("snapshot", None)
    top = None if top in (None, "") else str(top).strip().lower()
    bound = top == snapshot
    for row in answer["reviews"].values():
        if not isinstance(row, dict):
            continue
        if str(row.get("snapshot") or "").strip().lower() == snapshot:
            bound = True
        for item, field in _references(row):
            match = _TAGGED.search(item[field])
            if match and match[2].lower() == snapshot:
                bound = True
    errors = {}
    for sid, row in list(answer["reviews"].items()):
        if not isinstance(row, dict):
            continue
        own = row.pop("snapshot", None)
        own = None if own in (None, "") else str(own).strip().lower()
        error = STALE if any(v is not None and v != snapshot for v in (top, own)) else ""
        for item, field in _references(row):
            value = item[field]
            match = _TAGGED.search(value)
            if match:
                if match[2].lower() != snapshot:
                    error = STALE
                item[field] = _TAGGED.sub(r"\1", value, count=1)
            elif strict and not bound and not error and _positional(value):
                if field == "statement" or (
                    field == "claim" and item.get("statement") in (None, "")
                    and re.fullmatch(r"\s*(?:statement(?:Index)?\s*[:=]\s*)?\[?s?\d+\.\d+#\d+\]?\s*", value, re.I)
                ):
                    error = UNBOUND
        if error:
            errors[sid] = error
            del answer["reviews"][sid]
    return answer, errors


def statement_for(index, block, text):
    """The index entry holding an evaluated excerpt, or the block when it spans several."""
    needle = _norm(text)
    entries = [(k, _norm(e["text"])) for k, e in index.items() if e["block"] == block]
    exact = [k for k, t in entries if t == needle]
    if exact:
        return exact[0]
    inside = [k for k, t in entries if needle and needle in t]
    return inside[0] if len(inside) == 1 else block


def identify(review, index):
    """Give every evaluated claim a content-derived identifier that survives renumbering."""
    if not isinstance(review, dict) or not isinstance(review.get("claims"), list):
        return review
    claims, seen = [], {}
    for claim in review["claims"]:
        if not isinstance(claim, dict):
            claims.append(claim)
            continue
        basis = claim.get("reviewerBasis") or claim.get("basis")
        base = "c-" + _digest([_norm(claim.get("claim")), basis, str(claim.get("citation") or "")])
        seen[base] = seen.get(base, 0) + 1
        cid = base if seen[base] == 1 else f"{base}-{seen[base]}"
        claims.append(dict(
            claim, claimId=cid, statementId=statement_for(index, str(claim.get("block")), claim.get("claim")),
        ))
    return dict(review, claims=claims)


def is_outage(exc):
    return bool(getattr(exc, "provider_failure", False)) and getattr(exc, "provider_code", None) != "AI_INVALID_SCHEMA"


def carry_outage(error, exc):
    error.provider_failure = True
    error.provider_code = getattr(exc, "provider_code", None)
    return error


def _mark(item):
    return json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)


def _short(item):
    if not isinstance(item, dict):
        return str(item)[:200]
    return {k: (v[:300] if isinstance(v, str) else v) for k, v in item.items()
            if k in ("block", "statement", "claim", "basis", "citation", "quote", "severity",
                     "category", "evidence", "message")}


class PartialReview:
    """What survives of one section's review between attempts on the same snapshot."""

    def __init__(self, probe_claim, probe_finding, mismatch, optional):
        self.probe_claim = probe_claim
        self.probe_finding = probe_finding
        self.mismatch = mismatch
        self.optional = optional
        self.claims = []      # (raw, key, record)
        self.findings = []
        self.requote = []     # claims whose quote is malformed; they stand unless replaced
        self.pending = []     # dict(id, kind, reason, item, optional)
        self.verdict = "pass"
        self.assessment = ""
        self.counter = 0
        self.conflict = None  # the failed verdict that named no blocking finding

    def _add_pending(self, kind, reason, item, optional=False):
        mark = _mark(item)
        if any(p["kind"] == kind and _mark(p["item"]) == mark for p in self.pending):
            return
        self.counter += 1
        self.pending.append(dict(id=f"u{self.counter}", kind=kind, reason=reason, item=item, optional=optional))

    @staticmethod
    def usable(row):
        return (
            isinstance(row, dict) and row.get("verdict") in ("pass", "fail")
            and isinstance(row.get("assessment"), str) and len(row["assessment"].strip()) >= 8
            and isinstance(row.get("claims"), list)
            and (isinstance(row.get("findings"), list)
                 or ("findings" not in row and row["verdict"] == "pass" and bool(row["claims"])))
        )

    def _settle(self, kind, fresh, older):
        # Only items left over from an earlier attempt can be settled by this one.
        waiting = [p for p in self.pending if p["kind"] == kind and p["id"] in older]
        left = []
        for raw, record in fresh:
            tag = str(raw.get("resolves") or "").strip() if isinstance(raw, dict) else ""
            hit = next((p for p in waiting if p["id"] == tag), None)
            if hit:
                waiting.remove(hit)
                self.pending.remove(hit)
            else:
                left.append(record)
        for record in left:
            if not waiting:
                break
            def affinity(p):
                item = p["item"] if isinstance(p["item"], dict) else {}
                cite = str(item.get("citation") or "").strip("[] ")
                return (bool(cite) and cite == str(record.get("citation") or ""),
                        str(item.get("block") or "") == str(record.get("block") or ""),
                        not p["optional"])
            hit = max(waiting, key=affinity)
            waiting.remove(hit)
            self.pending.remove(hit)
        for p in waiting:
            if p["optional"]:
                self.pending.remove(p)

    def _reject(self, kind, reason, raw, older, optional=False):
        tag = str(raw.get("resolves") or "").strip() if isinstance(raw, dict) else ""
        waiting = [p for p in self.pending if p["kind"] == kind and p["id"] in older]
        again = next((p for p in waiting if p["id"] == tag), None) or next(
            (p for p in waiting if _mark(p["item"]) == _mark(raw)), None)
        if again is None and waiting and not tag:
            again = waiting[0]
        if again is None:
            self._add_pending(kind, reason, raw, optional)
            return
        older.discard(again["id"])
        again.update(reason=reason, item=raw, optional=optional)

    def absorb(self, row, retry_quotes):
        """Fold one response into this state and return the merged row for validation."""
        row = dict(row)
        stated = row.get("verdict")
        explained = isinstance(row.get("assessment"), str) and len(row["assessment"].strip()) >= 8
        listed = isinstance(row.get("findings"), list)
        if row.get("verdict") not in ("pass", "fail"):
            row["verdict"] = self.verdict
        if not (isinstance(row.get("assessment"), str) and len(row["assessment"].strip()) >= 8):
            row["assessment"] = self.assessment
        claims = row.get("claims") if isinstance(row.get("claims"), list) else []
        findings = row.get("findings")
        if findings is None:
            findings = []
        if not isinstance(findings, list):
            return row

        known = {key for _, key, _ in self.claims}
        older = {p["id"] for p in self.pending}
        fresh = []
        for raw in claims:
            key, record, reason = self.probe_claim(raw)
            if reason:
                self._reject("claim", reason, raw, older)
                continue
            if key in known:
                # A repeat settles an item only when the reviewer says that item meant this claim.
                tag = str(raw.get("resolves") or "").strip()
                self.pending = [p for p in self.pending
                                if not (p["id"] == tag and p["kind"] == "claim" and tag in older)]
                continue
            known.add(key)
            fresh.append((raw, record))
            self.requote = [q for q in self.requote if (q[2].get("block"), q[2].get("citation"))
                            != (record.get("block"), record.get("citation"))]
            (self.requote if retry_quotes and self.mismatch(record) else self.claims).append((raw, key, record))
        self._settle("claim", fresh, older)

        fresh = []
        for raw in findings:
            record, reason = self.probe_finding(raw)
            if reason:
                self._reject("finding", reason, raw, older, self.optional(reason))
                continue
            if _mark(record) in {_mark(r) for _, r in self.findings}:
                continue
            self.findings.append((raw, record))
            fresh.append((raw, record))
        self._settle("finding", fresh, older)

        self.assessment = row["assessment"]
        if self.conflict is not None:
            # The reviewer was shown its contradiction and asked to settle it.
            if stated == "pass" and explained and listed:
                self.verdict, self.conflict = "pass", None
            elif stated == "fail":
                # Insisting on failure makes the named defects blocking, so they are repaired.
                self.findings = [(dict(raw, severity="major"), dict(rec, severity="major"))
                                 if rec.get("severity") == "minor" and str(raw.get("severity")) == "minor"
                                 else (raw, rec) for raw, rec in self.findings]
                self.verdict = "fail"
        else:
            # A failed verdict with no finding at all stays failed, so validation still refuses it.
            self.verdict = "fail" if "fail" in (self.verdict, row["verdict"]) else "pass"
        return dict(row, verdict=self.verdict, assessment=self.assessment,
                    claims=[copy.deepcopy(c) for c, _, _ in self.claims + self.requote],
                    findings=[copy.deepcopy(f) for f, _ in self.findings])

    def ask_verdict(self):
        """Mark a failed verdict without a blocking finding for the next attempt to settle."""
        if self.conflict is None:
            self.conflict = dict(verdict="fail", assessment=self.assessment[:400],
                                 findings=[_short(rec) for _, rec in self.findings])

    def error(self):
        required = [p for p in self.pending if not p["optional"]]
        if not required:
            return ""
        return f"{UNRESOLVED}: " + ", ".join(p["id"] for p in required) + f" ({required[0]['reason']})"

    def request(self):
        items = [dict(id=p["id"], kind=p["kind"], problem=p["reason"], previous=_short(p["item"]))
                 for p in self.pending]
        items += [dict(id=f"q{i}", kind="claim", problem="quote is not an exact excerpt from the cited passage",
                       previous=_short(raw)) for i, (raw, _, _) in enumerate(self.requote, 1)]
        asked = dict(conflictingVerdict=self.conflict) if self.conflict is not None else {}
        return dict(
            asked,
            keptClaims=[dict(block=r.get("block"), citation=r.get("citation"), claim=str(r.get("claim"))[:120])
                        for _, _, r in self.claims],
            keptFindings=len(self.findings),
            unresolvedItems=items,
        )

    def reviewed(self):
        return {(str(r.get("block")), str(r.get("citation"))) for _, _, r in self.claims
                if r.get("citation") and r.get("basis") in ("published", "foundational")}
