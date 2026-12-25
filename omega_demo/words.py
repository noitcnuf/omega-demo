"""How one stored value may be written in a sentence. A number in an answer must be one of these forms, letter for letter."""
import datetime as dt

MONTHS = {'tr': 'Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık'.split(),
          'en': 'January February March April May June July August September October November December'.split()}
WORDS = {'tr': 'sıfır bir iki üç dört beş altı yedi sekiz dokuz on'.split(),
         'en': 'zero one two three four five six seven eight nine ten'.split()}


def _number(value, language, decimals=0):
    text = f'{value:,.{decimals}f}'
    return text.translate(str.maketrans(',.', '.,')) if language == 'tr' else text


def count(value, language):
    forms = {_number(value, language)}
    if value == int(value) and 0 <= value <= 10:
        word = WORDS[language][int(value)]
        forms |= {word, word[:1].upper() + word[1:]}
    return forms


def days(value, language):
    return {_number(value, language, 1), _number(int(value + 0.5), language)}


def money(value, language):
    if language == 'tr':
        forms = {f'{_number(value, language)} TL', f'{_number(int(value / 1000 + 0.5), language)} bin TL'}
        if value >= 1_000_000:
            forms.add(f'{_number(int(value / 100_000 + 0.5) / 10, language, 1)} milyon TL')
    else:
        forms = {f'TRY {_number(value, language)}', f'TRY {_number(int(value / 1000 + 0.5), language)} thousand'}
        if value >= 1_000_000:
            forms.add(f'TRY {_number(int(value / 100_000 + 0.5) / 10, language, 1)} million')
    return forms


def percent(value, language):
    whole = _number(int(value * 100 + 0.5), language)
    return {f'yüzde {whole}', f'%{whole}'} if language == 'tr' else {f'{whole} percent', f'{whole}%'}


def day(value, language):
    d = dt.date.fromisoformat(value)
    return {f'{d.day} {MONTHS[language][d.month - 1]}', f'{d.day} {MONTHS[language][d.month - 1]} {d.year}'}


def name(value, language):
    return {value}


FORMS = {f.__name__: f for f in (count, days, money, percent, day, name)}
