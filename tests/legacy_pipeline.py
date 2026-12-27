"""Keep pre-V15 mocked tests focused on the pipeline they were written to verify.

V15 tests enable the default pipeline explicitly and add integration coverage.
"""

import os
from contextlib import contextmanager


@contextmanager
def pipeline_for(module):
    name = str(module or "").split(".")[-1]
    previous = os.environ.get("SRIT_ACADEMIC_PIPELINE")
    if name.startswith("test_v15_"):
        os.environ["SRIT_ACADEMIC_PIPELINE"] = "1"
    else:
        os.environ["SRIT_ACADEMIC_PIPELINE"] = "0"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("SRIT_ACADEMIC_PIPELINE", None)
        else:
            os.environ["SRIT_ACADEMIC_PIPELINE"] = previous
