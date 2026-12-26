"""The written answers, and the drafts that carry one deliberate error."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def answers():
    return {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in sorted((ROOT / 'answers').glob('*.json'))}


def _replace(value, find, put):
    if isinstance(value, str):
        return value.replace(find, put)
    if isinstance(value, list):
        return [_replace(v, find, put) for v in value]
    return {k: _replace(v, find, put) for k, v in value.items()}


def drafts():
    """[(draft, the faulty answer)]: each is a good answer with one deliberate error."""
    good, found = answers(), []
    for draft in json.loads((ROOT / 'drafts' / 'drafts.json').read_text(encoding='utf-8')):
        answer = copy.deepcopy(good[draft['answer']])
        for language in ('tr', 'en'):
            change = draft[language]
            if 'find' in change:
                before = answer[language]['short']
                answer[language]['short'] = _replace(before, change['find'], change['put'])
                if answer[language]['short'] == before:
                    raise ValueError(f'{draft["id"]}: nothing was changed in {language}')
            if 'clear' in change:
                answer[language][change['clear']] = []
        answer['bindings'].update(draft.get('bindings', {}))
        answer['data'] = draft.get('data', answer['data'])
        found.append((draft, answer))
    return found
