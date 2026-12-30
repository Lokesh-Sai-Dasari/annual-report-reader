import pytest

from reader.answer import calculate, decide, is_correct, read_number, untraced

PAGE = ["Acme annual report 2015, page 3\nrevenue was $ 1,250.5 million in 2015 and 1,000 in 2014"]


@pytest.mark.parametrize("text,value", [
    ("(1,250.5 - 1,000) / 1,000", 0.2505), ("$ 10 + 5", 15), ("12%", 0.12), ("-3 * 2", -6), ("4 / 2 = 2", 2)])
def test_calculates_plain_arithmetic(text, value):
    assert calculate(text) == pytest.approx(value)


@pytest.mark.parametrize("text", ["__import__('os')", "2 ** 999999", "1 / 0", "a + 1", "", "(1 + ", "True + 1"])
def test_refuses_everything_else(text):
    assert calculate(text) is None


def test_releases_when_every_number_is_on_the_page():
    d = decide("FORMULA: (1250.5 - 1000) / 1000", PAGE)
    assert d["released"] and d["value"] == pytest.approx(0.2505)


def test_holds_a_number_that_is_not_on_the_page():
    d = decide("FORMULA: (1250.5 - 990) / 990", PAGE)
    assert not d["released"] and "990" in d["reason"]


def test_holds_when_model_finds_nothing_or_uses_no_figure():
    assert not decide("FORMULA: NONE", PAGE)["released"]
    assert not decide("I am not sure", PAGE)["released"]
    assert not decide("FORMULA: 100 / 2", PAGE)["released"]


def test_unit_constants_are_allowed():
    assert untraced("1250.5 * 1000 / 12", PAGE) == []


def test_scoring_accepts_percent_or_fraction_but_not_a_wrong_sign():
    assert is_correct(12.5, 0.125) and is_correct(0.1251, 0.125)
    assert not is_correct(-0.125, 0.125) and not is_correct(0.13, 0.125) and not is_correct(None, 1)
    assert is_correct(0.0, 0) and not is_correct(0.5, 0)


@pytest.mark.parametrize("text,value", [("0.05", 0.05), ("1.05 * 2", 2.1), ("100.04 - 3", 97.04), ("007", 7), ("0.25", 0.25)])
def test_zeros_inside_decimals_are_kept(text, value):
    assert calculate(text) == pytest.approx(value)


@pytest.mark.parametrize("reply,value", [
    ("ANSWER: 0.2", 0.2), ("0.2", 0.2), ("**ANSWER:** 12.5%", 0.125), ("ANSWER: <-1,250.5>", -1250.5),
    ("ANSWER: $637 million", 637), ("ANSWER: (120 - 100) / 100", 0.2), ("ANSWER: NONE", None), ("I cannot tell", None)])
def test_reads_a_direct_answer_however_it_is_worded(reply, value):
    assert read_number(reply) == (None if value is None else pytest.approx(value))
