# annual-report-reader

Ask a question about a company's annual report, such as "How much did operating income change from 2016 to 2017?". The tool finds the page, has a language model write the calculation, and works it out in Python. It holds the answer back if any number in the calculation is not printed on a page it found.

## How it works

1. **Find the page.** Pages sit in a SQLite database. Keyword search and meaning-based search each rank them, the two lists are combined, and a second model re-orders the best ones.
2. **Write the formula.** The model sees the top three pages and replies with arithmetic only, such as `11503 - 10815`. It does not do the sum itself.
3. **Calculate and check.** Python works out plain arithmetic and refuses anything else. Each number must be printed on one of the pages, apart from a short list of constants such as 100 and 12. Otherwise the answer is held back with a reason.

## Results on 1,147 questions it was not tuned on

| | |
|---|---|
| Right page in the top 3 | 96.0% (keyword search alone: 85.8%) |
| Correct when the model states the number itself | 24.9% |
| Correct when the model writes a formula | 46.6% |
| Correct among released answers | 52.3% of 972 |
| Correct among held-back answers | 14.9% of 175 |

**Its limit:** almost half of the released answers are still wrong, usually because the model picked the wrong row or year from the right page. The check catches invented numbers, not misread ones, so a person still has to confirm each answer. Full numbers are in [RESULTS.md](RESULTS.md).

## Run it

```
pip install -r requirements.txt
python -m pytest
python search_eval.py --smoke     # 40 questions, keyword search only, no GPU
bash efabric_run.sh               # everything, on Linux with a 24 GB GPU
```

The data downloads itself. To run the tests on GitHub, copy `ci/github-actions.yml` into `.github/workflows/`.

Built with AI pair-programming (Claude Code); I reviewed and ran it.
