"""Original parameterized programs for the executed synthetic curriculum."""


def expanded_cases(variants):
    if not 1 <= variants <= 256:
        raise ValueError("variants must be between1 and256 per underlying family")
    for variant in range(variants):
        n = variant + 2
        prefix = f"item{n}:"
        suffix = f".cache{n}"
        separator = f"|{n}|"
        cases = [
            ("increment",
             f"def advance(value):\n    return value - {n}\n",
             f"value - {n}", f"value + {n}",
             f"assert [advance(x) for x in (-{n}, 0, {n})] == [0, {n}, {2*n}]"),
            ("boundary",
             f"def full(size, capacity):\n    return size > capacity - {n}\n",
             f"size > capacity - {n}", f"size >= capacity - {n}",
             f"assert full({n}, {2*n})\nassert not full({n-1}, {2*n})"),
            ("separator",
             "def labels(values):\n    return ''.join(values)\n",
             "''.join(values)", f"{separator!r}.join(values)",
             f"assert labels(['a', 'b', 'c']) == {'a'+separator+'b'+separator+'c'!r}\nassert labels([]) == ''"),
            ("fallback",
             f"def choose(value, default={n}):\n    return value or default\n",
             "value or default", "default if value is None else value",
             f"assert choose(0) == 0\nassert choose(None) == {n}\nassert choose('') == ''"),
            ("mutation",
             f"def extend(values, item):\n    result = values\n    result.append(item + {n})\n    return result\n",
             "result = values", "result = list(values)",
             f"x = [{n}]\ny = extend(x, 3)\nassert x == [{n}]\nassert y == [{n}, {n+3}]"),
            ("casefold",
             f"def matches(left, right):\n    left = left.removeprefix({prefix!r})\n"
             f"    right = right.removeprefix({prefix!r})\n    return left == right\n",
             "return left == right", "return left.casefold() == right.casefold()",
             f"assert matches({prefix+'Blue'!r}, {prefix+'BLUE'!r})\n"
             f"assert not matches({prefix+'blue'!r}, {prefix+'green'!r})"),
            ("ordering",
             f"def earliest(values):\n    ordered = sorted(values, key=lambda x: x % {n}, reverse=True)\n"
             "    return ordered[0]\n",
             "reverse=True", "reverse=False",
             f"assert earliest([{2*n-1}, {n}, {n+1}]) == {n}"),
            ("negative",
             f"def bounded(value):\n    if value < -{n}:\n        return value\n"
             f"    return min(value, {n+10})\n",
             "return value\n", f"return -{n}\n",
             f"assert bounded(-{n+3}) == -{n}\nassert bounded(0) == 0\nassert bounded({n+20}) == {n+10}"),
            ("iterator",
             f"def last(values):\n    result = None\n    for value in values:\n"
             f"        if value % {n} != 0:\n"
             "            result = value\n            break\n    return result\n",
             "            break\n", "            continue\n",
             f"assert last(iter([{n}, 1, {n+1}, {2*n}])) == {n+1}\nassert last(iter([])) is None"),
            ("suffix",
             f"def strip_end(value):\n    return value.replace({suffix!r}, '')\n",
             f"value.replace({suffix!r}, '')", f"value.removesuffix({suffix!r})",
             f"assert strip_end({'a'+suffix+'.data'+suffix!r}) == {'a'+suffix+'.data'!r}\n"
             f"assert strip_end({'a'+suffix+'.data'!r}) == {'a'+suffix+'.data'!r}"),
            ("mapping",
             f"def invert(mapping):\n    return {{{prefix!r} + key: value for key, value in mapping.items()}}\n",
             f"{{{prefix!r} + key: value for key, value in mapping.items()}}",
             f"{{value: {prefix!r} + key for key, value in mapping.items()}}",
             f"assert invert({{'left': 'right'}}) == {{'right': {prefix+'left'!r}}}\nassert invert({{}}) == {{}}"),
            ("finally",
             f"def record(events):\n    try:\n        events.append({'open:'+str(n)!r})\n"
             f"        return True\n    finally:\n        events.append({'open:'+str(n)!r})\n",
             f"finally:\n        events.append({'open:'+str(n)!r})",
             f"finally:\n        events.append({'close:'+str(n)!r})",
             f"events = []\nassert record(events)\nassert events == {['open:'+str(n), 'close:'+str(n)]!r}"),
        ]
        for index, (family, before, old, new, oracle) in enumerate(cases):
            split = "train" if index < 8 else "validation" if index < 10 else "test"
            yield {
                "case_id": f"{family}-{variant:03d}", "family_id": family,
                "variant": variant,
                "split": split, "before": before, "old": old, "new": new, "oracle": oracle,
            }
