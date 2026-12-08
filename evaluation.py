"""Small manually labelled synthetic retrieval experiment, not a benchmark."""
import json
from recallledger import Ledger

FACTS = [
    ('location', 'Lives in Porto'),
    ('drink', 'Prefers jasmine tea'),
    ('diet', 'Avoids peanuts'),
    ('work', 'Designs solar panels'),
    ('hobby', 'Practices pottery on weekends'),
    ('language', 'Speaks Portuguese and Spanish'),
    ('music', 'Enjoys jazz concerts'),
    ('travel', 'Travels by train'),
]
# Explicit labels, including semantic/paraphrase challenges without shared words.
CASES = [
    ('Porto', 'location'), ('jasmine tea', 'drink'), ('peanuts', 'diet'),
    ('solar panels', 'work'), ('pottery', 'hobby'), ('Portuguese', 'language'),
    ('live music', 'music'), ('railway', 'travel'),
]

def evaluate():
    ledger = Ledger(':memory:')
    try:
        for key, value in FACTS:
            ledger.commit('synthetic', ledger.propose('synthetic', key, value))
        cases = []
        for query, expected in CASES:
            results = ledger.search('synthetic', query)
            actual = results[0]['key'] if results else None
            cases.append({'query': query, 'expected': expected, 'actual': actual, 'hit': actual == expected})
        return {'metric': 'top-1 accuracy', 'total': len(cases), 'hits': sum(c['hit'] for c in cases), 'cases': cases}
    finally:
        ledger.close()

if __name__ == '__main__':
    print(json.dumps(evaluate(), indent=2, ensure_ascii=False))
