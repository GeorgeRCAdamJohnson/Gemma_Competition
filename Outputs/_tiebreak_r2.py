src = open(r"Outputs\_tiebreak_files.py", encoding="utf-8").read().split("n = len(cases)")[0]
ns = {}; exec(src, ns); cases = ns["cases"]
ch = [c for c in cases if c["r2_diff"]]
print(f"R2 (fewest files) changes {len(ch)} of {len(cases)} tie-break picks")
print(f"  gold-touch: current {sum(c['gold_pick'] for c in ch)} -> R2 {sum(c['gold_r2'] for c in ch)}; exact-gold {sum(c['exact_pick'] for c in ch)} -> {sum(c['exact_r2'] for c in ch)}")
print(f"  current pick solved in {sum(c['ok'] for c in ch)} of the changed cases (at risk); of those, R2 pick touches gold in {sum(c['ok'] and c['gold_r2'] for c in ch)}")
lose = [c for c in ch if c["gold_pick"] and not c["gold_r2"]]; gain = [c for c in ch if not c["gold_pick"] and c["gold_r2"]]
print(f"  gold -> non-gold: {len(lose)} (solved now {sum(c['ok'] for c in lose)}); non-gold -> gold: {len(gain)} (solved now {sum(c['ok'] for c in gain)})")
p_g, p_n = 87 / 238, 17 / 134
print(f"  expected solve change ~ {len(gain) * (p_g - p_n) - len(lose) * (p_g - p_n):+.1f} over {len(cases)} tie-breaks "
      f"(using the gold / non-gold pick solve rates)")
