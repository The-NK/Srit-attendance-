"""Probe a reason-first technical prompt on one paragraph (whole and per sentence).

Usage: python tech_prompt_variant.py <case> <kind> <block> [rounds]
"""
import runpy, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
from portal.pdf_engine import independent_review as ir

ir.TECHNICAL_PROMPT = ir.TECHNICAL_PROMPT.replace(
    'Return {"results":[{"id":"ID","correct":true or false,',
    'First check each sentence in a short note: what it claims and whether that follows from the field\'s\n'
    'established facts and from the rest of the statement. Then decide.\n'
    'Return {"results":[{"id":"ID","check":"one short note per sentence","correct":true or false,',
)
assert '"check"' in ir.TECHNICAL_PROMPT
sys.argv = [r"C:\tmp\srit-v15\tech_sentence_probe.py", *sys.argv[1:]]
runpy.run_path(sys.argv[0], run_name="__main__")
