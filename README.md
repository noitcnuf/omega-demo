# OMEGA demo

**Tap a figure, see the records behind it: [noitcnuf.github.io/omega-demo](https://noitcnuf.github.io/omega-demo/)** (English and Turkish)

[![The demo page: an answer with its figures marked, and the records behind one of them](docs/card.png)](https://noitcnuf.github.io/omega-demo/)

OMEGA is a decision support system I build. A manager asks a question about the company, and the answer comes from the company's own records. The hard part is not writing an answer. It is that a wrong figure looks exactly like a right one.

OMEGA's own code stays closed, because a real company's business is all through it. This repository is a small example written from scratch to show one part of it: how a figure is tied to its records, and how a wrong answer is stopped. The company, its customers and every amount are invented.

## What it does

1. `company.py` makes an invented packaging wholesaler from a fixed seed: 1,779 invoices, 1,666 payments, 546 purchases.
2. `queries.py` asks the database. The connection may only read; SQLite itself refuses a write.
3. `recount.py` works out the same results again in plain Python, without SQL.
4. An answer in `answers/` marks each figure and names its source: `[[s|TRY 554 thousand]]` points to one cell of one query.
5. `check.py` holds nine rules. An answer that breaks one is not shown.

| Rule | What it refuses |
|---|---|
| `same_data` | an answer written on an earlier state of the records |
| `counted_twice` | a query result that the second count does not reach |
| `adds_up` | a total that its own records do not add up to |
| `bound` | a figure with no source |
| `matches` | a figure that is not the one in the records |
| `largest` | "the largest customer" when another one is larger |
| `no_invented_cause` | a reason the records do not hold |
| `says_what_it_does_not_know` | an answer that hides what is not known |
| `same_in_both_languages` | Turkish and English that use different figures |

`drafts/` holds six answers spoiled on purpose, one thing wrong in each. The tests also remove each rule in turn and check that a bad answer then gets through, so no rule is there for show.

## Run it

Python 3.10 or newer, nothing to install.

```
python -m omega_demo --en      # the four answers, checked, and the six refusals
python -m unittest             # the tests
python build_page.py           # writes docs/index.html
```

## What it does not do

- No model runs here. The four answers were written with Claude from the query results; the figures and the refusals come from running the code.
- The rules read figures, names and a few words, not meaning. A wrong conclusion drawn from right figures would pass. In OMEGA an independent reader checks for that.
- The data is tidy and small. Real records are neither.

## Türkçe

OMEGA, yöneticinin sorusunu şirketin kendi kayıtlarından yanıtlayan bir karar destek sistemi. İçinde gerçek bir şirketin işi olduğu için kodu kapalı. Bu depo, bir sayının kayda nasıl bağlandığını ve yanlış bir yanıtın nasıl durdurulduğunu göstermek için uydurma verilerle sıfırdan yazıldı. [Sayfada](https://noitcnuf.github.io/omega-demo/?lang=tr) bir sayıya dokununca arkasındaki kayıtlar açılıyor. Yanıt metinleri Claude ile yazıldı, burada canlı bir model çalışmıyor.

Neşet Özeren · [LinkedIn](https://www.linkedin.com/in/nesetozeren)
