"""Attributed measurements absent from the cited source are recoverable; first-person ones are not."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from portal.pdf_engine import evidence, provenance
from portal.pdf_engine.claim_recovery import verify_generated

URL = "https://doi.org/10.1234/seismic"
CONTRACT = {
    "researchLedger": [{
        "citation": 1, "url": URL, "metadataStatus": "verified",
        "passage": "Borehole seismometers recorded ground accelerations that decayed with depth.",
    }],
}
UNSOURCED = (
    "Comparative studies report that borehole sensors resolve accelerations below 0.002 g "
    "based on observed amplitudes between 3 and 8 mm [1]."
)


def plan(text):
    return {
        "abstract": [],
        "body": [("Analysis", "", [
            ("p", "Seismic monitoring compares surface and borehole records to separate site effects. " + text),
        ])],
        "refs": ["Borehole seismology study. " + URL],
    }


def run(fn, *args):
    token = evidence.active.set(CONTRACT)
    try:
        return fn(*args)
    finally:
        evidence.active.reset(token)


def test_attributed_unsourced_measurement_is_an_unsupported_quantity():
    with pytest.raises(provenance.UnsupportedQuantity):
        run(provenance.verify_claims, plan(UNSOURCED), "", "")


def test_first_person_measurement_still_fails_outright():
    text = "We observed amplitudes between 3 and 8 mm in the borehole [1]."
    with pytest.raises(ValueError) as error:
        run(provenance.verify_claims, plan(text), "", "")
    assert not isinstance(error.value, provenance.UnsupportedQuantity)
    assert "documented method, dataset and results" in str(error.value)


def test_recovery_rewrites_the_unsourced_measurement():
    draft = plan(UNSOURCED)
    rewrite = (
        "Comparative studies describe the resolution of borehole sensors qualitatively, "
        "relating it to the observed signal amplitudes [1]."
    )
    call = AsyncMock(return_value={"replacements": [rewrite]})
    run(lambda: asyncio.run(verify_generated(draft, "", "", [("Borehole seismology study.", URL)], "", call)))
    assert rewrite in draft["body"][0][2][0][1]
    run(provenance.verify_claims, draft, "", "")
