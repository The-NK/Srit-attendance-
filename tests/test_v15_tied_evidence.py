"""Synthetic offline regression proposals. Run from a V15.1 checkout with pytest.
These are unit-level probes of specific helpers, not a reconstruction of a student draft.
"""
import copy

import pytest
from portal.pdf_engine import checkpoints, evidence, semantic_v9
from portal.pdf_engine.performance_recovery import recover_generated_performance

LINK = 'https://example.invalid/synthetic-study'


def example(text, *extra):
    return dict(abstract=[], body=[('Analysis', '', [('p', text), *extra])], refs=['Study ' + LINK])


def chart(title, unit, number):
    return ('fig', 'bar', title, dict(title=title, unit=unit, basis='illustrative',
            dataExplanation='Synthetic series for a local control only.',
            bars=[['A', number], ['B', number * 2], ['C', number * 3]], highlight=0))


def test_unrelated_series_with_same_magnitude_survives():
    untouched = chart('Power comparison in W', 'W', 0.5)
    plan = example('The query latency was 0.5 s for 100 records.', copy.deepcopy(untouched))
    assert recover_generated_performance(plan, '')
    assert plan['body'][0][2][1] == untouched


def test_simple_preflight_does_not_strand_a_chart():
    plan = example('The query latency was 0.5 s.', chart('Query latency in s', 's', 0.5))
    assert recover_generated_performance(plan, '')
    assert plan['body'][0][2][1][1] != 'bar'


def test_equivalent_unit_chart_tracks_withdrawn_value():
    plan = example('The query latency was 0.5 s for 100 records.', chart('Query latency in ms', 'ms', 500))
    assert recover_generated_performance(plan, '')
    assert plan['body'][0][2][1][1] != 'bar'


def test_other_metric_at_the_same_time_is_not_local_support():
    plan = example('The study reports a query latency of 0.5 s [1].')
    token = evidence.active.set(dict(researchLedger=[dict(citation=1, url=LINK,
        metadataStatus='verified', passage='The validation time was 0.5 s.')]))
    try:
        assert semantic_v9.performance_claim_issues(plan)
    finally:
        evidence.active.reset(token)


def test_support_equivalent_seconds_positive_control():
    plan = example('The study reports a query latency of 0.5 s [1].')
    token = evidence.active.set(dict(researchLedger=[dict(citation=1, url=LINK,
        metadataStatus='verified', passage='The study reports a query latency of 500 ms.')]))
    try:
        before = copy.deepcopy(plan)
        assert not semantic_v9.performance_claim_issues(plan)
        assert not recover_generated_performance(plan, '')
        assert plan == before
    finally:
        evidence.active.reset(token)


def test_mixed_claim_recovery_reaches_a_fixed_point():
    plan = example('Query latency was 32 ms for 100 records. Therefore this is faster.')
    assert recover_generated_performance(plan, '')
    saved = copy.deepcopy(plan)
    semantic_v9.check_performance(plan)
    assert '32 ms' not in str(plan)
    assert 'Therefore this is faster' not in str(plan)
    assert not recover_generated_performance(plan, '')
    assert saved == plan


def test_protected_input_unchanged():
    plan = example('The response time target is 0.5 s.')
    before = copy.deepcopy(plan)
    with pytest.raises(semantic_v9.PerformanceEvidenceError):
        recover_generated_performance(plan, 'Target 0.5 s.')
    assert plan == before


def test_saved_correction_reopens_without_stale_review(tmp_path, monkeypatch):
    monkeypatch.setattr(checkpoints.db, 'get_db_path', lambda: tmp_path/'db.sqlite')
    job_id = ('synthetic-owner', 'synthetic-draft', 'synthetic-job')
    inputs = {'pages': 17, 'kind': 'mini'}
    plan = example('The query latency was 32 ms for 100 records.')
    with checkpoints.scope(job_id, inputs):
        job = checkpoints.current.get()
        job.put('validated_plan', plan)
        job.put('independent-review-unresolved-v15', {'plan': plan})
        job.put('independent-review-passed-v15', {'plan': plan})
        job.put('fixture-verified-source', {'check': 8})
    with checkpoints.scope(job_id, inputs):
        job = checkpoints.current.get()
        candidate = job.get('validated_plan')
        with pytest.raises(semantic_v9.PerformanceEvidenceError):
            semantic_v9.check_performance(candidate)
        assert recover_generated_performance(candidate, '')
        job.commit_repair(candidate)
    with checkpoints.scope(job_id, inputs):
        job = checkpoints.current.get()
        loaded = job.get('validated_plan')
        assert loaded == candidate
        assert not recover_generated_performance(loaded, '')
        assert job.get('fixture-verified-source') == {'check': 8}
        assert job.get('independent-review-unresolved-v15') is None
        assert job.get('independent-review-passed-v15') is None


def test_separate_sentence_with_matching_value_is_not_enough():
    plan = example('The study reports a query latency of 0.5 s [1].')
    plan['numericEvidence'] = [dict(basis='cited', citation='[1]', url=LINK, value='0.5', unit='s')]
    token = evidence.active.set(dict(researchLedger=[dict(citation=1, url=LINK,
        metadataStatus='verified', passage='The query latency varies. Validation time was 0.5 s.')]))
    try:
        assert semantic_v9.performance_claim_issues(plan)
    finally:
        evidence.active.reset(token)


def test_equivalent_student_target_protects_entire_candidate():
    plan = example('The query latency was 32 ms.', ('p', 'The response time target is 0.5 s.'))
    before = copy.deepcopy(plan)
    with pytest.raises(semantic_v9.PerformanceEvidenceError):
        recover_generated_performance(plan, 'Target 500 ms.')
    assert plan == before


def test_separate_metric_with_same_time_survives():
    other = chart('Validation time in s', 's', 0.5)
    plan = example('The query latency was 0.5 s for 100 records.', copy.deepcopy(other))
    assert recover_generated_performance(plan, '')
    assert plan['body'][0][2][1] == other


def test_table_preflight_with_equivalent_chart_retracts_only_latency():
    from portal.pdf_engine.performance_recovery import repair_performance
    first = ['A', '500', '15 W']
    plan = example('Evaluation options.', ('table', [['Machine','Latency (ms)','Power'],first],
                   [0.3,0.35,0.35],'Comparison'), chart('Query latency in s', 's', 0.5))
    assert repair_performance(plan, '', preflight=True)
    assert plan['body'][0][2][1][1][1] == ['A','Test required','15 W']
    assert plan['body'][0][2][2][1] != 'bar'
