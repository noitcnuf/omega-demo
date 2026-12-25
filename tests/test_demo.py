"""python -m unittest: standard library only."""
import copy
import datetime as dt
import sqlite3
import unittest
from unittest import mock

from omega_demo import queries, words
from omega_demo.check import RULES, check
from omega_demo.company import DATA_DATE, build, fingerprint
from omega_demo.recount import RECOUNTS, recount
from omega_demo.store import answers, drafts


def database(test):
    db = build()
    test.addCleanup(db.close)
    return db


class Company(unittest.TestCase):
    def test_the_same_company_every_time(self):
        first, second = (fingerprint(database(self)) for _ in range(2))
        self.assertEqual(first, second)
        self.assertEqual({a['data'] for a in answers().values()}, {first[:16]})

    def test_nothing_happens_after_the_data_date(self):
        db = database(self)
        for table in ('invoice', 'payment', 'purchase'):
            last = db.execute(f'SELECT max(day) FROM {table}').fetchone()[0]
            self.assertLessEqual(dt.date.fromisoformat(last), DATA_DATE, table)


class Queries(unittest.TestCase):
    def setUp(self):
        self.db = database(self)

    def test_every_query_has_a_recount_and_agrees_with_it(self):
        self.assertEqual(set(queries.QUERIES), set(RECOUNTS))
        for name in queries.QUERIES:
            rows = queries.run(self.db, name)
            self.assertTrue(rows, name)
            self.assertEqual(rows, recount(self.db, name), name)

    def test_the_records_behind_every_row_add_up_to_it(self):
        for name, query in queries.QUERIES.items():
            for row in queries.run(self.db, name):
                records = queries.behind(self.db, name, row['id'])
                self.assertEqual(sum(r['amount'] for r in records), row[query.adds_up], (name, row['id']))

    def test_a_query_cannot_write(self):
        before = fingerprint(self.db)
        for sql in ('DELETE FROM payment', 'UPDATE stock SET boxes = 0', 'DROP TABLE stock', 'CREATE TABLE x(a)', 'PRAGMA user_version = 3',
                    "ATTACH ':memory:' AS other", 'INSERT INTO stock VALUES(99, 1)', 'WITH x AS (SELECT 1) DELETE FROM payment'):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                queries.read(self.db, sql)
        self.assertEqual(fingerprint(self.db), before)


class Words(unittest.TestCase):
    def test_how_values_may_be_written(self):
        for form, value, language, written in (
                ('money', 554298, 'tr', '554 bin TL'), ('money', 554298, 'tr', '554.298 TL'), ('money', 1288980, 'tr', '1,3 milyon TL'),
                ('money', 554298, 'en', 'TRY 554 thousand'), ('money', 1288980, 'en', 'TRY 1.3 million'), ('money', 689, 'en', 'TRY 689'),
                ('days', 35.3, 'tr', '35,3'), ('days', 35.3, 'en', '35'), ('percent', 0.2907, 'tr', 'yüzde 29'), ('percent', 0.2907, 'en', '29%'),
                ('day', '2026-04-17', 'tr', '17 Nisan 2026'), ('day', '2026-04-17', 'en', '17 April'), ('count', 5, 'tr', 'Beş'), ('count', 3140, 'en', '3,140')):
            self.assertIn(written, words.FORMS[form](value, language), (form, value, language))

    def test_a_rounding_that_goes_too_far_is_no_form(self):
        for form, value, language, written in (('money', 554298, 'tr', '550 bin TL'), ('money', 554298, 'tr', '0,6 milyon TL'),
                                               ('money', 554298, 'en', 'TRY 555 thousand'), ('days', 35.3, 'en', '36'), ('percent', 0.2907, 'en', '30%')):
            self.assertNotIn(written, words.FORMS[form](value, language), (form, value, language))


def bad_answers(db):
    """{rule: (answer, queries to put in place)}: for every rule, a bad answer that this rule alone refuses."""
    found = {draft['breaks']: (answer, {}) for draft, answer in drafts()}
    good = answers()

    # The query leaves small sales out, and the answer repeats its figures faithfully: only a second count can tell.
    autumn, answer = queries.QUERIES['autumn'], copy.deepcopy(good['4-why-sales-fell'])
    small = ' JOIN line l ON l.invoice_id = i.id AND l.boxes > 8'
    slip = queries.Query(autumn.rows.replace(' JOIN line l ON l.invoice_id = i.id', small),
                         autumn.behind.replace(' JOIN line l ON l.invoice_id = i.id', small), autumn.adds_up)
    row = queries.read(db, slip.rows)[0]
    for language in ('tr', 'en'):
        for key, form, value in (('a', 'count', row['last_year']), ('b', 'count', row['this_year']),
                                 ('p', 'percent', row['drop_'] / row['last_year']), ('q', 'percent', 1442 / row['drop_'])):
            old = next(m for m in answer[language]['short'].split('[[') if m.startswith(key + '|')).split(']]')[0]
            answer[language]['short'] = answer[language]['short'].replace(old, f'{key}|{sorted(words.FORMS[form](value, language))[-1]}')
    found['counted_twice'] = (answer, {'autumn': slip})

    # The list of records shown to the reader is cut short.
    found['adds_up'] = (good['4-why-sales-fell'], {'autumn': autumn._replace(behind=autumn.behind + ' LIMIT 5')})

    # One figure is left out of one language.
    answer = copy.deepcopy(good['3-below-cost'])
    answer['en']['short'] = answer['en']['short'].replace(', in [[k|17]] sales', '')
    found['same_in_both_languages'] = (answer, {})
    return found


class Rules(unittest.TestCase):
    def setUp(self):
        self.db = database(self)

    def test_every_answer_passes(self):
        for name, answer in answers().items():
            self.assertEqual(check(self.db, answer), [], name)

    def test_every_draft_is_refused_by_the_rule_it_breaks(self):
        for draft, answer in drafts():
            self.assertEqual({r.rule for r in check(self.db, answer)}, {draft['breaks']}, draft['id'])

    def test_every_rule_is_needed(self):
        """Take a rule out and something bad gets through. A rule nobody would miss is not a safeguard."""
        bad = bad_answers(self.db)
        self.assertEqual(set(bad), set(RULES))
        for name, (answer, changed) in bad.items():
            with mock.patch.dict(queries.QUERIES, changed):
                self.assertEqual({r.rule for r in check(self.db, answer)}, {name}, name)
                without = {k: v for k, v in RULES.items() if k != name}
                self.assertEqual(check(self.db, answer, without), [], name)

    def test_a_source_that_does_not_exist(self):
        answer = copy.deepcopy(answers()['1-late-payers'])
        answer['bindings']['o'] = {**answer['bindings']['o'], 'row': 999}
        self.assertEqual({(r.rule, r.records) for r in check(self.db, answer)}, {('matches', 'there is no such record')})


if __name__ == '__main__':
    unittest.main()
