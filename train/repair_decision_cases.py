"""Original non-security repair decisions. One authored mechanism per record."""

from dataclasses import dataclass
from textwrap import dedent


@dataclass(frozen=True)
class Decision:
    id: str
    category: str
    issue: str
    files: dict[str, str]
    target: str
    old: str
    good: str
    wrong: str
    issue_test: str
    regressions: str


def lines(text: str) -> str:
    return dedent(text).strip("\n")


def case(name, category, issue, source, old, good, wrong, issue_test, regressions, caller=""):
    files = {"contract.py": lines(source) + "\n"}
    if caller:
        files["view.py"] = lines(caller) + "\n"
    return Decision(name, category, issue, files, "contract.py", lines(old), lines(good), lines(wrong),
                    lines(issue_test), lines(regressions))


TRAIN = (
    case("median-even", "edge-coverage",
         "A tray's median is the mean of the two middle readings for even sizes. Keep the odd and empty conventions.",
         """
         def median(samples):
             values = sorted(samples)
             if not values:
                 return None
             i = len(values) // 2
             return values[i]
         """, "return values[i]",
         "return (values[i - 1] + values[i]) / 2 if len(values) % 2 == 0 else values[i]",
         "return (values[i - 1] + values[i]) // 2 if len(values) % 2 == 0 else values[i]",
         "assert median([10, 3, 5, 6]) == 5.5",
         "assert median([3, 1, 2]) == 2\nassert median([]) is None"),
    case("calendar-month-overflow", "edge-coverage",
         "Moving a booking ahead one month should clamp its day to the last day of the destination month.",
         """
         import calendar

         def next_month(day):
             year = day.year + (day.month == 12)
             month = day.month % 12 + 1
             return day.replace(year=year, month=month, day=min(day.day, 28))
         """, "day=min(day.day, 28)", "day=min(day.day, calendar.monthrange(year, month)[1])",
         "day=min(day.day, calendar.monthrange(year, day.month)[1], 29)",
         """
         from datetime import date
         assert next_month(date(2024, 1, 31)) == date(2024, 2, 29)
         assert next_month(date(2024, 3, 31)) == date(2024, 4, 30)
         """, "from datetime import date\nassert next_month(date(2024, 12, 16)) == date(2025, 1, 16)"),
    case("stable-podium", "contract-preservation",
         "Rank higher scores first, but preserve sign-up order among tied participants.",
         "def podium(entries):\n    return sorted(entries, key=lambda x: (-x[1], x[0]))",
         "key=lambda x: (-x[1], x[0])", "key=lambda x: -x[1]", "key=lambda x: (x[1], x[0]), reverse=True",
         "assert podium([('z', 8), ('a', 8), ('y', 8), ('q', 10)]) == [('q', 10), ('z', 8), ('a', 8), ('y', 8)]",
         "assert podium([]) == []\nassert podium([('a', 2), ('b', 6)]) == [('b', 6), ('a', 2)]"),
    case("interval-envelope", "contract-preservation",
         "When overlapping segments merge, retain the furthest end even if the second segment is nested.",
         """
         def envelope(first, second):
             if first[1] < second[0]:
                 return [first, second]
             return [(first[0], second[1])]
         """, "return [(first[0], second[1])]", "return [(first[0], max(first[1], second[1]))]",
         "return [(first[0], first[1])]",
         "assert envelope((1, 9), (3, 5)) == [(1, 9)]\nassert envelope((1, 6), (3, 9)) == [(1, 9)]",
         "assert envelope((1, 3), (6, 9)) == [(1, 3), (6, 9)]"),
    case("repeatable-ticket-lines", "shared-owner",
         "Counts and rendering must see the same ticket labels when the caller provides a one-pass iterable.",
         """
         class Ticket:
             def __init__(self, labels):
                 self.labels = labels

             def count(self):
                 return sum(1 for _ in self.labels)

             def render(self):
                 return '/'.join(self.labels)
         """, "self.labels = labels", "self.labels = tuple(labels)",
         "self.labels = tuple(labels) if hasattr(labels, '__len__') else labels",
         "ticket = Ticket(iter(['A', 'B']))\nassert ticket.count() == 2\nassert ticket.render() == 'A/B'",
         "assert Ticket(['x']).render() == 'x'\nassert Ticket([]).count() == 0"),
    case("receipt-escaped-label", "rendered-output",
         "Receipt lines use CSV, including merchant names with commas or quotes. Keep the existing LF line ending.",
         """
         import csv
         from io import StringIO

         def receipt(merchant, total):
             return f'{merchant},{total}\\n'
         """, "return f'{merchant},{total}\\n'",
         "out = StringIO()\n    csv.writer(out, lineterminator='\\n').writerow((merchant, total))\n    return out.getvalue()",
         """return f'"{merchant}",{total}\\n' if ',' in merchant else f'{merchant},{total}\\n'""",
         """assert list(csv.reader(StringIO(receipt('Maya, "West"', 7)))) == [['Maya, "West"', '7']]""",
         "assert receipt('Cafe', 0) == 'Cafe,0\\n'"),
    case("retry-counter-order", "state-transition",
         "Reset the streak before reporting an accepted delivery. Rejections still report the updated streak.",
         """
         class Counter:
             def __init__(self):
                 self.streak = 0

             def observe(self, accepted):
                 if accepted:
                     return self.streak
                 self.streak += 1
                 return self.streak
         """, "if accepted:\n            return self.streak",
         "if accepted:\n            self.streak = 0\n            return self.streak",
         "if accepted:\n            return 0",
         "c = Counter()\nassert [c.observe(v) for v in [False, True, False]] == [1, 0, 1]",
         "c = Counter()\nassert c.observe(True) == 0\nassert [c.observe(False), c.observe(False)] == [1, 2]"),
    case("seat-number-width", "rendered-output",
         "Render seat numbers padded to three digits for both paper and SMS; never truncate four-digit numbers.",
         "def seat_number(n):\n    return str(n)",
         "return str(n)", "return f'{n:03d}'", "return str(n).zfill(3)[-3:]",
         "import view\nassert view.paper(7) == 'Seat 007'\nassert view.sms(1052) == '#1052'",
         "import view\nassert view.sms(112) == '#112'",
         "from contract import seat_number\n\ndef paper(n):\n    return 'Seat ' + seat_number(n)\n\n"
         "def sms(n):\n    return '#' + seat_number(n)"),
    case("weighted-empty-sample", "parallel-paths",
         "Average only observations with weights greater than zero. Ignore nonpositive weights in the numerator and denominator.",
         """
         def average(pairs):
             pairs = list(pairs)
             weight = sum(w for _, w in pairs)
             return sum(v * w for v, w in pairs) / weight if weight else None
         """, "pairs = list(pairs)", "pairs = [(v, w) for v, w in pairs if w > 0]",
         "pairs = [(v, w) for v, w in pairs if w != 0]",
         "assert average([(3, 2), (60, -1), (500, 0)]) == 3\nassert average([(3, -1)]) is None",
         "assert average([(2, 1), (8, 2)]) == 6\nassert average([]) is None"),
    case("rightmost-woven-delimiter", "edge-coverage",
         "Separate a loom section from its shade at the last colon, leaving colons within the section name intact.",
         "def decode(label):\n    head, sep, tail = label.partition(':')\n    return (head, tail) if sep else (head, None)",
         "label.partition(':')", "label.rpartition(':') if ':' in label else (label, '', '')",
         "label.rpartition(':')",
         "assert decode('north:outer:gold') == ('north:outer', 'gold')",
         "assert decode('inner:') == ('inner', '')\nassert decode('plain') == ('plain', None)"),
    case("decimal-cart-rounding", "contract-preservation",
         "Apply half-up cent rounding to the final cart total, not to individual adjustments.",
         """
         from decimal import Decimal, ROUND_HALF_UP

         def total(adjustments):
             return sum((Decimal(x) for x in adjustments), Decimal(0)).quantize(Decimal('.01'))
         """, "quantize(Decimal('.01'))", "quantize(Decimal('.01'), rounding=ROUND_HALF_UP)",
         "quantize(Decimal('.01'), rounding='ROUND_HALF_DOWN')",
         "assert total(['0.002', '0.003']) == Decimal('0.01')\nassert total(['-0.005']) == Decimal('-0.01')",
         "assert total(['0.001', '0.005']) == Decimal('0.01')\nassert str(total([])) == '0.00'"),
    case("utf8-packet-length", "shared-owner",
         "Both packet headers should advertise UTF-8 byte length, not Unicode character count.",
         "def payload_size(text):\n    return len(text)",
         "return len(text)", "return len(text.encode('utf-8'))", "return len(text.encode('utf-16-le'))",
         "import view\nassert view.header('e\\u0301') == 'L=3'\nassert view.short('\\u2603') == '3:'",
         "import view\nassert view.header('abc') == 'L=3'\nassert view.short('') == '0:'",
         "from contract import payload_size\n\ndef header(text):\n    return f'L={payload_size(text)}'\n\n"
         "def short(text):\n    return f'{payload_size(text)}:'"),
    case("snapshot-rack", "state-transition",
         "An undo snapshot must preserve the rack before later assignments, without copying the immutable labels.",
         """
         class Rack:
             def __init__(self):
                 self.slots = {}

             def snapshot(self):
                 return self.slots

             def put(self, slot, label):
                 self.slots[slot] = label
         """, "return self.slots", "return self.slots.copy()", "return dict.fromkeys(self.slots)",
         "r = Rack()\nr.put(1, 'blue')\nsaved = r.snapshot()\nr.put(1, 'red')\nassert saved == {1: 'blue'}",
         "r = Rack()\nassert r.snapshot() == {}\nr.put(0, None)\nassert r.snapshot() == {0: None}"),
    case("escapable-caption", "rendered-output",
         "A caption can contain brackets and newlines; preserve the exact label when a reader parses the JSON document.",
         """
         import json

         def caption(label):
             return '{"label":"' + label + '"}'
         """, """return '{"label":"' + label + '"}'""", "return json.dumps({'label': label}, separators=(',', ':'))",
         """return json.dumps({'label': label.replace('\\n', ' ')}, separators=(',', ':'))""",
         """label = 'day "[one]"\\nnight'
try:
    value = json.loads(caption(label))
except json.JSONDecodeError:
    value = None
assert value == {'label': label}""",
         """assert caption('plain') == '{"label":"plain"}'"""),
    case("stepwise-temperature", "parallel-paths",
         "Preview and history take the same Celsius readings. Convert absolute readings with the offset and deltas without it.",
         """
         def fahrenheit(value, *, delta=False):
             return value * 9 / 5 + 32

         def preview(value):
             return fahrenheit(value)

         def history_change(value):
             return fahrenheit(value, delta=True)
         """, "return value * 9 / 5 + 32", "return value * 9 / 5 + (0 if delta else 32)",
         "return value + 0 if delta else value * 9 / 5 + 32",
         "assert history_change(-5) == -9\nassert history_change(5) == 9",
         "assert preview(0) == 32\nassert preview(100) == 212"),
    case("resample-midpoint-tie", "edge-coverage",
         "When a sample is equally close to two recorded ticks, take the earlier tick even if ticks arrive out of order.",
         "def nearest(ticks, requested):\n    return min(ticks, key=lambda t: abs(t - requested))",
         "key=lambda t: abs(t - requested)", "key=lambda t: (abs(t - requested), t)", "key=lambda t: (abs(t - requested), -t)",
         "assert nearest([20, 10, 1], 15) == 10", "assert nearest([20, 5, 1], 6) == 5"),
    case("stencil-margin", "rendered-output",
         "Remove the common left margin from a stencil, not the extra indentation within its second line.",
         """
         from textwrap import dedent

         def stencil(source):
             return '\\n'.join(line.strip() for line in source.strip('\\n').splitlines())
         """, "return '\\n'.join(line.strip() for line in source.strip('\\n').splitlines())",
         "return dedent(source).strip('\\n')", "return source.strip()",
         "assert stencil('\\n  A\\n    B\\n  C\\n') == 'A\\n  B\\nC'",
         "assert stencil('\\nABC\\n') == 'ABC'\nassert stencil('') == ''"),
    case("window-carry", "state-transition",
         "The rolling display must drop every sample outside the time window, not just the first stale sample.",
         """
         from collections import deque

         class Window:
             def __init__(self, span):
                 self.span = span
                 self.samples = deque()

             def add(self, tick):
                 self.samples.append(tick)
                 if self.samples[0] < tick - self.span:
                     self.samples.popleft()
                 return list(self.samples)
         """, "if self.samples[0] < tick - self.span:", "while self.samples[0] < tick - self.span:",
         "if self.samples[0] < tick - self.span - 1:",
         "w = Window(3)\nfor i in [1, 2, 4]:\n    w.add(i)\nassert w.add(7) == [4, 7]",
         "w = Window(3)\nassert w.add(1) == [1]\nassert w.add(4) == [1, 4]"),
    case("empty-batch-completion", "contract-preservation",
         "Treat a batch with no samples as not complete, even though no sample in it failed.",
         "def complete(batch):\n    return all(batch)",
         "return all(batch)", "items = list(batch)\n    return bool(items) and all(items)", "return any(batch)",
         "assert complete(iter([])) is False\nassert complete(iter([False, True])) is False",
         "assert complete(iter([True, True])) is True\nassert complete([False]) is False"),
    case("private-list-backed-order", "state-transition",
         "Each packing order should start independently; explicitly supplied starting items should be copied.",
         """
         class Order:
             def __init__(self, items=[]):
                 self.items = items

             def add(self, item):
                 self.items.append(item)
         """, "def __init__(self, items=[]):\n        self.items = items",
         "def __init__(self, items=None):\n        self.items = [] if items is None else list(items)",
         "def __init__(self, items=None):\n        self.items = [] if items is None else items",
         "a = Order()\na.add('pad')\nassert Order().items == []\nstart = ['box']\nOrder(start).add('bag')\nassert start == ['box']",
         "assert Order(('strap',)).items[0] == 'strap'"),
    case("column-pair-completeness", "parallel-paths",
         "A ragged survey should not lose later columns just because one respondent omitted their last answers.",
         """
         from itertools import zip_longest

         def counts(rows):
             return [sum(x is not None for x in column) for column in zip(*rows)]
         """, "for column in zip(*rows)", "for column in zip_longest(*rows)",
         "for column in zip(*sorted(rows, key=len, reverse=True))",
         "assert counts([[0], [1, 2, 3], [None, 5]]) == [2, 2, 1]",
         "assert counts([]) == []\nassert counts([[None, 1], [4, None]]) == [1, 1]"),
    case("contrast-bounds", "edge-coverage",
         "Separate display clipping from absolute value: values below 0 become 0, values above 255 become 255.",
         "def channel(v):\n    return min(abs(v), 255)",
         "min(abs(v), 255)", "max(0, min(v, 255))", "min(v, 255)",
         "assert channel(-4) == 0", "assert channel(42) == 42\nassert channel(310) == 255"),
    case("currency-symbol-composition", "rendered-output",
         "The sign belongs before the currency symbol, and the same formatting contract applies to receipts and ledgers.",
         "def amount(cents, symbol):\n    return f'{symbol}{cents / 100:.2f}'",
         "return f'{symbol}{cents / 100:.2f}'",
         "sign = '-' if cents < 0 else ''\n    return f'{sign}{symbol}{abs(cents) // 100}.{abs(cents) % 100:02d}'",
         "return f'-{symbol}{cents / 100:.2f}' if cents < 0 else f'{symbol}{cents / 100:.2f}'",
         "import view\nassert view.ledger(-5) == 'balance -AUD0.05'\nassert view.receipt(-123) == 'total -$1.23'",
         "import view\nassert view.ledger(0) == 'balance AUD0.00'\nassert view.receipt(200) == 'total $2.00'",
         "from contract import amount\n\ndef ledger(cents):\n    return 'balance ' + amount(cents, 'AUD')\n\n"
         "def receipt(cents):\n    return 'total ' + amount(cents, '$')"),
    case("exit-action-restoration", "state-transition",
         "A temporary speed must be restored after the callback returns normally or raises.",
         """
         def at_speed(config, temporary, action):
             old = config['speed']
             config['speed'] = temporary
             result = action()
             config['speed'] = old
             return result
         """, "result = action()\n    config['speed'] = old\n    return result",
         "try:\n        return action()\n    finally:\n        config['speed'] = old",
         "try:\n        return action()\n    except ValueError:\n        config['speed'] = old\n        raise",
         """
         cfg = {'speed': 40}
         def broken():
             raise LookupError('bad gear')
         try:
             at_speed(cfg, 20, broken)
         except LookupError:
             pass
         assert cfg['speed'] == 40
         """,
         "cfg = {'speed': 10}\nassert at_speed(cfg, 20, lambda: cfg['speed']) == 20"),
)


VALIDATION = (
    case("canonical-angle", "shared-owner",
         "Both dials use directions from 0 inclusive to 360 exclusive. Negative angles wrap around instead of mirroring.",
         "def angle(degrees):\n    return abs(degrees) % 360",
         "return abs(degrees) % 360", "return degrees % 360",
         "return degrees % 360 if degrees >= -360 else -degrees % 360",
         "import view\nassert view.arrow(-90) == '270 deg'\nassert view.axis(-450) == 270",
         "import view\nassert view.arrow(0) == '0 deg'\nassert view.axis(720) == 0",
         "from contract import angle\n\ndef axis(degrees):\n    return angle(degrees)\n\n"
         "def arrow(degrees):\n    return f'{angle(degrees)} deg'"),
    case("precedence-of-pause", "contract-preservation",
         "A paused greenhouse station should never water, even during a heat alert. Heat alerts otherwise override the timer.",
         "def water(paused, heat, timer):\n    return heat or timer and not paused",
         "return heat or timer and not paused", "return not paused and (heat or timer)",
         "return not heat and not paused and timer",
         "assert not water(True, True, True)\nassert water(False, True, False)",
         "assert not water(False, False, False)\nassert water(False, False, True)"),
    case("utf8-chunk-stream", "edge-coverage",
         "Decode consecutive pieces of one UTF-8 message; a multibyte character can straddle two pieces.",
         """
         def join_text(chunks):
             return ''.join(chunk.decode('utf-8', errors='replace') for chunk in chunks)
         """, "return ''.join(chunk.decode('utf-8', errors='replace') for chunk in chunks)",
         "return b''.join(chunks).decode('utf-8', errors='replace')",
         "return ''.join(chunk.decode('utf-8', errors='ignore') for chunk in chunks)",
         "assert join_text(iter([b'A\\xc3', b'\\xa9B'])) == 'A\\u00e9B'",
         "assert join_text([b'a', b'b']) == 'ab'\nassert join_text([]) == ''"),
    case("partial-load-transition", "state-transition",
         "If a load is larger than the pending amount, carry the remainder to the next load instead of clearing it.",
         """
         class Loader:
             def __init__(self):
                 self.pending = 0

             def add(self, amount, batch):
                 self.pending += amount
                 loads = self.pending // batch
                 if loads:
                     self.pending = 0
                 return loads
         """, "self.pending = 0\n        return loads",
         "self.pending %= batch\n        return loads", "self.pending -= batch\n        return loads",
         "loader = Loader()\nassert loader.add(11, 5) == 2\nassert loader.add(4, 5) == 1",
         "loader = Loader()\nassert loader.add(2, 5) == 0\nassert loader.add(3, 5) == 1"),
    case("paragraph-ordinal", "rendered-output",
         "Number nonempty paragraphs consecutively. Blank paragraphs shouldn't advance the ordinal.",
         "def outline(parts):\n    return [f'{i}. {p}' for i, p in enumerate(parts, 1) if p.strip()]",
         "return [f'{i}. {p}' for i, p in enumerate(parts, 1) if p.strip()]",
         "return [f'{i}. {p}' for i, p in enumerate((p for p in parts if p.strip()), 1)]",
         "return [f'{i}. {p}' for i, p in enumerate(filter(None, parts), 1)]",
         "assert outline(['Opening', ' ', '', 'Closing']) == ['1. Opening', '2. Closing']",
         "assert outline([]) == []\nassert outline(['  item']) == ['1.   item']"),
    case("iso-week-owner", "shared-owner",
         "Label the report with ISO week-year as well as week number; early January can belong to the preceding week-year.",
         "def week_id(day):\n    return f'{day.year}-W{day.isocalendar().week:02d}'",
         "return f'{day.year}-W{day.isocalendar().week:02d}'",
         "year, week, _ = day.isocalendar()\n    return f'{year}-W{week:02d}'",
         "return f'{day.year - (day.month == 1)}-W{day.isocalendar().week:02d}'",
         "from datetime import date\nimport view\nassert view.title(date(2021, 1, 1)) == 'Report 2020-W53'\n"
         "assert view.title(date(2021, 1, 11)) == 'Report 2021-W02'",
         "from datetime import date\nimport view\nassert view.title(date(2021, 7, 5)) == 'Report 2021-W27'",
         "from contract import week_id\n\ndef title(day):\n    return 'Report ' + week_id(day)"),
    case("drawing-tile-snapping", "edge-coverage",
         "A drawing extends into negative coordinates; return the index of the tile containing each coordinate.",
         "def tile(x, size):\n    return int(x / size)",
         "return int(x / size)", "return x // size", "return int(x / size) - int(x < 0)",
         "assert tile(-1, 5) == -1\nassert tile(-10, 5) == -2",
         "assert tile(10, 5) == 2\nassert tile(0, 5) == 0"),
    case("rotation-composed-index", "parallel-paths",
         "A ring should support offsets beyond a full turn in either direction when reading or updating a marker.",
         """
         class Ring:
             def __init__(self, markers):
                 self.markers = list(markers)

             def _slot(self, start, offset):
                 slot = start + offset
                 return slot - len(self.markers) if slot >= len(self.markers) else slot

             def get(self, start, offset):
                 return self.markers[self._slot(start, offset)] if 0 <= self._slot(start, offset) < len(self.markers) else None

             def put(self, start, offset, marker):
                 if 0 <= self._slot(start, offset) < len(self.markers):
                     self.markers[self._slot(start, offset)] = marker
         """, "return slot - len(self.markers) if slot >= len(self.markers) else slot",
         "return slot % len(self.markers) if self.markers else slot",
         "return abs(slot) % len(self.markers) if self.markers else slot",
         "r = Ring('abc')\nassert r.get(1, 8) == 'a'\nr.put(0, -4, 'x')\nassert r.get(0, 2) == 'x'",
         "assert Ring('abc').get(1, 2) == 'a'\nassert Ring([]).get(0, 0) is None"),
)
