# Results

Run on 30 December 2026 on an EFabric RTX A5000 24 GB with `bash efabric_run.sh`.

- **Data:** the FinQA part of T2-RAGBench: 2,789 annual-report pages. The tuning set has 883 questions and the final set 1,147. Every question has a numeric reference answer.
- **Models:** `BAAI/bge-m3` and `BAAI/bge-reranker-v2-m3` for search, `Qwen/Qwen2.5-7B-Instruct` on vLLM for answers.

## Finding the right page (final set, 1,147 questions)

| Search | Right page first | In the top 3 | In the top 10 |
|---|---|---|---|
| Keyword (SQLite BM25) | 64.3% | 85.8% | 96.3% |
| Meaning (bge-m3) | 57.4% | 79.8% | 95.2% |
| Both combined | 66.2% | 87.8% | 98.0% |
| **Both, then re-ranked** | **79.0%** | **96.0%** | **98.9%** |

## Answering

| Method | Tuning set right | Final set right |
|---|---|---|
| Model alone, no pages | 4.5% | 5.1% |
| Top 3 pages, model states the number | 25.4% | 24.9% (286) |
| **Top 3 pages, model writes a formula, Python calculates it** | **46.4%** | **46.6% (534)** |
| Same, but given the correct page | 56.3% | 53.5% (614) |

An answer is right if it is within 1% of the reference. 12.5 and 0.125 count as the same percentage. A wrong sign, or millions given as full dollars, counts as wrong.

## The release rule (final set, formula method)

| | Answers | Right |
|---|---|---|
| Released: every number in the formula is printed on a retrieved page | 972 | 508 (52.3%) |
| Held back | 175 | 26 (14.9%) |

Reasons for holding back: 109 used a number that was not on the page, 34 found no answer, 26 wrote something that is not plain arithmetic, and 6 used no figure from the page.

## What this does not show

- **It is not accurate enough to use without a person checking.** Almost half of the released answers are wrong. Tracing a number shows that it was printed on the page, not that it was the right number.
- Most wrong released answers use the wrong row or year. On the final set, 34 formula answers had the right size but the wrong sign, and 22 were off by a factor of a thousand or a million.
- Some reference answers are doubtful, and a few questions really ask for yes or no. They were left in.
- When the direct answer and the released formula agreed, the answer was right 181 times out of 236 (77%), and 145 of 188 (77%) on the tuning set. This was noticed after the run and is not part of the tool.
- The page collection holds only the pages the questions were written from, not whole reports, so search is easier here than in real use.

## How the run was done

Search and answering ran as two jobs. The first was stopped while answering tuning questions, because a cleanup step turned 1.05 into 1.5 and many direct answers were not being read. Both faults were fixed and have tests. The final questions were answered once, after the fix.
