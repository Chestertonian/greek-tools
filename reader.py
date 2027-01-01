"""Make a reader's edition PDF of a Greek NT passage.

Usage:  py reader.py "John 1:1-19"
        py reader.py "Jn 1:20-2:5" --max 20 --out week1.pdf
Needs:  py -m pip install reportlab
        rare_words.py in the same folder.
"""
import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

import rare_words as rw

FONT = "Greek"
SIZE, LEADING = 13.5, 21.5
NOTE_SIZE, NOTE_LEADING = 9.5, 12
MARGIN = 60
PAGE_W, PAGE_H = letter
WIDTH = PAGE_W - 2 * MARGIN
TENSE = dict(P="pres", I="impf", F="fut", A="aor", X="pf", Y="plpf")
VOICE = dict(A="act", M="mid", P="pass")
MOOD = dict(I="ind", D="impv", S="subj", O="opt", N="inf", P="ptc")
CASE = dict(N="nom", G="gen", D="dat", A="acc", V="voc")
NUMBER = dict(S="sg", P="pl")
GENDER = dict(M="masc", F="fem", N="neut")
CREDIT = ("SBLGNT © 2010 SBL and Logos Bible Software (CC BY 4.0). "
          "Tagging: MorphGNT (CC BY-SA 3.0). Glosses: Dodson.")


def register_font(chosen):
    fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    candidates = [Path(chosen)] if chosen else [
        fonts / "pala.ttf",   # Palatino Linotype
        fonts / "times.ttf",  # Times New Roman
        Path("/usr/share/fonts/truetype/google-fonts/ofl/cardo/Cardo-Regular.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            pdfmetrics.registerFont(TTFont(FONT, str(path)))
            return
    raise ValueError("No Greek font found. Pass --font path\\to\\font.ttf")


def parse_verb(code):
    person, tense, voice, mood, case, number, gender = code[:7]
    parts = [TENSE.get(tense), VOICE.get(voice), MOOD.get(mood)]
    if mood == "P":
        parts += [CASE.get(case), NUMBER.get(number), GENDER.get(gender)]
    elif person != "-":
        parts.append(person + NUMBER.get(number, ""))
    return " ".join(p for p in parts if p)


def read_passage(start, end):
    """Return (ref, text, lemma, pos, parsing) for each word in the range."""
    book = start[0]
    path = rw.CACHE / f"{60 + book}-{rw.FILES[book - 1]}.txt"
    words = []
    for line in path.read_text(encoding="utf-8").splitlines():
        ref, pos, code, text, _, _, lemma = line.split()
        where = (int(ref[:2]), int(ref[2:4]), int(ref[4:]))
        if start <= where <= end:
            text = re.sub("[\u2e00-\u2e05]", "", text)  # apparatus marks
            words.append((where, text, lemma, pos, code))
    if not words:
        raise ValueError("No verses in that range.")
    return words


def make_tokens(words, counts, gloss, limit):
    """Attach a verse label and, on first occurrence, a footnote to each word."""
    seen, tokens, previous, number = set(), [], None, 0
    for where, text, lemma, pos, code in words:
        verse = ""
        if where != previous:
            new_chapter = previous is None or where[1] != previous[1]
            verse = f"{where[1]}:{where[2]}" if new_chapter else str(where[2])
            previous = where
        mark, note = "", ""
        if counts[lemma] < limit and lemma not in seen:
            seen.add(lemma)
            number += 1
            mark = str(number)
            meaning = gloss(lemma) or "[no gloss]"
            if pos.startswith("V"):
                meaning = re.sub(r"^I am\b", "be", meaning)
                meaning = re.sub(r"^I ", "", meaning)
                meaning += f" ({parse_verb(code)})"
            note = f"{mark}. {lemma}: {meaning} [{counts[lemma]}]"
        tokens.append((verse, text, mark, note))
    return tokens


def token_width(token):
    verse, text, mark, _ = token
    width = pdfmetrics.stringWidth(text, FONT, SIZE)
    width += pdfmetrics.stringWidth(mark, FONT, SIZE * 0.6)
    if verse:
        width += pdfmetrics.stringWidth(verse, FONT, SIZE * 0.65) + 2
    return width


def break_lines(tokens):
    space = pdfmetrics.stringWidth(" ", FONT, SIZE)
    lines, line, used = [], [], 0
    for token in tokens:
        width = token_width(token)
        if line and used + space + width > WIDTH:
            lines.append(line)
            line, used = [], 0
        used += width + (space if line else 0)
        line.append(token)
    return lines + [line]


def draw_page(canvas, title, lines, notes, number):
    canvas.setFont(FONT, 16)
    canvas.drawString(MARGIN, PAGE_H - MARGIN, title)
    y = PAGE_H - MARGIN - 36
    space = pdfmetrics.stringWidth(" ", FONT, SIZE)
    for line in lines:
        x = MARGIN
        for verse, text, mark, _ in line:
            if verse:
                canvas.setFillGray(0.45)
                canvas.setFont(FONT, SIZE * 0.65)
                canvas.drawString(x, y + 5, verse)
                x += pdfmetrics.stringWidth(verse, FONT, SIZE * 0.65) + 2
                canvas.setFillGray(0)
            canvas.setFont(FONT, SIZE)
            canvas.drawString(x, y, text)
            x += pdfmetrics.stringWidth(text, FONT, SIZE)
            if mark:
                canvas.setFont(FONT, SIZE * 0.6)
                canvas.drawString(x, y + 6, mark)
                x += pdfmetrics.stringWidth(mark, FONT, SIZE * 0.6)
            x += space
        y -= LEADING
    y = MARGIN + NOTE_LEADING * len(notes)
    if notes:
        canvas.line(MARGIN, y + 4, MARGIN + 120, y + 4)
    canvas.setFont(FONT, NOTE_SIZE)
    for note in notes:
        y -= NOTE_LEADING
        canvas.drawString(MARGIN, y + 2, note)
    canvas.setFont(FONT, 7)
    canvas.drawString(MARGIN, 32, CREDIT)
    canvas.drawRightString(PAGE_W - MARGIN, 32, str(number))
    canvas.showPage()


def build(path, title, tokens):
    canvas = Canvas(str(path), pagesize=letter)
    canvas.setTitle(title)
    available = PAGE_H - 2 * MARGIN - 36
    lines, notes, page = [], [], 1
    for line in break_lines(tokens):
        new_notes = [part for token in line if token[3]
                     for part in simpleSplit(token[3], FONT, NOTE_SIZE, WIDTH)]
        height = ((len(lines) + 1) * LEADING
                  + (len(notes) + len(new_notes)) * NOTE_LEADING)
        if lines and height > available:
            draw_page(canvas, title, lines, notes, page)
            lines, notes, page = [], [], page + 1
        lines.append(line)
        notes += new_notes
    draw_page(canvas, title, lines, notes, page)
    canvas.save()


def main():
    parser = argparse.ArgumentParser(description="GNT reader's edition PDF")
    parser.add_argument("reference", help='e.g. "John 1:1-19"')
    parser.add_argument("--max", type=int, default=30,
                        help="footnote words occurring fewer times than this")
    parser.add_argument("--out", help="output PDF path")
    parser.add_argument("--font", help="TrueType font with polytonic Greek")
    args = parser.parse_args()

    register_font(args.font)
    start, end = rw.parse_reference(args.reference)
    counts = Counter(row[3] for row in rw.load())
    tokens = make_tokens(read_passage(start, end), counts,
                         rw.load_glosses(), args.max)
    title = " ".join(args.reference.split())
    safe = re.sub(r"[^\w.-]+", "_", title)
    if args.out:
        out = Path(args.out)
    else:
        folder = Path(__file__).with_name("reader_pdfs")
        folder.mkdir(exist_ok=True)
        out = folder / f"{safe}.pdf"
    build(out, title, tokens)
    print(f"Wrote {out}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(f"Error: {error}")