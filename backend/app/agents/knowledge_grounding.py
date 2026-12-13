"""Conservative scope/quantity checks for generated knowledge claims.

These checks reject detectable attribution errors; lexical overlap is never an
entailment proof or authority to invent an answer when generation fails.
"""
import re
from decimal import Decimal

from app.citations.manager import _extract_numbers
from app.sensors.sensor_registry import strip_accents


def cultivars(text):
    normalized = re.sub(r'\bmd\s*-?\s*2\b', 'md2', strip_accents(text or '').replace('_',' '))
    return set(re.findall(r'\b(?:queen|cayenne|md2)\b', normalized))


def _normalize(text):
    return re.sub(r'\s+', ' ', strip_accents(text or '').replace('–', '-').replace('−', '-')).strip()


def _number(value):
    return format(Decimal(value.replace(',', '.')).normalize(), 'f')


_VALUE = r'\d+(?:[.,]\d+)?'
_AMOUNT = rf'({_VALUE})(?:\s*-\s*({_VALUE}))?'
_UNIT = r'(kg|mg|g|ml|lit|l|mm|cm|m|%|°c|°)(?![a-z])(?:\s*/\s*(ha|cay|goc|lit|l|m2|m3))?'
_QUANTITY = re.compile(rf'\b{_AMOUNT}\s*{_UNIT}')


def quantities(text):
    result = set()
    for match in _QUANTITY.finditer(_normalize(text)):
        first, last, unit, denominator = match.groups()
        unit = 'l' if unit == 'lit' else unit
        denominator = 'l' if denominator == 'lit' else denominator
        for value in (first, last):
            if value is not None:
                result.add((_number(value), unit, denominator))
    return result


def _stages(text):
    return set(re.findall(r'\b(?:sinh truong|ra hoa|nuoi qua|sau thu hoach|vu to|vu goc|kien thiet co ban)\b', _normalize(text)))


def _fertilizer_rates(text):
    normalized = _normalize(text)
    rates = set()
    fertilizer = r'(ure|u re|kcl|dap|npk|kali|lan|dam)'
    for match in _QUANTITY.finditer(normalized):
        before = re.search(fertilizer + r'\s*[:=]?\s*$', normalized[:match.start()])
        after = re.match(r'\s*(?:phan\s+)?' + fertilizer + r'\b', normalized[match.end():])
        label = after or before
        if label:
            name = label.group(1).replace('u re', 'ure')
            rates.update((name, *amount) for amount in quantities(match.group()))
    return rates


def _fertilizer_shares(text):
    # Preserve Vietnamese accents here: OCR "lần" must not become "lân".
    share = r'(\d+\s*/\s*\d+|\d+(?:[.,]\d+)?\s*%|toàn bộ|một nửa|toàn phần)'
    fertilizer = r'(đạm|kali|lân|urê|u rê|kcl|dap|npk)'
    pattern = share + r'\s+(?:lượng\s+)?(?:phân\s+)?' + fertilizer + r'\b'
    return {(re.sub(r'\s+','',amount.casefold()), strip_accents(label).replace('u re','ure'))
            for amount,label in re.findall(pattern,text,flags=re.I)}


def _logical_blocks(text):
    """Join PDF line wraps, retaining bullet entries and individual table rows."""
    buffer = []
    for line in text.splitlines():
        line = line.strip()
        boundary = not line or line.startswith(('#','|','<!--')) or bool(re.match(
            r'^(?:[-+*]\s+|lần\s+\d+\s*:)',line,re.I))
        if boundary and buffer:
            yield ' '.join(buffer)
            buffer = []
        if not line or line.startswith('<!--') or line.isdigit():
            continue
        if line.startswith(('#','|')):
            yield line
        else:
            buffer.append(line)
    if buffer:
        yield ' '.join(buffer)


def _windows(text):
    # Never pool numeric table rows or alternative schedules into one bag.
    # Keep the current heading so a subsequent row retains its applicability.
    context, table_header = '', None
    blocks = (piece for block in _logical_blocks(text) for piece in re.split(
        r'(?<=[.!?;])\s+(?!\d)|(?=\blần\s+\d+\s*(?::|vào|bón|sau|trước))', block, flags=re.I))
    for line in blocks:
        line = line.strip()
        if not line:
            continue
        if line.startswith('|'):
            cells = [cell.strip() for cell in line.strip('|').split('|')]
            if all(re.fullmatch(r'[-: ]+', cell) for cell in cells):
                continue
            if table_header is None:
                table_header = cells
                continue
            line = ' | '.join(f'{label}: {value}' for label,value in zip(table_header,cells))
        else:
            table_header = None
        if line.startswith('#') or (line.endswith(':') and not _extract_numbers(line)):
            context = line
            continue
        if cultivars(line):
            context = ' '.join(sorted(cultivars(line) | _stages(line)))
        yield context + ' ' + line


def scope_error(text, candidate):
    """Keep a numeric claim within one source passage, cultivar and unit."""
    source = candidate.snippet
    source_scope = cultivars(' '.join((candidate.title or '', candidate.section or '', source)))
    claim_scope = cultivars(text)
    if claim_scope and not claim_scope <= source_scope:
        return 'SYNTHESIS_UNSUPPORTED_SCOPE'
    if not _stages(text) <= _stages(' '.join((candidate.title or '', candidate.section or '', source))):
        return 'SYNTHESIS_UNSUPPORTED_STAGE'
    if not quantities(text) <= quantities(source):
        return 'SYNTHESIS_UNSUPPORTED_UNIT'
    windows = list(_windows(source))
    source_rates = set().union(*(_fertilizer_rates(window) for window in windows)) if windows else set()
    if not _fertilizer_rates(text) <= source_rates:
        return 'SYNTHESIS_UNSUPPORTED_FERTILIZER_RATE'
    source_shares = set().union(*(_fertilizer_shares(window) for window in windows)) if windows else set()
    if not _fertilizer_shares(text) <= source_shares:
        return 'SYNTHESIS_UNSUPPORTED_FERTILIZER_SHARE'
    numeric = _extract_numbers(text)
    if not numeric:
        return None
    # Named cultivar codes contain digits, but those are not application rates.
    numeric = _extract_numbers(re.sub(r'\bmd\s*-?\s*2\b', '', text, flags=re.I))
    if not numeric:
        return None
    if len(source_scope) > 1 and not claim_scope:
        return 'SYNTHESIS_SCOPE_REQUIRED'
    for clause in _windows(text):
        values = _extract_numbers(re.sub(r'\bmd\s*-?\s*2\b', '', clause, flags=re.I))
        if not values:
            continue
        supported = False
        for window in windows:
            local_scope = cultivars(window) or cultivars(' '.join((candidate.title or '', candidate.section or '')))
            if claim_scope and local_scope and not claim_scope <= local_scope:
                continue
            local_stage = _stages(window) or _stages(' '.join((candidate.title or '', candidate.section or '')))
            if _stages(clause) and local_stage and not _stages(clause) <= local_stage:
                continue
            # Normalization matches the existing citation number conventions.
            source_values = _extract_numbers(window)
            if all(_number(value) in {_number(v) for v in source_values} for value in values):
                if (quantities(clause) <= quantities(window)
                        and _fertilizer_rates(clause) <= _fertilizer_rates(window)
                        and _fertilizer_shares(clause) <= _fertilizer_shares(window)):
                    supported = True
                    break
        if not supported:
            return 'SYNTHESIS_CROSS_PASSAGE_NUMBERS'
    return None
