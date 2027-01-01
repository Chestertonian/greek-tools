"""Fill glosses.tsv for lemmas that the Dodson spelling match misses.

Usage:  py make_glosses.py
Needs:  rare_words.py in the same folder.
Existing lines in glosses.tsv are left unchanged; new ones are appended.
Source: MorphGNT morphological-lexicon.
"""
import sys
from collections import Counter

import rare_words as rw

URL = ("https://raw.githubusercontent.com/morphgnt/"
       "morphological-lexicon/master/lexemes.yaml")


def unquote(value):
    """Strip YAML quoting from a single-line scalar."""
    if len(value) > 1 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) > 1 and value[0] == value[-1] == '"':
        return value[1:-1].replace('\\"', '"')
    return value


def read_glosses(path):
    """Read just the lemma and gloss fields of lexemes.yaml."""
    glosses, lemma = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line[0].isspace() and line.endswith(":"):
            lemma = unquote(line[:-1])
        elif lemma and line.strip().startswith("gloss:"):
            glosses[lemma] = unquote(line.split(":", 1)[1].strip())
    return glosses


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    counts = Counter(row[3] for row in rw.load())
    lookup = rw.load_glosses()  # includes any existing overrides
    path = rw.CACHE / "lexemes.yaml"
    rw.fetch(URL, path)
    lexicon = read_glosses(path)

    added, blank = [], []
    for lemma in sorted(counts):
        if lookup(lemma):
            continue
        gloss = lexicon.get(lemma)
        if gloss:
            added.append(f"{lemma}\t{' '.join(gloss.split())}")
        else:
            blank.append(lemma)

    if added:
        old = (rw.OVERRIDES.read_text(encoding="utf-8-sig")
               if rw.OVERRIDES.exists() else "")
        if old and not old.endswith("\n"):
            old += "\n"
        rw.OVERRIDES.write_text(old + "\n".join(added) + "\n",
                                encoding="utf-8")
    print(f"Added {len(added)} glosses to {rw.OVERRIDES.name}.")
    if blank:
        print("Still missing:", ", ".join(blank))


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(f"Error: {error}")