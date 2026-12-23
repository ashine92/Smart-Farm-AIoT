"""Which named disease a text is about (2026-12-21, found on the live knowledge base).

A passage headed "Triệu chứng bệnh thối rễ dứa" is not evidence for "bệnh héo đỏ đầu lá": the symptoms of one
disease must never be quoted as the signs of another. Names are read with their diacritics (đỏ ≠ do) and only
when the word after "bệnh" is a usual head of a Vietnamese disease name, so "bệnh do virus", "bệnh nặng" or
"đặc trị bệnh, phương pháp…" name nothing.
"""
from __future__ import annotations

import re

_HEADS = {'héo', 'thối', 'thán', 'đốm', 'khô', 'vàng', 'cháy', 'sương', 'lở', 'phấn', 'gỉ', 'xoăn', 'khảm',
          'loét', 'chết', 'nấm', 'tuyến', 'mốc', 'ghẻ', 'đen'}
_NAME = re.compile(r'\bbệnh\s+((?:[^\W\d_]+\s*){1,5})', re.I)
# Words that end a disease name: links, crops, cause.
_STOP = {'và', 'do', 'trên', 'ở', 'của', 'hại', 'dứa', 'dừa', 'cây', 'là', 'có', 'gây', 'thường', 'khi', 'với', 'này'}


def disease_names(text: str) -> list[tuple[str, ...]]:
    """('héo', 'đỏ', 'đầu', 'lá'), ('thối', 'rễ') … for each disease the text names."""
    names = []
    for phrase in _NAME.findall((text or '').lower()):
        tokens = []
        for token in phrase.split():
            if token in _STOP:
                break
            tokens.append(token)
        if len(tokens) >= 2 and tokens[0] in _HEADS and tuple(tokens) not in names:
            names.append(tuple(tokens))
    return names


def same_disease(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """Same head and one more word in common: "héo đỏ đầu lá" = "héo khô đầu lá" (the usual names of the
    wilt), but "héo rũ" or "thối rễ" are not it."""
    return a == b or (a[0] == b[0] and bool(set(a[1:]) & set(b[1:])))


def other_disease(asked_text: str, source_text: str) -> bool:
    """True when the request names a disease and the source names only other diseases."""
    asked = disease_names(asked_text)
    source = disease_names(source_text)
    return bool(asked and source and not any(same_disease(a, b) for a in asked for b in source))
