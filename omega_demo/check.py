"""The gate between a written answer and the manager who reads it.

A language model may write the sentences; it may not vouch for them. Every figure and name in an answer is marked, [[id|as written]],
and its id names one cell of one query. The rules below look the cell up again and refuse the answer when anything does not hold.
A refusal says what was written and what the records say.

The rules read figures, names and a short list of words. They do not understand sentences: a wrong conclusion made of right figures
passes. That is why a second reader exists in the product, and why this file says so."""
import re
from typing import NamedTuple

from .company import DATA_DATE, fingerprint
from .queries import DAY, QUERIES, behind, run
from .recount import recount
from .words import FORMS, WORDS

LANGUAGES = ('tr', 'en')
MARK = re.compile(r'\[\[([a-z0-9_]+)\|([^\]|]+)\]\]')
CAUSE = {'tr': r'\b(çünkü|yüzünden|nedeniyle|sebebiyle|sayesinde|dolayı)\b', 'en': r'\b(because|due to|caused by|thanks to|as a result of)\b'}
MOST = {'tr': r'\ben (çok|büyük|büyüğü|az|yüksek|düşük)\b', 'en': r'\b(largest|biggest|most|least|highest|lowest)\b'}
NUMBER_WORDS = {language: r'\b(' + '|'.join(words[2:]) + r')\b' for language, words in WORDS.items()}      # "one" is also an article


class Refusal(NamedTuple):
    rule: str
    place: str
    written: str
    records: str


class Evidence:
    """The cited queries, run once for one check."""

    def __init__(self, db, answer):
        self.db, self.answer, self._rows = db, answer, {}

    def rows(self, query):
        if query not in self._rows:
            self._rows[query] = run(self.db, query)
        return self._rows[query]

    def cell(self, binding):
        """The value that a binding names; a KeyError when there is no such cell."""
        if 'window' in binding:
            return (DATA_DATE - type(DATA_DATE).fromisoformat(DAY[binding['window']])).days
        for row in self.rows(binding['query']):
            if row['id'] == binding['row']:
                value = row[binding['column']]
                return value / self.cell(binding['of']) if 'of' in binding else value
        raise KeyError(binding['row'])

    def queries(self):
        """Every query that a binding reads, with the rows it reads there."""
        found = {}
        for binding in self.answer['bindings'].values():
            for b in (binding, binding.get('of', {})):
                if 'query' in b:
                    found.setdefault(b['query'], set()).add(b['row'])
        return found


def texts(answer):
    """(language, place, text) of everything a reader sees below the question."""
    for language in LANGUAGES:
        part = answer[language]
        yield language, 'short', part['short']
        for name in ('actions', 'unknown', 'changes'):
            for i, text in enumerate(part[name], 1):
                yield language, f'{name} {i}', text


RULES = {}


def rule(function):
    RULES[function.__name__] = function
    return function


@rule
def same_data(answer, evidence):
    """The answer was written on exactly this data."""
    now = fingerprint(evidence.db)[:16]
    if answer['data'] != now:
        yield 'data', answer['data'], f'the records are now {now}'


@rule
def counted_twice(answer, evidence):
    """Every cited query gives what an independent count gives."""
    for query in evidence.queries():
        first, second = evidence.rows(query), recount(evidence.db, query)
        if first != second:
            yield query, f'{len(first)} rows', f'the second count differs: {len(second)} rows'


@rule
def adds_up(answer, evidence):
    """The single records behind a cited row sum to that row."""
    for query, keys in evidence.queries().items():
        column = QUERIES[query].adds_up
        for row in evidence.rows(query):
            if row['id'] in keys:
                total = sum(r['amount'] for r in behind(evidence.db, query, row['id']))
                if total != row[column]:
                    yield f'{query}, row {row["id"]}', f'{column} {row[column]}', f'its records add up to {total}'


@rule
def bound(answer, evidence):
    """No figure stands in the text without a source."""
    for language, place, text in texts(answer):
        for key, written in MARK.findall(text):
            if key not in answer['bindings']:
                yield f'{language}, {place}', written, f'no source is named for "{key}"'
        rest = MARK.sub(' ', text)
        for found in re.findall(r'\d[\d.,]*', rest) + re.findall(NUMBER_WORDS[language], rest, re.I):
            yield f'{language}, {place}', found, 'no source is named'


@rule
def matches(answer, evidence):
    """What is written is what the cell holds."""
    for language, place, text in texts(answer):
        for key, written in MARK.findall(text):
            binding = answer['bindings'].get(key)
            if not binding:
                continue
            try:
                value = evidence.cell(binding)
            except KeyError:
                yield f'{language}, {place}', written, 'there is no such record'
                continue
            if written not in FORMS[binding['form']](value, language):
                yield f'{language}, {place}', written, f'the records say {value if isinstance(value, str) else round(value, 3)}'


@rule
def largest(answer, evidence):
    """"The largest" is the largest."""
    for binding in answer['bindings'].values():
        if 'largest' in binding:
            column = binding['largest']
            top = max(evidence.rows(binding['query']), key=lambda r: r[column])
            if top['id'] != binding['row']:
                yield binding['query'], f'row {binding["row"]} as the largest {column}', f'it is row {top["id"]}'
    for language, place, text in texts(answer):
        ranked = any('largest' in answer['bindings'].get(key, {}) for key, _ in MARK.findall(text))
        word = re.search(MOST[language], text, re.I)
        if word and not ranked:
            yield f'{language}, {place}', word.group(), 'nothing says of what, or shows it'


@rule
def no_unsupported_cause(answer, evidence):
    """The records of this company hold what happened, never why. A reason in an answer has no record behind it."""
    for language, place, text in texts(answer):
        word = re.search(CAUSE[language], text, re.I)
        if word:
            yield f'{language}, {place}', word.group(), 'no record gives a reason'


@rule
def says_what_it_does_not_know(answer, evidence):
    """What can be done, what is not known and what would change the answer are all there."""
    for language in LANGUAGES:
        for name in ('actions', 'unknown', 'changes'):
            if not answer[language][name]:
                yield f'{language}, {name}', 'nothing', 'this part may not be empty'


@rule
def same_in_both_languages(answer, evidence):
    """The two languages carry the same figures, and every named source is used."""
    used = {language: {key for l, _, text in texts(answer) if l == language for key, _ in MARK.findall(text)} for language in LANGUAGES}
    for key in sorted(set(answer['bindings']) | used['tr'] | used['en']):
        for language in LANGUAGES:
            if key not in used[language]:
                yield language, key, 'the figure is missing here'


def check(db, answer, rules=None):
    """Every refusal of one answer; an empty list lets it through."""
    evidence = Evidence(db, answer)
    return [Refusal(name, *found) for name, function in (rules or RULES).items() for found in function(answer, evidence)]
