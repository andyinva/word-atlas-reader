#!/usr/bin/env python3
"""
atlas_report_head.py  -  the Word Atlas report standard, in one place.

THE STANDARD (set by Andrew, 15 December 2026).  Every report file that
Word Atlas writes:

  1. has the word "report" in its file name            runs_report.txt
  2. says at its head which program file wrote it,     Written by: runs_scan.py
     which version of Word Atlas, and the date and     Word Atlas 0.10.118
     time; and explains what the file holds            WHAT THIS REPORT HOLDS
  3. has a glossary of the terms it uses               GLOSSARY
  4. lists examples of how to run it, with switches    HOW TO RUN IT
  5. keeps its head to one screen (32 lines at most);  the full glossary is in
     the head is compact, each part run together       documentation/GLOSSARY.md

A report is a file written to be READ.  A table written to be sorted or
loaded (a .tsv, a .db) is data, not a report, and keeps its plain name.

So that every report says these things the same way, a script does not
write its own head.  It makes a ReportHead and asks it for the lines:

    import atlas_report_head as head

    top = head.ReportHead(
        title="The runs of every book",
        script=__file__,
        holds="For each book, the word families it uses far more than ...",
        terms=["family", "run", "lift", "G2"],          # from TERMS below
        more_terms=[("core", "the shortest stretch ...")],   # this report's own
        examples=[("runs_scan.py", "all 39 books"),
                  ("runs_scan.py --books Rut Jol", "only these books")],
        switches=[("--books CODE ...", "the books to scan"),
                  ("--show N", "runs printed for each book")],
        built_from=["lxx.db (TAHOT Hebrew text)", "families.tsv"])
    path = head.report_path(folder, "runs")             # .../runs_report.txt
    lines = top.lines(path) + the_body_lines

The glossary wording lives in TERMS, so "lift" means the same thing in
every report and is corrected in one place.

To check files against the standard:

    cd ~/projects/word_atlas
    venv/bin/python atlas_report_head.py word_map/*_report.txt
    venv/bin/python atlas_report_head.py --rules        print the standard

This module uses the standard library only, and no Qt.
"""

import argparse
import datetime
import os
import sys
import textwrap

WIDTH = 118                      # the widest line of a head
RULE = "=" * WIDTH

# The four headings every report head carries, in this order
HEADINGS = ("WHAT THIS REPORT HOLDS", "GLOSSARY", "HOW TO RUN IT")

# ---- the shared glossary ------------------------------------------------------
# One wording for each term, used by every report that names it.
TERMS = {
    "family": "Related Strong's numbers counted as one word: ga'al \"redeem\" (H1350) with "
              "ge'ullah \"redemption\" (H1353).  Built by family_check.py and named by its head number.",
    "head": "The number a family is named by: the word the others are counted with.",
    "member": "One Strong's number of a family.",
    "Strong's number": "The number of a Hebrew word in Strong's dictionary, H1 to H8674.",
    "extended number": "A Strong's number with a letter (H3384B), by which STEPBible tells apart two "
                       "words that share one number: yarah \"teach\" from yarah \"shoot\".",
    "content word": "Any word that is not a function word (and, the, to, of, not ...).",
    "name": "The name of a person, place or people.  Names are counted but listed apart.",
    "uses": "How many times a word or family stands in the text named.",
    "expected": "The uses a book would have if it used the family at the rate of the whole Old "
                "Testament: (uses in the Old Testament) x (content words in the book) / (content "
                "words in the Old Testament).",
    "lift": "Uses divided by expected.  A lift of 5 is five times the usual rate.",
    "G2": "How surprising a count is against what chance would give (Dunning's log-likelihood).  "
          "10.8 or more is under 1 chance in 1000; the higher, the surer.",
    "bunching": "Whether the uses come in clusters: near +1 they are bunched together, near 0 they "
                "fall as chance would scatter them, below 0 they are spaced evenly.",
    "run": "A family that one book uses far more than the Old Testament rate: redeem in Ruth.",
    "strong run": "A run with G2 of 10.8 or more and a lift of 3 or more.",
    "core": "Where a run rises: the shortest stretch of the book that holds half of its uses, and "
            "the share of the book that stretch covers.  A small share means one tight place.",
    "window": "How many Hebrew words apart two words may stand and still count as close (10 unless "
              "a switch says otherwise), counted in whole Hebrew words, function words included.",
    "meeting": "One use of a family standing within the window of one use of another.",
    "intersection": "Two families that meet in a book again and again: at least 3 meetings in at "
                    "least 2 verses, and more than chance would give in the book or across the "
                    "Old Testament.  One of the two is a strong run of the book.",
    "chance": "The meetings two families would have if their uses fell at random: (uses of one) x "
              "(uses of the other) x 2 x window / (words in the text).",
    "seen in": "Which test an intersection passed: book (surprising inside the book), OT "
               "(surprising across the Old Testament) or both.",
    "echo": "A rare phrase or word that stands in two or more books and in no more than 6 verses "
            "of the Old Testament, counted by family and in Hebrew word order.",
    "phrase": "2 to 6 content words in a row in one verse, by family.",
    "rare word": "A family, not a name, used in only 2 to 6 verses.",
    "echo link": "Two verses of different books joined by one or more echoes.",
    "shared": "The different families two linked verses share in their echoes.",
    "level": "The rating of a part of the map, 5 (key) to 1 (slight).  Your own mark in "
             "map_marks.tsv wins over the level the program works out.  L5* marks a level that "
             "is your own mark.",
    "crossroads": "A verse's score for how much of the rest of the Old Testament passes through "
                  "it: the pairs of other books that meet in it and its echo links.",
    "switch": "A choice about the word families that can be turned on or off in "
              "family_switches.tsv, to see what it changes.",
    "correction": "A hand-kept line of family_overrides.tsv that cuts a word from a family or "
                  "joins it to one.  A correction wins over what the dictionary says.",
    "chain": "The steps from a word up to the head of its family, each a derivation that Strong's "
             "dictionary gives.",
    "apart": "The number of Hebrew words between two words (1 = side by side).",
    "TAHOT": "STEPBible's Hebrew Old Testament with Strong's numbers, the text all counts are made on.",
}


def report_path(folder, stem, ext=".txt"):
    """The standard path of a report: the stem with _report added unless 'report' is already in it."""
    name = stem if "report" in stem.lower() else stem + "_report"
    return os.path.join(folder, name + ext)


# ---- one reports folder, with a subfolder for each kind of report -------------
# Everything Word Atlas writes to be read goes under reports/ in the program
# folder, in the subfolder of its kind: reports/dossier/dossier_ruth_report.txt,
# reports/heat/heat_joel_all_report.txt.  The kind is the first word of the
# report's name.  Data kept beside the reports (results.db, the .wadb packs)
# stays in reports/ itself.
PROGRAM_DIR = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(PROGRAM_DIR, "reports")
KINDS = ("book", "chapter", "word", "kin", "testament", "compare", "section", "passage", "theme",
         "dossier", "heat", "renderings", "sets", "results", "brief", "translit", "map", "family")


def kind_of(stem):
    """The subfolder a report belongs in: the first word of its name, or 'other'."""
    first = stem.split("_")[0].lower()
    return first if first in KINDS else "other"


def report_file(stem, ext=".txt", reports_dir=None, make=True, subfolder=None):
    """
    reports/<kind>/<stem>_report<ext> under the program folder (the subfolder
    is made if need be).  subfolder names the subfolder outright, for a group
    of reports kept together: every report of the word map is in reports/word_map.
    """
    folder = os.path.join(reports_dir or REPORTS_DIR, subfolder or kind_of(stem))
    if make:
        os.makedirs(folder, exist_ok=True)
    return report_path(folder, stem, ext)


def short_folder(folder):
    """A folder as the user types it: ~/projects/word_atlas for /home/andrew/projects/word_atlas."""
    home = os.path.expanduser("~")
    return "~" + folder[len(home):] if folder.startswith(home) else folder


def wrap(text, indent, width=WIDTH, hang=0):
    """Fold a paragraph to the width; lines after the first are indented 'hang' spaces more."""
    return textwrap.wrap(" ".join(text.split()), width=width, initial_indent=indent,
                         subsequent_indent=indent + " " * hang) or [indent.rstrip()]


class ReportHead:
    """The standard head of one report.  lines(path) gives it as a list of text lines."""

    def __init__(self, title, script, holds, terms=(), more_terms=(), examples=(), switches=(),
                 built_from=(), folder=None, python="../venv/bin/python"):
        self.title = title
        # the program file that writes the report, by its bare name
        self.script = os.path.basename(script)
        # the folder the examples are run from, as the user types it
        if folder is None:
            folder = short_folder(os.path.dirname(os.path.abspath(script)))
        self.folder = folder
        self.holds = holds                    # one paragraph, or a list of paragraphs
        self.terms = list(terms)              # names of entries in TERMS
        self.more_terms = list(more_terms)    # (term, meaning) this report alone uses
        self.examples = list(examples)        # (arguments after the python, what it does)
        self.switches = list(switches)        # (switch, what it does)
        self.built_from = list(built_from)    # the files the figures rest on
        self.python = python

    def glossary(self):
        """(term, meaning) for every term of the report, the shared wording first."""
        unknown = [t for t in self.terms if t not in TERMS]
        if unknown:
            raise KeyError("not in the shared glossary (atlas_report_head.TERMS): " + ", ".join(unknown))
        return [(t, TERMS[t]) for t in self.terms] + self.more_terms

    def lines(self, path, when=None):
        """
        The head, for the report file at this path.  It is COMPACT: every
        part is run together and folded to the width, so the whole head
        shows on one screen (MAX_LINES lines at most).  If the glossary
        would push it past that, the glossary is cut short and points to
        documentation/GLOSSARY.md, where every term is given in full.
        """
        name = os.path.basename(path)
        if "report" not in name.lower():
            raise ValueError(f"{name}: a report's file name must hold the word 'report' "
                             "(use atlas_report_head.report_path)")
        when = when or datetime.datetime.now()
        out = [RULE, self.title.upper(),
               f"Report file: {name}   Written by: {self.script}   Word Atlas {program_version()}   "
               f"Written on: {when.strftime('%Y-%m-%d %H:%M')}"]
        if self.built_from:
            out += wrap("Built from: " + "; ".join(self.built_from), "", hang=12)

        paragraphs = [self.holds] if isinstance(self.holds, str) else list(self.holds)
        out += wrap(HEADINGS[0] + ": " + " ".join(paragraphs), "", hang=2)

        # how to run it: the folder, then each command with what it does
        run = [f"cd {self.folder}"] + [f"{self.python} {a}  ({what})" for a, what in self.examples]
        run_lines = wrap(HEADINGS[2] + ": " + "  |  ".join(run), "", hang=2)
        switches = "; ".join(f"{sw} = {what}" for sw, what in self.switches) or "none"
        run_lines += wrap("Switches: " + switches, "", hang=2)

        # the glossary takes what room is left: each term with the first sentence of its meaning
        entries = [(t, first_sentence(m)) for t, m in self.glossary()]
        room = MAX_LINES - len(out) - len(run_lines) - 2
        gloss = wrap(HEADINGS[1] + ": " + ("; ".join(f"{t} = {m}" for t, m in entries) or "no special terms"),
                     "", hang=2)
        if len(gloss) > room:
            # too long for one screen: keep as many whole terms as fit, and point to the full glossary
            tail = f" ... and {{}} more: every term is given in full in {GLOSSARY_FILE}."
            kept = len(entries)
            while kept > 0:
                kept -= 1
                text = HEADINGS[1] + ": " + "; ".join(f"{t} = {m}" for t, m in entries[:kept]) \
                    + tail.format(len(entries) - kept)
                gloss = wrap(text, "", hang=2)
                if len(gloss) <= max(room, 3):
                    break
        else:
            gloss[-1] = gloss[-1]            # it fits whole
        out += gloss + run_lines + [RULE]
        return out


MAX_LINES = 32                   # the most lines a head may take: one screen
GLOSSARY_FILE = "documentation/GLOSSARY.md"
_VERSION = None


def program_version():
    """
    The version of Word Atlas, read from atlas_pages.py without importing it
    (atlas_pages opens the atlas; a report head must not need it).
    """
    global _VERSION
    if _VERSION is None:
        _VERSION = "?"
        try:
            with open(os.path.join(PROGRAM_DIR, "atlas_pages.py"), encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VERSION ="):
                        _VERSION = line.split('"')[1]
                        break
        except (OSError, IndexError):
            pass
    return _VERSION


def first_sentence(text):
    """The first sentence of a meaning, for the compact glossary of a head."""
    text = " ".join(text.split())
    for i, ch in enumerate(text):
        # a full stop that ends a sentence: followed by a space and a capital, or the end
        if ch == "." and (i + 1 == len(text) or (text[i + 1] == " " and text[i + 2:i + 3].isupper())):
            return text[:i + 1].rstrip(".")
    return text.rstrip(".")


def write_glossary(path, column_help=None):
    """
    Write documentation/GLOSSARY.md: every term of the shared glossary in
    full, and the meaning of every column heading of the pages (given by
    the caller, read from atlas_help.py), so a head can stay short.
    """
    out = ["# Glossary of Word Atlas", "",
           f"Written by `document_databases.py` for Word Atlas {program_version()} on "
           f"{datetime.date.today().isoformat()}. Do not edit: it is written afresh each time. "
           "The terms are kept in `atlas_report_head.py` (TERMS) and the column headings in "
           "`atlas_help.py` (COLUMN_HELP).", "",
           "A report's head gives each term in one short line. This file gives every term in full.", "",
           "## Terms", ""]
    for term in sorted(TERMS, key=str.lower):
        out.append(f"- **{term}**: {' '.join(TERMS[term].split())}")
    if column_help:
        out += ["", "## Column headings of the pages", ""]
        for heading in sorted(column_help, key=str.lower):
            out.append(f"- **{heading}**: {' '.join(column_help[heading].split())}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def check(path):
    """What a report file lacks against the standard: a list of plain sentences (empty = it conforms)."""
    problems = []
    name = os.path.basename(path)
    if "report" not in name.lower():
        problems.append("the file name does not hold the word 'report'")
    try:
        with open(path, encoding="utf-8") as f:
            top = [next(f, "") for _ in range(400)]
    except (OSError, UnicodeDecodeError) as problem:
        return problems + [f"could not be read: {problem}"]
    if name.lower().endswith(".csv"):
        # a comma-separated report carries its head as lines begun with "# ", so a
        # spreadsheet can start its import below it; the head is read without them
        top = [line[2:] if line.startswith("# ") else line[1:] if line.startswith("#") else line
               for line in top]
    text = "".join(top)
    if "Written by: " not in text:
        problems.append("the head does not say which program file wrote it (Written by)")
    if "Word Atlas " not in text or "Written on: " not in text:
        problems.append("the head does not give the version of Word Atlas and the date and time")
    for heading, lack in zip(HEADINGS, ("no explanation of what the file holds",
                                        "no glossary", "no examples of how to run it")):
        if "\n" + heading + ":" not in text:
            problems.append(f"{lack} ({heading})")
    head_lines = text.split(RULE + "\n")
    if len(head_lines) >= 3 and head_lines[1].count("\n") + 2 > MAX_LINES:
        problems.append(f"the head is longer than one screen ({MAX_LINES} lines)")
    return problems


def rules():
    """The standard, as printed by --rules (the first part of this file's own heading)."""
    text = __doc__.strip().split("\n\nSo that every report")[0]
    return text


def main():
    ap = argparse.ArgumentParser(description="Check report files against the Word Atlas report standard.")
    ap.add_argument("files", nargs="*", help="report files to check")
    ap.add_argument("--rules", action="store_true", help="print the standard and stop")
    args = ap.parse_args()
    if args.rules or not args.files:
        print(rules())
        return
    failed = 0
    for path in args.files:
        problems = check(path)
        if problems:
            failed += 1
            print(f"NOT TO STANDARD  {path}")
            for p in problems:
                print(f"     {p}")
        else:
            print(f"ok               {path}")
    print(f"\n{len(args.files) - failed} to standard, {failed} not")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
