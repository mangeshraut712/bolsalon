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
    # Unsupported relative day: consume the longer phrase so "tomorrow" cannot win.
    (r"day\s+after\s+tomorrow", ""),
    (r"tomorrow|आने\s+वाल[ाे]\s+कल", "आने वाला कल"),
    (r"कल|kal", ""),
))
_PERIOD_RULES = _rules((
    (r"morning|सुबह|subah", "सुबह"),
    (r"afternoon|दोपहर|dopahar", "दोपहर"),
    (r"evening|शाम|shaam|sham", "शाम"),
    (r"night|रात|raat", "रात"),
))
_EARLY_NIGHT_HOURS = {1, 2, 3}
_LATE_NIGHT_HOURS = {7, 8, 9, 10, 11}
_PERIODS = {label for _, label in _PERIOD_RULES}
_PERIOD_PATTERN = "|".join(pattern.pattern for pattern, _ in _PERIOD_RULES)
_TRAILING_PERIOD = re.compile(rf"(?:{_PERIOD_PATTERN})\Z")
_EXPLICIT_HOUR = re.compile(
    rf"(?<![\w०-९:/-])(?:(?P<period>{_PERIOD_PATTERN})(?P<ko>\s+को(?=\s))?\s*)?"
    r"(?:(?P<at>\bat)\s+)?(?P<hour>[0-9०-९]+)"
    # Consume broken separators as one option, never as a shorter valid clock.
    r"(?::(?P<minute>[0-9०-९]{2})|\.(?P<dot_minute>[0-9०-९]{2})"
    r"|(?P<malformed>(?:[.:]+[0-9०-९]+)+))?(?![.:]+[0-9०-९])"
    r"\s*(?P<suffix>बजे|baje|[ap]\.?m\.?)?(?![\w०-९:/-])"
)
_PRICE = _word(r"price|cost|charges?|how\s+much|rates?|कितन[ाीे](?!\s*(?:बजे|baje))|दाम|भाव|खर्च|कीमत|क़ीमत")
_BOOKING = _word(
    r"book(?:\s+me)?|schedule|make\s+an?\s+appointment|want\s+an?\s+appointment"
    r"|बुक\s+कर(?:ना|वाना|ना\s+है|\s+दो|\s+दीजिए)?|अपॉइंटमेंट\s+चाहिए"
    r"|स्लॉट\s+चाहिए|समय\s+चाहिए"
)
# Keep correction words local to the field they introduce.
_PREFIX_NEGATIVE = {
    "service": re.compile(r"(?:^|[\s,;।])(?:(?:not|instead\s+of)(?:\s+(?:a|the))?|no|मत)\s+$"),
    "day": re.compile(r"(?:^|[\s,;।])(?:(?:not|instead\s+of)(?:\s+on)?|मत)\s+$"),
    "time": re.compile(r"(?:^|[\s,;।])(?:(?:not|instead\s+of)(?:\s+(?:at|in\s+the))?|मत)\s+$"),
}
# Same word set as _word(): the danda (U+0964) ends a sentence, it is not part of the word
_POSTFIX_NEGATIVE = re.compile(r"^\s*(?:(?:को|ko)\s+)?(?:नहीं|नही|nahi|nahin)(?![\w\u0900-\u0963\u0966-\u097f])")
_DAY_TIME_GAP = re.compile(r"\s*(?:(?:को|ko|at)\s+)?")
_TIME_DAY_GAP = re.compile(r"\s*(?:(?:on|को|ko)\s+)?")
_SLOT_PARTICLES = {"on", "at", "को", "ko"}
_ALTERNATIVES = {"or", "या", "ya"}
_PARTY_UNIT = _word(r"people|persons?|customers?|लोगों|लोग")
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


def _pm_period(hour):
    """Use the same dayparts for PM labels and 24-hour clocks."""
    if 4 <= hour % 12 < 9:
        return "शाम"
    return "रात" if hour % 12 >= 9 else "दोपहर"


def _compatible_period(hour, period):
    """Compare a spoken daypart with the hour on a 24-hour clock."""
    if hour == 0:
        return period == "रात"
    if hour < 12:
        return period == "सुबह" or (hour in _EARLY_NIGHT_HOURS and period == "रात")
    if hour == 12:
        return period == "दोपहर"
    return period in {"दोपहर", "शाम"} or (hour - 12 in _LATE_NIGHT_HOURS and period == "रात")


def _clock_value(part, period_text):
    """Normalize one reading of a clock match, keeping invalid inputs unknown."""
    cue = bool(period_text or part["at"] or part["suffix"])
    if not (cue or part["minute"]):
        return None
    minute_text = part["minute"] or (part["dot_minute"] if cue else None)
    hour = int(part["hour"].translate(_DIGITS))
    minute = int(minute_text.translate(_DIGITS)) if minute_text else None
    suffix = (part["suffix"] or "").replace(".", "")
    if hour > 23 or (suffix in {"am", "pm"} and not 1 <= hour <= 12):
        return None
    if minute is not None and minute >= 60:
        return None
    period = next((
        label for pattern, label in _PERIOD_RULES
        if period_text and pattern.fullmatch(period_text)
    ), "")
    if suffix in {"am", "pm"}:
        absolute_hour = hour % 12 + (12 if suffix == "pm" else 0)
        if period and not _compatible_period(absolute_hour, period):
            return ""
        if not period:
            period = _pm_period(hour) if suffix == "pm" else ("रात" if hour == 12 else "सुबह")
    elif period and (hour == 0 or hour > 12):
        # A daypart alone must not turn a party size or a decimal into a clock.
        if not (part["at"] or part["minute"] or suffix):
            return None
        if not _compatible_period(hour, period):
            return ""
        period = ""
    shown = str(hour) if minute is None else f"{hour}:{minute:02d}"
    return f"{period} {shown} बजे".strip()


def _shared_clock_suffixes(text, clocks):
    """Share a clock cue across adjacent numeric alternatives in either order."""
    shared = {}
    pairs = list(zip(clocks, clocks[1:]))
    for forward in (False, True):
        for left, right in (pairs if forward else reversed(pairs)):
            if text[left.end():right.start()].replace(",", " ").strip() not in _ALTERNATIVES:
                continue
            source, target = (left, right) if forward else (right, left)
            if target["suffix"] or any(m["period"] or m["malformed"] for m in (source, target)):
                continue
            # A count such as "6 people" cannot inherit a clock cue.
            if _PARTY_UNIT.match(text[target.end():].lstrip()):
                continue
            suffix = source["suffix"] or shared.get(source.start())
            # A 24-hour clock is already explicit, even beside an AM/PM choice.
            if (target["minute"] or target["at"]) and (
                target["hour"].startswith(("0", "०")) or not 1 <= int(target["hour"]) <= 12
            ):
                continue
            if suffix:
                # Inherit the cue, never the punctuation from another token.
                shared.setdefault(target.start(), suffix.replace(".", ""))
    return shared


def _add_explicit_times(text, candidates, slot_text):
    """Recognize a clock time only with an explicit time cue."""
    unknown = set()
    clocks = list(_EXPLICIT_HOUR.finditer(text))
    shared = _shared_clock_suffixes(text, clocks)
    for match in clocks:
        # An attached identifier can prevent matching the first number.
        # Do not restart at a trailing fragment such as "ref123..5 pm".
        part = match.groupdict()
        # Leave a sentence stop after an unclear reading outside the
        # token. Keep the punctuation of an abbreviation like "p.m.".
        unclear_end = match.end()
        if part["suffix"] in {"am.", "pm."} and not _POSTFIX_NEGATIVE.match(text[unclear_end:]):
            unclear_end -= 1
        if match.start() in shared:
            part["suffix"] = shared[match.start()]
        start = match.start("hour")
        if start and text[start - 1] == "." and text[:start].rstrip(".:")[-1:].isdecimal():
            # Keep the entire token at the choice boundary. A bare
            # reference number without a time cue is still unrelated.
            if part["suffix"] or ":" in match.group():
                # Stop at an existing field, even with no whitespace
                # between it and the identifier ("Friday.ref123.5 pm").
                boundary = max((m.end for m in candidates if m.end <= start), default=0)
                while start > boundary and not slot_text[start - 1].isspace() and text[start - 1] not in ",;":
                    start -= 1
                unknown.add(_Match(start, unclear_end, "time", ""))
            continue
        # In "शाम को 2 लोगों" the number is a count, not an invalid time
        # option. Leave the standalone daypart in the candidate list.
        if part["ko"] and not any(part[key] for key in ("at", "suffix", "minute", "dot_minute", "malformed")):
            continue
        value = None
        if len(part["hour"]) <= 2 and not part["malformed"]:
            value = _clock_value(part, part["period"])
        if value is not None:
            candidates.append(_Match(match.start(), match.end() if value else unclear_end, "time", value))
        elif part["at"] or part["period"] or part["suffix"] or part["minute"] or ":" in match.group():
            # Never let an invalid option select the other time by default.
            # Uncued decimals and unrelated counts remain outside the draft.
            unknown.add(_Match(match.start(), unclear_end, "time", ""))

    if not unknown:
        return
    # Only absorb punctuation directly joining a malformed clock to an
    # adjacent field. A space or a word like "or" starts a separate gap.
    starts = {field.start for field in candidates}
    ends = {field.end for field in candidates}
    attached = set()
    for clock in unknown:
        start, end = clock.start, clock.end
        while start and text[start - 1] in ".।":
            start -= 1
        while end < len(text) and text[end] in ".।":
            end += 1
        attached.add(_Match(start if start in ends else clock.start,
                            end if end in starts else clock.end, "time", ""))
    unknown = attached

    # A daypart belongs to its unclear clock, just as in "evening 5.3 pm".
    # Services are recorded separately and do not split an appointment.
    slots = []
    for field in _nonoverlap([*candidates, *unknown]):
        if slots:
            left = slots[-1]
            qualifies = (left in unknown and field.value in _PERIODS
                         or field in unknown and left.value in _PERIODS)
            if qualifies and not _slot_words(slot_text, left, field):
                slots.pop()
                field = _Match(left.start, field.end, "time", "")
                unknown.add(field)
        slots.append(field)

    # Check each choice boundary independently. A day-only option
    # between two clocks can have a different connector on each side.
    slots = _group_clock_periods(slot_text, slots)
    options = set()
    for i, (left, right) in enumerate(zip(slots, slots[1:])):
        # Keep an unclear clock in a rejected slot so the day cannot
        # survive as a correction, e.g. "Saturday 5.3 pm nahi".
        if left in unknown or right in unknown:
            if _denied_slot(text, slot_text, slots, i):
                options.update((left, right))
        words = _slot_words(slot_text, left, right)
        if len(words) != 1 or words[0] not in _ALTERNATIVES:
            continue
        options.update((left, right))
        # The clock may be separated from the connector by its own day.
        if left.key == "day" and i and not _slot_words(slot_text, slots[i - 1], left):
            options.add(slots[i - 1])
        if right.key == "day" and i + 2 < len(slots) and not _slot_words(slot_text, right, slots[i + 2]):
            options.add(slots[i + 2])
    candidates.extend(unknown & options)


def _nonoverlap(candidates):
    # For example, prefer “आने वाला कल” over ambiguous “कल”, and prefer
    # “शाम 5 बजे” over a separate “शाम” match starting at the same offset.
    chosen = []
    for candidate in sorted(candidates, key=lambda span: (span.start, -(span.end - span.start))):
        if not chosen or candidate.start >= chosen[-1].end:
            chosen.append(candidate)
    return chosen


def _slot_words(text, before, after):
    between = text[before.end:after.start]
    gap = between.replace(",", " ").split()
    # A party size after a daypart belongs to the first option. Keep
    # the connector visible in "शाम को 2 या Saturday 6 pm".
    # A grouped clock or day can end in the same spoken daypart even
    # when its normalized value is a weekday, a 24-hour time or blank.
    if (len(gap) >= 3 and gap[0] == "को" and gap[1].isdecimal()
            and _TRAILING_PERIOD.search(text, before.start, before.end)):
        rest = gap[2:]
        if rest[:3] == ["लोगों", "के", "लिए"]:
            rest = rest[3:]
        elif rest[0] in {"लोगों", "लोग", "people"}:
            rest = rest[1:]
        if rest and rest[0] in _ALTERNATIVES:
            gap = rest
    return [word for word in gap if word not in _SLOT_PARTICLES]


def _qualify_clock(value, period, clock_text):
    """Apply a trailing daypart without overwriting explicit or conflicting cues."""
    if not value:
        return ""
    first = value.split()[0]
    if first in _PERIODS:
        # Reuse the same meridiem check in either word order without
        # overriding a second, conflicting daypart already in the clock.
        clock = _EXPLICIT_HOUR.fullmatch(clock_text)
        if clock and not clock["period"]:
            return _clock_value(clock.groupdict(), period) or ""
        return value if first == period else ""
    hour = int(first.split(":")[0])
    if 1 <= hour <= 12:
        return f"{period} {value}"
    # Retain the original 24-hour notation, including minutes.
    return value if _compatible_period(hour, period) else ""


def _attached_to_day(text, matches, index):
    """A preceding day can own the clock unless it already has a time."""
    if index < 1 or matches[index - 1].key != "day":
        return False
    day = matches[index - 1]
    if _slot_words(text, day, matches[index]):
        return False
    if index < 2 or matches[index - 2].key != "time":
        return True
    prior = matches[index - 2]
    # A comma can join a slot, but "not 6 pm, Friday" starts a correction.
    if _slot_words(text, prior, day):
        return True
    return "," in text[prior.end:day.start] and bool(_PREFIX_NEGATIVE[prior.key].search(text[:prior.start]))


def _group_clock_periods(text, matches):
    """Apply a trailing daypart directly or across an intervening day."""
    grouped = []
    for match in matches:
        grouped.append(match)
        if len(grouped) < 2 or match.key != "time" or match.value not in _PERIODS:
            continue
        clock = grouped[-2]
        # In "Saturday 6 pm evening" the daypart qualifies the clock.
        # Leave punctuation and correction words as separate boundaries.
        clock_text = text[clock.start:clock.end]
        if (clock.key == "time" and _EXPLICIT_HOUR.fullmatch(clock_text)
                and not text[clock.end:match.start].strip()):
            grouped[-2:] = [_Match(clock.start, match.end, "time",
                                   _qualify_clock(clock.value, match.value, clock_text))]
            continue
        if len(grouped) < 3:
            continue
        clock, day, period = grouped[-3:]
        if clock.key != "time" or day.key != "day":
            continue
        if _slot_words(text, clock, day) or _slot_words(text, day, period):
            continue
        # A rejected clock before a comma must leave the correction intact.
        if (_PREFIX_NEGATIVE[clock.key].search(text[:clock.start])
                and not _TIME_DAY_GAP.fullmatch(text[clock.end:day.start])):
            continue
        # A clock already attached to the preceding day cannot qualify
        # the next one, e.g. "Friday at 5 pm Saturday evening".
        if _attached_to_day(text, grouped, len(grouped) - 3):
            continue
        # Unknown clock choices still own their daypart. Otherwise the
        # qualifier starts a correction and silently picks the last day.
        clock_text = text[clock.start:clock.end]
        if clock.value and not _EXPLICIT_HOUR.fullmatch(clock_text):
            continue
        # A matching period retains the exact clock. Leave conflicting
        # cues blank so a user can confirm the intended time.
        value = _qualify_clock(clock.value, period.value, clock_text)
        grouped[-3:] = [
            _Match(clock.start, clock.end, "time", value),
            _Match(day.start, period.end, "day", day.value),
        ]
    return grouped


def _denied_slot(text, slot_text, matches, index):
    """Return the rejected day and time together, in either spoken order."""
    first, second = matches[index:index + 2]
    if {first.key, second.key} != {"day", "time"}:
        return None
    if not (_PREFIX_NEGATIVE[first.key].search(text[:first.start])
            or _POSTFIX_NEGATIVE.match(text[second.end:])):
        return None
    if first.key == "day":
        if _DAY_TIME_GAP.fullmatch(slot_text[first.end:second.start]):
            return first, second
        return None
    # In "Friday 5 pm Saturday nahi", 5 pm already belongs to Friday.
    if _attached_to_day(slot_text, matches, index):
        return None
    if _TIME_DAY_GAP.fullmatch(slot_text[first.end:second.start]):
        return second, first
    return None


def _slot_key(key, value):
    """Compare normalized clocks without changing the draft's display format."""
    if key != "time" or not value.endswith(" बजे"):
        return value
    period, _, clock = value.removesuffix(" बजे").rpartition(" ")
    hour, _, minutes = clock.partition(":")
    hour = int(hour)
    # Keep unqualified 1–12 readings distinct from both AM and PM.
    if not period and (hour == 0 or hour > 12):
        period = "रात" if hour == 0 else _pm_period(hour)
        hour = hour % 12 or 12
    if period == "रात" and hour in _EARLY_NIGHT_HOURS:
        period = "सुबह"
    elif hour != 12 and (period in {"दोपहर", "शाम"}
                         or (period == "रात" and hour in _LATE_NIGHT_HOURS)):
        # Compare the clock, not the speaker's choice of PM label.
        period = _pm_period(hour)
    return period, hour, int(minutes or 0)


def _rejected_requests(text, services, slots):
    """Keep a complete correction together without mixing two appointments."""
    if len(services) < 2 or len(slots) < 2:
        return set(), []
    fields = sorted(services + slots, key=lambda field: field.start)
    rejected = set()
    spans = []

    def connected(group):
        return (len({item.key for item in group}) == len(group)
                and rejected.isdisjoint(group)
                and all(re.fullmatch(r"(?:\s*,\s*|\s+)(?:(?:on|at|for|a|the|ko|को)\s+)*",
                                     text[left.end:right.start])
                        for left, right in zip(group, group[1:])))

    def identity(group):
        return {item.key: _slot_key(item.key, item.value) for item in group}

    def option(index, direction):
        # Prefer the full request so a matching pair cannot retract a longer slot.
        for size in (3, 2):
            start = index if direction > 0 else index - size
            group = fields[start:start + size]
            if (start >= 0 and len(group) == size and connected(group)
                    and any(item.key == "service" for item in group)):
                return group
        return None

    chain_end = None
    for i in range(2, len(fields) - 1):
        gap = text[fields[i - 1].end:fields[i].start]
        marker = re.fullmatch(r"\s*,?\s*(not|instead\s+of)\s+(?:(?:a|the|on|at)\s+)?", gap)
        reject_service = fields[i].key == "service" and re.fullmatch(r"\s*,?\s*no\s+", gap)
        if not (marker or reject_service or gap.strip() == ","):
            continue
        replacement = option(i, 1)
        if not replacement:
            continue
        end = replacement[-1].end
        postfix = gap.strip() == "," and _POSTFIX_NEGATIVE.match(text[end:])
        if not (marker or reject_service or postfix):
            continue
        if i != chain_end:
            preferred = option(i, -1)
            if not preferred:
                continue
            options = [preferred]
            # A speaker can explicitly withdraw either choice in "A or B, not A".
            cursor = i - len(preferred)
            while cursor >= 2:
                words = _slot_words(text, fields[cursor - 1], fields[cursor])
                # In "or a facial", the article belongs to the next service.
                if fields[cursor].key == "service" and words[-1:] in (["a"], ["the"]):
                    words = words[:-1]
                if len(words) != 1 or words[0] not in _ALTERNATIVES:
                    break
                earlier = option(cursor, -1)
                if not earlier:
                    break
                options.append(earlier)
                cursor -= len(earlier)
        chain_end = i + len(replacement)
        if not marker or marker[1] == "not":
            for index, choice in enumerate(options):
                if identity(choice) == identity(replacement):
                    rejected.update(choice)
                    # Options run right to left. Remove the connector
                    # before each withdrawn choice so adjacent withdrawals
                    # cannot leave two "or"s between the surviving options.
                    start = (options[index + 1][-1].end if index + 1 < len(options)
                             else choice[0].start)
                    spans.append((start, choice[-1].end))
        rejected.update(replacement)
        spans.append((fields[i - 1].end, end + (postfix.end() if postfix else 0)))
    return rejected, spans


def _service_choice(text, services, slots):
    # The day or time can separate the service from "or" in either option.
    gap_text = list(text)
    for slot in slots:
        gap_text[slot.start:slot.end] = " " * (slot.end - slot.start)
    gap_text = "".join(gap_text)
    choices = set()
    previous = None
    for service in services:
        # A rejected appointment can put its service after the day or time.
        # Without an earlier service, the single service applies to both slots.
        if previous is not None:
            gap = gap_text[previous.end:service.start]
            # "Haircut, not haircut" retracts the service itself. Only treat
            # "not" as rejecting another appointment when a slot is present.
            marker = re.fullmatch(
                r"[,\s]*(instead\s+of|not)\s+(?:(?:on|at)\s+)*(?:(?:a|the)\s+)?", gap
            )
            if marker and marker[1] != "not":
                continue
            if marker and gap != text[previous.end:service.start]:
                # Only slots on the rejected side can qualify the service.
                after_not = previous.end + marker.end(1)
                if any(after_not <= slot.start < service.start or
                       (slot.start >= service.end and re.fullmatch(
                           r"[ ,]*(?:(?:at|on)\s+)?", text[service.end:slot.start]))
                       for slot in slots):
                    continue
        if (_PREFIX_NEGATIVE["service"].search(text[:service.start])
                or _POSTFIX_NEGATIVE.match(text[service.end:])):
            choices.discard(service.value)
        else:
            if previous is not None:
                words = _slot_words(gap_text, previous, service)
                if not words or words[0] not in _ALTERNATIVES or words[1:] not in ([], ["a"], ["the"]):
                    choices.clear()
            choices.add(service.value)
        previous = service
    return next(iter(choices)) if len(choices) == 1 else ""


def parse_transcript(text: str) -> dict:
    """Return three reviewable requested fields, not availability or a booking.

    Unrecognized fields are empty strings. Relative time is deliberately not
    converted into a date and plain Hindi “कल” stays unspecified. All input is
    treated as text, including role-like or command-like phrases.
    """
    draft = {"service": "", "day": "", "time": ""}
    text = unicodedata.normalize("NFC", text).casefold().strip()
    # Parentheses can group either an alternative or a rejected appointment.
    text = text.replace("(", " ").replace(")", " ")
    if not text:
        return draft
    if _PRICE.search(text) and not _BOOKING.search(text):
        return draft

    # Keep service extraction independent of the order of days and times.
    # Blank the span for slot comparisons without changing any offsets.
    services = []
    _add_matches(text, "service", _SERVICES, services)
    services = _nonoverlap(services)
    chars = list(text)
    for service in services:
        # Mask the service article as well so "Friday or a facial Saturday"
        # still leaves the two weekdays joined by just the alternative.
        article = re.search(r"\b(?:a|the)\s+$", text[:service.start])
        start = article.start() if article else service.start
        chars[start:service.end] = " " * (service.end - start)
    slot_text = "".join(chars)
    candidates = []
    _add_matches(text, "day", _DAYS, candidates)
    _add_matches(text, "time", _PERIOD_RULES, candidates)
    _add_explicit_times(text, candidates, slot_text)

    chosen = _group_clock_periods(slot_text, _nonoverlap(candidates))
    rejected, spans = _rejected_requests(text, services, chosen)
    if rejected:
        # Preserve offsets while exposing connectors between retained options.
        for start, end in spans:
            blank = " " * (end - start)
            text = text[:start] + blank + text[end:]
            slot_text = slot_text[:start] + blank + slot_text[end:]
        services = [item for item in services if item not in rejected]
        chosen = [item for item in chosen if item not in rejected]
    draft["service"] = _service_choice(text, services, chosen)
    skip_next = False
    previous = None
    slot_values = {}
    current_slot = set()
    for i, candidate in enumerate(chosen):
        if skip_next:
            skip_next = False
            continue
        following = chosen[i + 1] if i + 1 < len(chosen) else None
        # A rejected service can have its own slot. Keep the requested slot
        # in "haircut Friday instead of a facial Saturday". With no earlier
        # slot, "haircut instead of a facial Friday" still requests Friday.
        if previous is not None:
            gap = slot_text[previous.end:candidate.start]
            if (gap != text[previous.end:candidate.start]
                    and re.fullmatch(r"[,\s]*(?:instead\s+of|not)\s+(?:(?:on|at)\s+)?", gap)):
                if following and following.key != candidate.key:
                    join = _DAY_TIME_GAP if candidate.key == "day" else _TIME_DAY_GAP
                    skip_next = bool(join.fullmatch(slot_text[candidate.end:following.start]))
                continue
        denied = _denied_slot(text, slot_text, chosen, i) if following else None
        if denied:
            day, clock = denied
            # Sharing just one field does not retract a different appointment.
            if (day.value and clock.value and draft["day"] == day.value
                    and _slot_key("time", draft["time"]) == _slot_key("time", clock.value)):
                draft["day"] = draft["time"] = ""
            skip_next = True
            continue
        prefix = bool(_PREFIX_NEGATIVE[candidate.key].search(text[:candidate.start]))
        suffix = bool(_POSTFIX_NEGATIVE.match(text[candidate.end:]))
        if prefix or suffix:
            if _slot_key(candidate.key, draft[candidate.key]) == _slot_key(candidate.key, candidate.value):
                draft[candidate.key] = ""
        else:
            # Compare each field across adjacent choices. Friday or Saturday
            # evening has one time, while Friday morning or Saturday evening has two.
            if previous is not None:
                words = _slot_words(slot_text, previous, candidate)
                # In "Friday 5 pm or 6 pm, Saturday 7 pm", Saturday belongs
                # to the complete correction, not to the preceding 6 pm.
                starts_correction = (
                    candidate.key != previous.key
                    and following is not None
                    and following.key == previous.key
                    and not _slot_words(slot_text, candidate, following)
                )
                if len(words) == 1 and words[0] in _ALTERNATIVES:
                    current_slot.clear()
                elif candidate.key in current_slot or words or starts_correction:
                    current_slot.clear()
                    slot_values.clear()
            current_slot.add(candidate.key)
            values = slot_values.setdefault(candidate.key, {})
            first = values.setdefault(_slot_key(candidate.key, candidate.value), candidate.value)
            draft[candidate.key] = first if len(values) == 1 else ""
            previous = candidate
    return draft
