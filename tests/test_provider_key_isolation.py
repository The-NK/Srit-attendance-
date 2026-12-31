"""Offline tests run without any provider key, whichever key variables the machine defines."""

import os

from portal.ai_provider import _get_gemini_api_keys, _get_openai_api_keys, is_provider_key_variable
from tests.conftest import PROVIDER_KEY_VARIABLES


def test_every_key_variable_the_provider_reads_is_cleared():
    assert {"GEMINI_API_KEY_1", "GEMINI_API_KEY_20", "GOOGLE_API_KEY", "GEMINI_API_KEYS"} <= set(PROVIDER_KEY_VARIABLES)
    assert not [name for name in os.environ if is_provider_key_variable(name)]
    assert _get_gemini_api_keys() == []
    assert _get_openai_api_keys() == []
