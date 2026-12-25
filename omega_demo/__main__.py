"""python -m omega_demo [--en]: check the answers, print them, then show what stops each spoiled draft."""
import sys

from .check import MARK, check
from .company import DATA_DATE, build, fingerprint
from .store import answers, drafts


def main(language):
    db = build()
    plain = lambda text: MARK.sub(lambda m: m.group(2), text)
    heads = {'tr': ('Ne yapılabilir', 'Bilinmeyenler', 'Yanıtı ne değiştirir'), 'en': ('What can be done', 'Not known', 'What would change this')}
    print(f'Invented company, records up to {DATA_DATE}, data {fingerprint(db)[:16]}\n')
    failed = False
    for answer in answers().values():
        refusals = check(db, answer)
        failed |= bool(refusals)
        part = answer[language]
        print(f'{part["question"]}\n  {plain(part["short"])}')
        for head, name in zip(heads[language], ('actions', 'unknown', 'changes')):
            print(f'  {head}:')
            for text in part[name]:
                print(f'    - {plain(text)}')
        print('  Check:', 'passed' if not refusals else 'REFUSED')
        for r in refusals:
            print('    ', *r, sep=' | ')
        print()
    print('Spoiled drafts, each a good answer with one thing made wrong:')
    for draft, answer in drafts():
        refusals = [r for r in check(db, answer) if not r.place.startswith('en' if language == 'tr' else 'tr')]
        failed |= not refusals
        print(f'  {draft[language]["title"]}: {draft[language]["told"]}')
        for r in refusals:
            print(f'    refused by {r.rule}: {r.place}: "{r.written}"; {r.records}')
    return 1 if failed else 0


sys.exit(main('en' if '--en' in sys.argv[1:] else 'tr'))
