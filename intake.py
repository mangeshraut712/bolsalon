"""Deterministic, narrow salon-request extraction; not a booking engine."""

from dataclasses import dataclass
import re
import unicodedata


def _word(pattern):
    # Python's \b treats Devanagari vowel marks as punctuation. Include the
    # script block explicitly to avoid matching inside a longer word.
    left = r"[\w\u0900-\u0963\u0966-\u097f]"
    return re.compile(rf"(?<!{left})(?:{pattern})(?!{left})")


def _rules(entries):
    return [(_word(pattern), label) for pattern, label in entries]


_SERVICES = _rules((
    (r"hair[ -]?cut|हेयर\s*कट|हेअर\s*कट|बाल\s*(?:कटवाना|कटवाने|काटना|कटाना|काटने)", "हेयरकट"),
    (r"hair\s*spa|हेयर\s*स्पा|हेअर\s*स्पा|बालों?\s*(?:का\s*)?स्पा", "हेयर स्पा"),
    (r"hair\s*colou?r(?:ing)?|हेयर\s*कलर|हेअर\s*कलर|बालों?\s*(?:का|में)\s*रंग", "हेयर कलर"),
    (r"facial|फेशियल|फ़ेशियल", "फेशियल"),
    (r"threading|थ्रेडिंग", "थ्रेडिंग"),
))
_DAYS = _rules((
    (r"monday|सोमवार|somvaar|somvar", "सोमवार"),
    (r"tuesday|मंगलवार|mangalvaar|mangalvar", "मंगलवार"),
    (r"wednesday|बुधवार|budhvaar|budhvar", "बुधवार"),
    (r"thursday|गुरुवार|बृहस्पतिवार|guruvaar|guruvar", "गुरुवार"),
    (r"friday|शुक्रवार|shukravaar|shukravar|shukrawar", "शुक्रवार"),
    (r"saturday|शनिवार|shanivaar|shanivar", "शनिवार"),
    (r"sunday|रविवार|ravivaar|ravivar", "रविवार"),
    (r"today|आज|aaj", "आज"),
    (r"tomorrow|आने\s+वाल[ाे]\s+कल", "आने वाला कल"),
    (r"कल|kal", ""),
))
_PERIOD_RULES = _rules((
    (r"morning|सुबह|subah", "सुबह"),
    (r"afternoon|दोपहर|dopahar", "दोपहर"),
    (r"evening|शाम|shaam|sham", "शाम"),
    (r"night|रात|raat", "रात"),
))
_PERIOD_PATTERN = "|".join(pattern.pattern for pattern, _ in _PERIOD_RULES)
_EXPLICIT_HOUR = re.compile(
    rf"(?<![\w०-९:/-])(?P<period>{_PERIOD_PATTERN})?\s*"
    r"(?:(?P<at>\bat)\s+)?(?P<hour>[0-9०-९]{1,2})"
    r"(?::(?P<minute>[0-9०-९]{2}))?"
    # "5.30 pm" / "शाम 5.30 बजे": a dotted minute counts only with its own time cue.
    # A sentence-ending period is fine ("at 5.30."), but "5.30.2026" or "5.305" is not a
    # time, and the bare hour must not survive on its own either.
    r"(?:\.(?P<dot_minute>[0-9०-९]{2})(?![0-9०-९]|\.[0-9०-९]))?(?!\.[0-9०-९])"
    r"\s*(?P<suffix>बजे|baje|[ap]\.?m\.?)?(?![\w०-९:/-])"
)
_PRICE = _word(r"price|cost|charges?|how\s+much|rates?|कितना|कितनी|कितने|दाम|भाव|खर्च|कीमत|क़ीमत")
_BOOKING = _word(
    r"book(?:\s+me)?|schedule|make\s+an?\s+appointment|want\s+an?\s+appointment"
    r"|बुक\s+कर(?:ना|वाना|ना\s+है|\s+दो|\s+दीजिए)?|अपॉइंटमेंट\s+चाहिए"
    r"|स्लॉट\s+चाहिए|समय\s+चाहिए"
)
_PREFIX_NEGATIVE = re.compile(r"(?:^|[\s,;।])(?:not|मत)\s*$")
# Same word set as _word(): the danda (U+0964) ends a sentence, it is not part of the word
_POSTFIX_NEGATIVE = re.compile(r"^\s*(?:नहीं|नही|nahi|nahin)(?![\w\u0900-\u0963\u0966-\u097f])")
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@dataclass(frozen=True)
class _Match:
    start: int
    end: int
    key: str
    value: str


def _add_matches(text, key, rules, result):
    for pattern, label in rules:
        for match in pattern.finditer(text):
            result.append(_Match(match.start(), match.end(), key, label))


def _add_explicit_times(text, candidates):
    """Recognize a clock time only with an explicit time cue."""
    for match in _EXPLICIT_HOUR.finditer(text):
        part = match.groupdict()
        cue = any(part[key] for key in ("period", "at", "suffix"))
        if not (cue or part["minute"]):
            continue
        minute_text = part["minute"] or (part["dot_minute"] if cue else None)
        hour = int(part["hour"].translate(_DIGITS))
        minute = int(minute_text.translate(_DIGITS)) if minute_text else None
        suffix = (part["suffix"] or "").replace(".", "")
        uses_meridiem = suffix in ("am", "pm") or part["period"] is not None
        if hour > (12 if uses_meridiem else 23) or (uses_meridiem and hour == 0):
            continue
        if minute is not None and minute >= 60:
            continue
        explicit_period = part["period"]
        period = next((
            label for pattern, label in _PERIOD_RULES
            if explicit_period and pattern.fullmatch(explicit_period)
        ), "")
        if not period:
            period = {"am": "सुबह", "pm": "शाम" if hour >= 4 and hour < 9 else
                      "रात" if 9 <= hour <= 11 else "दोपहर"}.get(suffix, "")
        shown = str(hour) if minute is None else f"{hour}:{minute:02d}"
        value = f"{period} {shown} बजे".strip()
        candidates.append(_Match(match.start(), match.end(), "time", value))


def _nonoverlap(candidates):
    # For example, prefer “आने वाला कल” over ambiguous “कल”, and prefer
    # “शाम 5 बजे” over a separate “शाम” match starting at the same offset.
    chosen = []
    for candidate in sorted(candidates, key=lambda span: (span.start, -(span.end - span.start))):
        if not chosen or candidate.start >= chosen[-1].end:
            chosen.append(candidate)
    return chosen


def parse_transcript(text: str) -> dict:
    """Return three reviewable requested fields, not availability or a booking.

    Unrecognized fields are empty strings. Relative time is deliberately not
    converted into a date and plain Hindi “कल” stays unspecified. All input is
    treated as text, including role-like or command-like phrases.
    """
    draft = {"service": "", "day": "", "time": ""}
    text = unicodedata.normalize("NFC", text).casefold().strip()
    if not text:
        return draft
    if _PRICE.search(text) and not _BOOKING.search(text):
        return draft

    candidates = []
    _add_matches(text, "service", _SERVICES, candidates)
    _add_matches(text, "day", _DAYS, candidates)
    _add_matches(text, "time", _PERIOD_RULES, candidates)
    _add_explicit_times(text, candidates)

    chosen = _nonoverlap(candidates)
    for i, candidate in enumerate(chosen):
        previous = chosen[i - 1] if i else None
        following = chosen[i + 1] if i + 1 < len(chosen) else None
        prefix = bool(_PREFIX_NEGATIVE.search(text[:candidate.start]))
        suffix = bool(_POSTFIX_NEGATIVE.match(text[candidate.end:]))
        # A weekday and directly adjacent time form one phrase for an
        # immediate denial (“not Friday morning”, “शुक्रवार सुबह नहीं”).
        if previous and previous.key == "day" and candidate.key == "time":
            if not text[previous.end:candidate.start].strip():
                prefix |= bool(_PREFIX_NEGATIVE.search(text[:previous.start]))
        if following and candidate.key == "day" and following.key == "time":
            if not text[candidate.end:following.start].strip():
                suffix |= bool(_POSTFIX_NEGATIVE.match(text[following.end:]))
        if prefix or suffix:
            # Withdraw a prior identical field without disturbing unrelated
            # positive details (Thursday, then “not Thursday”).
            if draft[candidate.key] == candidate.value:
                draft[candidate.key] = ""
        else:
            draft[candidate.key] = candidate.value
    return draft
