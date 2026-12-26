"""V9 structural/semantic checks. Deterministic safeguards, not a truth oracle."""
import re, math
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any

_CIT=re.compile(r'\[\s*\d+(?:\s*,\s*\d+)*\s*\]')
_ID=re.compile(r'\b(?:section|block|stage|checkpoint|check|step|audit)\s+\d+(?:[.\-]\d+){1,4}\b',re.I)
_SENT=re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9])')
_WORD=re.compile(r"[\w’'-]+",re.UNICODE)
def sentence_key(s):
    s=_CIT.sub('',str(s))
    s=_ID.sub(lambda m:m.group(0).split()[0]+' ID',s)
    return ' '.join(_WORD.findall(s.casefold()))
def similarity(a,b):
    if a==b:return 1.
    if not a or not b:return 0.
    A=set(a.split());B=set(b.split())
    if len(A&B)/max(1,len(A|B))<.72:return 0.
    return SequenceMatcher(None,a,b,autojunk=False).ratio()
def repetition_issues(plan):
    """Ignore mechanical section/citation identifiers, but do not erase real numbers."""
    seen=[];hits=[]
    sections=[]
    for i,entry in enumerate(plan.get('body',[]),1):
        if len(entry)<3:continue
        for b in entry[2]:
            if b[0]!='p':continue
            for sent in _SENT.split(' '.join(str(b[1]).split())):
                key=sentence_key(sent)
                if len(key.split())<14:continue
                for prior_page,prior in seen:
                    if similarity(key,prior)>=.9:
                        hits.append(f'Near-duplicate prose in body sections {prior_page} and {i}: {sent[:90]}')
                        break
                seen.append((i,key))
    # A single repeated sentence can be a deliberate recap; repeated filler or
    # same-section duplicate paragraphs is not acceptable.
    if len(hits)>=3:return hits[:3]
    return []
def table_reuse_issues(plan):
    titles=set();sigs={}
    blocks=list(plan.get('abstract') or [])
    for entry in plan.get('body',[]):blocks.extend(entry[2])
    for b in blocks:
        if b[0]!='table' or len(b)<2:continue
        rows=b[1]
        if len(rows)<3:continue
        title=str(b[3] if len(b)>3 else '').casefold().strip()
        # Only strip appended mechanical numbers from the first textual label
        # when every row uses the same suffix. Retain numerical measurement columns.
        raw=[str(row[0]) for row in rows[1:]]
        suffix=[re.search(r'\s+(\d+)$',x) for x in raw]
        mechanical=bool(suffix and all(suffix) and len({m.group(1) for m in suffix})==1)
        def norm_cell(v):return ' '.join(str(v).casefold().split())
        data=tuple(tuple(norm_cell(re.sub(r'\s+\d+$','',str(v)) if col==0 and mechanical else v)
                         for col,v in enumerate(row)) for row in rows[1:])
        if data in sigs:return [f'Duplicate table data: {sigs[data]} and {title}']
        sigs[data]=title
        if title in titles and title:return [f'Duplicate table title: {title}']
        titles.add(title)
    return []
def caption_type(caption):
    s=str(caption).casefold()
    if re.search(r'\b(?:entity[- ]relationship|er diagram)\b',s):return 'er'
    if re.search(r'\b(?:bar chart|histogram|latency (?:across|comparison)|comparison of query latency|quantitative comparison|storage size by)\b',s):return 'bar'
    return None
def figure_contract(expected_type,block):
    if not isinstance(block,(list,tuple)) or len(block)<3 or block[0]!='fig':raise ValueError('Invalid figure block.')
    actual=str(block[1]);c=caption_type(block[2])
    if expected_type in ('er','bar') and actual!=expected_type:
        raise ValueError(f'Figure contract: required {expected_type}, renderer received {actual}. Regenerate figure data.')
    if c and c!=actual:
        raise ValueError(f'Figure caption promises {c}, but the rendered graphic is {actual}.')
    if actual in ('er','bar') and (len(block)<4 or not isinstance(block[3],dict)):
        raise ValueError('Structured figure payload is missing.')
    if actual=='bar':
        bars=block[3].get('bars',[])
        if len(bars)<2 or any(len(b)!=2 or not math.isfinite(float(b[1])) for b in bars):
            raise ValueError('Bar chart requires complete finite values.')
    if actual=='er':
        ents=block[3].get('entities',[]);rels=block[3].get('relationships',[])
        if len(ents)<3 or not rels or any(not e.get('name') or not e.get('keys') for e in ents):
            raise ValueError('ER diagram requires entities, keys and explicit relationships.')
    return block
_PERF=re.compile(r"\b(?:latency|throughput|cache hit(?: rate)?|response time|query time|execution time|validation time|join operation|query operation|transactions per second)\b",re.I)
_QUANTITY=re.compile(r"(?<![\w.])([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*(ms|milliseconds?|seconds?|s|%|percent|tps|transactions/s)(?![\w])",re.I)
def _unit(unit):
    u=str(unit).casefold().strip()
    return {'millisecond':'ms','milliseconds':'ms','second':'s','seconds':'s','percent':'%','transactions/s':'tps'}.get(u,u)
def _evidence_supported(record,value,unit):
    if not isinstance(record,dict):return False
    try:
        if float(record.get('value'))!=value or _unit(record.get('unit'))!=_unit(unit):return False
    except (TypeError,ValueError):return False
    basis=str(record.get('basis','')).lower()
    if basis=='measured':
        return all(len(str(record.get(k,'')))>=8 for k in ('method','dataset','result_artifact'))
    if basis=='cited':
        return bool(re.fullmatch(r'\[\d+\]',str(record.get('citation','')).strip())) and str(record.get('url','')).startswith('https://')
    if basis in ('computed','illustrative'):
        # Structural evidence: integration must independently execute the derivation.
        return len(str(record.get('inputs','')))>8 and len(str(record.get('derivation','')))>8
    return False
def performance_claim_issues(plan):
    """Require traceable metadata on numerical performance claims.
    Proof records must still be independently verified; matching metadata isn't proof."""
    records=plan.get('numericEvidence') or []
    if not isinstance(records,list):return ['Malformed numericEvidence list.']
    chunks=[]
    for block in plan.get('abstract',[]):
        if block[0]=='p':chunks.extend(_SENT.split(str(block[1])))
    for _name,_ch,blocks in plan.get('body',[]):
        for b in blocks:
            if b[0]=='p':chunks.extend(_SENT.split(str(b[1])))
            elif b[0]=='table' and b[1]:
                headers=b[1][0]
                for j,head in enumerate(headers):
                    if not _PERF.search(str(head)):continue
                    um=re.search(r'\((ms|s|%|tps)\)',str(head),re.I)
                    if um:
                        for row in b[1][1:]:
                            if j<len(row):
                                for n in re.findall(r'\d+(?:\.\d+)?',str(row[j])):
                                    chunks.append(str(head)+' '+n+' '+um.group(1))
    err=[]
    for sentence in chunks:
        if not _PERF.search(sentence):continue
        for m in _QUANTITY.finditer(sentence):
            value=float(m[1].replace(',',''));unit=m[2]
            if not any(_evidence_supported(r,value,unit) for r in records):
                err.append(f'Unsupported performance quantity {m[1]} {unit}: supply independently verified evidence.')
    return list(dict.fromkeys(err))[:6]
def semantic_issues(plan):
    errors=repetition_issues(plan)+table_reuse_issues(plan)+performance_claim_issues(plan)
    for entry in plan.get('body',[]):
        for b in entry[2]:
            if b[0]=='fig':
                try:figure_contract(None,b)
                except (ValueError,TypeError) as e:errors.append(str(e))
    return errors
def validate_semantics(plan):
    errors=semantic_issues(plan)
    if errors:raise ValueError('Semantic quality gate: '+errors[0])
    return plan
