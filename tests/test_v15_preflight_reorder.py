"""REVIEW-19: repairing chapter order keeps labels, continued pages and cross-references consistent."""

import copy

from portal.pdf_engine import consistency_guards as kg, guard_repair
from tests.test_v15_guard_repair import MORE, SPARE, recover
from tests.test_v15_preflight_mutations import BODY, CLOSE, INTRO, report


def mini():
    return {"abstract": [["p", "Chapter 2 describes the gutters."]], "body": [
        ["Introduction", "Chapter 1", [["h", "1.1 Overview"], ["p", INTRO + " See Chapter 2 and Section 2.2."]]],
        ["Introduction", "Chapter 1 / continued", [["h", "1.2 Concepts"], ["p", SPARE]]],
        ["Collection design", "Chapter 2", [["h", "2.1 Gutters"], ["p", BODY]]],
        ["Collection design", "Chapter 2 / continued", [["h", "2.2 Weirs"], ["p", MORE]]],
        ["Conclusion", "", [["p", CLOSE], ["h", "References"], ["ref", "[1]", "Mehta (2020). Roofs.", ""]]],
    ]}


def shape(plan):
    return [(p[0], p[1]) for p in plan["body"]]


def test_ordered_report_is_left_alone():
    plan = mini()
    assert not guard_repair.reorder(plan) and plan == mini()


def test_mini_report_with_chapter_labels_is_restored():
    plan = mini()
    plan["body"] = [plan["body"][4], *plan["body"][:4]]
    assert guard_repair.reorder(plan)
    assert plan["body"] == mini()["body"]


def test_chapter_labels_follow_the_new_order_with_references():
    plan = mini()
    b = plan["body"]
    b[0][0] = b[1][0] = "Conclusion"
    b[4] = ["Introduction", "Chapter 3", [["h", "3.1 Close"], ["p", CLOSE]]]
    assert guard_repair.reorder(plan)
    assert shape(plan) == [("Introduction", "Chapter 1"), ("Collection design", "Chapter 2"),
                           ("Collection design", "Chapter 2 / continued"), ("Conclusion", "Chapter 3"),
                           ("Conclusion", "Chapter 3 / continued")]
    assert [p[2][0][1] for p in plan["body"]] == ["1.1 Close", "2.1 Gutters", "2.2 Weirs", "3.1 Overview",
                                                  "3.2 Concepts"]
    plan = mini()
    b = plan["body"]
    b[0][0] = b[1][0] = "Conclusion"
    b[2][0] = b[3][0] = "Introduction"
    b[4] = ["References", "", [b[4][2][-1]]]
    assert guard_repair.reorder(plan)
    assert shape(plan)[:2] == [("Introduction", "Chapter 1"), ("Introduction", "Chapter 1 / continued")]
    assert plan["body"][0][2][0][1] == "1.1 Gutters" and plan["body"][2][2][0][1] == "2.1 Overview"
    assert "See Chapter 1 and Section 1.2." in plan["body"][2][2][1][1]
    assert plan["abstract"][0][1] == "Chapter 1 describes the gutters."
    assert plan["body"][-1][0] == "References"


def test_continued_pages_move_with_their_chapter():
    plan = {"body": [
        ["3. Conclusion", "", [["p", CLOSE]]],
        ["3. Conclusion (continued)", "", [["p", SPARE]]],
        ["2. Design", "", [["p", BODY]]],
        ["2. Design (continued)", "", [["p", MORE]]],
        ["1. Introduction", "", [["p", INTRO]]],
        ["1. Introduction (continued)", "", [["p", SPARE]]],
    ], "academicPlan": {"sections": [{"id": "1.0", "page": 1}, {"id": "4.2", "page": 4}]}}
    assert guard_repair.reorder(plan)
    assert [p[0] for p in plan["body"]] == ["1. Introduction", "1. Introduction (continued)", "2. Design",
                                            "2. Design (continued)", "3. Conclusion", "3. Conclusion (continued)"]
    assert plan["academicPlan"]["sections"] == [{"id": "5.0", "page": 5}, {"id": "0.2", "page": 0}]


def test_unnumbered_continued_pages_stay_together():
    plan = {"body": [["Conclusion", "", [["p", CLOSE]]], ["Conclusion (continued)", "", [["p", SPARE]]],
                     ["Introduction", "", [["p", INTRO]]], ["Introduction (continued)", "", [["p", MORE]]],
                     ["Design", "", [["p", BODY]]]]}
    assert guard_repair.reorder(plan)
    assert [p[0] for p in plan["body"]] == ["Introduction", "Introduction (continued)", "Design", "Conclusion",
                                            "Conclusion (continued)"]


def test_renumbering_in_place_carries_prose_references():
    plan = {"body": [
        ["1. Introduction", "", [["p", "Chapters 5 and 3 cover design. Section 5.1 sizes gutters."]]],
        ["5. Design", "", [["h", "5.1 Gutters"], ["p", BODY], ["fig", "flow", "Layout from Chapter 5.", []]]],
        ["5. Design (continued)", "", [["h", "5.2 Weirs"], ["p", "As Section 5.2 shows, and per Section 9.4 of "
                                                                 "the code and Chapter 5 of [2], flow holds."]]],
        ["3. Conclusion", "", [["p", CLOSE]]],
    ]}
    assert guard_repair.reorder(plan)
    b = plan["body"]
    assert [p[0] for p in b] == ["1. Introduction", "2. Design", "2. Design (continued)", "3. Conclusion"]
    assert b[0][2][0][1] == "Chapters 2 and 3 cover design. Section 2.1 sizes gutters."
    assert b[1][2][2][2] == "Layout from Chapter 2." and b[2][2][0][1] == "2.2 Weirs"
    assert b[2][2][1][1] == ("As Section 2.2 shows, and per Section 9.4 of the code and Chapter 5 of [2], "
                             "flow holds.")


def test_numbered_chapters_keep_unnumbered_back_matter_in_place():
    plan = {"body": [["Preface", "", [["p", SPARE]]], ["3. Conclusion", "", [["p", CLOSE]]],
                     ["2. Design", "", [["p", BODY]]], ["1. Introduction", "", [["p", INTRO]]],
                     ["References", "", [["ref", "[1]", "Mehta (2020). Roofs.", ""]]]]}
    assert guard_repair.reorder(plan)
    assert [p[0] for p in plan["body"]] == ["Preface", "1. Introduction", "2. Design", "3. Conclusion",
                                            "References"]


def test_ambiguous_duplicate_numbers_do_not_move_references():
    plan = {"body": [["2. Introduction", "", [["p", "Chapter 2 explains."]]], ["1. Design", "", [["p", BODY]]],
                     ["2. Conclusion", "", [["p", CLOSE]]]]}
    assert guard_repair.reorder(plan)
    assert plan["body"][0][2][0][1] == "Chapter 2 explains." and not kg.order_issue(plan)


def test_continued_pages_recover_in_the_repair_loop():
    plan = report(MORE)
    plan["body"] = [["3. Conclusion", "", [["p", CLOSE]]], ["3. Conclusion (continued)", "", [["p", SPARE]]],
                    *copy.deepcopy(plan["body"][:2])]
    out, _ = recover(plan)
    assert [p[0] for p in out["body"]] == ["1. Introduction", "2. Collection design", "3. Conclusion",
                                           "3. Conclusion (continued)"]
