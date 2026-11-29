"""Read NCVEC DOCX pools without modifying installed data."""
from dataclasses import dataclass, asdict
from .shuffle_audit import shuffle_safe
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import re
from defusedxml import ElementTree as ET

MAX_DOCX_EXPANDED = 128 * 1024 * 1024
MAX_DOCX_MEMBERS = 4096

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
HEADER = re.compile(r'([TGE]\d[A-Z]\d{2})\s+\(([A-D])\)\s*(.*)')
DELETED = re.compile(r'([TGE]\d[A-Z]\d{2})\s+Question Deleted \(section not renumbered\)', re.I)
CHOICE = re.compile(r'([A-D])\.\s*(.+)', re.S)
GROUP = re.compile(r'([TGE]\d[A-Z])\s+(.+)')
FIGURE = re.compile(r'\bfigure\s+([TGE]-?\d(?:-?\d)?)\b', re.I)

@dataclass(frozen=True)
class QuestionRecord:
    official_id: str
    wording: str | None
    choices: tuple[tuple[str, str], ...]
    correct_choice: str | None
    citation: str
    withdrawn: bool
    figures: tuple[str, ...]
    shuffle_safe: bool

    @property
    def checksum(self):
        return sha256(json.dumps(dict(asdict(self), shuffle_safe=False), ensure_ascii=False, sort_keys=True).encode()).hexdigest()

@dataclass(frozen=True)
class ParsedPool:
    source_checksum: str
    license_class: str
    groups: dict[str, str]
    questions: tuple[QuestionRecord, ...]
    images: dict[str, bytes]


def paragraph_text(p):
    return ''.join(n.text or '' if n.tag == W+'t' else '\n' if n.tag == W+'br' else '\t' if n.tag == W+'tab' else '' for n in p.iter()).strip()


def parse_docx(path):
    path = Path(path)
    with ZipFile(path) as z:
        members = z.infolist()
        if len(members) > MAX_DOCX_MEMBERS or sum(m.file_size for m in members) > MAX_DOCX_EXPANDED:
            raise ValueError('Oversized DOCX archive')
        if len({m.filename for m in members}) != len(members):
            raise ValueError('Duplicate DOCX archive member')
        root = ET.fromstring(z.read('word/document.xml'), forbid_dtd=True, forbid_entities=True, forbid_external=True)
        paragraphs = [paragraph_text(p) for p in root.iter(W+'p')]
        images = {n: z.read(n) for n in z.namelist() if n.startswith('word/media/') and not n.endswith('/')}
    starts = [i for i,p in enumerate(paragraphs) if re.fullmatch(r'FCC Element [234] Question Pool', p)]
    ends = [i for i,p in enumerate(paragraphs) if re.fullmatch(r'~+end of question pool text~+', p, re.I)]
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise ValueError('Missing or ambiguous pool boundaries')
    start, end = starts[0], ends[0]
    cls = {'2':'T','3':'G','4':'E'}[paragraphs[start].split()[2]]
    groups = {}
    records = []
    block = []
    for p in paragraphs[start+1:end]:
        if not p:
            continue
        if not block and p.startswith('SUBELEMENT '):
            continue
        if not block and (g := GROUP.fullmatch(p)):
            groups[g[1]] = g[2]
            continue
        if p == '~~':
            if not block:
                raise ValueError('Empty question block')
            records.append(parse_block(block))
            block = []
        elif not block and not (HEADER.fullmatch(p) or DELETED.fullmatch(p)):
            if not records and p.startswith('Effective '):
                continue
            raise ValueError(f'Unexpected pool paragraph: {p!r}')
        else:
            block.append(p)
    if block or not records:
        raise ValueError('Incomplete or empty question pool')
    ids = [q.official_id for q in records]
    if len(set(ids)) != len(ids) or any(q[0] != cls or q[:3] not in groups for q in ids):
        raise ValueError('Duplicate or invalid question ID/group')
    return ParsedPool(sha256(path.read_bytes()).hexdigest(), cls, groups, tuple(records), images)


def parse_block(block):
    if (m := DELETED.fullmatch(block[0])) and len(block) == 1:
        return QuestionRecord(m[1], None, (), None, '', True, (), False)
    m = HEADER.fullmatch(block[0])
    if not m:
        raise ValueError(f'Invalid question header: {block[0]}')
    wording = []
    choices = []
    for p in block[1:]:
        if (c := CHOICE.fullmatch(p)):
            choices.append((c[1], c[2]))
        elif choices:
            letter, text = choices[-1]
            choices[-1] = (letter, text+'\n'+p)
        else:
            wording.append(p)
    if not wording or [c[0] for c in choices] != list('ABCD'):
        raise ValueError(f'Invalid question/choices: {m[1]}')
    text = '\n'.join(wording)
    refs = tuple(dict.fromkeys(FIGURE.findall(text)))
    return QuestionRecord(m[1], text, tuple(choices), m[2], m[3], False, refs, shuffle_safe(text, choices))
