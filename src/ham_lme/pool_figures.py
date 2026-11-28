"""Verified embedded figure identities and question fingerprints."""
from dataclasses import replace
from hashlib import sha256
import re

# Image identities verified against printed figure labels.
KNOWN = {
    '7e5f000404feeae942c625a773f0a02c3ee3b5bafda2218d6b8b0d3653288462': 'T-1',
    '36313bc65ea22bd483e9b0ff2cd8e7dbce3784e2b009046879d8e5959cc9ebf7': 'T-2',
    '6db1d838f067ecd00a1ee8ad1e396c9e4d4415cfbc75764169a7bc868e44dc52': 'T-3',
    '3f40fe6f2f720f7577fd0b9d9ecd9647719e38074a49563245238ad6d7f5bf2f': 'G7-1',
    '392b375d2f11c9bc04dbfcea36e29ea768ddc7d4d2d1cd55bcb86d667437b599': 'E5-1',
    '1e39504f553cc93bd0e27d177044bfcb06958e1156270c864e67aa0cc0b1b7dc': 'E6-1',
    'ad5fcb161914a6dd6ad711cddeb4339b1e3b62037d6e3ca3afd98d560a6d628d': 'E6-2',
    '36d0f4a0e6e3282767a5982d52a999ba637a1d94fc1f957e73489e4755688a5c': 'E6-3',
    'e4e82c7b8c2db7db3a65ffa21d00a6f93d0e6176f0aa3700b8c449bbf80dfd63': 'E7-1',
    '12397bc7db5216e4f9c37b9f2c86902f5a641d296d89b491397eb94d32ca343b': 'E7-2',
    '8fe2e9a50e600f8b2e46e129ab97d78a0aaa34b882d7443801ec6a21fbbd0753': 'E7-3',
    '95fbbb54ee84e187103724c380780823c2bf3cd951f17778496e0cd107250bee': 'E9-1',
    '5f9d206847b717f78f8b072e0e627cc01f91b972e51651d0a810ec9e04749225': 'E9-2',
    'a56159fd267d8a6d0cb7b247749f9fd4e3b0cfb62d6894380cac0ba8859f7c8f': 'E9-3',
}

def canonical_figure(ref):
    ref = ref.upper()
    return {'E73': 'E7-3', 'E92': 'E9-2',
            'T1': 'T-1', 'T2': 'T-2', 'T3': 'T-3'}.get(ref, ref)

def resolve_figures(pool):
    """Return canonical figure IDs mapped to original media bytes."""
    found = {}
    for name, data in pool.images.items():
        digest = sha256(data).hexdigest()
        figure = KNOWN.get(digest)
        if figure is None or not figure.startswith(pool.license_class):
            raise ValueError(f'Unverified image: {name} ({digest})')
        if figure in found:
            raise ValueError(f'Duplicate figure: {figure}')
        found[figure] = data
    required = {canonical_figure(ref) for q in pool.questions for ref in q.figures}
    missing = required - found.keys()
    if missing:
        raise ValueError(f'Missing figures: {sorted(missing)}')
    return found

def question_fingerprint(question, figures):
    """Hash record plus the exact bytes of every referenced figure."""
    parts = [question.checksum]
    for ref in question.figures:
        key = canonical_figure(ref)
        parts.extend((key, sha256(figures[key]).hexdigest()))
    return sha256('\n'.join(parts).encode()).hexdigest()
