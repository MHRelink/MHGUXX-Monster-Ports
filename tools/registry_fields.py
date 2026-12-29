"""Strict, shared reservation and JSON field validation."""
import json
import re

CHARS = re.compile(r'[a-z0-9][a-z0-9_.-]{0,47}')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def fields(obj, names):
    expected = set(names.split())
    require(isinstance(obj, dict), 'expected an object')
    require(obj.keys() == expected, f'unexpected/missing keys: {sorted(obj.keys() ^ expected)}')


def integer(n, low, high):
    require(type(n) is int and low <= n <= high, f'{n!r} outside {low}..{high}')
    return n


def clean_name(s):
    require(isinstance(s,str) and CHARS.fullmatch(s) and not s.endswith('.')
            and s not in {'shared','hunt-collections'}
            and not re.fullmatch(r'(con|nul|prn|aux|com[1-9]|lpt[1-9])(\..*)?',s),
            f'invalid or reserved module ID {s!r}')
    return s


def pathkey(s):
    require(isinstance(s,str) and len(s) <= 180 and
            all(re.fullmatch(r'[a-zA-Z0-9_-][a-zA-Z0-9_.-]*', t) and not t.endswith('.')
                for t in s.split('/')), f'expected a relative resource path: {s!r}')
    return s.lower()


def distinct(pairs):
    obj = {}
    for k,v in pairs:
        require(k not in obj, f'duplicate JSON key {k}')
        obj[k] = v
    return obj


def parse(text):
    return json.loads(text, object_pairs_hook=distinct)
