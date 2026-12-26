from why_ci_failed.locate import (
    AT_THE_END,
    FOR_THE_MODEL,
    LIMIT,
    Clues,
    best_starts,
    candidates,
    find_place,
    look_for_clues,
)
from why_ci_failed.log import Line


def clues(length: int, scores: dict[int, float], report: int | None = None) -> Clues:
    """A step whose first line is line 101, with a few scores above zero."""
    step = [Line(101 + i, f"line {i}") for i in range(length)]
    return Clues("make", step, [scores.get(i, 0.0) for i in range(length)], report)


def test_shows_a_screen_around_the_best_line() -> None:
    place = find_place(clues(500, {200: 2.0, 300: 1.0}))
    assert (place.first, place.start, place.last) == (295, 301, 324)
    assert place.last - place.first + 1 == LIMIT
    assert not place.sure


def test_a_known_report_beats_the_classifier() -> None:
    place = find_place(clues(500, {200: 9.0}, report=50))
    assert place.start == 151
    assert place.sure


def test_shows_only_lines_of_the_failed_step() -> None:
    place = find_place(clues(12, {0: 1.0}))
    assert (place.first, place.last) == (101, 112)
    assert place.sure


def test_shows_the_whole_last_screen_when_the_start_is_near_the_end() -> None:
    place = find_place(clues(500, {499: 1.0}))
    assert (place.first, place.start, place.last) == (571, 600, 600)


def test_starts_are_not_close_together() -> None:
    assert best_starts(clues(200, {100: 3.0, 101: 2.9, 20: 2.0}))[:2] == [100, 20]


def test_model_gets_a_short_step_completely_without_blank_lines() -> None:
    found = clues(FOR_THE_MODEL, {})
    found.step[3] = Line(104, "")
    assert [line.number for line in candidates(found)] == [
        number for number in range(101, 101 + FOR_THE_MODEL) if number != 104
    ]


def test_model_gets_the_best_parts_of_a_long_step_and_its_end() -> None:
    numbers = {line.number for line in candidates(clues(5000, {3000: 2.0, 1000: 1.0}))}
    assert len(numbers) <= FOR_THE_MODEL
    assert {3101, 1101} <= numbers
    assert set(range(5101 - AT_THE_END, 5101)) <= numbers


def test_the_classifier_finds_a_compiler_error_between_harmless_lines() -> None:
    harmless = [f"Compiling module{i}.c" for i in range(60)]
    error = ["src/cart.c:12:5: error: expected ';' before 'return'", "    return total;", "    ^"]
    texts = ["$ make", *harmless, *error, *harmless[:40], 'The command "make" exited with 2.']
    log = [Line(number, text) for number, text in enumerate(texts, start=1)]
    assert find_place(look_for_clues(log)).start == 62
