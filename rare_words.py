"""List words in a Greek NT passage that occur fewer than N times in the GNT.

Usage:  py rare_words.py "John 1:1-19"
        py rare_words.py --file passage.txt
        py rare_words.py                  (paste text, then Ctrl+Z, Enter)
Data: MorphGNT SBLGNT (CC BY-SA 3.0) and the Dodson lexicon (public domain),
downloaded on first run. To add or replace a gloss, put lines of the form
lemma<TAB>gloss in glosses.tsv next to this script.
"""
import argparse
import csv
import re
import shutil
import sys
import textwrap
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

URL = "https://raw.githubusercontent.com/morphgnt/sblgnt/master/{}-morphgnt.txt"
CACHE = Path(__file__).with_name("morphgnt")
DODSON_URL = ("https://raw.githubusercontent.com/biblicalhumanities/"
              "Dodson-Greek-Lexicon/master/dodson.csv")
OVERRIDES = Path(__file__).with_name("glosses.tsv")
BETA_LETTERS = dict(zip("abgdezhqiklmncoprstufxyw", "αβγδεζηθικλμνξοπρστυφχψω"))
BETA_MARKS = {")": "\u0313", "(": "\u0314", "/": "\u0301", "\\": "\u0300",
              "=": "\u0342", "|": "\u0345", "+": "\u0308"}
# Book abbreviations in canonical order; files are numbered from 61.
FILES = ("Mt Mk Lk Jn Ac Ro 1Co 2Co Ga Eph Php Col 1Th 2Th 1Ti 2Ti Tit Phm "
         "Heb Jas 1Pe 2Pe 1Jn 2Jn 3Jn Jud Re").split()
NAMES = ("matthew mark luke john acts romans 1corinthians 2corinthians galatians "
         "ephesians philippians colossians 1thessalonians 2thessalonians 1timothy "
         "2timothy titus philemon hebrews james 1peter 2peter 1john 2john 3john "
         "jude revelation").split()
APOSTROPHES = str.maketrans({c: "’" for c in "'ʼ᾽᾿"})


def fetch(url, path):
    if path.exists():
        return
    print(f"Downloading {path.name}...", file=sys.stderr)
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read()
    temp = path.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def load():
    CACHE.mkdir(exist_ok=True)
    rows = []
    for number, abbr in enumerate(FILES, start=61):
        stem = f"{number}-{abbr}"
        path = CACHE / f"{stem}.txt"
        fetch(URL.format(stem), path)
        for line in path.read_text(encoding="utf-8").splitlines():
            ref, _, _, _, word, norm, lemma = line.split()
            book, chapter, verse = int(ref[:2]), int(ref[2:4]), int(ref[4:])
            rows.append(((book, chapter, verse), word, norm, lemma))
    return rows


def key(word, strip_accents=False):
    word = unicodedata.normalize("NFD", word.translate(APOSTROPHES)).casefold()
    if strip_accents:
        word = "".join(c for c in word if not unicodedata.combining(c))
    else:
        word = word.replace("\u0300", "\u0301")  # grave -> acute
    return unicodedata.normalize("NFC", word)


def from_beta(text):
    """Convert a Beta Code headword such as "*)abraa/m, o(" to Unicode."""
    out, pending, capital = [], "", False
    for ch in text.split(",")[0].strip().lower():
        if ch == "*":
            capital = True
        elif ch in BETA_LETTERS:
            letter = BETA_LETTERS[ch]
            out.append((letter.upper() if capital else letter) + pending)
            pending, capital = "", False
        elif ch in BETA_MARKS:
            if capital:  # marks precede capital letters in Beta Code
                pending += BETA_MARKS[ch]
            else:
                out.append(BETA_MARKS[ch])
        else:
            out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def load_glosses():
    path = CACHE / "dodson.csv"
    fetch(DODSON_URL, path)
    exact, loose = {}, defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in list(csv.reader(handle, delimiter="\t"))[1:]:
            head, gloss = from_beta(row[2]), row[3]
            exact.setdefault(key(head), gloss)
            loose[key(head, True)].add(gloss)
    overrides = {}
    if OVERRIDES.exists():
        for line in OVERRIDES.read_text(encoding="utf-8-sig").splitlines():
            lemma, tab, gloss = line.partition("\t")
            if tab:
                overrides[key(lemma.strip())] = gloss.strip()

    def lookup(lemma):
        k = key(lemma)
        if k in overrides:
            return overrides[k]
        if k in exact:
            return exact[k]
        # Ignore accents only when that yields a single candidate.
        candidates = loose.get(key(lemma, True), set())
        return next(iter(candidates)) if len(candidates) == 1 else ""

    return lookup


def parse_reference(text):
    m = re.fullmatch(r"\s*([1-3]?\s*[A-Za-z]+)\.?\s+(\d+):(\d+)"
                     r"(?:\s*[-–]\s*(?:(\d+):)?(\d+))?\s*", text)
    if not m:
        raise ValueError(f"Can't parse reference: {text!r}")
    name = m[1].replace(" ", "").casefold()
    hits = [i for i, (full, abbr) in enumerate(zip(NAMES, FILES), start=1)
            if name in (full, abbr.casefold())]
    if not hits:
        hits = [i for i, full in enumerate(NAMES, start=1) if full.startswith(name)]
    if len(hits) != 1:
        raise ValueError(f"Unknown or ambiguous book: {m[1]!r}")
    book, ch, vs = hits[0], int(m[2]), int(m[3])
    end = (book, int(m[4] or ch), int(m[5] or vs))
    return (book, ch, vs), end


def lemmas_from_text(text, rows):
    # For each spelling, count how often it belongs to each lemma.
    exact, loose = defaultdict(Counter), defaultdict(Counter)
    for _, word, norm, lemma in rows:
        for k in {key(word), key(norm)}:
            exact[k][lemma] += 1
        for k in {key(word, True), key(norm, True)}:
            loose[k][lemma] += 1
    found, unknown = [], []
    text = unicodedata.normalize("NFC", text.translate(APOSTROPHES))
    # Runs of Greek letters/combining marks, plus a trailing elision mark.
    for token in re.findall(r"[\u0300-\u036f\u0370-\u03ff\u1f00-\u1fff’]+", text):
        if not any(c.isalpha() for c in token):
            continue
        matches = exact.get(key(token)) or loose.get(key(token, True))
        if matches:
            # Homographs resolve to the usual reading of that spelling.
            found.append((matches.most_common(1)[0][0], token))
        else:
            unknown.append(token)
    return found, unknown


def format_table(table):
    """Aligned columns for the terminal, with long glosses wrapped."""
    header = ("Lemma", "Count", "In passage", "Gloss")
    widths = [max(len(row[i]) for row in [header, *table]) for i in range(3)]
    indent = sum(widths) + 6
    room = max(shutil.get_terminal_size().columns - indent - 1, 20)
    lines = []
    for row in [header, tuple("-" * w for w in widths) + ("-" * 5,), *table]:
        lemma, count, form, gloss = row
        parts = textwrap.wrap(gloss, room) or [""]
        lines.append(f"{lemma:<{widths[0]}}  {count:>{widths[1]}}  "
                     f"{form:<{widths[2]}}  {parts[0]}".rstrip())
        lines.extend(" " * indent + part for part in parts[1:])
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Rare words in a GNT passage")
    parser.add_argument("reference", nargs="?", help='e.g. "John 1:1-19"')
    parser.add_argument("--file", help="UTF-8 file containing Greek text")
    parser.add_argument("--max", type=int, default=30, help="show counts below this")
    parser.add_argument("--out", help="write results to this file")
    args = parser.parse_args()

    rows = load()
    counts = Counter(row[3] for row in rows)
    unknown = []
    if args.reference:
        start, end = parse_reference(args.reference)
        found = [(lemma, word) for ref, word, _, lemma in rows
                 if start <= ref <= end]
        if not found:
            raise ValueError("No verses in that range.")
    else:
        if args.file:
            text = Path(args.file).read_text(encoding="utf-8-sig")
        else:
            print("Paste Greek text, then Ctrl+Z and Enter:", file=sys.stderr)
            sys.stdin.reconfigure(encoding="utf-8")
            text = sys.stdin.read()
        found, unknown = lemmas_from_text(text, rows)
        if not found and not unknown:
            raise ValueError("No Greek words found.")

    gloss = load_glosses()
    seen, table = set(), []
    for lemma, form in found:
        if counts[lemma] < args.max and lemma not in seen:
            seen.add(lemma)
            table.append((lemma, str(counts[lemma]), form.strip('.,;·'), gloss(lemma)))
    footer = ""
    if unknown:
        footer = "\n\nNot matched: " + ", ".join(dict.fromkeys(unknown))
    if args.out:
        # Files stay tab-separated so they open cleanly in a spreadsheet.
        header = ("lemma", "count", "form in passage", "gloss")
        result = "\n".join("\t".join(row) for row in [header, *table])
        Path(args.out).write_text(result + footer + "\n", encoding="utf-8-sig")
    else:
        print(format_table(table) + footer)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(f"Error: {error}")