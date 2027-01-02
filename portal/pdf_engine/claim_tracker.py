"""The claim dependency map inside a review run.

The map is saved in the job checkpoint after every reading and in the approved plan. Repair and
re-review ask it which unchanged claims lost their support, and a later run reuses the passing
review of a section only when nothing that section depends on has changed.
"""

import contextvars
import copy
import json
import logging
import re
from contextlib import contextmanager

from . import checkpoints, claim_map, evidence, finding_ledger

SAVED = "independent-review-claim-map-v1"
FIELD = "claimMap"
VERSION = 1
_active = contextvars.ContextVar("claim_tracker", default=None)
_REFERS = re.compile(r"\b(?:fig(?:ure)?s?|diagram|chart|graph|table|illustration)\b", re.I)
_GLOBAL_BASIS = ("computed", "user-supplied")
logger = logging.getLogger(__name__)


def approved(plan):
    """The signed map stored with a plan's approval, or None."""
    review = plan.get("independentReview") if isinstance(plan, dict) else None
    held = review.get(FIELD) if isinstance(review, dict) else None
    trusted = evidence.trusted(held) if isinstance(held, dict) else None
    if not trusted or trusted.get("purpose") != "claim-map" or trusted.get("version") != VERSION:
        return None
    return trusted


def _failed(exc):
    from .academic_plan import RecoverableAcademicError

    logger.error("Claim map unavailable", exc_info=exc)
    return RecoverableAcademicError(
        "The record of the evidence behind this report could not be completed, so the report was not approved. "
        "Your work is saved; retry to continue.")


def _safe(fn):
    """Retry once without earlier state, then withhold approval. No report is approved unmapped."""
    def run(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except Exception:
            logger.warning("Claim map step %s failed; retrying without earlier state", fn.__name__, exc_info=True)
        self.saved, self.previous, self.structure = {}, None, None
        try:
            return fn(self, *args, **kwargs)
        except Exception as exc:
            raise _failed(exc) from exc
    return run


@contextmanager
def scope():
    token = _active.set(None)
    try:
        yield
    finally:
        _active.reset(token)


def start(plan, d, contract, sources, analysis, ledger, job):
    try:
        tracker = Tracker(plan, d, contract, sources, analysis, ledger, job)
    except Exception as exc:
        raise _failed(exc) from exc
    _active.set(tracker)
    return tracker


def reused(sid, inventory):
    """A saved passing review for an unchanged section that no changed dependency touches."""
    tracker = _active.get()
    return tracker.reuse(sid, inventory) if tracker is not None else None


def dependents_of(key):
    """What a rewrite of one paragraph should know about the claims elsewhere that rest on it."""
    tracker = _active.get()
    return dict(tracker.resting.get(key) or {}) if tracker is not None else {}


def forced():
    """Sections whose support changed, so that no earlier review of them may be served."""
    tracker = _active.get()
    return set(tracker.forced) if tracker is not None else set()


def _plain(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)


class Tracker:
    def __init__(self, plan, d, contract, sources, analysis, ledger, job):
        from . import independent_review as ir

        self.ir, self.d, self.contract, self.sources, self.analysis = ir, d, contract, sources, analysis
        self.ledger, self.job = ledger, job
        self.resting = {}
        saved = job.get(SAVED) if job is not None else None
        self.saved = saved if isinstance(saved, dict) and isinstance(saved.get("map"), dict) else {}
        self.previous = self.saved.get("map") or approved(plan)
        self.map, self.plan, self.structure = None, None, None
        self.forced, self.reused, self.trace = set(), set(), []
        self.frame = ir.review_cache_key(
            "claim-map", title=plan.get("title"), request={k: d.get(k) for k in ("input", "kind", "notes")},
            disciplines=contract.get("disciplines", []), units=plan.get("units"),
            planned=ir._effective_planned_objectives(plan.get("academicPlan"), analysis),
            retired=bool((plan.get("academicPlan") or {}).get("retiredObjectives"))
            if isinstance(plan.get("academicPlan"), dict) else False,
            sources=[[n, claim_map._source_id(s)] for n, s in sources.items()],
            analysed=bool(analysis), code=[_plain(b[1]) for _, _, bl in evidence.blocks(plan) for b in bl
                                           if b and b[0] == "code"])
        self.inputs = dict(
            sources={n: checkpoints.digest(s) for n, s in sources.items()},
            analysis=checkpoints.digest(analysis) if analysis else "",
            figures=self._figures(plan))

    @staticmethod
    def _figures(plan):
        return {f"{g}.{j}": checkpoints.digest(list(b)) for g, _, bl in evidence.blocks(plan)
                for j, b in enumerate(bl) if b and b[0] in ("fig", "table")}

    def _build(self, plan, reviews=None, findings=(), protected=(), previous=None):
        inventory = self.ir.sections(plan, self.d["kind"])
        failed = {}
        for f, name in findings:
            failed.setdefault(f.get("block"), []).append(name)
        checked = dict(failed=failed, protected=set(protected),
                       sections={k: sid for sid, s in inventory.items() for k in s["blocks"]})
        return claim_map.build(plan, self.d, {"sections": reviews or {}}, previous, checked)

    def _shape(self, plan, previous=None):
        return self._build(plan, previous=previous)

    # ------------------------------------------------------------ across runs
    @_safe
    def reuse(self, sid, inventory):
        saved, section = self.saved, inventory.get(sid)
        if not saved or section is None or sid in self.forced or saved.get("frame") != self.frame:
            return None
        held = (saved.get("reviews") or {}).get(sid)
        if not held or held.get("section") != checkpoints.digest(section) or saved.get("open"):
            return None
        if sid in self.ir._summary_ids(inventory) or finding_ledger._DERIVED.search(section["section"]):
            return None
        old, now = saved["inputs"], self.inputs
        review = held["review"]
        text = " ".join(_plain(v) for v in section["blocks"].values())
        claims = [c for c in review.get("claims") or [] if isinstance(c, dict)]
        moved = {n for n, h in now["sources"].items() if old["sources"].get(n) != h}
        analysed = old["analysis"] != now["analysis"]
        drawn = old["figures"] != now["figures"]
        if not (moved or analysed or drawn):
            return None  # The ordinary cache decides when no evidence changed.
        used = set(self.ir.citation_numbers(text, self.sources))
        used |= {str(c.get("citation") or "").strip("[] ") for c in claims}
        used |= {n for k in section["blocks"] for n in self.ir.planned_sources(self.plan, k)}
        before = saved["map"]
        mine = {c: r for c, r in before["claims"].items() if r["location"] in section["blocks"]}
        used |= {str(before["dependencies"][u].get("citation")) for r in mine.values() for u in r["dependsOn"]}
        if used & moved:
            return None
        kinds = {before["dependencies"][u]["kind"] for r in mine.values() for u in r["dependsOn"]}
        if analysed and (re.search(r"\d", claim_map._CITE.sub("", text)) or kinds & {"computed", "assumption", "illustrative"}
                         or any(c.get("basis") in (*_GLOBAL_BASIS, "illustrative") for c in claims)
                         or any(not isinstance(v, str) for v in section["blocks"].values())):
            return None
        if drawn and (_REFERS.search(text) or kinds & {"figure", "table"}):
            return None
        if set(mine) & set(claim_map.invalidated(saved["shape"], self._now())):
            return None
        self.reused.add(sid)
        return copy.deepcopy(review)

    def _now(self):
        if self.structure is None:
            self.structure = self._shape(self.plan, self.saved.get("shape"))
        return self.structure

    @_safe
    def begin(self, plan):
        self.plan = plan
        shape = self.saved.get("shape")
        if shape:
            now = self._now()
            lost = claim_map.undermined(shape, now)
            self.forced |= {now["claims"][c]["sectionId"] for c in lost}
            self._note("resume", shape, now)

    # ------------------------------------------------------------ within a run
    def _note(self, step, before, after, **extra):
        lost = claim_map.invalidated(before, after)
        self.trace.append(dict(step=step, changed=claim_map.changed(before, after)[:40],
                               invalidated=lost[:80], reused=len(after["claims"]) - len(lost), **extra))
        del self.trace[:-8]

    @_safe
    def reread(self, plan, after):
        """Unchanged sections holding a claim whose support a repair altered."""
        if self.map is None or plan is None:
            return set()
        before, old = self.shape, self.blocks
        now = self._shape(plan, before)
        hit = {now["claims"][c]["sectionId"] for c in claim_map.undermined(before, now)}
        prose = {k: v for s in after.values() for k, v in s["blocks"].items()}
        for c, row in before["claims"].items():
            # A claim that left the map because its support vanished is undermined too.
            if c not in now["claims"] and row["location"] in prose and prose[row["location"]] == old.get(row["location"]):
                hit.add(row["sectionId"])
        hit = {sid for sid in hit if sid in after}
        self.forced |= hit
        self.plan, self.structure = plan, None
        self._note("repair", before, now, reread=sorted(hit))
        return hit

    @_safe
    def stale(self, only):
        """Blocks whose earlier whole-report check no longer holds."""
        if only is None or not self.forced or self.plan is None:
            return only
        inventory = self.ir.sections(self.plan, self.d["kind"])
        return set(only) | {k for sid in self.forced if sid in inventory for k in inventory[sid]["blocks"]}

    @_safe
    def repair(self, targets, protected, allowed, payload, history):
        """Tell the repair which claims rest on what it edits, and let it correct them."""
        if self.map is None:
            return {}
        claims, deps = self.map["claims"], self.map["dependencies"]
        edited = [c for c, r in claims.items() if r["location"] in targets]
        resting, seen = {}, {}
        for k, row in deps.items():
            if row.get("location") in targets:
                for c in claim_map.dependents(self.map, k):
                    where = claims[c]["location"]
                    if where not in targets and where not in protected:
                        resting.setdefault(where, []).append(c)
                        seen.setdefault(row["location"], []).append(claims[c]["text"])
        # A figure or table that the edited paragraph describes depends on that description.
        for c in edited:
            for u in claims[c]["dependsOn"]:
                if deps[u]["kind"] in ("figure", "table") and deps[u]["location"] not in targets:
                    seen.setdefault(claims[c]["location"], []).append(
                        f"This paragraph refers to {deps[u]['label']}; keep that reference.")
        self.resting = {k: dict(dependentClaims=dict(
            statements=list(dict.fromkeys(v))[:6],
            guidance="These statements elsewhere in the report, or this paragraph's own references, rely on "
                     "what it says. Keep any value or reference they rely on unless a listed problem concerns it."))
            for k, v in seen.items()}
        history["claims"] = dict(edited=edited[:60], dependents=sorted(c for v in resting.values() for c in v)[:60])
        inventory = self.ir.sections(self.plan, self.d["kind"])
        blocks = {k: v for s in inventory.values() for k, v in s["blocks"].items()}
        extra = {k: blocks[k] for k in sorted(resting) if isinstance(blocks.get(k), str)}
        if extra:
            allowed |= set(extra)
            payload["dependentClaims"] = extra
        return extra

    @_safe
    def record(self, plan, reviews, local, technical, protected):
        findings = [(f, "deterministic") for f in self.ir._blocking(local)]
        findings += [(f, "technical_check") for f in self.ir._blocking(technical)]
        findings += [(f, "independent_review") for r in reviews.values() for f in self.ir._blocking(r["findings"])]
        self.map = self._build(plan, reviews, findings, protected, self.map or self.previous)
        self.plan, self.forced, self.structure = plan, set(), None
        inventory = self.ir.sections(plan, self.d["kind"])
        self.blocks = {k: v for s in inventory.values() for k, v in s["blocks"].items()}
        shape = self.shape = self._shape(plan, self.saved.get("shape"))
        if self.job is None:
            return
        kept = {sid: dict(section=checkpoints.digest(inventory[sid]), review=r) for sid, r in reviews.items()
                if sid in inventory and r.get("verdict") == "pass" and not r.get("findings")}
        self.job.put(SAVED, dict(map=self.map, shape=shape, frame=self.frame, inputs=self.inputs, reviews=kept,
                                 open=bool(self.ledger.open_entries()), trace=self.trace))

    def approve(self, plan, result):
        """Attach the signed map to the approved plan. Returns the result for the caller."""
        if self.map is None:
            raise _failed(ValueError("No claim map was recorded."))
        claims = self.map["claims"]
        for row in claims.values():
            row["status"] = "approved"
        body = json.loads(json.dumps(dict(
            purpose="claim-map", version=VERSION, contentHash=result["contentHash"], kind=self.d.get("kind"),
            evidence=(plan.get("evidenceContract") or {}).get("signature"),
            claims=claims, dependencies=self.map["dependencies"], trace=self.trace,
            reusedSections=sorted(self.reused)), default=str))
        body["digest"] = checkpoints.digest([body["contentHash"], body["evidence"], body["claims"], body["dependencies"]])
        plan["independentReview"][FIELD] = evidence.seal(body)
        return dict(result, **{FIELD: dict(digest=body["digest"], claims=len(claims),
                                           dependencies=len(body["dependencies"]),
                                           reusedSections=sorted(self.reused))})
