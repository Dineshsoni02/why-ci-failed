from why_ci_failed.log import read_log, visible_text


def texts(data: bytes) -> list[str]:
    return [line.text for line in read_log(data)]


def test_lines_are_numbered_like_grep_does() -> None:
    lines = read_log(b"one\r\n\r\nthree\r\n")
    assert [(line.number, line.text) for line in lines] == [(1, "one"), (2, ""), (3, "three")]


def test_last_line_without_a_line_break_counts() -> None:
    assert texts(b"one\ntwo") == ["one", "two"]


def test_colours_are_removed_but_red_is_remembered() -> None:
    lines = read_log(b"\x1b[31;1mfailed\x1b[0m\n\x1b[32mpassed\x1b[0m\n\x1b[38;5;196mbad\x1b[0m\n")
    assert [(line.text, line.red) for line in lines] == [
        ("failed", True),
        ("passed", False),
        ("bad", True),
    ]


def test_progress_bar_shows_its_last_state() -> None:
    assert visible_text("10%\r50%\rdone\r") == "done"


def test_erased_text_is_gone() -> None:
    assert visible_text("travis_fold:end:install\r\x1b[0K") == ""
    assert visible_text("travis_time:start:01\r\x1b[0K$ make test") == "$ make test"


def test_backspaces_remove_what_was_printed() -> None:
    assert visible_text("Receiving 1%\b\b20%") == "Receiving 20%"


def test_other_escape_codes_and_control_characters_are_removed() -> None:
    assert visible_text("\x1b(B\x1b]0;title\x07\x1b=a\x00b\x9bc\td") == "abc\td"


def test_github_time_stamps_are_removed() -> None:
    assert visible_text("2024-05-01T10:00:00.1234567Z npm ERR! missing") == "npm ERR! missing"
    assert visible_text("\ufeff2024-05-01T10:00:00.1234567Z first") == "first"
    assert visible_text("build\tRun tests\t2024-05-01T10:00:00.1234567Z   indented") == "  indented"


def test_a_tab_separated_line_without_a_time_stamp_is_kept() -> None:
    assert visible_text("FAIL\tgithub.com/a/b\t0.01s") == "FAIL\tgithub.com/a/b\t0.01s"


def test_utf16_from_older_powershell_is_read() -> None:
    assert texts("error: ü\r\n".encode("utf-16")) == ["error: ü"]


def test_broken_utf8_does_not_stop_the_reader() -> None:
    assert texts(b"caf\xe9 failed\n") == ["caf\ufffd failed"]
