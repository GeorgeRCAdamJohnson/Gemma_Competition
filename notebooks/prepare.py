"""Prepare private Kaggle and user-run Colab notebooks locally; no cloud actions."""
import argparse
import json
from pathlib import Path
import re
import textwrap

from kaggle_pkg.run_experiment import digest, preflight
from train.build_colab_evidence_to_edit_notebook import build as build_colab


HERE = Path(__file__).resolve().parent
KAGGLE_TEMPLATE = HERE / "kaggle-seed39"
ARM_SETTING = "RUN_REGISTERED_EVALUATION = False"
COLAB_TEMPLATE_TAG = "template-colab-seed-pilot"
COLAB_INTRO = """# Colab seed pilot template

Default `inspect` prints the frozen profile and performs no runtime work.
Prepare a fresh notebook and run tag with `python -m notebooks.prepare colab`
before launching. See `docs/COLAB_BEST_PRACTICES.md` in the repository.
"""


def title_slug(title):
    if not re.fullmatch(r"[A-Za-z0-9 -]{5,50}", title) or not title[0].isalnum():
        raise ValueError("Use a 5 to 50 character Kaggle title: ASCII letters, digits, spaces, hyphens")
    return re.sub(r"[ -]+", "-", title.lower()).strip("-")


def write_kaggle(destination, notebook, metadata, registration):
    notebook_bytes = json.dumps(notebook, indent=1).encode("utf-8")
    registration["notebook_sha256"] = digest(notebook_bytes)
    destination.mkdir(parents=True, exist_ok=False)
    (destination / metadata["code_file"]).write_bytes(notebook_bytes)
    for name, value in (("kernel-metadata.json", metadata), ("registration.json", registration)):
        (destination / name).write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
    preflight(destination)


def freeze_seed_template(source, destination):
    metadata, registration = preflight(source)
    if (registration["slug"] != "comfyops/e4b-evidence-to-edit-seed39"
            or registration["rounds"] != 1 or registration["max_model_len"] != 32768
            or registration["task_content"] != "mounted" or len(registration["task_ids"]) != 39
            or metadata["enable_internet"] is not False):
        raise ValueError("Expected the original frozen one-pass Seed39 evaluation")
    notebook = json.loads((source / metadata["code_file"]).read_bytes())
    registration["parent_slug"] = registration["slug"]
    registration["parent_notebook_sha256"] = registration["notebook_sha256"]
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            cell["source"] = ("if RUN_REGISTERED_EVALUATION:\n"
                              + textwrap.indent("".join(cell["source"]), "    ")).splitlines(keepends=True)
    notebook["cells"][0]["source"] += [
        "\nTemplate defaults to inspect-only. Generate a fresh registered runnable package "
        "with `python -m notebooks.prepare kaggle`. See `docs/KAGGLE_BEST_PRACTICES.md`.\n",
    ]
    notebook["cells"].insert(1, {
        "cell_type": "code", "id": "run-mode", "execution_count": None,
        "metadata": {}, "outputs": [],
        "source": [ARM_SETTING + "\n", "if not RUN_REGISTERED_EVALUATION:\n",
                   "    print('INSPECT: Seed39 one-pass, 32K, fixer adapter/base verifier, four L4s. "
                   "No work started.')\n"],
    })
    title = "E4B Seed39 Notebook Template"
    slug = "comfyops/" + title_slug(title)
    metadata.update(id=slug, title=title, code_file="kaggle-seed39.ipynb")
    registration.update(slug=slug, inspect_only=True)
    write_kaggle(destination, notebook, metadata, registration)


def prepare_kaggle(destination, title):
    metadata, registration = preflight(KAGGLE_TEMPLATE)
    notebook = json.loads((KAGGLE_TEMPLATE / metadata["code_file"]).read_bytes())
    slug = metadata["id"].partition("/")[0] + "/" + title_slug(title)
    if slug in (registration["slug"], registration["parent_slug"]):
        raise ValueError("Use a fresh title, not the template or original run title")
    setting = notebook["cells"][1]["source"]
    if registration.get("inspect_only") is not True or setting[0].strip() != ARM_SETTING:
        raise ValueError("Expected the inspect-only template")
    setting[0] = "RUN_REGISTERED_EVALUATION = True\n"
    notebook["cells"][0]["source"][-1] = "\nPrepared for registered execution, not leaderboard submission.\n"
    metadata.update(id=slug, title=title)
    registration.update(slug=slug, inspect_only=False)
    write_kaggle(destination, notebook, metadata, registration)


def prepare_colab(destination, wheelhouse, tag, *, template=False):
    if template != (tag == COLAB_TEMPLATE_TAG):
        raise ValueError("Use a fresh run tag for a prepared Colab notebook")
    document = build_colab(wheelhouse, run_tag=tag)
    if template:
        document["cells"][0]["source"][:0] = COLAB_INTRO.splitlines(keepends=True)
    document["cells"][1]["source"][0] = 'MODE = "inspect"\n'
    run = document["cells"][-1]
    run["source"] = (
        'if MODE == "inspect":\n'
        '    print("INSPECT: one L4, three pilot updates; no work started.", REGISTRATION["run_tag"])\n'
        f'elif MODE == "pilot" and REGISTRATION["run_tag"] == {COLAB_TEMPLATE_TAG!r}:\n'
        '    raise ValueError("Prepare a fresh Colab notebook before launching a pilot.")\n'
        'else:\n' + textwrap.indent("".join(run["source"]), "    ")
    ).splitlines(keepends=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(document, stream, indent=1)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="platform", required=True)
    kaggle = commands.add_parser("kaggle", help="Prepare a registered exact Seed39 replication")
    kaggle.add_argument("--title", required=True)
    colab = commands.add_parser("colab", help="Prepare a fresh Colab seed pilot")
    colab.add_argument("--wheelhouse", required=True, type=Path)
    colab.add_argument("--tag", required=True)
    for command in (kaggle, colab):
        command.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.platform == "kaggle":
        prepare_kaggle(args.out, args.title)
    else:
        prepare_colab(args.out, args.wheelhouse, args.tag)
    print(f"Prepared {args.out}; no cloud actions performed.")


if __name__ == "__main__":
    main()
