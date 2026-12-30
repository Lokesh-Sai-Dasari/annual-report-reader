import pandas as pd

from reader.data import build_store, keyword_search
from search_eval import fuse, measure


def page(file, company, text):
    return dict(file_name=file, company_name=company, report_year=2015, page_number=1, pre_text=text, table="", post_text="")


def store():
    return build_store([pd.DataFrame([page("a", "Acme", "revenue from turbines"), page("b", "Bolt", "revenue from paint"),
                                      page("a", "Acme", "revenue from turbines")])])


def test_repeated_pages_are_stored_once():
    assert store().execute("SELECT count(*) FROM pages").fetchone()[0] == 2


def test_search_puts_the_named_company_first():
    db = store()
    best = keyword_search(db, "What was Bolt's revenue in 2015?")[0]
    assert db.execute("SELECT file FROM pages WHERE id=?", (best,)).fetchone()[0] == "b"


def test_search_survives_odd_punctuation():
    assert keyword_search(store(), '"!? *(') == []


def test_fusion_rewards_agreement():
    assert fuse([1, 2, 3], [2, 4, 1])[0] == 2


def test_measure_counts_positions():
    m = measure([[5, 6, 7], [8, 9]], [6, 1])
    assert m["top_1"] == 0 and m["top_3"] == 0.5
