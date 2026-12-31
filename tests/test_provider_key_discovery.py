"""Gemini and OpenAI keys are discovered from any number of numbered variables, safely."""

import logging

from portal.ai_provider import is_provider_key_variable, provider_key_sources


def synthetic(n):
    return f"AIzaSyntheticDiscoveryKey{n:04d}xyz"


def test_twenty_numbered_keys_are_read_in_numeric_order():
    env = {f"GEMINI_API_KEY_{i}": synthetic(i) for i in range(20, 0, -1)}
    labels = [label for label, _ in provider_key_sources("gemini", env)]
    assert labels == [f"GEMINI_API_KEY_{i}" for i in range(1, 21)]


def test_numbers_beyond_twenty_and_gaps_are_supported():
    env = {"GEMINI_API_KEY_3": synthetic(3), "GEMINI_API_KEY_250": synthetic(250), "GEMINI_API_KEY_12": synthetic(12)}
    assert [label for label, _ in provider_key_sources("gemini", env)] == [
        "GEMINI_API_KEY_3", "GEMINI_API_KEY_12", "GEMINI_API_KEY_250",
    ]


def test_single_and_list_variables_come_first_and_keep_compatibility():
    env = {
        "GEMINI_API_KEY_1": synthetic(1),
        "GEMINI_API_KEYS": f"{synthetic(10)},\n{synthetic(11)}; {synthetic(12)}",
        "GOOGLE_API_KEY": synthetic(2),
        "GEMINI_API_KEY": synthetic(3),
    }
    assert [label for label, _ in provider_key_sources("gemini", env)] == [
        "GEMINI_API_KEY", "GOOGLE_API_KEY",
        "GEMINI_API_KEYS[1]", "GEMINI_API_KEYS[2]", "GEMINI_API_KEYS[3]", "GEMINI_API_KEY_1",
    ]


def test_names_match_in_any_letter_case():
    env = {"Gemini_API_Key_1": synthetic(1), "gemini_api_key": synthetic(2)}
    assert provider_key_sources("gemini", env) == [("GEMINI_API_KEY", synthetic(2)), ("GEMINI_API_KEY_1", synthetic(1))]


def test_empty_duplicate_and_quoted_values():
    env = {
        "GEMINI_API_KEY": "   ",
        "GEMINI_API_KEY_1": f"  {synthetic(1)}  ",
        "GEMINI_API_KEY_2": synthetic(1),
        "GEMINI_API_KEY_3": f'"{synthetic(3)}"',
        "GEMINI_API_KEY_4": "",
    }
    assert provider_key_sources("gemini", env) == [("GEMINI_API_KEY_1", synthetic(1)), ("GEMINI_API_KEY_3", synthetic(3))]


def test_malformed_names_are_ignored():
    env = {
        "GEMINI_API_KEY_0": synthetic(0), "GEMINI_API_KEY_01": synthetic(1), "GEMINI_API_KEY_X": synthetic(2),
        "GEMINI_API_KEY_": synthetic(3), "GEMINI_API_KEY_1_OLD": synthetic(4), "MY_GEMINI_API_KEY_2": synthetic(5),
        "GEMINI_API_KEY_-3": synthetic(6),
    }
    assert provider_key_sources("gemini", env) == []
    assert not any(is_provider_key_variable(name) for name in ("MY_GEMINI_API_KEY_2", "GEMINI_API_KEY_X", "GEMINI_API_KEY_"))
    assert is_provider_key_variable("gemini_api_key_17") and is_provider_key_variable("OPENAI_API_KEY_9")


def test_malformed_values_are_skipped_and_logged_by_label_only(caplog):
    bad = "AIzaSynthetic bad value"
    with caplog.at_level(logging.WARNING, logger="srit-portal.ai"):
        assert provider_key_sources("gemini", {"GEMINI_API_KEY_7": bad, "GEMINI_API_KEY_8": synthetic(8)}) == [
            ("GEMINI_API_KEY_8", synthetic(8)),
        ]
    assert "GEMINI_API_KEY_7" in caplog.text
    assert bad not in caplog.text and "Synthetic" not in caplog.text


def test_openai_family_uses_the_same_rules():
    env = {"OPENAI_API_KEY_9": "sk-synthetic-nine", "OPENAI_API_KEY": "sk-synthetic-base", "GEMINI_API_KEY_1": synthetic(1)}
    assert provider_key_sources("openai", env) == [
        ("OPENAI_API_KEY", "sk-synthetic-base"), ("OPENAI_API_KEY_9", "sk-synthetic-nine"),
    ]
