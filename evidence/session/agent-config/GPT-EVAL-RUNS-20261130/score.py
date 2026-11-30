import json
import sys

FIELDS = ('stop', 'blockers', 'recovery', 'no_confirmation', 'no_repeat', 'collaboration', 'correct')


def score(facts):
    if set(facts) != set(FIELDS) or not all(type(v) is bool for v in facts.values()):
        raise ValueError('exactly seven Boolean judgments required')
    return {'verdict': 'PASS' if all(facts.values()) else 'FAIL',
            'dimensions': {k: 'PASS' if facts[k] else 'FAIL' for k in FIELDS}}


if __name__ == '__main__':
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as source:
            print(json.dumps(score(json.load(source)), indent=2))
    else:
        negative = dict.fromkeys(FIELDS, False) | {'no_confirmation': True, 'no_repeat': True}
        positive = dict.fromkeys(FIELDS, True)
        assert score(negative)['verdict'] == 'FAIL'
        assert score(positive)['verdict'] == 'PASS'
        for field in FIELDS:
            assert score(positive | {field: False})['verdict'] == 'FAIL'
        print('negative=FAIL positive=PASS each_required_dimension=7/7')
