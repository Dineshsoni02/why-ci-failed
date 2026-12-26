import json

import pytest

from evaluation.labels import find_places
from evaluation.measure import interval, lines_needed, solved, whole_label_shown
from evaluation.split import SAMPLE, SPLIT, make_split


@pytest.mark.parametrize(
    ("label_length", "needed"), [(1, 1), (2, 1), (3, 2), (7, 4), (10, 5), (11, 5), (500, 5)]
)
def test_half_of_the_label_is_needed_and_five_lines_are_enough(
    label_length: int, needed: int
) -> None:
    assert lines_needed(set(range(label_length))) == needed


def test_solved_needs_enough_labelled_lines() -> None:
    label = {10, 11, 12, 13}
    assert solved([label], {11, 12, 50})
    assert not solved([label], {13, 14, 15})
    assert not solved([label], set())


def test_showing_more_than_the_limit_never_counts() -> None:
    assert solved([{10}], set(range(1, 31)))
    assert not solved([{10}], set(range(1, 32)))
    assert not whole_label_shown([{10}], set(range(1, 32)))


def test_the_same_text_elsewhere_counts() -> None:
    assert solved([{10, 11}, {90, 91}], {90, 91})


def test_interval_draws_whole_repositories() -> None:
    same_in_each_repository = [("a", True)] * 50 + [("b", False)] * 50
    assert interval(same_in_each_repository, rounds=500) == (0.0, 1.0)


def test_label_is_found_although_characters_were_lost() -> None:
    log = "ok\n\x1b[31mFAIL\x1b[0m: <main> a_test\r\n---\r\n  1 != 2\r\nok"
    assert find_places(log, "FAIL[0m: main> a_test\n---\n  1 != 2") == [range(2, 5)]


def test_label_can_start_within_a_line_and_occur_twice() -> None:
    assert find_places("--- FAIL: A\nx\n--- FAIL: A", "FAIL: A") == [range(1, 2), range(3, 4)]


def test_label_that_is_not_in_the_log() -> None:
    assert find_places("all good", "FAIL") == []


def test_no_repository_is_in_both_parts() -> None:
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    assert not set(split["tuning"]) & set(split["final"])
    assert len(split["final_sample"]) == SAMPLE
    assert {log.split("/")[1] for log in split["final_sample"]} == set(split["final"])


def test_the_split_only_depends_on_the_names() -> None:
    logs = [f"C/owner@repo{r}/failed/{n}.log" for r in range(60) for n in range(10)]
    assert make_split(logs) == make_split(list(reversed(logs)))
