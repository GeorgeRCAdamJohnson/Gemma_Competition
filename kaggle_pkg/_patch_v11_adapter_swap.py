"""Add --adapter-dir / --dataset / --name to _build_e4b_v11_lora_ab.py: serve a different fixer adapter (e.g. multiflaw
epoch 2 or 4) under the name repair_decisions_v1, as _build_e4b_multiflaw_eval.py does (dataset folder + the two file
hashes swapped in the frozen staging cell; vLLM serving rank read from adapter_config.json by the runner)."""
from pathlib import Path

p = Path("kaggle_pkg/_build_e4b_v11_lora_ab.py")
s = p.read_text(encoding="utf-8")
pairs = [
    ("def build(*, rounds, tag, output_root=ROOT / \"Outputs\"):\n    title = f\"E4B V11 Lora AB R{rounds} {tag}\"",
     "def build(*, rounds, tag, adapter_dir=None, dataset=None, name=None, output_root=ROOT / \"Outputs\"):\n"
     "    title = f\"E4B V11 {name} AB R{rounds} {tag}\" if name else f\"E4B V11 Lora AB R{rounds} {tag}\""),
    ("    stage = replace_once(stage, encoded, base64.b64encode(bundle).decode()).replace(parent[\"bundle_sha256\"], bundle_hash)\n",
     "    stage = replace_once(stage, encoded, base64.b64encode(bundle).decode()).replace(parent[\"bundle_sha256\"], bundle_hash)\n"
     "    swap = None\n"
     "    if adapter_dir:\n"
     "        from pathlib import Path as _P\n"
     "        ad = _P(adapter_dir)\n"
     "        msha = hashlib.sha256((ad / \"adapter_model.safetensors\").read_bytes()).hexdigest()\n"
     "        csha = hashlib.sha256((ad / \"adapter_config.json\").read_bytes()).hexdigest()\n"
     "        OLD_DS, OLD_M, OLD_C = (\"e4b-repair-decisions-v1-pilot\",\n"
     "                                \"9f6b42913234eb5b9ff27a9c686bb68348c29403ca0ba9c761c8d6538827cc85\",\n"
     "                                \"a0d3ea9560655956305345562eeb7985a49f3622eff8e3539bf665343baa53cf\")\n"
     "        stage = replace_once(stage, f'p.parent.name == \"{OLD_DS}\"', f'p.parent.name == \"{dataset.split(\"/\")[1]}\"')\n"
     "        if stage.count(OLD_M) != 3:\n"
     "            raise ValueError(\"Unexpected adapter hash layout in frozen input\")\n"
     "        stage = stage.replace(OLD_M, msha)\n"
     "        stage = replace_once(stage, OLD_C, csha)\n"
     "        metadata[\"dataset_sources\"] = [d for d in metadata[\"dataset_sources\"] if not d.endswith(OLD_DS)] + [dataset]\n"
     "        swap = dict(adapter_dir=str(ad), dataset=dataset, adapter_sha256=msha, adapter_config_sha256=csha, name=name)\n"),
    ("search_rule_text=RULE, sandbox_root=\"/tmp\",", "search_rule_text=RULE, sandbox_root=\"/tmp\", adapter_swap=swap,"),
    ("    parser.add_argument(\"--tag\", required=True)\n    a = parser.parse_args()\n    print(build(rounds=a.rounds, tag=a.tag))",
     "    parser.add_argument(\"--tag\", required=True)\n    parser.add_argument(\"--adapter-dir\")\n    parser.add_argument(\"--dataset\")\n"
     "    parser.add_argument(\"--name\")\n    a = parser.parse_args()\n"
     "    print(build(rounds=a.rounds, tag=a.tag, adapter_dir=a.adapter_dir, dataset=a.dataset, name=a.name))"),
]
for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"anchor count {s.count(old)}: {old[:70]!r}")
    s = s.replace(old, new, 1)
compile(s, str(p), "exec")
p.write_text(s, encoding="utf-8")
print("ok")
