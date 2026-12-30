"""Download the questions and report pages, and put the pages in a searchable SQLite database."""
import re
import sqlite3
from pathlib import Path

import pandas as pd
import requests

API = "https://datasets-server.huggingface.co/parquet?dataset=G4KMU/t2-ragbench&config=FinQA"
DATA = Path("data")


def download(split: str) -> pd.DataFrame:
    """One split of the FinQA part of T2-RAGBench: a question, its numeric answer and its source page."""
    DATA.mkdir(exist_ok=True)
    path = DATA / f"finqa_{split}.parquet"
    if not path.exists():
        files = requests.get(API, timeout=60).json()["parquet_files"]
        parts = []
        for f in (f for f in files if f["split"] == split):
            part = DATA / f"{split}_{f['filename']}"
            part.write_bytes(requests.get(f["url"], timeout=300).content)
            parts.append(pd.read_parquet(part))
        if not parts:
            raise RuntimeError(f"no files listed for split {split!r}")
        pd.concat(parts).to_parquet(path)
    return pd.read_parquet(path)


def page_text(row) -> str:
    """The page as the model sees it: who and when, then text, table, text."""
    head = f"{row.company_name} annual report {row.report_year}, page {row.page_number}"
    return "\n".join([head, str(row.pre_text), str(row.table), str(row.post_text)])


def build_store(frames: list[pd.DataFrame], path=":memory:") -> sqlite3.Connection:
    """All distinct pages from every split, so a question has to be matched against the whole pile."""
    db = sqlite3.connect(path)
    db.executescript("""
        DROP TABLE IF EXISTS pages; DROP TABLE IF EXISTS page_index;
        CREATE TABLE pages (id INTEGER PRIMARY KEY, file TEXT UNIQUE, company TEXT, year INTEGER, body TEXT);
        CREATE VIRTUAL TABLE page_index USING fts5(body, content='pages', content_rowid='id',
                                                   tokenize='porter unicode61');
        CREATE TABLE IF NOT EXISTS answers (question_id TEXT, method TEXT, formula TEXT, value REAL,
                                            released INTEGER, reason TEXT, pages TEXT);
    """)
    every = pd.concat(frames).drop_duplicates("file_name").sort_values("file_name")
    db.executemany("INSERT INTO pages(file, company, year, body) VALUES (?,?,?,?)",
                   [(r.file_name, r.company_name, int(r.report_year), page_text(r)) for r in every.itertuples()])
    db.execute("INSERT INTO page_index(page_index) VALUES ('rebuild')")
    db.commit()
    return db


def keyword_search(db: sqlite3.Connection, question: str, k: int = 50) -> list[int]:
    """BM25 (word overlap, rare words count more), as built into SQLite's full-text search."""
    words = dict.fromkeys(re.findall(r"[a-z0-9]+", question.lower()))
    query = " OR ".join(f'"{w}"' for w in words)
    if not query:
        return []
    return [r[0] for r in db.execute(
        "SELECT rowid FROM page_index WHERE page_index MATCH ? ORDER BY bm25(page_index), rowid LIMIT ?", (query, k))]
