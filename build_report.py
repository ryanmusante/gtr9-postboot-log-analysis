#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["reportlab>=5.0", "matplotlib>=3.11", "svglib>=2.2", "pillow>=12"]
# ///
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Ryan Musante
"""build_report.py 7.44.0 (2027-01-02): analyze a cachyos-bugreport.log and ry-verify and ry-install logs into a PDF."""

from __future__ import annotations

import os
import signal

if __name__ == "__main__":

    def _quit(*_: object) -> NoReturn:
        """Exit 130 on Ctrl-C, SIGTERM, or SIGHUP before main() installs its handlers: nothing is written yet."""
        try:  # stderr may be closed; contextlib loads only once these handlers are in place
            os.write(2, b"build_report.py: interrupted; nothing written\n")
        finally:
            os._exit(130)  # no teardown, where a C extension caught half loaded could crash

    for _name in ("SIGINT", "SIGTERM", "SIGHUP"):  # as SIGNALS names them; a shared constant would precede imports
        if hasattr(signal, _name) and signal.getsignal(getattr(signal, _name)) is not signal.SIG_IGN:  # nohup's stays
            signal.signal(getattr(signal, _name), _quit)

import argparse
import atexit
import bisect
import contextlib
import copy
import datetime as dt
import hashlib
import importlib.util
import io
import itertools
import json
import logging
import math
import re
import stat
import struct
import sys
import tempfile
import textwrap
import warnings
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, NamedTuple, NoReturn, TextIO

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
    from types import ModuleType

    from _typeshed import SupportsWrite
    from matplotlib.artist import Artist
    from matplotlib.axes import Axes
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
    from matplotlib.figure import Figure
    from matplotlib.transforms import Transform
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.colors import Color
    from reportlab.pdfgen.canvas import Canvas

# ── SETUP ─────────────────────────────────────────────────────────────
# Version, exit codes, fonts, command line, preflight, and the shared build state.
__version__ = "7.44.0"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_PREFLIGHT, EXIT_INTERRUPT = 0, 1, 2, 3, 130  # 130 = 128 + SIGINT, as shells report


def user_font_dir() -> Path:
    """Return $XDG_DATA_HOME/fonts, else ~/.local/share/fonts; without a home directory, a path no file matches."""
    try:
        data = Path(os.environ.get("XDG_DATA_HOME", ""))
        return (data if data.is_absolute() else Path("~/.local/share").expanduser()) / "fonts"
    except RuntimeError:
        return Path("/nonexistent/.local/share/fonts")


FONT_DIRS = (Path("/usr/share/fonts/TTF"), Path("/usr/share/fonts/truetype/ibm-plex"), user_font_dir())
FONT_FILES = {
    "Plex": "IBMPlexSans-Regular", "Plex-It": "IBMPlexSans-Italic", "Plex-Md": "IBMPlexSans-Medium",
    "Plex-SB": "IBMPlexSans-SemiBold", "Plex-SBIt": "IBMPlexSans-SemiBoldItalic",
    "PlexC": "IBMPlexSansCondensed-Regular", "PlexC-SB": "IBMPlexSansCondensed-SemiBold",
    "PlexM": "IBMPlexMono-Regular", "PlexM-SB": "IBMPlexMono-SemiBold",
}  # fmt: skip
# The pacman package of each module beyond reportlab; a failed import and the preflight name every missing one.
MODULES = {"matplotlib": "python-matplotlib", "svglib": "python-svglib", "PIL": "python-pillow"}
MAX_PASSES = 6  # layout passes allowed before the page references must have settled
SCRATCH_TRIES = 100  # scratch names write_scratch() tries; of 64 random bits each, the first all but always serves
EPOCH_MAX = 253402300799  # 9999-12-31 23:59:59 UTC, the last second a PDF date can hold


def out_path(text: str) -> Path:
    """Return an --out or --json value as a path; one that ends in /, /., or /.. names a directory, a usage error."""
    if text.endswith("/") or text.rpartition("/")[2] in (".", ".."):  # . and .. too; Path() drops a closing /.
        msg = f"names a directory: {text}"
        raise argparse.ArgumentTypeError(msg)
    return Path(text)


OPTIONS: tuple[tuple[str, dict[str, Any]], ...] = (  # in the README's order
    ("--bugreport", {"type": Path, "required": True, "metavar": "PATH",
                     "help": "cachyos-bugreport.log from cachyos-bugreport.sh"}),
    ("--verify", {"type": Path, "required": True, "metavar": "PATH", "help": "ry-verify JSONL log (verify-*.jsonl)"}),
    ("--install", {"type": Path, "metavar": "PATH", "help": "ry-install JSONL log (install-*.jsonl) to read as well"}),
    ("--out", {"type": out_path, "metavar": "PATH",
               "help": "output PDF (default: ./post-boot-log-analysis-<capture date>.pdf, -brief.pdf under --brief)"}),
    ("--brief", {"action": "store_true",
                 "help": "build the cover, the contents page, and Sections 1 to 3 only, for paper"}),
    ("--json", {"type": out_path, "metavar": "PATH",
                "help": "also write the findings as a JSON summary, for a later --compare"}),
    ("--compare", {"type": Path, "metavar": "PATH",
                   "help": "an earlier run's JSON summary: mark findings new or changed and name those resolved"}),
    ("--no-attach", {"action": "store_true", "help": "leave the inputs out of the PDF, which otherwise attaches them"}),
    ("--fonts", {"type": Path, "metavar": "DIR",
                 "help": "directory with the IBM Plex TTF files (default: system and user font directories)"}),
    ("--check", {"action": "store_true", "help": "parse the inputs and run the cross-checks; build nothing"}),
    ("--verbose", {"action": "store_true",
                   "help": "report the setup and a build's parsing, analysis, charts, layout passes, and outputs"}),
    ("--version", {"action": "version", "version": f"%(prog)s {__version__}", "help": "print the version and exit"}),
)  # fmt: skip


class Parser(argparse.ArgumentParser):
    """The command-line parser; a usage error with stderr closed prints nothing, not argparse's usage on stdout."""

    def error(self, message: str) -> NoReturn:
        """Exit 2 with the usage and the error on stderr; with stderr closed, quietly."""
        if sys.stderr is None:  # argparse would print the usage on stdout, which carries only the written path
            self.exit(EXIT_USAGE)
        super().error(message)

    def _print_message(self, message: str, file: SupportsWrite[str] | None = None) -> None:
        """Print on the stream argparse names; with stdout closed, --help and --version print nothing, not on stderr."""
        if file is not None:
            super()._print_message(message, file)


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser with OPTIONS; its epilog lists the exit codes from the EXIT_* constants."""
    about = "Analyze a cachyos-bugreport.log and ry-verify and optional ry-install JSONL logs into a PDF report."
    codes = f"Exit codes: {EXIT_OK} built (--check: inputs parsed), {EXIT_FAIL} input or build failed, "
    codes += f"{EXIT_USAGE} usage, {EXIT_PREFLIGHT} preflight failed, {EXIT_INTERRUPT} interrupted."
    parser = Parser(prog="build_report.py", description=about, add_help=False, epilog=codes)
    for flag, options in OPTIONS:
        parser.add_argument(flag, **options)
    parser.add_argument("-h", "--help", action="help", help="print this help and exit")  # last, as in the README
    return parser


def leave(status: int) -> NoReturn:
    """Flush stdout and stderr and exit with status, skipping teardown, whose flush exits 120 on a closed pipe."""
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, OSError, ValueError):  # a stream closed or never opened
            stream.flush()
    atexit._run_exitfuncs()  # as matplotlib's, which removes the cache it made in /tmp when HOME was unusable
    os._exit(status)


_ARGS: argparse.Namespace | None = None
if __name__ == "__main__":
    # Unbuffered (python -u or PYTHONUNBUFFERED), argparse swallows a failed write's error, and a write a full disk
    # cuts short raises none: with a buffer in between, the flush below raises for both.
    if isinstance(_raw := getattr(sys.stdout, "buffer", None), io.RawIOBase):
        sys.stdout = io.TextIOWrapper(io.BufferedWriter(_raw), sys.stdout.encoding, sys.stdout.errors)
    # Parse before importing ReportLab, so --help, --version, and argparse's usage errors work without the dependencies.
    try:
        _ARGS = build_parser().parse_args()
    except SystemExit as _stop:  # --help, --version, or a usage error
        _code = _stop.code if isinstance(_stop.code, int) else EXIT_USAGE
        if _code == EXIT_OK:  # --help or --version: a closed, full, or broken stdout fails, as in ry-install on fish 3
            try:
                sys.stdout.flush()
            except (AttributeError, OSError, ValueError):
                _code = EXIT_FAIL
        leave(_code)

try:
    # ReportLab runs ~/.reportlab_mods or a reportlab_mods module as it loads, and ~/.reportlab_settings or a
    # reportlab_settings module; an empty module stands in for each pair.
    for _name in ("reportlab_mods", "reportlab_settings"):
        sys.modules.setdefault(_name, type(sys)(_name))
    from reportlab import rl_config, rl_settings

    # rl_config took RL_* variables as it loaded, and the modules below copy settings as they load: ReportLab's shipped
    # values return first, as matplotlib's defaults do; the page size and search paths, which rl_config converts, keep
    # theirs and change nothing here
    vars(rl_config).update(
        {k: getattr(rl_settings, k) for k in rl_settings.__all__ if not k.endswith(("SearchPath", "PageSize"))},
        unShapedFontGlob=[],  # what rl_config makes of the shipped None
    )
    from reportlab.graphics import shapes as rl_shapes
    from reportlab.lib import colors
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.pdfmetrics import registerFontFamily, stringWidth
    from reportlab.pdfbase.ttfonts import TTFError, TTFont
    from reportlab.platypus import (
        BaseDocTemplate,
        CondPageBreak,
        Flowable,
        Frame,
        KeepTogether,
        NextPageTemplate,
        PageBreak,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.platypus import tables as rl_tables
    from reportlab.platypus.doctemplate import LayoutError
except ImportError as exc:
    missing = exc.name or "reportlab"
    root = missing.partition(".")[0]
    what = f"{missing} (pacman: {MODULES.get(root, 'python-reportlab')})"
    if (exc.path or "").endswith(".so"):  # it is there but does not load, as without a library it links to
        what = f"{exc.path}: {str(exc).removeprefix(f'{exc.path}: ')}"  # the loader's reason may open with the path
    elif not exc.name:  # no module is missing, as where Pillow finds its own files of two versions
        what = f"ReportLab: {' '.join(str(exc).split())}"
    others = [n for n in ("reportlab", *MODULES) if n != root and importlib.util.find_spec(n) is None]
    also = ", ".join(f"{n} (pacman: {MODULES.get(n, 'python-reportlab')})" for n in others)  # one pacman line for all
    if sys.stderr is not None:  # print() would fall back to stdout, which carries only the written path
        tail = f"; also missing: {also}" if also else ""
        with contextlib.suppress(OSError):  # a closed pipe loses the message, not the exit code
            print(f"build_report.py: cannot import {what}{tail}", file=sys.stderr)
    if __name__ != "__main__":  # a program that imported the script gets a SystemExit it can catch, not os._exit()
        sys.exit(EXIT_PREFLIGHT)
    leave(EXIT_PREFLIGHT)
except OSError as exc:  # an unreadable module, or os.getcwd() in rl_config, whose error names no file
    gone = isinstance(exc, FileNotFoundError) and not exc.filename
    code, why = (EXIT_FAIL, "the current directory no longer exists") if gone else (EXIT_PREFLIGHT, exc)
    if sys.stderr is not None:
        with contextlib.suppress(OSError):
            print(f"build_report.py: cannot load ReportLab: {why}", file=sys.stderr)
    if __name__ != "__main__":
        sys.exit(code)
    leave(code)
except (ValueError, LookupError, AttributeError, TypeError) as exc:  # a value rl_config rejects, as RL_invariant=maybe
    if sys.stderr is not None:
        with contextlib.suppress(OSError):
            print(f"build_report.py: ReportLab rejects a setting: {' '.join(str(exc).split())}", file=sys.stderr)
    if __name__ != "__main__":
        sys.exit(EXIT_FAIL)
    leave(EXIT_FAIL)


class PreflightError(Exception):
    """A missing module, font, or input; maps to exit code 3."""


class InputError(Exception):
    """An input that is present but not in the expected format; maps to exit code 1."""


def unreadable(path: Path) -> str:
    """Return why path is no regular file this process can read, as the error names it; "" when it is one."""
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return "no such file"
    except (OSError, ValueError) as exc:  # a directory on the way it cannot enter, say; ValueError: a NUL byte
        return (getattr(exc, "strerror", None) or str(exc)).lower()
    if stat.S_ISDIR(mode):
        return "a directory"
    if not stat.S_ISREG(mode):
        return "no regular file"  # a pipe or a device, which a read would not finish
    return "" if os.access(path, os.R_OK) else "permission denied"


def preflight(fonts: Path | None, inputs: Sequence[Path]) -> Path:
    """Return the font directory, or raise PreflightError naming what is missing, unreadable, or no TrueType font."""
    missing = [f"{name} (pacman: {pkg})" for name, pkg in MODULES.items() if importlib.util.find_spec(name) is None]
    if missing:
        msg = "missing Python modules: " + ", ".join(missing)
        raise PreflightError(msg)
    need = [f"{stem}.ttf" for stem in FONT_FILES.values()]
    dirs = (fonts,) if fonts else FONT_DIRS
    if (font_dir := next((d for d in dirs if not any(unreadable(d / f) for f in need)), None)) is None:
        best = max(dirs, key=lambda d: sum(not unreadable(d / f) for f in need))  # the first that holds the most
        lacking = [f"{best / f} ({why})" for f in need if (why := unreadable(best / f))]
        more = f" and {len(lacking) - 1} more" if len(lacking) > 1 else ""
        searched = ", ".join(str(d) for d in dirs)
        msg = f"IBM Plex TTF files missing or unreadable: {lacking[0]}{more}; searched {searched} "
        msg += "(pacman: ttf-ibm-plex, or --fonts)"
        raise PreflightError(msg)
    for stem in FONT_FILES.values():
        path = font_dir / f"{stem}.ttf"
        # A damaged file raises more than TTFError: a zero unitsPerEm divides by zero, and a font with no PostScript,
        # full, or family name reads a setting ReportLab 5 misnames (autoGenerateTTFMissingTTFName), an AttributeError.
        # validate=1 checks the checksums: damage in glyph data, which the parse skips and the build reads, fails here.
        # A glyph past maxp's count can pass both and fail as the PDF is saved: a subset of every character finds it.
        try:
            face = TTFont(stem, str(path), validate=1).face  # parses the file; run() registers the faces
            face.makeSubset(list(face.charToGlyph or ()))  # each glyph the PDF can embed; a bad one raises IndexError
        except (TTFError, struct.error, ValueError, LookupError, ArithmeticError, AttributeError) as exc:
            msg = f"not a TrueType font: {path} ({'no font name' if isinstance(exc, AttributeError) else exc})"
            raise PreflightError(msg) from exc
    if blocked := [f"{p} ({why})" for p in inputs if (why := unreadable(p))]:
        msg = "cannot read input: " + ", ".join(blocked)
        raise PreflightError(msg)
    return font_dir


@dataclass
class BuildState:
    """Mutable state shared by every step of a build, from the analysis to the page callbacks."""

    ref: dict[str, int] = field(default_factory=dict)  # anchor pages from the previous pass
    anchors: dict[str, int] = field(default_factory=dict)  # anchor pages seen in this pass
    h1pos: dict[int, list[tuple[str, bool]]] = field(default_factory=dict)  # page -> [(heading, opens the page)]
    page_section: dict[int, str] = field(default_factory=dict)  # page -> running-header text
    unresolved: set[str] = field(default_factory=set)  # page references not known in this pass
    figures: list[tuple[int, str]] = field(default_factory=list)  # (number, title) in reading order, this pass
    fig_ref: list[tuple[int, str]] = field(default_factory=list)  # the same from the previous pass, for the contents
    model: Model | None = None
    tables: int = 0
    total: int = 0
    chart_dir: Path = field(default_factory=Path)
    charts: dict[str, str | None] = field(default_factory=dict)  # rendered chart per key; None when not drawn
    drawings: dict[str, Drawing] = field(default_factory=dict)  # each chart as svglib converted it, once per build
    templates: dict[str, str] = field(default_factory=dict)  # each message's message_template(), once per build
    figure_notes: set[str] = field(default_factory=set)  # what svglib warned of while converting the charts
    font_dir: Path = field(default_factory=Path)
    root_uuid: str = ""  # the root UUID from the kernel command line, else ry-verify's ROOT_UUID_OK; mask() names it
    logins: re.Pattern[str] | None = None  # the logins the JSONL logs' home directories name, which mask() hides
    login: str = ""  # the one they name most, which with_login() puts back where cachyos-bugreport.sh redacted it
    input_tags: str = ""  # the footer's SHA256 prefixes of the inputs
    report_id: str = ""  # the ID that the footer, the PDF's keywords, and the JSON summary of one build share
    brief: bool = False  # --brief: the cover, the contents page, and Sections 1 to 3 only
    attach: bool = True  # the inputs ride along as PDF attachments; --no-attach leaves them out
    compare: dict[str, Any] | None = None  # --compare: an earlier run's JSON summary
    uptime_shared: bool = False  # a label of the uptime strip names findings that first show close together
    mpl: ModuleType | None = None

    def reset(self) -> None:
        """Forget the previous build's model, pages, anchors, and figures; keep matplotlib, which loads once."""
        self.__init__(mpl=self.mpl)


STATE = BuildState()


# ── INPUT ─────────────────────────────────────────────────────────────
# Parsers for the capture formats: cachyos-bugreport.sh output and ry-verify and ry-install JSONL.
SEPARATOR = re.compile(r"^(?:_{44}|-{44})[ \t]*$")  # the 44-character rules cachyos-bugreport.sh writes, padded or not
# What cachyos-bugreport.sh puts for the login, the host name, or (from cachyos-settings 1.4.5 on) a Wi-Fi network's
# name wherever a line holds it as a word, its own lines included.
HIDDEN = r"<(?:username|hostname|ssid)-redacted>"


def own_words(text: str) -> str:
    """Return a pattern for words cachyos-bugreport.sh writes itself, any of them redacted as a name of one word."""
    first, *rest = (f"(?:{word}|{HIDDEN})" for word in text.split())
    return first + "".join(f"(?: {word}|(?<=<ssid-redacted>))" for word in rest)  # a network's name may be several


# Matched ignoring case: cachyos-settings 1.4.2 and later lowercase the two "Getting" titles.
SECTION_TITLES = {
    "Start of CachyOS bug report log file": "header", "Getting Hardware Information": "inxi",
    "Getting Scheduler information": "sched", "dmesg": "dmesg", "journalctl of current boot": "journal-current",
    "journalctl of previous boot": "journal-previous", "Installed packages": "packages",
}  # fmt: skip
# A title with redacted words is its whole line, or the header's first sentence.
REDACTED_TITLES = {re.compile(rf"(?i){own_words(title)}(?:\.|$)"): name for title, name in SECTION_TITLES.items()}
SECTION_LABELS = {  # the names the report gives the sections
    "header": "header", "inxi": "inxi", "sched": "scheduler", "dmesg": "dmesg",
    "journal-current": "current-boot journal", "journal-previous": "previous-boot journal", "packages": "package list",
}  # fmt: skip
DMESG_LINE = re.compile(r"^\[\s*(?P<t>\d{1,10}\.\d+)\]\s?(?P<msg>.*)$")  # past 10 digits (317 years), no stamp
# A line in whose stamp the capture script hid a name, as that of a Wi-Fi network called 404: its text is still whole.
HIDDEN_STAMP = re.compile(rf"^\[\s*(?:\d{{1,10}}|{HIDDEN})\.(?:\d+|{HIDDEN})\]\s?(?P<msg>.*)$")
# A process name can hold spaces, as Plex Media Server[1037], or be empty; the first colon and space end it. A host name
# ends in no colon: a line without one, as "Dec 16 14:00:00 kernel: usb 1-4: …", is unread, not process usb 1-4's.
JOURNAL_LINE = re.compile(
    r"^(?P<mon>[A-Z][a-z]{2}) (?P<day>[ \d]\d) (?P<time>\d{2}:\d{2}:\d{2}) (?P<host>\S*[^\s:]) "
    r"(?P<ident>.*?)(?:\[(?P<pid>\d+)\])?: (?P<msg>.*)$"
)
MONTHS = {
    m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)
}


@dataclass
class DmesgEntry:
    """One kernel ring-buffer message: bug-report line, seconds since kernel start, text."""

    no: int
    t: float
    text: str


@dataclass
class JournalEntry:
    """One journal entry of the capture's `journalctl -p 4..1`: warning through alert."""

    no: int
    boot: str  # "current" or "previous"
    when: dt.datetime
    ident: str
    pid: str
    text: str
    day: str = ""  # the strftime format of its date and a space where its boot's entries fall on several days, else ""

    @property
    def process(self) -> str:
        """Return the process name with the redacted login put back, as the rules read it; ident is as logged."""
        return with_login(self.ident)

    @property
    def from_kernel(self) -> bool:
        """Return whether the kernel logged the entry; one a program logs as "kernel" shows that program's PID."""
        return self.process == "kernel" and not self.pid

    @property
    def stamp(self) -> str:
        """Return the entry's time as the report prints it: with its date where its boot's entries fall on several."""
        return f"{self.when:{self.day}%H:%M:%S}"

    @property
    def line(self) -> str:
        """Return the entry as quoted in the report: stamp, process, message."""
        proc = f"{self.ident}[{self.pid}]" if self.pid else self.ident
        return f"{self.stamp} {proc}: {self.text}"


@dataclass
class BugReport:
    """The parsed cachyos-bugreport.log."""

    path: Path
    raw: bytes
    lines: list[str]
    sections: dict[str, tuple[int, int]]  # name -> (first line, last line), 1-based
    date_text: str
    captured: dt.datetime | None
    uname: str
    cmdline: str
    inxi: list[tuple[int, str]]  # logical lines: (first line number, wrapped parts joined)
    inxi_parts: dict[int, list[tuple[int, str]]]  # per logical line, by its first line: (line number, part as joined)
    dmesg: list[DmesgEntry]
    dmesg_unparsed: list[int]  # dmesg-section lines without a readable stamp that continue no message
    journal: list[JournalEntry]
    journal_unparsed: list[int]  # journal-section lines that are neither entries, continuations, nor markers
    packages: list[int]  # lines of the package list that name a repository/package and a version
    repeats: list[tuple[str, int]]  # a section's later blocks, which the parser does not read: (name, title line)
    dated: bool  # whether the date line or the ry-verify log states the year, which the journal's stamps lack

    @property
    def day(self) -> str:
        """Return the strftime format of the journal's dates: without the year when it is not known (dated)."""
        return "%Y-%m-%d" if self.dated else "%m-%d"


@dataclass
class VerifyItem:
    """One ry-verify or ry-install result record."""

    no: int
    phase: str  # "preamble", "static", or "runtime"; "install" for a ry-install record
    section: str
    status: str  # OK, INFO, WARN, FAIL, ERR
    text: str
    heading: str = ""  # the sub-heading above the record within its section, as "environment.d"

    @property
    def counted(self) -> str:
        """Return the status the record counts under: ERR as FAIL, and ry-verify's failed generator as GEN_FAIL."""
        if self.status == "ERR":
            return "FAIL"
        return "GEN_FAIL" if self.status == "FAIL" and GENERATOR_FAILED.search(self.text) else self.status


@dataclass
class JsonlLog:
    """A parsed ry-verify or ry-install JSONL log: the frame both write, the result records, and the events."""

    path: Path
    raw: bytes
    records: list[dict[str, Any]]
    header: dict[str, Any]
    footer: dict[str, Any]
    header_no: int  # the header record's line
    footer_no: int  # the footer record's line; 0 without a footer
    last_no: int  # the last record's line
    started: dt.datetime | None  # the header's timestamp, else the first one of a record that can be read
    start_no: int  # that record's line; 0 without one
    items: list[VerifyItem] = field(default_factory=list)
    events: dict[str, tuple[int, str]] = field(default_factory=dict)  # KEY: first (line, text); MATRIX_RENDERED: last

    def meta(self, key: str) -> str:
        """Return a header field for display: sanitized, a tab or line feed as U+FFFD, and cut to META_CLIP; or "?"."""
        value = self.header.get(key)
        shown = "?" if value is None else sanitized_head(str(value), META_CLIP).translate({9: FFFD, 10: FFFD})
        return clip(shown, META_CLIP)

    @property
    def finished(self) -> dt.datetime | None:
        """Return the footer timestamp."""
        return parse_iso(self.footer.get("ts", ""))

    @property
    def interrupted(self) -> bool:
        """Return whether the footer says the run was interrupted; its counts are those at the signal."""
        return self.footer.get("interrupted") is True

    @property
    def root_uuid(self) -> str:
        """Return the root filesystem's UUID that the run resolved (its ROOT_UUID_OK record), or "" without one."""
        found = re.fullmatch(rf"uuid=({UUID})", self.events.get("ROOT_UUID_OK", (0, ""))[1])
        return found[1].lower() if found else ""

    @property
    def identity(self) -> dict[str, str]:
        """Return what the run's RUN_IDENTITY record names of the boot, the system, and the script; {} without one."""
        found = RUN_IDENTITY.fullmatch(self.events.get("RUN_IDENTITY", (0, ""))[1].strip())
        return {key: value for key, value in found.groupdict().items() if value != "unknown"} if found else {}

    @property
    def version(self) -> tuple[int, int, int] | None:
        """Return the header's version as numbers, as (7, 258, 0), or None when it states none of three numbers."""
        found = re.fullmatch(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})", str(self.header.get("version", "")))
        return (int(found[1]), int(found[2]), int(found[3])) if found else None


def read_log(path: Path, tool: str, modes: Sequence[str], kind: str) -> tuple[list[tuple[int, Any]], dict[str, Any]]:
    """Return a JSONL log's numbered records and its frame as JsonlLog fields; raise InputError for no such log."""
    raw = path.read_bytes()
    numbered = read_jsonl(raw, path.name)
    records = [rec for _, rec in numbered]
    headers = [(n, rec) for n, rec in numbered if rec.get("event") == "header"]
    if not headers or "version" not in headers[0][1]:
        msg = f"{path.name}: not a {tool} log (no header record with a version)"
        raise InputError(msg)
    header_no, header = headers[0]
    if len(headers) > 1:  # each run opens a file of its own: joined logs would pair one's header with another's footer
        msg = f"{path.name}: holds the logs of {len(headers):,} runs (headers on lines "
        msg += f"{clip(', '.join(str(n) for n, _ in headers), 40)}); pass the log of one"
        raise InputError(msg)
    if "mode" in header and header["mode"] not in modes:
        msg = f"{path.name}: not {kind} (mode {clip(repr(header['mode']), 40)})"
        raise InputError(msg)
    foot: dict[str, Any] = next((r for r in reversed(records) if r.get("event") == "footer"), {})
    for key in FOOTER_NUMBERS:
        value = foot.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < FOOTER_LIMIT:
            msg = f"{path.name}: footer field {key} is not a whole number from 0 to {FOOTER_LIMIT - 1:,} "
            msg += f"({clip(repr(value), 40)})"
            raise InputError(msg)
    # a record that date(1) failed for has an empty stamp; the one after the header follows it by milliseconds
    stamps = ((n, parse_iso(rec.get("ts", ""))) for n, rec in [(header_no, header), *numbered])
    start_no, started = next((stamp for stamp in stamps if stamp[1]), (0, None))
    frame = {
        "path": path, "raw": raw, "records": records, "header": header, "footer": foot, "header_no": header_no,
        "footer_no": next((n for n, rec in reversed(numbered) if rec is foot), 0), "last_no": numbered[-1][0],
        "started": started, "start_no": start_no,
    }  # fmt: skip
    return numbered, frame


@dataclass(kw_only=True)
class VerifyLog(JsonlLog):
    """The parsed ry-verify JSONL log."""

    phase_results: dict[str, dict[str, int]] = field(default_factory=dict)  # phase -> its VERIFY_RESULT counts
    combined: dict[str, int] = field(default_factory=dict)

    @property
    def footer_counts_all(self) -> bool:
        """Return whether the footer counts every record: a finished run's, or an interrupted one's from 7.257.0 on."""
        whole = all(name in self.footer for name in FOOTER_FIELDS.values())  # a count it lacks is no zero
        return whole and (not self.interrupted or (self.version or (0, 0, 0)) >= FOOTER_COUNTS_ALL)

    @property
    def totals(self) -> dict[str, int]:
        """Return the run's ok, fail, warn, and gen_fail counts from the best source the log holds."""
        keys = ("ok", "fail", "warn", "gen_fail")
        if self.footer_counts_all:
            return {k: self.footer.get(FOOTER_FIELDS[k.upper()], 0) for k in keys}  # integers, checked on parse
        if self.combined:
            return {k: self.combined.get(k, 0) for k in keys}
        out = {k: sum(r.get(k, 0) for r in self.phase_results.values()) for k in keys}
        for item in self.items:
            if item.phase != "preamble" and item.phase not in self.phase_results and item.counted.lower() in out:
                out[item.counted.lower()] += 1
        return out

    @property
    def unlogged(self) -> str:
        """Return the FAIL, GEN_FAIL, and WARN the run counted beyond the log's records, as 2 FAIL and 1 WARN; or ""."""
        totals, seen = self.totals, Counter(i.counted for i in self.items)
        more = {k: totals[k.lower()] - seen[k] for k in ("FAIL", "GEN_FAIL", "WARN")}
        return series([f"{n:,} {k}" for k, n in more.items() if n > 0])

    @property
    def status(self) -> tuple[str, str]:
        """Return the verdict in ry-install's words with the exit text, interrupted, or unknown (no footer or exit)."""
        if not self.footer:
            return "unknown", "no footer"
        if (code := self.footer.get("exit_code")) is None:
            return "unknown", "no exit code"
        if self.interrupted:
            return "interrupted", f"exit {code}"
        if code == VERIFY_PREFLIGHT:
            return "PREFLIGHT", f"exit {code}"
        totals = self.totals
        if totals["fail"] or totals["gen_fail"] or code:
            return "FAIL", f"exit {code}"
        return ("PASS-WITH-WARNINGS" if totals["warn"] else "PASS"), f"exit {code}"

    @property
    def stopped(self) -> VerifyItem | None:
        """Return the ERR record that stopped ry-verify before any check ran, at startup or in a phase, else None."""
        ran = [i for i in self.items if i.phase != "preamble"]
        if ran or self.phase_results or self.status[0] != "PREFLIGHT":
            return stop_record(ran)
        return next((i for i in reversed(self.items) if i.status == "ERR"), None)  # a startup gate's, past any WARN

    @property
    def phase_stops(self) -> list[VerifyItem]:
        """Return the first ERR record of each phase that stopped before its checks, when another phase ran them."""
        if self.stopped:
            return []
        return [s for p in ("static", "runtime") if (s := stop_record([i for i in self.items if i.phase == p]))]

    @property
    def hint_records(self) -> dict[int, VerifyItem]:
        """Return, by each hint's line, the FAIL, WARN, or ERR record ry-verify logged the hint under."""
        out: dict[int, VerifyItem] = {}
        record: VerifyItem | None = None
        for item in self.items:
            if item.status in ("FAIL", "WARN", "ERR"):
                record = item
            elif item.status == "OK":
                continue  # ry-verify checks every udev rule before it says why udev ignores one
            elif not item.text.startswith("↳ "):
                record = None  # a hint below an INFO row belongs to that row
            elif record and (record.phase, record.section, record.heading) == (item.phase, item.section, item.heading):
                out[item.no] = record
            else:
                record = None
        return out

    @property
    def hints(self) -> list[VerifyItem]:
        """Return the INFO records in which ry-verify suggests a fix or adds a note to a record, in log order."""
        under = self.hint_records
        return [i for i in self.items if i.status == "INFO" and (i.no in under or RUN_HINT.search(i.text))]

    @property
    def fixes(self) -> list[VerifyItem]:
        """Return the FAIL and WARN records that end by naming their fix, as a chown or a restart."""
        return [i for i in self.items if i.status in ("FAIL", "WARN") and FIX_COMMAND.search(i.text)]

    @property
    def lapses(self) -> list[VerifyItem]:
        """Return the WARN records in which ry-verify skipped a check because its sudo cache lapsed."""
        return [i for i in self.items if i.status == "WARN" and SUDO_LAPSE.search(i.text)]

    @property
    def kernel(self) -> str:
        """Return the kernel release ry-verify ran on (its KERNEL_RELEASE record, from 7.265.0), or "" without one."""
        found = re.fullmatch(rf"\S{{1,{RELEASE_LIMIT}}}", self.events.get("KERNEL_RELEASE", (0, ""))[1].strip())
        return found[0] if found and found[0] != "unknown" else ""

    @property
    def outside_totals(self) -> list[str]:
        """Return the preamble FAIL and WARN records the totals leave out, as ["2 WARN"], judged by the totals."""
        out = []
        for status in ("FAIL", "WARN"):
            before = sum(1 for i in self.items if i.phase == "preamble" and i.counted == status)
            every = sum(1 for i in self.items if i.counted == status)
            if before and self.totals[status.lower()] == every - before:
                out.append(f"{before:,}{NBSP}{status}")
        return out


CLOCK_YEARS = range(1970, 9999)  # years a capture or a JSONL stamp can name; others are no clock reading


def parse_iso(text: object) -> dt.datetime | None:
    """Return a datetime from a JSONL log's ISO stamp (YYYY-MM-DDTHH:MM:SS.fff±hhmm), or None for anything else."""
    if not isinstance(text, str):
        return None
    try:
        when = dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%f%z")
    except ValueError:
        return None
    return when if when.year in CLOCK_YEARS else None


def section_names(title: str) -> list[str]:
    """Return the sections a block's title can name: more than one where the word that tells them apart is redacted."""
    known = title.casefold()
    named = [name for k, name in SECTION_TITLES.items() if known.startswith(k.casefold())]
    return named or [name for pattern, name in REDACTED_TITLES.items() if pattern.match(title)]


def parse_sections(lines: Sequence[str]) -> tuple[dict[str, tuple[int, int]], list[tuple[str, int]]]:
    """Split the bug report at its separator lines and name each block by its first text line; list repeated ones."""
    blocks, start = [], 1
    for n, line in enumerate(lines, 1):
        if SEPARATOR.match(line):
            blocks.append((start, n - 1))
            start = n + 1
    blocks.append((start, len(lines)))
    sections = {}
    repeats = []  # a section's later blocks, as two joined bug reports hold: (name, title line)
    read: Counter[str] = Counter()  # the blocks per section so far
    for first, last in blocks:
        if (title_no := next((n for n in range(first, last + 1) if lines[n - 1].strip()), None)) is None:
            continue
        if not (names := section_names(lines[title_no - 1].strip())):
            continue
        name = min(names, key=read.__getitem__)  # of several, the first still missing: the script writes them in order
        read[name] += 1
        if name not in sections:
            sections[name] = (title_no + 1, last) if name != "header" else (first, last)
        else:
            repeats.append((name, title_no))
    return sections, repeats


def section_slice(lines: Sequence[str], sections: dict[str, tuple[int, int]], name: str) -> list[tuple[int, str]]:
    """Return (line number, text) for every line of a named bug-report section."""
    first, last = sections.get(name, (1, 0))
    return [(n, lines[n - 1]) for n in range(first, last + 1)]


CAPTURE_FORMATS = (  # glibc's `date` layouts in the C and English locales, once the zone and commas are dropped
    "%a %b %d %H:%M:%S %Y",  # C, POSIX
    "%a %b %d %I:%M:%S %p %Y",  # en_US
    "%a %d %b %H:%M:%S %Y",  # en_GB, en_AG, en_SC, en_ZM
    "%a %d %b %Y %H:%M:%S",  # en_AU, en_BW, en_IE, en_IL, en_NG, en_NZ, en_ZA, en_ZW
    "%a %d %b %Y %I:%M:%S %p",  # en_CA, en_SG
    "%A %d %B %Y %I:%M:%S %p",  # en_IN, en_PH
    "%A %B %d %Y %p%I:%M:%S",  # en_HK
    "%Y-%m-%dT%H:%M:%S",  # en_DK, en_SE
)
ZONE_WORD = re.compile(r"ChST|[A-Z]{3,5}|[+-]\d{2}(?::?\d{2})?|UTC[+-]?\d*")  # BST, AEDT, ChST, +04, +0545, -03:00
ZONE_OFFSET = re.compile(r"(?<=:\d\d)[+-]\d\d(?::?\d\d)?\b")  # an offset written onto the time, as in 14:06:40+02:00


def parse_capture_date(text: str) -> dt.datetime | None:
    """Return the capture time from the bug report's `date` line, or None when no English layout fits."""
    text = ZONE_OFFSET.sub("", text.replace(",", " "))
    cleaned = " ".join(w for w in text.split() if not ZONE_WORD.fullmatch(w))
    for layout_ in CAPTURE_FORMATS:
        try:
            when = dt.datetime.strptime(cleaned, layout_)
        except ValueError:
            continue
        return when if when.year in CLOCK_YEARS else None
    return None


def parse_dmesg(lines: Iterable[tuple[int, str]]) -> tuple[list[DmesgEntry], list[int]]:
    """Return the dmesg messages and the lines that parsed as nothing."""
    entries: list[DmesgEntry] = []
    unparsed: list[int] = []
    more: dict[int, list[str]] = {}  # continuation lines, which dmesg indents, per entry index, joined once
    last = -1  # the entry a continuation joins; -1 for none
    for n, line in lines:
        if m := DMESG_LINE.match(line):
            entries.append(DmesgEntry(n, float(m.group("t")), m.group("msg")))
            last = len(entries) - 1
        elif last >= 0 and line.startswith((" ", "\t")) and line.strip():
            more.setdefault(last, []).append(line.strip())
        elif line.strip():
            unparsed.append(n)
            last = -1  # a continuation below an unread line belongs to it, not to the entry before
    for i, parts in more.items():
        entries[i].text = " ".join([entries[i].text, *parts])
    return entries, unparsed


# journalctl's markers and the capture script's own notice, which is its whole line: the placeholder that can stand for
# all of it opens every entry where a Wi-Fi network is named as the month
JOURNAL_NOTICE = re.compile(rf"-- |{own_words('No previous boot log available')}\s*$")


def journal_time(m: re.Match[str], reference: dt.datetime) -> dt.datetime | None:
    """Return a journal line's time, or None for a date or time no calendar has."""
    hh, mm, ss = (int(x) for x in m.group("time").split(":"))
    month, day = MONTHS[m.group("mon")], int(m.group("day"))
    latest = min(reference, dt.datetime.max - dt.timedelta(days=1)) + dt.timedelta(days=1)
    for year in range(reference.year + 1, reference.year - 9, -1):  # leap days lie up to 8 years apart (2096, 2104)
        try:
            when = dt.datetime(year, month, day, hh, mm, ss)  # journal time, no zone
        except ValueError:  # a day the year lacks, a year out of range, or no time of day
            continue
        if when <= latest:
            return when
    return None


# the newest journal entry is dated within this of a ry-verify start, either way, any other at most this past the next
HALF_YEAR = dt.timedelta(days=182)


def newest_entry(lines: Sequence[str], sections: dict[str, tuple[int, int]], start: dt.datetime) -> dt.datetime | None:
    """Return the newest journal entry's time, in the year that puts it within half a year of a ry-verify start."""
    for name in ("journal-current", "journal-previous"):
        for _, line in reversed(section_slice(lines, sections, name)):
            m = JOURNAL_LINE.match(line)
            if m and m.group("mon") in MONTHS and (when := journal_time(m, start + HALF_YEAR)):
                return when
    return None


def date_journal(lines: Sequence[str], entries: Sequence[JournalEntry], reference: dt.datetime) -> None:
    """Set back the year of each entry, up from the newest, that would come over HALF_YEAR after the one below it."""
    below = reference
    for e in reversed(entries):
        if e.when - below > HALF_YEAR and (m := JOURNAL_LINE.match(lines[e.no - 1])):
            e.when = journal_time(m, below + HALF_YEAR) or e.when
        if below - e.when <= HALF_YEAR:  # an older stamp is of a clock that was reset: it dates no entry above it
            below = e.when


def parse_journal(
    lines: Iterable[tuple[int, str]], boot: str, reference: dt.datetime
) -> tuple[list[JournalEntry], list[int]]:
    """Return the journal entries of one boot and the lines that parsed as nothing."""
    entries: list[JournalEntry] = []
    unparsed: list[int] = []
    more: dict[int, list[str]] = {}  # continuation lines per entry index
    last = -1  # the entry a continuation joins; -1 for none
    for n, line in lines:
        m = JOURNAL_LINE.match(line)
        when = journal_time(m, reference) if m and m.group("mon") in MONTHS else None
        if m and when:
            entries.append(JournalEntry(n, boot, when, m.group("ident"), m.group("pid") or "", m.group("msg")))
            last = len(entries) - 1
        elif last >= 0 and line.startswith((" ", "\t")) and line.strip():
            more.setdefault(last, []).append(line.strip())
        elif line.strip() and not JOURNAL_NOTICE.match(line):
            unparsed.append(n)
            last = -1  # a continuation below an unread line belongs to it, not to the entry before
    for i, parts in more.items():
        entries[i].text = " ".join([entries[i].text, *parts])
    return entries, unparsed


# The color code of inxi's first IRC key, as in "\x0312Kernel"; a background may follow, as normalize_inxi() allows.
IRC_KEY_COLOR = re.compile(r"\x03(\d{1,2})(?:,\d{1,2})?(?=[A-Za-z])")
IRC_PLAIN = re.compile(r"[\x02\x0f\x16\x1d\x1f]")  # IRC bold, reset, reverse, italic, underline


def normalize_inxi(text: str, key: str) -> str:
    """Return one inxi output line in its terminal form."""
    if key:
        opens = rf"\x03{key}(?:,\d{{1,2}})?(?=[A-Za-z])"
        keyed = re.compile(rf"{opens}([^\x03]*?)(?<!\s)(\s*)\x03")  # the key ends before its spaces, read once
        text = keyed.sub(lambda m: m[1] + ("" if m[1].endswith(":") else ":") + m[2], text)
        text = re.sub(rf"\x03{key}(\d+)( ?)\x03", r"\1:\2", text)  # numbered sub-keys: repo servers, core speeds
        text = re.sub(rf"{opens}|\x03", "", text)
    return IRC_PLAIN.sub("", text)


def inxi_logical_lines(
    lines: Iterable[tuple[int, str]],
) -> tuple[list[tuple[int, str]], dict[int, list[tuple[int, str]]]]:
    """Return inxi output with wrapped lines (indented 4 or more) joined to the entry above, and the parts of each."""
    lines = list(lines)
    found = next((m for _, raw in lines if (m := IRC_KEY_COLOR.search(raw))), None)
    key = found.group(1) if found else ""
    parts: dict[int, list[tuple[int, str]]] = {}
    first = 0  # the line number of the logical line a continuation joins; 0 for none yet
    for n, raw in lines:
        text = normalize_inxi(raw, key).rstrip()
        if not text.strip():
            continue
        if first and text.startswith("    "):
            parts[first].append((n, text.strip()))
        else:
            first = n
            parts[n] = [(n, text)]
    return [(n, " ".join(part for _, part in joined)) for n, joined in parts.items()], parts


PACKAGE_LINE = re.compile(r"\S[^\s/]*/\S+ \S")  # a package row; splitting the name at one slash reads it in one pass


def text_lines(raw: bytes) -> list[str]:
    """Return UTF-8 text (byte order mark optional) split at newlines only, numbered as rg -n and editors number it."""
    lines = raw.decode("utf-8-sig", errors="replace").split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def parse_bugreport(path: Path, fallback: dt.datetime | None) -> BugReport:
    """Parse cachyos-bugreport.log; raise InputError when it does not look like one."""
    raw = path.read_bytes()
    lines = text_lines(raw)
    sections, repeats = parse_sections(lines)
    if "header" not in sections or "dmesg" not in sections:
        msg = f"{path.name}: not a cachyos-bugreport.log (no report header or dmesg section)"
        raise InputError(msg)
    first, last = sections["header"]
    head = dict(ln.split(": ", 1) for ln in lines[first - 1 : last] if ": " in ln)
    captured = parse_capture_date(head.get("Date", ""))
    dmesg, unstamped = parse_dmesg(section_slice(lines, sections, "dmesg"))
    # Without a capture time, the newest entry bounds the journal in its place: the ry-verify start bounds it from
    # neither side, as that run may come days before the capture, in this boot or an earlier one, or just after it.
    # Without a stamp of either log, the year is not known (BugReport.dated), as a ry-install run, which can lie years
    # back, does not tell it: a start that puts a leap day into the year up to that entry stands in for the arithmetic.
    start = fallback or dt.datetime(1972, 8, 29)
    reference = captured or newest_entry(lines, sections, start) or start
    journal, unparsed = parse_journal(section_slice(lines, sections, "journal-current"), "current", reference)
    previous, unparsed_prev = parse_journal(section_slice(lines, sections, "journal-previous"), "previous", reference)
    date_journal(lines, [*previous, *journal], reference)
    for boot in (journal, previous):
        if len({e.when.date() for e in boot}) > 1:  # a time alone would not tell its day
            for e in boot:
                e.day = "%Y-%m-%d " if captured or fallback else "%m-%d "
    journal += previous
    unparsed += unparsed_prev
    packages = [n for n, line in section_slice(lines, sections, "packages") if PACKAGE_LINE.match(line)]
    inxi, inxi_parts = inxi_logical_lines(section_slice(lines, sections, "inxi"))
    date = clip(sanitized_head(head.get("Date", ""), QUOTE_LIMIT), QUOTE_LIMIT)  # the cover prints one no layout fits
    uname, cmdline = head.get("uname", ""), head.get("cmdline", "")
    return BugReport(path, raw, lines, sections, date, captured, uname, cmdline, inxi, inxi_parts, dmesg, unstamped,
                     journal, unparsed, packages, repeats, bool(captured or fallback))  # fmt: skip


# ERR is both tools' level for a fatal check or step; it counts as FAIL.
RESULT_LINE = re.compile(r"^(OK|INFO|WARN|FAIL|ERR):\s+(.*)$", re.DOTALL)  # a record's text may span lines
GENERATOR_FAILED = re.compile(r": generator failed\b")  # a FAIL record that ry-verify counts as GEN_FAIL
PHASE_BANNER = re.compile(r"^INFO: (?:Static|Runtime) verification \(")  # a phase heading logged as INFO, no result
# Both tools' signal handlers log this through _log, which counts nothing: no result either.
SIGNAL_NOTICE = re.compile(r"^WARN: Caught (?:SIG[A-Z]+|exit) — cleaning up")
# ERR lines ry-verify does not count: continuations of a counted ERR, and two notes, which are INFO from 7.257.0 (sudo)
# and 7.258.0 (ESP) on.
UNCOUNTED_ERR = re.compile(
    r"^ERR: (?:sudo required for verification$|\s+(?:Checking gfx1151/Strix Halo expectations "
    r"|Override \(at your risk\): |ESP autodetect failed AND /boot is not a directory))"
)
COUNTS = re.compile(r"\b(ok|fail|warn|gen_fail)=(\d{1,9})\b")
SCOPE = re.compile(r"\bscope=(static|runtime)\b")  # the phase a VERIFY_RESULT record closes (ry-verify 7.258.0)
EVENT = re.compile(r"^([A-Z][A-Z0-9_]*): (.*)$", re.DOTALL)  # a structured record, as ROOT_UUID_OK: uuid=…
RESULT_MODE = "verify"  # the ry-verify mode whose logs hold check results; --check logs none
TESTED = {"ry-verify": ((7, 265, 0), (7, 314, 0)), "ry-install": ((7, 304, 0), (7, 314, 0))}  # versions, as tested
META_CLIP = 40  # characters of a version, profile, or mode the report shows, and of a run-summary result or verdict
RELEASE_LIMIT = 64  # characters a kernel release holds at most (the kernel's utsname field), and the report shows
SECTION_CLIP = 60  # characters of a section name shown, and of a ry-verify one kept; ry-verify's longest is 21
FOOTER_NUMBERS = ("pass", "fail", "warn", "gen_fail", "exit_code")  # footer fields the report reads as integers
FOOTER_FIELDS = {"OK": "pass", "FAIL": "fail", "WARN": "warn", "GEN_FAIL": "gen_fail"}  # status: the footer's count
FOOTER_LIMIT = 10**9  # footer counts lie from 0 up to this, as the VERIFY_RESULT counts (COUNTS) do
FOOTER_COUNTS_ALL = (7, 257, 0)  # from this ry-verify on, an interrupted run's footer counts every section's rows
VERIFY_PREFLIGHT = 3  # both tools' exit when a gate stops the run, as for missing sudo, a dependency, or a validator
SUDO_LAPSE = re.compile(r"\b(?:cache lapsed|sudo lapse)\b")  # a check ry-verify skipped as its sudo cache lapsed
UNCHECKED = re.compile(  # a check it skipped or could not make, for that or another reason, as its FAIL or WARN says
    rf"{SUDO_LAPSE.pattern}|\b(?:skipped|skipping|unverified|unverifiable|unreadable|server unreachable|stat failed"
    r"|generator failed|gave no answer|[Cc]ould not|cannot (?:check|determine|enumerate|verify))\b"
)
# The same as its OK or INFO says, where a skipped check is one that does not apply; 7.313.0 calls a mount not compared.
UNKNOWN = re.compile(r"\b(?:unverified|undetermined|cannot query|Not compared)\b")
# But two INFO records leave out a check that does apply, here by their words, each with that check's check_name(): a
# headset's profiles, with none connected or no PulseAudio server to ask, and Wi-Fi's power save, with a cable instead.
LEFT_OUT = {
    "profile check skipped": "Bluetooth audio roles",
    "(a wired link is connected)": "Wi-Fi power save",
}
# The preamble's WARN without a root UUID: the static boot configuration then checks only that the file names one.
ROOT_UNMATCHED = "exact root=UUID match in /etc/kernel/cmdline skipped"
SUDO_UNCACHED = re.compile(r"\bsudo -v left sudo -n unusable\b")  # a gate's reason when sudo -v caches nothing
# A fix a FAIL or WARN record names in its last clause, after a dash (— sudo chown …), a parenthesis, or a semicolon.
FIX_VERB = r"(?:systemctl|journalctl|coredumpctl|chown|chmod|iw reg|mount)"  # the command that opens the clause
# After other words, the commands no sentence uses as a word; findmnt only here, as (findmnt failed) opens a reason.
FIX_WORD = r"(?:systemctl|journalctl|coredumpctl|findmnt)"
FIX_COMMAND = re.compile(  # a verb before and, or, or empty names a tool in a reason: (journalctl and dmesg both empty)
    rf"(?:—|\(|;)\s*+(?:(?:sudo )?{FIX_VERB}\s(?!and\b|or\b|empty\b)|restart \S|re-run ry-install\b"
    rf"|[^—(;]*?\s(?:sudo {FIX_VERB}|{FIX_WORD})\s)"
)
# A hint's fix: a command after Run: or Install missing:, or a sudo or ry-install one after a dash, a colon, or "then".
RUN_HINT = re.compile(  # ry-install is ./ry-install.fish from ry-verify 7.313.0 on
    r"\b(?:Run|Install missing): (?=\S)"
    r"|(?:—|:|then) (?=sudo (?!cache\b)\S|re-run ry-install\b|(?:\./)?ry-install(?:\.fish)? --)"
)


def fix_start(text: str) -> int:
    """Return where in text the clause that names a ry-verify record's fix starts, or the "(" that opens it; else -1."""
    if hit := FIX_COMMAND.search(text):
        return hit.start() if hit[0].startswith("(") else hit.end() - len(hit[0][1:].lstrip())
    hit = RUN_HINT.search(text)
    return hit.end() if hit else -1


def stop_record(items: Sequence[VerifyItem]) -> VerifyItem | None:
    """Return the first ERR of records holding nothing else but INFO, as a run or phase stopped by a gate; else None."""
    results = [i for i in items if i.status != "INFO"]
    return results[0] if results and all(i.status == "ERR" for i in results) else None


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Return a JSON object's pairs as a dict; raise ValueError for a key given twice, where json keeps the last."""
    found = dict(pairs)
    if len(found) < len(pairs):
        twice = next(k for k, n in Counter(k for k, _ in pairs).items() if n > 1)
        msg = f"duplicate key {clip(repr(twice), 40)}"
        raise ValueError(msg)
    return found


def appended_footer(line: str) -> dict[str, Any] | None:
    """Return the footer a run appended to a record a full disk cut short, on that record's line; else None."""
    at = line.rfind('{"ts":', 1)  # a record's own text escapes its quotes: the last one starts the footer
    try:
        rec = json.loads(line[at:], object_pairs_hook=unique) if at > 0 else None
    except (ValueError, RecursionError):
        return None
    return rec if isinstance(rec, dict) and rec.get("event") == "footer" else None


def read_jsonl(raw: bytes, name: str) -> list[tuple[int, dict[str, Any]]]:
    """Return (line number, object) per JSONL line, skipping blanks and a cut-short last line; else raise InputError."""
    records: list[tuple[int, dict[str, Any]]] = []
    lines = text_lines(raw)
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line, object_pairs_hook=unique)
        except (ValueError, RecursionError) as exc:  # bad JSON, a key twice, an over-long integer, too deep a nesting
            if n == len(lines) and not raw.endswith(b"\n"):  # a last line cut short, as a full disk or a kill leaves it
                break
            if n == len(lines) and (foot := appended_footer(line)) is not None:  # the footer after a cut-short record
                records.append((n, foot))
                break
            why = str(getattr(exc, "msg", exc)).partition(";")[0]  # without Python's hint on raising the integer limit
            why += f": column {exc.colno}" if isinstance(exc, json.JSONDecodeError) else ""
            msg = f"{name}: line {n} is not JSON ({why})"
            raise InputError(msg) from exc
        if not isinstance(rec, dict):
            msg = f"{name}: line {n} is not a JSON object"
            raise InputError(msg)
        records.append((n, rec))
    return records


@dataclass
class VerifyCursor:
    """Where the ry-verify log stands while it is read: phase, section, sub-heading, and the last phase started."""

    phase: str = "preamble"  # static, runtime, preamble, or "" between phases
    last_phase: str = "static"  # the phase a VERIFY_RESULT record belongs to
    section: str = "PREAMBLE"
    heading: str = ""  # the sub-heading within the section, as ry-verify draws it between rules

    def advance(self, data: str) -> bool:
        """Apply a marker, section, or sub-heading record; return True when the record was one."""
        if m := re.match(r"^=== (STATIC|RUNTIME) VERIFICATION (START|END) ===$", data):
            self.phase = m.group(1).lower() if m.group(2) == "START" else ""
            self.last_phase, self.section, self.heading = m.group(1).lower(), "BEFORE THE FIRST SECTION", ""
            return True
        if m := re.match(r"^ECHO: ([A-Z][A-Z0-9 /&-]+)$", data):
            # names findings, anchors, and table rows; masked before the cut, which could split an identifier
            self.section, self.heading = clip(sanitized_head(m.group(1), SECTION_CLIP), SECTION_CLIP), ""
            return True
        if m := re.match(r"^ECHO: ─+ (.+?) ─+$", data):
            self.heading = m.group(1)
            return True
        return False


def parse_verify(path: Path) -> VerifyLog:
    """Parse a ry-verify JSONL log; raise InputError when it is not one. Records are numbered by file line."""
    numbered, frame = read_log(path, "ry-verify", (RESULT_MODE,), "a --verify log")  # only --verify logs results
    items: list[VerifyItem] = []
    phase_results: dict[str, dict[str, int]] = {}
    combined: dict[str, int] = {}
    events: dict[str, tuple[int, str]] = {}
    at = VerifyCursor()
    for n, rec in numbered:
        data = str(rec.get("data", "")) if rec.get("event") == "log" else ""
        if not data or at.advance(data):  # no log text, or a marker, section, or sub-heading record
            continue
        if data.startswith("VERIFY_RESULT_COMBINED:"):
            combined = {k: int(v) for k, v in COUNTS.findall(data)}
        elif data.startswith("VERIFY_RESULT:"):
            scope = SCOPE.search(data)  # older logs name no scope: the record follows the phase it closes
            phase_results[scope[1] if scope else at.last_phase] = {k: int(v) for k, v in COUNTS.findall(data)}
        elif m := RESULT_LINE.match(data):
            no_result = PHASE_BANNER.match(data) or SIGNAL_NOTICE.match(data) or UNCOUNTED_ERR.match(data)
            if at.phase and at.section != "VERIFICATION SUMMARY" and not no_result:
                items.append(VerifyItem(n, at.phase, at.section, m.group(1), m.group(2).strip(), at.heading))
        elif (e := EVENT.match(data)) and e[1] != "ECHO":
            events.setdefault(e[1], (n, e[2]))
    return VerifyLog(**frame, items=items, events=events, phase_results=phase_results, combined=combined)


INSTALL_MODES = ("install", "install-file")  # the ry-install modes: the unattended install and a one-file redeploy
# A row of ry-install's run summary; its check and evidence hold no line break, as ry-install writes them. The first
# ' result=… evidence=' closes the check, so a record without its closing quote is read once.
PHASE_RESULT = re.compile(r"^PHASE_RESULT: check='(?>(.*?)' result=([A-Z/-]+) evidence=')(.*)'$", re.DOTALL)
MATRIX_VERDICT = re.compile(r"\bverdict=([A-Z-]+)$")  # the run summary's verdict, closing its MATRIX_RENDERED record
MATRIX_COUNTS = re.compile(r"\b(pass|warn|fail|defer|skip|na)=(\d{1,9})\b")  # its rows per result
INSTALL_SECTION = re.compile(r"^=== (.+?)( START| END)? ===$")  # START and END bound the run; a bare one, a step's part
INSTALL_BEGAN = "=== INSTALLATION START ==="  # the marker an install logs past its lock, before its first step
PROG_STEP = re.compile(r"^PROG_STEP_(?:START: \[\d+/\d+\] (\S+)|END: )")  # a progress step: Preflight, …, Finalize
ROW_RESULTS = ("PASS", "WARN", "FAIL", "DEFER", "SKIP")  # the run summary's results; any other counts as N/A
INSTALL_BOOT_CRITICAL = 4  # ry-install's exit when a boot cascade fails (install or --install-file): do not reboot
INSTALL_LOCKED = 5  # ry-install's exit when another run holds the lock: this one did nothing
VERDICT_EXITS = {  # the exit ry-install ends with by its run summary's verdict; the rows alone give the first three
    "PASS": 0, "PASS-WITH-WARNINGS": 0, "FAIL": 1, "PREFLIGHT": VERIFY_PREFLIGHT,
    "FAIL-BOOT-CRITICAL": INSTALL_BOOT_CRITICAL,
}  # fmt: skip
MANUAL_STEP = "Manual step: "  # how ry-install's closing summary opens an INFO record that leaves a step to the user
NUMBERED_STEP = re.compile(r"\d+\. ")  # or numbers it, as it does the recovery steps after a boot-critical failure


@dataclass
class InstallRow:
    """One row of ry-install's run summary: its line, check, result, and evidence."""

    no: int
    check: str
    result: str  # PASS, WARN, FAIL, DEFER, SKIP, or another result, which ry-install counts as N/A
    evidence: str


@dataclass(kw_only=True)
class InstallLog(JsonlLog):
    """The parsed ry-install JSONL log: the frame both tools write, its result records (phase install), its rows."""

    rows: list[InstallRow] = field(default_factory=list)  # the run summary, one row per step, in log order
    matrix: str = ""  # the run summary's verdict, "" when the log holds none (--install-file prints none)

    @property
    def ended(self) -> dt.datetime | None:
        """Return when the run ended: the footer's timestamp, else its last record's, which lies in the same boot."""
        return self.finished or parse_iso(self.records[-1].get("ts", ""))

    @property
    def rows_cut(self) -> str:
        """Return what a failed write cost the log of a finished install: its run summary, or the end of it; or ""."""
        began = any(r.get("data") == INSTALL_BEGAN for r in self.records)
        # MATRIX_RENDERED closes the run summary of every install that no signal ends.
        if not (began and self.footer) or self.interrupted or "MATRIX_RENDERED" in self.events:
            return ""
        return "the end of its run summary" if self.rows else "its run summary"

    @property
    def whole(self) -> bool:
        """Return whether the log holds a whole run summary: its rows, and the MATRIX_RENDERED that closes them."""
        # a signal, a power loss, or a failed write cuts it short, and an --install-file run prints none
        return bool(self.rows) and "MATRIX_RENDERED" in self.events

    @property
    def logged(self) -> dict[int, str]:
        """Return each row and result record by its line, as a finding quotes it but not masked; "" for the footer's."""
        rows = {r.no: f"{r.result}: {r.check} — {r.evidence}" for r in self.rows}
        return {self.footer_no: "", **rows, **{i.no: f"{i.status}: {i.text}" for i in self.items}}

    @property
    def manual_steps(self) -> list[VerifyItem]:
        """Return the INFO records that leave a step to the user, in log order."""
        infos = (i for i in self.items if i.status == "INFO")
        return [i for i in infos if i.text.startswith(MANUAL_STEP) or NUMBERED_STEP.match(i.text)]

    @property
    def stops(self) -> list[int]:
        """Return the lines of the ERR records that say DO NOT REBOOT."""
        return [i.no for i in self.items if i.status == "ERR" and "DO NOT REBOOT" in i.text]

    @property
    def target(self) -> str:
        """Return the file an --install-file run's header names, masked, with a home directory as ~; "" without one."""
        argv = self.header.get("argv") if self.header.get("mode") == "install-file" else None
        args = [a for a in argv[1:] if isinstance(a, str)] if isinstance(argv, list) else []  # past the script's path
        path = next((f"/{hit[1]}" for a in args if (hit := re.fullmatch(r"(?:-[^/]*=)?/+([^/\n].*)", a))), "")
        return sanitize(re.sub(r"^/home/[^/]+/", "~/", os.path.normpath(path))) if path else ""

    @property
    def tally(self) -> dict[str, int]:
        """Return the run summary's rows per result, N/A for any result beyond ROW_RESULTS."""
        counts = Counter(row.result if row.result in ROW_RESULTS else "N/A" for row in self.rows)
        return {k: counts[k] for k in (*ROW_RESULTS, "N/A")}

    @property
    def counts(self) -> Counter[str]:
        """Return the FAIL and WARN counts ry-install kept: its footer's, else its records' but DO NOT REBOOT's."""
        if "fail" in self.footer and "warn" in self.footer:  # a message's continuation lines log its level uncounted
            return Counter({"FAIL": self.footer["fail"], "WARN": self.footer["warn"]})
        seen = Counter(i.counted for i in self.items if "DO NOT REBOOT" not in i.text)  # the banner counts nothing
        return Counter({"FAIL": seen["FAIL"], "WARN": seen["WARN"]})

    @property
    def results(self) -> dict[str, int]:
        """Return the run's results: its rows per result, but FAIL and WARN from counts without a whole run summary."""
        return self.tally if self.whole else {**self.tally, **self.counts}

    @property
    def conflicts(self) -> list[str]:
        """Return what contradicts the verdict of a finished install's run summary, as text: its exit, or its rows."""
        code, due = self.footer.get("exit_code"), VERDICT_EXITS.get(self.matrix)
        if code is None or due is None or self.interrupted:  # no end to hold it against, or a later version's verdict
            return []
        gave = "FAIL" if self.tally["FAIL"] else "PASS-WITH-WARNINGS" if self.tally["WARN"] else "PASS"
        odd = gave != self.matrix and (gave != "FAIL" or self.matrix.startswith("PASS"))  # a failure has a FAIL row
        return [*([f"exit {code}"] if code != due else []), *([f"rows, which give {gave}"] if odd else [])]

    @property
    def status(self) -> tuple[str, str]:
        """Return the verdict with the exit text: the run summary's, unless the exit or a row is worse; or unknown."""
        if not self.footer:
            return "unknown", "no footer"
        if (code := self.footer.get("exit_code")) is None:
            return "unknown", "no exit code"
        tally, passes = self.tally, not VERDICT_EXITS.get(self.matrix, 0)
        if code == INSTALL_BOOT_CRITICAL:  # whatever else the log says, a signal included: do not reboot
            verdict_ = "FAIL-BOOT-CRITICAL"
        elif self.interrupted:
            verdict_ = "interrupted"
        elif self.matrix and not (passes and (code or tally["FAIL"])):  # a pass stands only with exit 0 and no FAIL row
            verdict_ = self.matrix
        elif code == VERIFY_PREFLIGHT:
            verdict_ = "PREFLIGHT"
        elif code or tally["FAIL"]:
            verdict_ = "FAIL"
        else:
            warned = tally["WARN"] if self.whole else self.counts["WARN"]
            verdict_ = "PASS-WITH-WARNINGS" if warned else "PASS"
        return verdict_, f"exit {code}"


def parse_install(path: Path) -> InstallLog:
    """Parse a ry-install JSONL log; raise InputError when it is no log of an install or a one-file redeploy."""
    numbered, frame = read_log(path, "ry-install", INSTALL_MODES, "a ry-install log of an install")
    items: list[VerifyItem] = []
    rows: list[InstallRow] = []
    events: dict[str, tuple[int, str]] = {}
    run = section = "BEFORE THE FIRST SECTION"
    for n, rec in numbered:
        data = str(rec.get("data", "")) if rec.get("event") == "log" else ""
        if not data:
            continue
        if marker := INSTALL_SECTION.match(data):
            section = marker[1]
            run = section if marker[2] else run
        elif step := PROG_STEP.match(data):  # a step's records group under its name, those after it under the run's
            section = step[1] or run
        elif row := PHASE_RESULT.match(data):
            rows.append(InstallRow(n, row[1], clip(row[2], META_CLIP), row[3]))  # cut as a mode is
        elif m := RESULT_LINE.match(data):
            if not SIGNAL_NOTICE.match(data):
                items.append(VerifyItem(n, "install", section, m.group(1), m.group(2).strip()))
        elif (e := EVENT.match(data)) and e[1] != "ECHO":
            last = e[1] == "MATRIX_RENDERED"  # the last run summary stands, as ry-install prints it last
            events[e[1]] = (n, e[2]) if last else events.get(e[1], (n, e[2]))
    verdict_ = MATRIX_VERDICT.search(events.get("MATRIX_RENDERED", (0, ""))[1])
    matrix = clip(verdict_[1], META_CLIP) if verdict_ else ""  # cut as a mode is
    return InstallLog(**frame, items=items, events=events, rows=rows, matrix=matrix)


# ── RULES ─────────────────────────────────────────────────────────────
# Message patterns and what they mean: knowledge, never results; every count comes from the input lines matched.
# Then the identifiers mask() hides, and the helpers that clean, mask, quote, cut, and wrap log text.
SEVERITY_RANK = {"HIGH": 0, "MED": 1, "LOW": 2, "INFO": 3, "WATCH": 4, "SETTING": 5, "NOTE": 6}
FINDING_LEVELS = ("HIGH", "MED", "LOW", "INFO")
# A stop sequence logs its last lines within seconds; a longer window would reach into the session before it.
SHUTDOWN_WINDOW = 15  # seconds before the previous boot's last journal entry that count as shutdown
# Only a stop sequence logs this line, and the window is the shutdown only with it, as a quiet shutdown logs no warning:
# the system manager refuses a device's job for its stop. A user manager, which a logout ends, logs SYSTEMD_USER_WANTS.
SHUTDOWN_MARK = re.compile(
    r"SYSTEMD_WANTS job, .* is destructive "
    r"\((?:systemd-)?(?:shutdown|umount|reboot|poweroff|halt|kexec|soft-reboot)\.\w+ has 'start' "
)
# Words that mark a possible failure; not "tainted", as an untainted kernel's splat header reads "Not tainted".
KEYWORDS = (
    "fail", "failed", "failure", "failures", "error", "warn", "warning", "unable", "cannot", "can't", "could not",
    "couldn't", "not supported", "unsupported", "not found", "no such", "denied", "invalid", "timeout", "timed out",
    "abort", "aborted", "aborting", "crash", "crashed", "panic", "oops", "bug", "taint", "taints", "tainting",
    "call trace", "segfault", "fault", "faults", "io_page_fault", "killed", "refused", "reset", "hang", "lockup",
    "stall", "stalls", "corrupt", "corrupted", "corruption", "mismatch", "deprecated", "unknown", "lacking", "kaput",
    "critical temperature", "hardware protection",
)  # fmt: skip
KEYWORD_RE = re.compile(r"(?i)\b(?:" + "|".join(re.escape(k) for k in KEYWORDS) + r")\b")


@dataclass(frozen=True)
class Rule:
    """A message class: where it appears, how to recognize it, and what it means."""

    key: str
    title: str
    area: str
    severity: str
    streams: tuple[str, ...]
    patterns: tuple[str, ...]
    explanation: str
    action: str = "None"  # printed on a card or in the watch table; an INFO rule's advice goes into its explanation
    window: str = ""  # "shutdown": only in the previous boot's last SHUTDOWN_WINDOW seconds
    idents: str = ""  # journal: the process name must match this pattern
    mitigated_by: str = ""  # a ry-verify OK record matching this lowers the severity to INFO
    covers: str = ""  # "ids": the record or its sub-heading names each evidence device by its USB IDs, 0xVVVV/0xPPPP
    context: tuple[str, ...] = ()  # an event's other lines, claimed within CONTEXT_SPAN lines of it from its source
    lead: tuple[str, ...] = ()  # context only after a match that fits no context itself: a timeout's process line
    cites: str = ""  # ry-verify records about the same setting; the notes cite the last that matches
    task: str = ""  # the checklist's action for a finding that calls for one; RULE_COMMANDS holds its commands
    done: str = ""  # the task's completion test


# Block-layer names for failed I/O besides "I/O" (blk_errors[]); "critical nexus" is "reservation conflict" since 6.5.
BLOCK_ERRORS = (
    r"(?:critical (?:medium|target|nexus|space allocation)|recoverable transport|reservation conflict|protection"
    r"|timeout|device offline)"
)
# Where a redacted name is dev, "critical medium error, dev nvme0n1" reads "critical medium error, <…> nvme0n1".
DEV = rf"(?:dev|{HIDDEN})"
NETDEV = r"[^\s/:]+"  # a network device's name, any the kernel allows: enp193s0, wifi-5g, wlan.main
# The login's placeholder, which with_login() fills in, save where any can stand for dev or Link: the logs can name
# another login.
LOGIN_HIDDEN = re.compile(r"(?<!error, )(?<!error on )(?<!\d: /)(?<!p2p-)<username-redacted>(?! is Down)")
# The names under which the kernel's bugs.c prints the state of each CPU weakness, a space before the colon in some.
CPU_FLAWS = (
    r"(?:Spectre V[12]|Transient Scheduler Attacks|Speculative (?:Store Bypass|Return Stack Overflow)|RETBleed"
    r"|MMIO Stale Data|Register File Data Sampling|MDS|TAA|SRBDS|GDS|ITS|VMSCAPE)"
)
RESET_REASON = r"Previous system reset reason \[0x[0-9a-f]+\]: "  # amd.c prints one line per reason bit (6.16+)
# Each word of the reasons below can be redacted, as the host's or a network's name, which makes no reset abnormal.
OR_HIDDEN = rf"(?:\g<0>|{HIDDEN})"
# The reasons a reboot or power-off the system asked for leaves; keyboard reset is the reboot=k path.
ROUTINE_RESET = re.sub(
    r"[^ |]+",
    OR_HIDDEN,
    r"software wrote 0x[0-9A-F]+ to reset control register|software issued PCI reset|ACPI power state transition"
    r"|keyboard reset pin",
)
# a reset between two boots, before the kernel
FAILED_START = re.sub(r"[^ |]+", OR_HIDDEN, "system failed to boot before failed boot timer expired")
SECURE_BOOT = r"Secure boot (disabled|enabled|could not be determined)"  # the rule's pattern; the probe reads group 1
NAME_REDACTED = (  # how both redacted-unit rules have the reader name the unit
    "Name the unit with `journalctl -b -p warning -g 'Failed with result'` (`-b -1` for the previous boot; "
    "`systemd[1]` logs the system's units, any other PID a user's)"
)
KWIN = r"kwin_wayland(?:_wrapper)?"  # KWin's process, or the wrapper that its unit starts and that logs its stderr
ERROR_COUNT = "error count since last fsck"  # ext4's notice, minutes into a mount, of errors no fsck has cleared
# The kernel errors stated below warning level, by the level that shows them: btrfs's counts and the firmware's record
# of the previous boot's error, which no {1} opens; ext4's count, ntfs3's mark, and a loop F2FS finds in its recovery.
QUIET_ERRORS = (
    ("info", re.compile(r"BTRFS info|(?<!\})\[Hardware Error\]: event severity")),
    ("notice", re.compile(rf"{ERROR_COUNT}|due to NTFS errors|Run fsck to")),
)
# systemd's words after the name of a unit that failed, any of them redacted: the rules find what UNIT_RESULT counts
UNIT_FAILED = rf": {own_words('Failed with result')} '"
# systemd's warning on a unit that lost processes to the kernel's OOM killer or to systemd-oomd, whose own lines are
# notices, which the capture leaves out
OOM_RESULT = re.compile(rf"{UNIT_FAILED}oom-kill'")
R = Rule
RULES = (
    # The seven kernel error classes read all of dmesg but only the kernel's entries in the journal, so a program that
    # prints "Oops" there is not taken for it; attribute() adds systemd's OOM_RESULT entries to the out-of-memory kills.
    R("kernel-splat", "Kernel oops, BUG, or warning splat", "Kernel", "HIGH", ("dmesg",),
      (r"\bOops\b", r"\bBUG: ", r"kernel BUG at ", r"^general protection fault",
       r"^WARNING: (?:CPU: \d+ PID: \d+ |.*, CPU#\d+: )", r"^UBSAN: ",
       r"INFO: task .+ blocked(?: in I/O wait)? for more than",  # 7.1 names the wait
       r"detected hard LOCKUP", r"detected (?:expedited )?stalls? on CPU", r"\birq \d+: nobody cared",
       r"^CPU#\d+ Utilization every \d+m?s during lockup:"),  # the journal lacks a soft lockup's first line
      "The kernel reached an unexpected state and printed a splat; the lines after the first match name the "
      "module and function involved.",
      "Read the whole splat with `journalctl -k -b` (`-b -1` for the previous boot) and report it upstream with the "
      "module it names."),
    R("kernel-trace", "Kernel call trace without a splat", "Kernel", "LOW", ("dmesg",),
      (r"\bpage allocation (?:failure: |stall for )", r"\bunchecked MSR access error: ",
       r"^Freezing .+ failed after [\d.]+ seconds \([1-9]",  # no task that refuses, no trace; "aborted" is a wakeup's
       r"\bINFO: rcu_tasks\w* detected stalls on tasks", r"^io-wq: .+ stuck waiting for workers to exit"),
      "The kernel printed a call trace for an event other than a splat, an OOM kill, or a hung task: a failed memory "
      "allocation or register access, a task that holds up a suspend, RCU, or an io_uring exit, or an event whose "
      "first line no rule knows. The journal sections hold no emergency message, so a trace there can be a lockup's "
      "without its first line.",
      "Read the lines above each trace with `journalctl -k -b` (`-b -1` for the previous boot)."),
    R("kernel-taint", "Kernel taint flag set", "Kernel", "MED", ("dmesg",),
      (r"\bTainted: (?:[A-Z]|\[)", r"taints kernel\.", r"[Tt]ainting kernel", r": kernel tainted\.",
       r"inheriting taint", r"kernel taint\b", r"Write to unrecognized MSR 0x",  # 6.18 names no taint beside the MSR
       # nor does any kernel beside these
       (r"\bamdgpu\b.*(?:Overdrive is enabled|lockup timeout disabled)|: module is from the staging directory"
        r"|Unexpected write to kernel-exclusive config offset|disable the blobs SHA check")),
      "A taint flag marks the kernel as modified or degraded (an out-of-tree, staging, or unsigned module, an unsafe "
      "option, a raw write to a CPU or PCI register, an earlier oops); upstream wants reproductions on an untainted "
      "kernel.",
      "Read `/proc/sys/kernel/tainted`, which holds the running kernel's flags, and identify the module, option, or "
      "program that set the flag."),
    R("thermal", "A temperature limit was reached", "Platform / cooling", "HIGH", ("dmesg",),
      (r"\b[Cc]ritical temperature reached\b", r"\bHARDWARE PROTECTION \w+ \(",
       r"\bGPU over temperature range|\bshutdown due to GPU SW CTF"),
      "A sensor passed the limit at which the kernel shuts the machine down to protect it.",
      "Stop the load. Check the fans, the vents and the cooler, then compare the power and temperature limits in the "
      "BIOS with the profile's.",
      task="Fix the cooling before the next load", done="The same load stays below the limit"),
    R("gpu-hang", "GPU hang, reset, or failure", "GPU / amdgpu", "HIGH", ("dmesg",),
      ((r"^(?>.*?amdgpu).*(?:GPU reset|ring \S+ timeout|job timed out|GPU [Rr]ecovery|Ring \S+ reset fail(?:ed|ure)"
        r"|queue id \S+ at pasid \d+ is reset|Queues reset on process |device wedged"
        r"|(?:(?:flip|hw|cleanup)_done|commit wait) timed out|Fatal error during GPU init"
        r"|probe with driver amdgpu failed|(?:hw_init|late_init|resume) of IP block \S+ failed|device_ip_resume failed"
        r"|PM: failed to (?:resume|thaw|restore|recover)"
        # the GPU's scheduler (MES) that no longer answers, a reset without a ring's timeout, and what fails after one
        r"|MES(?:\(\d+\))? failed to respond to msg=|MES ring buffer is full|[Ff]ailed to (?:reset legacy queue"
        r"|detect (?:and reset )?hung queues)|MODE2 reset|GPU (?:mode1|link) reset failed"
        r"|Timeout waiting for VM flush ACK|(?i:ib (?:ring )?test failed))"),),
      "A GPU job or the GPU's scheduler (MES) got stuck, a display update timed out, or a GPU did not start or resume. "
      "After a stuck job, amdgpu tries to recover by ending the job (soft recovery) or resetting a ring, a queue, or "
      "the GPU; applications using it can lose work or contexts, and a failed recovery can leave the GPU unusable. A "
      "display update that timed out can freeze the screen, and a GPU that did not start or resume can leave it dark.",
      "Note the process the evidence names, if any, and check the amdgpu lines around the timeout, reset, or failure.",
      lead=(r"\bProcess .+? pid \d+ thread ",),  # a later page fault prints the same line
      context=(r"\bStarting \S+ ring reset\b", r"\bRing reset disabled by debug mask",
               r"\bRing \S+ reset (?:succeeded|failed|failure)\b", r"\bQueues reset on process ",
               r"\bdevice wedged\b", r"(?:_done|commit wait) timed out", r"\bPM: failed to ")),
    R("gpu-fault", "GPU page fault", "GPU / amdgpu", "MED", ("dmesg",),
      (r"^(?>.*?\bamdgpu\b).*\[(?:gfx|mm)hub\d*\] (?:(?:no-)?retry )?page fault\b",),
      "A program on the GPU read or wrote memory it does not own. The program or its driver is at fault, more often "
      "than the hardware. Its picture can break, and a hang can follow: that is a finding of its own.",
      "Note the process the evidence names. If it returns in the same program, save the whole kernel log and search "
      "the drm/amd and Mesa issues for its name before you change anything.",
      context=(r"\b[Pp]rocess .+? pid \d+ thread ", r"\bin page starting at address 0x",
               r"_L2_PROTECTION_FAULT_STATUS:|\bFaulty UTCL2 client ID:",
               r"\b(?:MORE_FAULTS|WALKER_ERROR|PERMISSION_FAULTS|MAPPING_ERROR|RW): 0x"),
      task="Look up the GPU page fault", done="The program runs without a GPU page fault"),
    R("gfx-second-ring", "amdgpu runs a second graphics ring", "GPU / amdgpu", "LOW", ("dmesg",),
      (r"^(?>.*?\bamdgpu\b).*\bring gfx_0\.[1-9]\d*\.\d+ uses VM inv eng ",),
      "The kernel opened a second graphics pipe on this GPU, as Linux 7.3.0 to 7.3.10 and the 7.4 release candidates "
      "do. Games and KWin have hung with it. Linux 7.3.11 and 7.4 open one again, as 6.18 LTS always has.",
      "Boot a kernel with one graphics ring, 7.3.11, 7.4 or later, and keep the boot entry that works until it has "
      "started.", cites=r"^Graphics rings: ",
      task="Boot a kernel with one graphics ring", done="dmesg names one graphics ring, gfx_0.0.0"),
    R("firmware-missing", "A driver's firmware file is missing", "Firmware", "LOW", ("dmesg",),
      (r"\bDirect firmware load for (?!regulatory\.db)\S+ failed with error ",),
      "A driver asked for a firmware file that is not there. Its device can fail, run an older file, or lack a "
      "feature; the lines after it tell.",
      "Update linux-firmware and rebuild the initramfs, which holds a copy for the drivers that start in it.",
      task="Restore the missing firmware file", done="No driver misses a firmware file"),
    R("mes-firmware", "GPU scheduler firmware (MES) in doubt", "GPU / amdgpu", "WATCH", ("dmesg",),
      (r"\bMES firmware reports incorrect version\b", r"\btry to fall back to \S+_mes\.bin"),
      "The scheduler firmware that runs states another version than its file, or the driver fell back to an older "
      "file. Hangs of this GPU depend on that version, so a package's version alone does not tell which one runs.",
      "Compare `fw_version/mes_fw_version` of the GPU under `/sys/class/drm/card*/device` before and after each "
      "linux-firmware update."),
    R("storage-errors", "Storage or filesystem errors", "Storage", "HIGH", ("dmesg",),
      (r"I/O error", rf"\b{BLOCK_ERRORS} error, {DEV} ", r"EXT4-fs error",
       rf"EXT4-fs \([^)]+\): (?:warning: mounting fs with errors|{ERROR_COUNT})",  # from an earlier mount
       r"EXT4-fs warning \([^)]+\): \S+ Filesystem error recorded from previous mount",
       (r"EXT4-fs (?:warning )?\([^)]+\): .*(?:[Cc]orrupt|[Ii]nvalid (?:superblock )?checksum"
        r"|Checksum for group \d+ failed|[Dd]ata (?:will be lost|loss)|run e2fsck to fix)"),
       r"^JBD2: (?:.*checksum (?:error|recovering|found)|corrupted|.* is corrupt)",  # ext4's journal
       r"BTRFS warning \([^)]+\): (?:csum|checksum verify) failed", r"XFS \([^)]+\): .*Shutting down filesystem",
       r"BTRFS info \([^)]+\): bdev \S+ errs: ",  # the error counts it keeps, at each mount until they are reset
       (r"F2FS-fs \([^)]+\): .*(?:[Rr]un fsck to|need to run fsck|checksum invalid, nid = \d+, ino_of_node"
        r"|[Cc]orrupt(?!ed extension)|[Ii]nconsistent|Remounting filesystem read-only"
        r"|Stopped filesystem due to reason: [1-9])"),  # 0: as a program asked it to
       r"ntfs3\([^)]+\): (?:Mark volume as dirty due to NTFS errors|(?!ino=).*corrupted)",  # ino= opens a file's name
       (r"\bntfs: \(device [^)]+\): (?:Filesystem has been set read-only|\w+\(\): (?!Windows is hibernated)"
        r".*(?:[Cc]orrupt|[Ii]nconsistent|(?:[Rr]un|or) chkdsk(?! and mount)))"),  # save what Windows left behind
       (r"\b(?:ex)?FAT-fs \([^)]+\): (?:error, |Filesystem has been set read-only|Medium has reported failures"
        r"|Invalid boot checksum|.*[Cc]orrupted)"),
       r"BTRFS:? (?:error|critical)",  # also "BTRFS: error (device …) in …", as btrfs forces the filesystem read-only
       r"XFS .*(?:[Cc]orrupt|CRC (?:error|mismatch)|Internal error|run xfs_repair)",
       r"nvme\d+: (?:controller is down|resetting controller due to )",  # "resetting controller" alone is nvme reset's
       r"nvme\d+: (?:Device not ready; aborting|Disabling device after reset failure)",
       r"nvme\d+: I/O (?:tag )?\d+ .*\bQID \d+ timeout, (?!completion polled)"),
      "The kernel reported failed I/O or filesystem damage; data on the affected device may be at risk.",
      "Check the drive with `sudo nvme log smart` on the device the evidence names (nvme-cli, which ry-install adds), "
      "or with `sudo smartctl -a` (smartmontools, which CachyOS's installer selects by default), and run a filesystem "
      "check from a live system, which also clears an error ext4 keeps from an earlier mount; btrfs keeps its error "
      "counts until `sudo btrfs device stats -z` on the mount point resets them."),
    R("machine-check", "Uncorrected hardware error", "CPU / memory", "HIGH", ("dmesg",),
      ((r"\[Hardware Error\]: (?:System Fatal error|Uncorrected, |event severity: (?:fatal|recoverable)"
        r"|CPU \d+: Machine Check(?: Exception)?: [0-9a-f]+ Bank \d+: [abef])"),),  # bit 61 of a bank's status: UC
      "The CPU or the firmware reported an error in a core, a cache, the memory, or a link between them that the "
      "hardware could not correct. One logged as the boot starts was left over from the previous boot, which it can "
      "have ended.",
      "Undo any overclock or undervolt, update the firmware, and test the memory with memtest86+; errors that return "
      "after that point to failing hardware.",
      context=(r"\[Hardware Error\]: ",)),
    R("oom-kill", "Out-of-memory kill", "Memory", "MED", ("dmesg",),
      (r"(?i)out of memory: Killed process", r"oom-kill:"),
      "System memory, or a memory cgroup's limit (MemoryMax=), ran out and the kernel killed a process to recover, or "
      "memory ran short and systemd-oomd killed the processes of a unit.",
      "Find the killed process or unit in the evidence and the memory consumer that caused it."),
    R("reset-abnormal", "Previous boot ended in an abnormal reset", "Boot / platform", "MED", ("dmesg",),
      (rf"{RESET_REASON}(?!{ROUTINE_RESET}|{FAILED_START})",),
      "The previous boot ended in neither a software reboot nor an ACPI power-off: a thermal trip, a held power "
      "button, a reset pin, a watchdog, or a hardware error ended it.",
      "Read the end of the previous boot with `journalctl -b -1 -e`; check cooling after a thermal trip and look for "
      "hardware errors after a watchdog or sync-flood reset."),
    R("core-dump", "A process crashed", "Processes", "MED", ("journal",),
      (r"Process \d+ \(.+\) of user \d+ (?:dumped core|terminated abnormally)",),
      "systemd-coredump recorded each crash; each evidence line names the program and its PID.",
      "Inspect each crash with `coredumpctl list` and `coredumpctl info <PID>`."),
    R("drive-health", "A drive fails its SMART health test", "Storage", "HIGH", ("inxi",), (r"\bhealth: FAILED",),
      "The drive expects to fail or, on NVMe, raises a critical warning: few spare blocks left, lost reliability, "
      "read-only media, or a temperature outside its limits.",
      "Back up its data first; `sudo smartctl -a` on the drive names the reason.",
      task="Back up the failing drive and read why it fails",
      done="smartctl reads the drive's health as PASSED, or the drive is replaced"),
    R("drive-unread", "inxi could not read a drive's SMART health", "Storage", "LOW", ("inxi",),
      (r"\bSMART Message: (?!Unknown USB bridge)", r"\bhealth: UNKNOWN"),
      "inxi asked smartctl for the drive's health and got none: smartmontools is missing, the command failed, or the "
      "drive states none. Its health is unknown, whatever another drive's reads.",
      "Install smartmontools if it is missing and read each drive with `sudo smartctl -a`.",
      task="Read the SMART health of each drive", done="inxi states a SMART health for each drive"),
    R("shutdown-noise", "Shutdown-only noise", "Session / shutdown", "INFO", ("journal",),
      (r"Failed to enqueue SYSTEMD_(?:USER_)?WANTS job", r"Transaction for .* is destructive", r"PipeWire remote error",
       r"context kaput", r"crashed \(signal (?:1|15)\)", r"Authentication error: .*crashed", r"dispatcher: .*failed",
       UNIT_FAILED, r"No object for name", r"Could not activate remote peer"),
      "Logged as services stopped for a reboot or power-off: SIGHUP and SIGTERM exits read as crashes, udev jobs "
      "meet the shutdown transaction, D-Bus refuses activations, and PipeWire clients lose their server.",
      window="shutdown"),
    R("redacted-dbus-unit", "A D-Bus-activated unit failed under a redacted name", "Services", "INFO", ("journal",),
      (rf"^dbus-:\S*<email-address-redacted>{UNIT_FAILED}", r"Failed to start dbus-:\S*<email-address-redacted>"),
      "cachyos-bugreport.sh redacts the name, which reads as an email address; on-demand services fail this way "
      f"when they exit on start, as KWallet's do with it off. {NAME_REDACTED}.", idents=r"systemd"),
    R("redacted-unit", "A unit failed under a redacted name", "Services", "LOW", ("journal",),
      (rf"<email-address-redacted>{UNIT_FAILED}", r"Failed to start \S*<email-address-redacted>(?: - |\.$)"),
      "A unit failed under a name cachyos-bugreport.sh redacted: template units such as getty@tty1.service read "
      "as email addresses.",
      f"{NAME_REDACTED}, then inspect it with `systemctl status` (`systemctl --user status` for a user unit).",
      idents=r"systemd",
      task="Name the redacted unit and inspect it", done="The unit is named and no longer fails"),
    R("device-timeout", "A device did not appear in time", "Services", "LOW", ("journal",),
      (r"^Timed out waiting for device ", r"\.device: Job \S+ timed out\."),
      "systemd waited for the device, by default for 90 s, then gave up on it and on the units that need it, as the "
      "mount of an `/etc/fstab` entry; the journal names each after `Dependency failed for`. None counts as a failed "
      "unit, so `systemctl --failed` lists none.",
      "For a drive, run `findmnt --verify`, which names the `/etc/fstab` entries whose source is missing; then connect "
      "the drive, correct its UUID, or remove the entry.", idents=r"systemd",
      task="Find the device that did not appear", done="systemd logs no device timeout"),
    R("kwallet-off", "ksecretd started without the PAM login handoff", "Session / KWallet", "INFO", ("journal",),
      (r"Lacking a socket, pipe",),
      "The login passed ksecretd no PAM socket, so the wallet stays locked; with the wallet disabled, ksecretd "
      "and its portal exit on start and fail. With it enabled, check that the login manager's PAM stack runs "
      "pam_kwallet5."),
    R("kde-startup", "KDE, portal, and D-Bus startup noise", "Desktop / KDE, portal, D-Bus", "INFO", ("journal",),
      (r"Activation request for '[^']+' failed", r"Service file '[^']+' is not named after the D-Bus name",
       r"Failed to register with host portal", r"[Cc]harge thresholds? .*not supported|chargethreshold",
       r"Failed enumerating MM objects", r"no kernel backlight interface", r"\.qml:\d+", r"[Dd]eprecated",
       r"gtk\.portal|Lockdown", r"UPower", r"[Ss]creencast", r"[Ss]creen configuration"),
      "Plasma, its portals, and D-Bus log these on working desktops: portal registration, legacy service names, "
      "absent services, hardware probes, screen notices, and QML warnings.",
      idents=rf"plasmashell|{KWIN}|ksmserver|kded6|org_kde_powerdevil|dbus-broker-launch"
      # GLib logs the portal under its path from 2.86 on, before under the 15 bytes the kernel keeps of its name.
      r"|(?:/usr/lib/)?xdg-desktop-por.*|plasmalogin|plasma-login-greeter|startplasma.*|kactivitymanagerd|powerdevil"
      r"|backlighthelper|baloo.*|kscreen.*|polkit-kde.*|xembedsniproxy|gmenudbusmenuproxy|kaccess|ksplashqml"
      r"|kglobalacceld|kiod6|krunner|kwalletd6|ksecretd|kdeconnectd|DiscoverNotifier"),
    R("greeter-helper", "Greeter authentication helper exits with status 255", "Login / plasmalogin", "INFO",
      ("journal",), (r"plasmalogin-helper exited with 255",),
      "The greeter's helper exits with 255 when the greeter stops after a successful handoff to the session."),
    R("kwin-commit", "KWin atomic commit refused at the session switch", "Desktop / KWin", "INFO", ("journal",),
      (r"(?i)atomic commit failed: (?:Permission denied|EACCESS)",),  # KWin 6.8 names the error code, spelled EACCESS
      "The outgoing compositor loses DRM master during the greeter-to-session switch and logs the refused commit."),
    R("kwin-killer", "KWin discards an unfinished kill prompt", "Desktop / KWin", "INFO", ("journal",),
      (r"kwin_killer_helper.*still running",),
      "KWin starts its killer helper when a closing window stops answering and discards it once the window goes "
      "away: an application hung briefly on close."),
    R("kwin-pageflip", "KWin display update timed out", "Desktop / KWin", "MED", ("journal",),
      (r"Pageflip (?:timed out!|arrived after all, )",),
      "The graphics driver did not report a page flip, the switch to the next frame, as done in time, so the screen "
      "stood still; KWin also logs one that arrives after all.",
      "Read the driver's lines at that time with `journalctl -k -b` (`-b -1` for the previous boot) and report the "
      "timeout upstream with them, as KWin asks.", idents=KWIN,
      task="Report the display timeout upstream", done="KWin logs no page flip timeout"),
    R("kwin-frame", "KWin could not show a frame", "Desktop / KWin", "WATCH", ("journal",),
      (r"(?i)\bfailed to create framebuffer\b", r"(?i)\batomic commit failed: "),
      "The display hardware did not take a picture KWin had drawn, so the screen kept the one before. That alone is no "
      "GPU hang: a hang or a reset has a finding of its own.",
      "Watch for a frozen, black or flickering screen at that time. If one shows, save `journalctl -k -b` of that boot "
      "with these lines.", idents=KWIN),
    R("unity-launcher", "Task manager finds no desktop file for a launcher entry", "Desktop / task manager", "INFO",
      ("journal",), (r"Failed to find service for Unity Launcher",),
      "Plasma's task manager maps Unity LauncherEntry updates to desktop files and drops updates naming files "
      "that do not exist."),
    R("bt-audio", "Bluetooth audio device connects and disconnects", "Bluetooth / BlueZ, pulseaudio-qt", "INFO",
      ("journal",), (r"load_remote_sep\(\) Unable to load LastUsed", r"ext_io_disconnected\(\) Unable to get io data",
                     r'No object for name "bluez_'),
      "bluetoothd skips a cached audio endpoint the sound server has not registered or the device no longer offers, "
      "or a profile connection closes before it is read; each node change makes pulseaudio-qt look up nodes that are "
      "gone."),
    R("audio-default", "Default audio device not found", "Audio / pulseaudio-qt", "INFO", ("journal",),
      (r"No object for name",),
      "pulseaudio-qt looks up the default sink and source on each device change and logs the name of one that is gone, "
      "as a sleeping monitor's or an unplugged USB device's, or not there yet, as while the sound server starts."),
    R("bolt-nhi", "bolt does not recognize the USB4 host interfaces", "USB4 / bolt", "INFO", ("journal",),
      (r"unknown NHI PCI id",),
      "bolt lacks these USB4 host IDs and treats the host UUID as unstable, the safe default; it matters only for "
      "devices that need bolt authorization."),
    R("regdom-helper", "A second Wi-Fi country helper fails", "Network / Wi-Fi", "INFO", ("journal",),
      (r"'/usr/bin/set-wireless-regdom' failed with exit code",),
      "Two helpers set the Wi-Fi country at boot. This one failed; the other, `/usr/lib/iw-set-regdomain`, reads the "
      "`/etc/iw-regdomain` that ry-install writes. ry-verify checks the country in force.",
      cites=r"^Regulatory domain: "),
    R("wpa-multicast", "wpa_supplicant multicast RX registration unsupported", "Network / wpa_supplicant", "INFO",
      ("journal",), (r"multicast RX registrations are not supported",),
      "nl80211 refuses multicast management-frame registrations when the driver does not advertise them; "
      "wpa_supplicant logs it and continues."),
    R("wext", "A program uses legacy wireless extensions", "Network / cfg80211", "INFO", ("dmesg", "journal"),
      (r"uses wireless extensions which will stop working",),
      "The kernel warns once per boot when a program queries Wi-Fi through the legacy wireless-extensions ioctls, "
      "which Wi-Fi 7 multi-link devices refuse; connectivity is unaffected."),
    R("nm-p2p", "NetworkManager warns on the Wi-Fi P2P device", "Network / NetworkManager", "LOW", ("journal",),
      (rf"p2p-{DEV}-\w.*(?:forwarding|No such file or directory)",),  # .* takes the rest of the name
      "NetworkManager configures a P2P device that has no kernel network device and logs the failure.",
      "Unmanage `type:wifi-p2p` devices in a NetworkManager conf.d drop-in.", mitigated_by=r"(?i)p2p",
      task="Unmanage the Wi-Fi P2P device", done="NetworkManager reads the device as unmanaged and logs no warning"),
    R("zswap-pool", "zswap pool initialized", "Memory / zswap", "INFO", ("dmesg",), (r"zswap: loaded using pool",),
      "zswap sets up its pool at boot when it starts enabled, as in CachyOS's kernel unless the command line has "
      "`zswap.enabled=0`, else at the first write to its `enabled` parameter, as CachyOS's zram udev rule makes."),
    R("wq-name", "Workqueue name truncated", "Kernel", "INFO", ("dmesg",), (r"workqueue: name exceeds WQ_NAME_LEN",),
      "A driver names a workqueue longer than the kernel's limit, and the kernel truncates the name; it warns once "
      "per boot, so the line can stand for several names."),
    R("bt-esco", "Bluetooth controller lacks enhanced synchronous-connection setup", "Bluetooth / btusb", "INFO",
      ("dmesg",), (r"Enhanced Setup Synchronous Connection command is advertised, but not supported",),
      "btusb marks the command broken for this controller, so a hands-free call's voice link (HFP/HSP) uses the "
      "legacy setup; A2DP audio is unaffected.", cites=r"^bluez5\.roles \(|HFP/HSP profile"),
    R("acp-machine", "Audio co-processor finds no machine driver", "Audio / ACP", "INFO", ("dmesg",),
      (r"No matching ASoC machine driver found",),
      "No ACP machine description matches the board, so audio runs through HDA and USB devices instead."),
    R("nvme-notice", "NVMe controller without SGL support", "Storage / NVMe", "INFO", ("dmesg",),
      (r"passthrough uses implicit buffer lengths",),
      "The kernel notes once per controller that a pass-through command's buffer length is implied by the command, as "
      "the controller takes no scatter-gather list."),
    R("nvme-nguid", "NVMe namespace without a UUID", "Storage / NVMe", "INFO", ("dmesg",),
      (r"No UUID available providing old NGUID",),
      "A program read the namespace's `uuid` attribute; the drive has none, so the kernel gave its NGUID instead."),
    R("tdx", "TDX message on a CPU without TDX", "Kernel / TDX", "INFO", ("dmesg",),
      (r"TDX not supported by the host platform",),
      "The kernel's Intel TDX host code logs this whenever the CPU lacks TDX host support."),
    R("aer-firmware", "Firmware keeps PCIe error reporting (AER)", "Platform / firmware", "INFO", ("dmesg",),
      (r"_OSC: platform does not support \[[^\]]*AER",),
      "The firmware does not hand AER to the kernel, so PCIe link errors go unreported; a clean dmesg is not proof of "
      "a clean PCIe link."),
    R("unit-directory-mode", "A unit's directory has another mode than its unit asks", "Boot / systemd", "INFO",
      ("journal",),
      (r"Directory '[^']+' already exists but the mode is different\. \(File system: \d+ \w+Mode: \d+\)",),
      "systemd found the unit's directory there and left its mode alone; the entry names the directory and both modes.",
      idents=r"systemd"),
    R("fan-speed", "No fan speed from the board", "Platform / firmware", "INFO", ("inxi",),
      (r"Fan Speeds \(rpm\): N/A",),
      "No driver exposes the board's fan tachometers, so inxi states N/A; a GPU's own fan speed can follow it."),
    R("usb-lpm", "USB link power management (LPM) off", "USB", "INFO", ("dmesg",),
      (r"We don't know the algorithms for LPM", r"No LPM exit latency info found"),
      "The kernel leaves LPM off for a USB host or device that states no exit latencies."),
    R("egistec", "Fingerprint reader without a driver", "Input / fingerprint", "INFO", ("dmesg",),
      (r"idVendor=1c7a, idProduct=0577",),
      "libfprint lists the EgisTec EH577 (1c7a:0577) as unsupported, so the sensor enumerates but no driver binds."),
    R("hid-joystick", "A Keychron keyboard or receiver exposes a HID joystick interface", "Input / HID", "LOW",
      ("dmesg",), (r"Joystick \[Keychron",),
      "The device presents a joystick interface that SDL and Proton games can take for a game controller.",
      "Add the device's VID/PID pairs to SDL_GAMECONTROLLER_IGNORE_DEVICES for the session.",
      mitigated_by=r"SDL_GAMECONTROLLER_IGNORE_DEVICES", covers="ids", task="Hide the HID joystick from SDL",
      done="ry-verify reports each device's IDs in SDL_GAMECONTROLLER_IGNORE_DEVICES"),
    R("usb-volume", "USB audio device reports a tiny hardware volume range", "Audio / USB", "INFO", ("dmesg",),
      (r"Unlikely small volume range",),
      "The device states a volume range under 1 dB, so the kernel takes its scale for linear or custom and warns on "
      "every probe, whatever the mixer; WirePlumber's soft mixer (api.alsa.soft-mixer) takes over a slider that "
      "barely acts."),
    R("jack-server", "A JACK server is installed beside PipeWire", "Audio / JACK", "LOW", ("inxi",),
      (r"Server-\d+: JACK",), "Its package, jack2 or jack, provides libjack, so JACK clients bypass PipeWire.",
      "Replace the JACK server with pipewire-jack.", mitigated_by=r"pipewire-jack",
      task="Replace the JACK server with pipewire-jack", done="inxi lists no JACK server"),
    R("sched-ext", "A sched_ext BPF scheduler ran", "CPU / scheduler", "LOW", ("dmesg",),
      (r'sched_ext: BPF scheduler "[^"]*" (?:enabled|disabled)\b',),
      "A BPF scheduler took over from the kernel's own scheduler for some or all tasks; this host's profile runs "
      "without sched_ext, so a service or a user started it.",
      "See what started it with `journalctl -b -g 'sched_ext|scx'` (`-b -1` for the previous boot) and stop it unless "
      "it is meant to run."),
    R("cpu-vulnerable", "The CPU reads as vulnerable", "CPU / security", "LOW", ("dmesg", "inxi"),
      (rf"^{CPU_FLAWS} ?: (?:User space: )?Vulnerable\b", r"\bType: \S+ status: (?:KVM: |Processor )?[Vv]ulnerable\b"),
      "The kernel has no full protection in force against the weakness the line names. `No microcode` means that the "
      "loaded revision lacks what the protection needs, even one that the boot has just updated. The protections "
      "against the other weaknesses stay in force.",
      "Keep the mitigations on. Update the system and the BIOS, reboot and read the state again. While the newest "
      "microcode still leaves it open, ask the board's vendor which firmware release closes it.",
      task="Close the CPU vulnerability with a microcode or BIOS update",
      done="No file in /sys/devices/system/cpu/vulnerabilities reads Vulnerable"),
    R("clocksource", "The kernel does not keep time by the TSC", "CPU / clock", "LOW", ("dmesg", "inxi"),
      (r"\bMarking (?:clocksource '?tsc\S*|TSC) (?:as )?unstable\b|\bTSC found unstable\b",
       r"\bKernel: \S+ .*\bclocksource: (?!tsc\b|kvm-clock\b|N/A)\w"),  # inxi's System line: the one in use
      "The kernel judged the CPU's time stamp counter unreliable and reads a slower clock, such as hpet. Programs that "
      "ask for the time often, as games do for every frame, then run slower.",
      "Read the reason on the line, update the BIOS and boot again. Do not force the counter with `tsc=reliable`: that "
      "hides a clock that drifts.", cites=r"^Clocksource: ",
      task="Find why the kernel dropped the TSC", done="The current clock source reads tsc"),
    R("cpu-ceiling", "CPU frequency limit below the CPU's own", "CPU / frequency", "LOW", ("inxi",),
      (r"\bmin/max: \d[\d:]*/(\d[\d:]*) .*?\bsc-(?:min/max: \d[\d:]*/|max: )(?!\1(?!\S))\d",),  # where they differ
      "The cpufreq policy caps the clock below the maximum the CPU states, so no load can reach it. cpupower, a tuning "
      "service or a tool lowered it; ry-install sets no such cap. A low reading at idle is none either.",
      "Find what wrote the cap and remove it.",
      task="Find what caps the CPU frequency", done="scaling_max_freq equals cpuinfo_max_freq on every policy"),
    R("cpu-driver", "amd-pstate could not take over the CPU frequency", "CPU / frequency", "LOW", ("dmesg",),
      ((r"^amd[_-]pstate: (?:.* value is incorrect|failed to register with return -|the _CPC object is not present"
        r"|The CPPC feature is supported but currently disabled)"),),
      "The firmware gave the driver no usable performance table (CPPC), so another driver or none sets the clock, and "
      "the profile's governor and energy preference do not apply.",
      "Turn CPPC on in the BIOS, or load its defaults and update it; ry-verify checks the driver's state.",
      cites=r"^amd_pstate status\b",
      task="Give amd-pstate its firmware table", done="ry-verify reads the amd_pstate status as active"),
    R("driver-failed", "A driver did not start its device", "Kernel / drivers", "LOW", ("dmesg",),
      (r"\bprobe with driver \S+ failed with error -\d",),
      "The device the line names has no working driver in this boot.",
      "Look above the line for the reason the driver gives. Shut down, cut the power for a minute and start again, as "
      "a card that hangs can keep its state through a reboot.",
      task="Bring the device back", done="The driver starts its device"),
    R("usb-host-died", "A USB controller died", "USB", "LOW", ("dmesg",),
      (r"\bxHCI host controller not responding, assume dead\b",),
      "The kernel gave up on a USB controller, and every device on it is gone until the next boot.",
      "Reboot, then find the device that was plugged in or woken just before the line.",
      task="Find what stopped the USB controller", done="No USB controller dies"),
    R("net-tx-timeout", "A network card stopped sending", "Network", "LOW", ("dmesg",),
      (r"\bNETDEV WATCHDOG: .*\btransmit queue \d+ timed out",),
      "A transmit queue stood still until the kernel's watchdog ran out, and the driver reset the card. The link drops "
      "for that time.",
      "Check the cable, the card's firmware and the driver's messages around the line.",
      task="Find why the network card stalled", done="No transmit queue times out"),
    R("iommu-fault", "A device touched memory it may not", "PCI and IOMMU", "LOW", ("dmesg",),
      (r"\bAMD-Vi: Event logged \[(?!RMP_)\w",),
      "The IOMMU logged an access of a device that its driver did not allow. The line names the device by its PCI "
      "address and what it tried.",
      "Find the device with `lspci -s` and its PCI address, then update its firmware and the kernel. Keep `iommu=pt`.",
      task="Name the device behind the IOMMU fault", done="The IOMMU logs no fault"),
    R("log-gap", "The logs have gaps", "Logging", "WATCH", ("dmesg", "journal"),
      (r"/dev/kmsg buffer overrun, some messages lost", r"^audit: (?:audit_lost=[1-9]|backlog limit exceeded)"),
      "Messages came faster than journald or the audit subsystem took them, and some are gone. Quiet logs around that "
      "time prove nothing.",
      "Watch for what floods the log just before the line."),
    R("journal-unclean", "The journal was not closed cleanly", "Logging", "WATCH", ("dmesg", "journal"),
      (r"\.journal corrupted or uncleanly shut down, renaming and replacing",),
      "The session before ended without a clean stop, as after a power cut, a freeze or a held power button, or the "
      "file was damaged. Its last messages can be missing.",
      "If nobody cut the power, read the end of that boot with `journalctl -b -1 -e` and the reset reason in dmesg."),
    R("recovery-copies", "No recovery copy of a boot file", "Boot / recovery", "WATCH", ("verify",),
      (r"^No \S+ or \.ry\.orig copies in ",),
      "ry-install keeps a copy of each boot file it rewrites, and ry-verify found none, so this disk holds no earlier "
      "file to go back to. Copies kept elsewhere do not show here.",
      "Before the next install or kernel update, test a live USB, and keep a copy of `/boot/loader/entries` and of the "
      "images that boot on another disk."),
    R("wifi-tx-cap", "Wi-Fi TX power capped by the access point", "Network / Wi-Fi", "WATCH", ("dmesg",),
      (r"Limiting TX power to \d+",), "The access point advertises a transmit-power limit and the driver applies it.",
      "Watch for a lower cap after router or firmware changes."),
    R("wifi-drop", "Wi-Fi link ended", "Network / Wi-Fi", "WATCH", ("dmesg",),
      (rf"^{NETDEV}: (?:deauthenticat|disassociat)(?:ed|ing) from ", rf"^{NETDEV}: Connection to AP \S+ lost"),
      "The link to the access point ended: one side deauthenticated or disassociated, or the access point stopped "
      "answering; the reason code names the cause, and an access point that restarts ends every link.",
      "Watch for links that end at other times than the access point's restarts."),
    R("wifi-regdom", "Wi-Fi link downgraded to a lower mode", "Network / Wi-Fi", "WATCH", ("dmesg",),
      (r"regulatory prevented using AP config, downgraded",),
      "The regulatory rules in force or the card's own limits did not allow the channel configuration the access point "
      "advertises, so the link came up in a lower mode: at boot, before the country code applies, or at every "
      "connection of a 160 MHz card to a 320 MHz access point.",
      "If the card supports the access point's channel width, watch for a link that stays downgraded once the country "
      "code is set; ry-verify checks the regulatory domain.",
      cites=r"^Regulatory domain: "),
    R("wifi-mcu-timeout", "Wi-Fi firmware message timeouts", "Network / Wi-Fi", "WATCH", ("dmesg",),
      (r"\bmt79\d\d\w* \S+: Message [0-9a-f]+ \(seq \d+\) timeout",),
      "The Wi-Fi card's firmware did not answer the driver in time. Unless the card is still starting, suspended, or "
      "already being reset, the driver then resets it, which drops the link.",
      "If Wi-Fi drops, check that the driver's ASPM is off; ry-verify checks the setting.",
      cites=r"^mt79\d\d\w*\.disable_aspm\b"),
    R("link-down", "Wired network link down", "Network / Ethernet", "WATCH", ("dmesg",),
      (rf"(?<!\S){NETDEV}: (?:NIC )?(?:Link|{HIDDEN}) is Down",),
      "A port that later logs `Link is Up` was negotiating; one that never does has no cable or link partner.",
      "Watch for a cabled port that stays down."),
    R("fat-dirty", "FAT volume not cleanly unmounted", "Storage / FAT", "WATCH", ("dmesg",),
      (r"\bFAT-fs \([^)]+\): Volume was not properly unmounted",),
      "The volume's dirty flag was set at mount: the session before did not unmount it, or the flag was never "
      "cleared; the EFI system partition is the usual one.",
      "Watch for it on every boot; `fsck.fat -a` on the unmounted volume clears a stale flag."),
    R("nvme-polled", "NVMe request done without its interrupt", "Storage / NVMe", "WATCH", ("dmesg",),
      (r"nvme\d+: I/O (?:tag )?\d+ .*\bQID \d+ timeout, completion polled",),
      "The drive had completed the request, but the driver saw no interrupt for it and found it done only when it "
      "timed out, by default after 30 s, or after 60 s on the admin queue (QID 0); the timeout itself failed no I/O.",
      "Watch for more: each can stall the boot or a program for that long."),
    R("start-failed", "A start attempt failed before this boot", "Boot / platform", "WATCH", ("dmesg",),
      (rf"{RESET_REASON}{FAILED_START}",),
      "After the previous boot, a start did not finish before the platform's failed-boot timer expired, so the "
      "platform reset the machine and started it again; the line does not tell how the previous boot ended.",
      "Watch for it on later boots; starts that fail often point to the firmware or the hardware."),
    R("machine-check-corrected", "Corrected or deferred hardware error", "CPU / memory", "WATCH", ("dmesg",),
      ((r"\[Hardware Error\]: (?:(?:Corrected|Deferred) error, no action required|event severity: corrected"
        r"|CPU \d+: Machine Check(?: Exception)?: [0-9a-f]+ Bank \d+: [89cd])"),),
      "The hardware corrected an error, or marked damaged data that nothing has used; the kernel asks for no action.",
      "Watch for more: errors that repeat point to unstable memory, an undervolt, or failing hardware.",
      context=(r"\[Hardware Error\]: ",)),
    R("ipv6-off", "IPv6 administratively disabled", "Network / IPv6", "SETTING", ("dmesg",),
      (r"IPv6: Loaded, but administratively disabled",), "ipv6.disable=1 on the kernel command line."),
    R("cstate-cap", "CPU idle states limited", "CPU / idle", "SETTING", ("dmesg",),
      (r"processor limited to max C-state",), "processor.max_cstate on the kernel command line."),
    R("cmdline-twice", "Kernel options given twice", "Boot", "SETTING", ("dmesg",),
      (r"^(?:Kernel )?[Cc]ommand line: (?:.* )?((?>[^\s=]+=\S+)) (?:.* )?\1(?!\S)",),
      "An option stands on the kernel command line twice with one value, as where sdboot-manage joins "
      "`/etc/kernel/cmdline` and LINUX_OPTIONS, to both of which ry-install writes the profile's options. The last "
      "copy counts, so equal ones change nothing; ry-verify reports a managed option that another value follows."),
    R("cmdline", "Kernel command line", "Boot", "NOTE", ("dmesg",),
      (r"^(?:Kernel )?[Cc]ommand line:", r"^Unknown kernel command line parameters "),
      "The command line the kernel booted with, and the parameters it passes on to userspace."),
    R("memmap", "Firmware memory map, ACPI table reservations", "Boot / firmware", "NOTE", ("dmesg",),
      (r"BIOS-e820:", r"^e820: ", r"^ACPI: .*(?:table|Reserving)", r"reserve setup_data"),
      "Boilerplate printed on every boot."),
    R("pnp-reserve", "PNP0C02 resource reservations", "Boot / ACPI", "NOTE", ("dmesg",),
      (r"system 00:\w+: \[(?:mem|io) .*\] (?:has been|could not be) reserved", r"PNP0C02", r"Could not reserve \[mem"),
      "Boilerplate printed on every boot."),
    R("pci-crs", "PCI host bridge windows from ACPI", "Boot / PCI", "NOTE", ("dmesg",),
      (r'host bridge windows from ACPI; if necessary, use "pci=(?:nocrs|use_crs)"',),
      "Printed on every x86 boot with ACPI; the closing request to report a bug is part of the standard message."),
    R("mitigations", "CPU vulnerability mitigations", "CPU / security", "NOTE", ("dmesg",),
      ((r"(?i)\b(?:spectre|meltdown|mmio stale data|retbleed|speculative store bypass|register file data sampling"
        r"|transient scheduler attacks|speculative return stack overflow)\b.*"
        r"(?:mitigation|vulnerable|not affected|disabled)"),
       r"\b(?:MDS|TAA|SRBDS|GDS|SRSO|RFDS|ITS|TSA|VMSCAPE|L1TF|SSB|BHI):", r"(?i)\bmitigations?: "),
      "Posture lines printed on every boot; inxi's Vulnerabilities block summarizes them."),
    R("xhci-quirks", "xHCI quirk masks", "USB", "NOTE", ("dmesg",), (r"xhci_hcd .*(?:hcc params|quirks)",),
      "Boilerplate printed on every boot."),
    R("drm-panic", "DRM panic screen registered", "GPU / DRM", "NOTE", ("dmesg",),
      (r"Registered \d+ planes with drm panic",),
      "Boilerplate printed on every boot by a kernel built with the DRM panic screen."),
    R("amdgpu-optional", "amdgpu optional features", "GPU / amdgpu", "NOTE", ("dmesg",),
      ((r"^(?!.*(?:\*ERROR\*|in kfd)).*\bamdgpu\b.*(?:not supported|is not available|runtime pm is manually disabled)"),
       r'Optional firmware "[^"]+" was not found'),
      "Optional firmware or features absent on this GPU; boilerplate. A failed direct firmware load concerns required "
      "firmware and is not boilerplate."),
    R("unmet-conditions", "systemd unmet conditions", "Boot / systemd", "NOTE", ("dmesg",),
      ((r"was skipped because (?:no trigger condition checks were met|of an unmet condition check|all trigger "
        r"condition checks failed)"), r"skipped, (?:no trigger condition checks were met|unmet condition check )"),
      "Units skipped by design on this system (no TPM measurement, no hibernation, and similar)."),
    R("audit", "Audit subsystem", "Kernel / audit", "NOTE", ("dmesg",),
      (r"^(?!.*(?:DENIED|denied|res=failed)).*\baudit[:(]",),  # a denial or a failed result is no boilerplate
      "Boilerplate printed on every boot."),
    R("reset-reason", "Previous reset reason: a reboot or power-off", "Boot / platform", "NOTE", ("dmesg",),
      (rf"{RESET_REASON}(?:{ROUTINE_RESET})",),
      "How the previous boot ended, as the platform recorded it: a reset the system asked for."),
    R("secure-boot", "Secure Boot state", "Boot / Secure Boot", "NOTE", ("dmesg",),
      (SECURE_BOOT,), "The firmware's Secure Boot state."),
    R("call-trace", "Kernel call traces", "Kernel", "NOTE", ("dmesg",),
      (r"Call Trace:", r"\binvoked oom-killer: ", r"^sysrq: Show ", r"^NMI backtrace for cpu \d", r"^task:.+ state:\w"),
      "Stack traces the kernel prints below a splat, an OOM report, or a hung-task report, or on a SysRq request; the "
      "line that heads each one names the event."),
    R("unit-failed", "A systemd unit failed", "Services", "LOW", ("journal",),
      (UNIT_FAILED, r"Failed to start "), "",
      "Check `systemctl --failed` and read each unit's journal in the boot it failed in; {s:sec-3} lists the commands.",
      idents=r"systemd"),
)  # fmt: skip
del R
COMPILED = {r.key: [re.compile(p) for p in r.patterns] for r in RULES}
CONTEXT = {r.key: [re.compile(p) for p in r.context] for r in RULES}
LEAD = {r.key: [re.compile(p) for p in r.lead] for r in RULES}
IDENT_RES = {r.key: re.compile(r.idents) for r in RULES if r.idents}
ERROR_RULES = (
    "kernel-splat", "kernel-trace", "kernel-taint", "gpu-hang", "storage-errors", "machine-check", "oom-kill",
    "reset-abnormal", "core-dump",
)  # fmt: skip
# The error classes journalctl -k shows, systemd-oomd's kills aside; resets and core dumps have their own actions.
KERNEL_ERRORS = ERROR_RULES[:7]
TRACE_HEADS = ("kernel-splat", "kernel-trace", "call-trace")  # the rules whose lines, traces aside, head a call trace
LONE_TRACE = next(r for r in RULES if r.key == "kernel-trace")  # takes a trace that none of them heads
OOM_RULE = next(r for r in RULES if r.key == "oom-kill")  # takes systemd's OOM_RESULT entries too
# Error classes the boot's dmesg shows, but not the capture's journal, as the kernel states them at info or emergency
# level; a hardware error the firmware reports is at error level, and in both.
BOOT_ONLY = {"reset-abnormal": "an abnormal reset", "machine-check": "hardware errors"}  # as the verdict names them
# Identifiers that make a quote traceable to one machine or person, with the placeholder mask() puts in their place.
HEX_BEFORE, HEX_AFTER = r"(?<![0-9A-Fa-f])", r"(?![0-9A-Fa-f])"  # not \b, which an underscore (dev_AC_80_) hides
UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
RUN_IDENTITY = re.compile(  # both tools log it from 7.314.0 on; a value the run could not read is unknown
    rf"boot_id=(?P<boot_id>{UUID}|unknown) kernel=(?P<kernel>\S+) "
    r"script_sha256=(?P<script_sha256>[0-9a-f]{64}|unknown) root_dev=(?P<root_dev>\S+) entry=(?P<entry>.+)"
)
NIL_UUID = r"0{8}-0{4}-[0-9]0{3}-[0-9a-fA-F]0{3}-0{12}"  # the nil UUID, or a placeholder with only version and variant
UNIT_DASH = r"\\x2d"  # systemd escapes "-" in unit names, as in dev-disk-by\x2duuid-1a2b3c4d\x2d5e6f…
NIL_UUID_UNIT = NIL_UUID.replace("}-", "}" + UNIT_DASH)  # the nil UUID as a unit name spells it
H16, V4 = r"[0-9A-Fa-f]{1,4}", r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}"
IPV4_PLACEHOLDER = "[IPv4]"  # the placeholder mask() spares a fact, where four dotted numbers are a version
# The characters of a word in any script: \w lacks an accent or a vowel sign that stands on its own (u and U+0308, or in
# Hindi and Thai) and a joiner between letters, so past Latin all count but the blocks of punctuation and of symbols.
WORD = r"\w\u0300-\u1fff\u200c\u200d\u2c00-\u2dff\u3021-\ufe2f\ufffd\U00010000-\U0010ffff"
# The login a home directory names, of 3 characters or more: a shorter one, such as "a", is also a word. One without a
# letter or an underscore, as 1.5 or 2026-12-21, which useradd takes too, is also a version or a date.
HOME_LOGIN = re.compile(rf"/home/(?=[\d.+-]*[^\W\d])([{WORD}.][{WORD}.+-]+?[{WORD}+-])\.?(?![{WORD}.+-])")
# What stands before a login: no character of a word, or the escape of a separator, which ends in one: \x2d in a unit
# name, \040 in fstab, %20 in a URL.
LOGIN_BEFORE = r"(?:(?<!\w)|(?<=\\x[0-9a-f]{2})|(?<=\\[0-7]{3})|(?<=%[0-9A-Fa-f]{2}))"
LOGINS_MAX = 32  # logins mask() hides by name: each is one more alternative at every word of every quote
IPV6 = (  # the full and the compressed forms, and an IPv4 address embedded after six groups or after ::, as ::ffff:
    rf"(?:{H16}:){{7}}{H16}|(?:{H16}:){{1,7}}:|(?:{H16}:){{1,6}}:{H16}|(?:{H16}:){{1,5}}(?::{H16}){{1,2}}"
    rf"|(?:{H16}:){{1,4}}(?::{H16}){{1,3}}|(?:{H16}:){{1,3}}(?::{H16}){{1,4}}|(?:{H16}:){{1,2}}(?::{H16}){{1,5}}"
    rf"|{H16}:(?::{H16}){{1,6}}|:(?::{H16}){{1,7}}|(?:(?:{H16}:){{1,5}}|:):(?:{H16}:){{0,5}}{V4}"
    rf"|(?:{H16}:){{6}}{V4}"
)
# Not after ::, nor right after a group of 1 to 4 hex digits and its colon, as in the tail of 1:2:3:4:5:6:7:8:9.
NOT_AFTER_GROUP = "(?<!::)" + "".join(rf"(?<!\b[0-9A-Fa-f]{{{n}}}:)" for n in range(1, 5))
# Nor within a longer run of groups: a colon ends an address, as in fe80::1: timed out, unless another colon or a whole
# group follows, and a period does, unless three numbers follow, the rest of an embedded IPv4 address.
NOT_BEFORE_GROUP = rf"(?!\w|::|:{H16}(?!\w)|(?:\.\d{{1,3}}){{3}})"
ZONE = rf"%[\w.]+(?:-(?!{IPV6})[\w.]*)*"  # up to a hyphen before another address
# An address with its zone, as fe80::1%wlan0; or eight groups, the first of four digits, before a port of up to four,
# which reads as a ninth.
IPV6_ADDRESS = (
    rf"(?:(?:{IPV6})(?:{ZONE}|{NOT_BEFORE_GROUP})"
    rf"|[0-9A-Fa-f]{{4}}:(?:{H16}:){{6}}{H16}(?=:\d{{1,4}}{NOT_BEFORE_GROUP}))"
)
MAC = rf"{HEX_BEFORE}(?:[0-9A-Fa-f]{{2}}:){{5}}[0-9A-Fa-f]{{2}}{HEX_AFTER}"  # the colon form
# An email address, its name redacted or not (john.<username-redacted>@…), but not a systemd unit: getty@tty1.service.
# It ends before a digit, an underscore or an accented letter too, unless more labels follow: vpn@my.conf_1.service.
EMAIL = re.compile(
    rf"(?<![{WORD}.%+-])(?:[{WORD}.%+-]*<[\w-]+>|[{WORD}.%+-]+)@(?:[\w-]+\.)+"
    r"(?!(?:service|socket|timer|target|mount|slice|scope)(?![A-Za-z]))[A-Za-z]{2,}(?![A-Za-z]|\w[\w-]*\.\w)"
)
IDENTIFIERS = (
    (re.compile(rf"root=UUID=(?!{NIL_UUID}){UUID}"), "root=UUID=[root UUID]"),  # the root filesystem, root=UUID=
    (re.compile(rf"\buuid: (?!{NIL_UUID}){UUID}"), "uuid: [DMI UUID]"),  # the DMI system UUID
    (re.compile(rf"{HEX_BEFORE}[0-9a-fA-F]{{8}}-[0-9a-fA-F]{{4}}-domain"), "<USB4 domain ID>-domain"),
    (re.compile(rf"{HEX_BEFORE}(?!{NIL_UUID}){UUID}{HEX_AFTER}"), "[UUID]"),  # any other UUID
    # and one with underscores, as in a KDE Connect ID or the D-Bus path of a bolt device
    (re.compile(rf"{HEX_BEFORE}(?!{NIL_UUID}){UUID}{HEX_AFTER}".replace("}-", "}_")), "[UUID]"),
    (re.compile(rf"(?:(?<={UNIT_DASH})|{HEX_BEFORE})(?!{NIL_UUID_UNIT})[0-9a-fA-F]{{8}}"  # a UUID inside a unit name
                rf"(?:{UNIT_DASH}[0-9a-fA-F]{{4}}){{3}}{UNIT_DASH}[0-9a-fA-F]{{12}}{HEX_AFTER}"), "[UUID]"),
    # A FAT or exFAT volume ID and an NTFS serial, where a UUID is named: UUID=, by-uuid/, or by\x2duuid- in unit names.
    (re.compile(rf"(?:(?<=UUID=)|(?<=by-uuid/)|(?<=by{UNIT_DASH}uuid-))"
                rf"(?:[0-9A-Fa-f]{{4}}(?:-|{UNIT_DASH})[0-9A-Fa-f]{{4}}|[0-9A-Fa-f]{{16}})(?![0-9A-Za-z])"), "[UUID]"),
    (re.compile(r"(?<=/log/journal/)[0-9a-f]{32}\b"), "[machine ID]"),  # /var/log/journal and /run/log/journal
    # any other 32 hex digits on their own: a boot entry's name starts with the machine ID, and journalctl's boot ID
    (re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{32}(?![0-9A-Za-z])"), "[128-bit ID]"),
    # USB serial numbers; a root hub's serial is its PCI address, as in SerialNumber: 0000:c5:00.0.
    (re.compile(r"SerialNumber: (?![<\[]|[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]$).+"), "SerialNumber: [serial]"),
    # A Steam Controller's serial, as hid-steam logs it: Steam Controller 'FXA…' connected.
    (re.compile(r"(?:(?<=Steam Controller ')|(?<=Steam Deck '))[^'\s]+"), "[serial]"),
    # A USB sound card's maker, model and serial in its PipeWire names, all but the interface number and what follows: a
    # mapping in an output's or input's name, alsa_output.usb-Focusrite_Scarlett_Solo_USB_Y76Q…-00.HiFi__hw_USB__sink,
    # and at most a counter in the card's own, alsa_card.usb-…-00.2. A surround mapping ends in such a number as well,
    # as in …-00.analog-surround-51.monitor.
    (re.compile(r"(?<=\.usb-)(?:(?<=put\.usb-)[\w.-]+(?<!-surround)(?=-[0-9a-f]{2}\.)"
                r"|[\w.-]+?(?=(?:-[0-9a-f]{2}(?:\.\d+)?)?\.?(?![\w.-])))"), "[serial]"),
    # A drive's model and serial, or its WWN or EUI, in a /dev/disk/by-id name and in its unit name: all but -partN,
    # and no device-mapper name (dm-name-cryptroot).
    (re.compile(r"(?<=/by-id/)(?![<\[]|dm-name-)[\w.:#+=@-]+?(?=-part\d+\b|\.?(?![\w.:#+=@-]))"), "[serial]"),
    (re.compile(r"(?<=by\\x2did-)(?![<\[]|dm\\x2dname\\x2d)(?:[\w.:]|\\x[0-9a-f]{2})+?"
                r"(?=\\x2dpart\d+\b|\.(?:device|swap|mount|service)\b|(?![\w.:]|\\x))"), "[serial]"),
    (re.compile(r"(?<=/UDisks2/drives/)\w+"), "[serial]"),  # and in the path UDisks2 gives the drive
    # An IPv6 address with six groups of two digits in a row, as 2a00:11:22:33:44:55:66:0, which read as a MAC address;
    # at most two groups, of four digits and a colon, stand before those six, so a long word is not read to its end.
    (re.compile(rf"(?<!\w|(?<!\.)\.){NOT_AFTER_GROUP}(?=[0-9A-Fa-f:]{{0,10}}{MAC}(?!\w)){IPV6_ADDRESS}"), "[IPv6]"),
    (re.compile(rf"{HEX_BEFORE}(?:[0-9A-Fa-f]{{2}}_){{5}}[0-9A-Fa-f]{{2}}{HEX_AFTER}"), "[BT MAC]"),  # underscore form
    (re.compile(MAC), "[MAC]"),
    (re.compile(rf"{HEX_BEFORE}(?:[0-9A-Fa-f]{{2}}-){{5}}[0-9A-Fa-f]{{2}}{HEX_AFTER}"), "[MAC]"),  # IEEE's dash form
    (re.compile(r"(?<=\b(?:en|wl|ww)x)[0-9a-f]{12}\b"), "[MAC]"),  # in a NIC's name by MAC, as enx00e04c680001
    (re.compile(rf"/home/(?!<)[{WORD}.@+-]+"), "/home/<user>"),  # with a domain, as SSSD may name it: /home/a@AD
    # A NetworkManager keyfile's name, its connection's: a Wi-Fi network's SSID unless renamed, as Chris' Net. It ends
    # at what ry-verify's permission row or NetworkManager's load warning puts after it, else at a quote before ": " or
    # a line's end, else at a quote before a colon, at ": ", or at a line's end, else at a quote no word character
    # follows, else at the next slash, short of the blanks before it, as another path stands there.
    (re.compile(r"(?<=/system-connections/)(?:[^/\n]+(?=\.nmconnection\b)"
                r"|[^/\n]+?(?=: (?:[0-7]+ [^:\n]+:[^:\n]+ \((?:un)?expected|stat (?:failed|output)|sudo cache lapsed)"
                r"|\"(?:: failed|$|\n))"
                r"|[^/\n]+?(?=[\"'](?:: |$|\n))|[^/\n]+?(?=[\"']:|: |$|\n)"
                r"|[^/\n]+?(?=[\"'](?!\w))|[^/\s](?:[^/\n]*[^/\s])?)"), "[connection]"),
    # Any other IPv6 address, also after a label's colon (src:fe80::1) and an ellipsis, but not after a lone period: the
    # last number of 10.0.0.2::80 and the c of ring.c::add() start none.
    (re.compile(rf"(?<!\w|(?<!\.)\.){NOT_AFTER_GROUP}{IPV6_ADDRESS}"), "[IPv6]"),
    # Four dotted numbers after a word character, ., -, :, /, or inxi's v:, or before a word character or a fifth
    # number, are a version, as in linux-firmware-1.20.3.4; after // they are a URL's host, and after -, :, or / before
    # a port, as in sshd@3-10.0.0.2:22-…, an address.
    (re.compile(rf"(?:(?<=//)|(?<!\bv: )(?<![\w.:/-])|(?<=[-:/])(?={V4}:\d+(?!\.?\d)))"
                rf"{V4}(?!\w|\.\d)"), IPV4_PLACEHOLDER),
    (EMAIL, "[email]"),
)  # fmt: skip
# The placeholders mask() writes, and those cachyos-bugreport.sh writes (<username-redacted>, <ipv4-redacted>, …).
PLACEHOLDER = re.compile(
    "|".join(sorted({re.escape(t) for _, p in IDENTIFIERS for t in re.findall(r"\[[^\]]+\]|<[^>]+>", p)}, reverse=True))
    + r"|<[\w-]+-redacted>"
)
# The identifiers a cut can end early, as they run on from a fixed start, and email addresses: beside a dropped escape,
# sanitize() keeps each as it is, nothing inside it masked, and the joined text masks it whole.
CUT_EARLY = ("SerialNumber: [serial]", "[serial]", "/home/<user>", "[connection]", "[email]")
WHOLE = re.compile("(" + "|".join(f"(?:{p.pattern})" for p, mark in IDENTIFIERS if mark in CUT_EARLY) + ")")
# About five lines of monospace; past that, a line is a data dump (a hex buffer, a long command line).
QUOTE_LIMIT = 400  # characters of a log line quoted in the report; the rest is cut with an ellipsis
# Escape sequences a program may have written into a log: CSI, 7- or 8-bit; OSC, DCS, SOS, PM, and APC strings, 7- or
# 8-bit, up to their terminator (an 8-bit one holds no introducer, so a line of introducers is read once); and the
# other escapes, as ESC ( B in tput sgr0.
ANSI_ESCAPE = re.compile(
    r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|\x1b[\]PX^_][^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)"
    r"|[\x90\x98\x9d-\x9f][^\x07\x1b\x90\x98\x9c-\x9f]*(?:\x07|\x1b\\|\x9c)|\x1b[ -/]*[0-~]"
)
# C0 and C1 controls but tab and newline, line and paragraph separators, format characters (Unicode 16's category Cf:
# marks that hide or reorder text, tags, number signs), surrogates.
CONTROL = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f-\x9f\xad\u0600-\u0605\u061c\u06dd\u070f\u0890\u0891\u08e2\u180e\u200b-\u200f"
    r"\u2028-\u202e\u2060-\u2064\u2066-\u206f\ufeff\ufff9-\ufffb\U000110bd\U000110cd\U00013430-\U0001343f"
    r"\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0001\U000e0020-\U000e007f"
    r"\ud800-\udfff\ue000-\ue002]"  # and LITERAL's stand-ins, which from a log would print as ` * and {
)
FFFD = "\ufffd"  # the replacement character: a control above, or a byte that is not UTF-8, reads as it


def mask(text: str, *, fact: bool = False) -> str:
    """Return text with every identifier and each login replaced by a placeholder, for quoting."""
    text = EMAIL.sub("[email]", text)  # first: no placeholder put in inside an address, as for a UUID, hides it
    if STATE.root_uuid:
        root = STATE.root_uuid.replace("-", rf"(?:-|{UNIT_DASH})")  # also as a unit name spells it
        text = re.sub(root, "[root UUID]", text, flags=re.IGNORECASE)
        # another one after root=UUID= is not the root's, as in a stale boot entry
        text = re.sub(rf"root=UUID=(?!{NIL_UUID}){UUID}", "root=UUID=[UUID]", text)
    for pattern, placeholder in IDENTIFIERS:
        if not (fact and placeholder == IPV4_PLACEHOLDER):
            text = pattern.sub(placeholder, text)
    if STATE.logins:  # last, so that a login splits no identifier; a placeholder, group 1, stays as it is
        text = STATE.logins.sub(lambda m: m[1] or "<user>", text)
    return text


def sanitize(text: str, *, fact: bool = False) -> str:
    """Return text with ANSI escapes removed, then masked, with controls and lone surrogates shown as U+FFFD."""
    if len(parts := ANSI_ESCAPE.split(text)) == 1:
        return CONTROL.sub(FFFD, mask(text, fact=fact))
    # each side of a dropped escape is masked on its own but for the identifiers in WHOLE, then the joined text, so an
    # identifier or login the escape glued to a word or split in two is masked either way; where it cuts an identifier
    # and a side's part of it gets a placeholder of its own (part of an IP address that reads as one; a login the
    # identifier holds where WHOLE does not take that part, as in a UUID, past a cut in /by-id/ or the name after it,
    # or in an email's domain), the placeholder can stay and the rest show
    sides = (piece if n % 2 else mask(piece, fact=fact) for part in parts for n, piece in enumerate(WHOLE.split(part)))
    return CONTROL.sub(FFFD, mask("".join(sides), fact=fact))


ESCAPE_START = re.compile(r"[\x1b\x90\x98\x9b\x9d-\x9f]")  # what opens an ANSI escape, 7- or 8-bit


def sanitized_head(text: str, keep: int) -> str:
    """Return text sanitized; past SCAN_LIMIT, only its head through a blank, when that holds over keep characters."""
    blank = text.rfind(" ", keep, SCAN_LIMIT) if len(text) > SCAN_LIMIT else -1
    if blank > 0 and not ESCAPE_START.search(text):  # an escape can span the blank
        head = sanitize(text[: blank + 1])  # with the blank, so only a mask that runs over blanks meets the cut
        if len(head) > keep:  # its first keep characters read as the whole text's but for a keyfile name over the cut
            return head
    return sanitize(text)


RUNS_ON = re.compile(r"SerialNumber: |/system-connections/")  # what opens an identifier that can hold blanks


def sanitized_tail(text: str, keep: int) -> str:
    """Return text sanitized; past SCAN_LIMIT, only its tail from a blank on, when that holds over keep characters."""
    blank = text.find(" ", len(text) - SCAN_LIMIT, len(text) - keep) if len(text) > SCAN_LIMIT else -1
    # an escape can span the blank, and so can an identifier that holds blanks, whose end would show
    if blank > 0 and not ESCAPE_START.search(text) and not RUNS_ON.search(text, 0, blank + 1):
        tail = sanitize(text[blank:])
        if len(tail) > keep:  # its last keep characters read as the whole text's
            return tail
    return sanitize(text)


def quote(text: str) -> str:
    """Return a log line sanitized and cut to QUOTE_LIMIT characters."""
    text = sanitized_head(text, QUOTE_LIMIT)
    return text if len(text) <= QUOTE_LIMIT else text[: QUOTE_LIMIT - 1] + "…"


def clip(text: str, limit: int) -> str:
    """Return text cut to at most limit characters, with an ellipsis when cut."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    word = (cut if text[limit - 1] == " " else cut.rsplit(" ", 1)[0]).rstrip(" ,;:")
    return (word if len(word) >= limit // 2 else cut.rstrip(" ")) + "…"


def clip_start(text: str, limit: int) -> str:
    """Return text cut from its start to at most limit characters, with an ellipsis first, keeping its end whole."""
    if len(text) <= limit:
        return text
    cut = text[len(text) - limit + 1 :]
    word = (cut if text[len(text) - limit] == " " else cut.split(" ", 1)[-1]).lstrip(" ")
    return "…" + (word if len(word) >= limit // 2 else cut.lstrip(" "))


# A hint or ry-install record that names commands takes QUOTE_LIMIT in a command comment; cut shorter, a repair could
# lose a step.
QUOTE_CLIP = 160  # characters of a JSONL record quoted in running text or a command comment: two lines at most
HINT_RECORD = 60  # characters a command comment keeps, at least, of the record a hint is logged under
COMMENT_WIDTH = 110  # characters per comment line in a command block; longer lines would shrink its type


def comment(text: str, keep: int = -1) -> list[str]:
    """Return text as fish comment lines of at most COMMENT_WIDTH characters, broken between words.

    A word longer than a line is broken inside it; with keep above 0, text[keep:] takes a line of its own where the
    wrap would split it and it fits one.
    """
    lines = textwrap.wrap(text, COMMENT_WIDTH, initial_indent="# ", subsequent_indent="# ", break_on_hyphens=False)
    tail = text[keep:].strip() if keep > 0 else ""
    if not tail or lines[-1].endswith(tail) or len(tail) > COMMENT_WIDTH - 2:
        return lines
    return [*comment(text[:keep].rstrip()), f"# {tail}"]


# ── ANALYSIS ──────────────────────────────────────────────────────────
# Findings, health checks, log statistics, the boot timeline, and actions, all from the parsed inputs.
JSONL_STREAMS = ("verify", "install")  # the evidence streams of the ry-verify and ry-install logs; the rest, the BR's
LOG_TAGS = ("BR", "VJ", "IJ")  # how a line reference names its log: bug report, ry-verify, ry-install


@dataclass
class Match:
    """One input line attributed to a finding."""

    stream: str  # dmesg, journal, inxi, verify, or install
    no: int  # bug-report line or JSONL line
    text: str  # masked quote
    boot: str = ""
    when: dt.datetime | None = None
    logged: str = field(default="", repr=False)  # a dmesg or journal message as far as the rules read it, not masked


@dataclass
class Finding:
    """A finding, watch item, setting, or boilerplate family with its evidence."""

    key: str
    title: str
    area: str
    severity: str
    explanation: str
    action: str
    matches: list[Match] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    fid: str = ""
    # Where the register links a finding that has no card: its ry-verify section's row or LOG_ANCHOR; for ry-install,
    # its run-summary row (ryi-N), sub-9.2 for the record counts of a log without one, else INSTALL_ANCHOR.
    anchor: str = ""
    # what the records behind a ry-verify finding check: check_name(); the models of the drives behind drive-health
    checks: list[str] = field(default_factory=list)

    def count(self, stream: str, boot: str = "") -> int:
        """Return how many evidence lines come from one stream (and, for the journal, one boot)."""
        return sum(1 for m in self.matches if m.stream == stream and (not boot or m.boot == boot))

    def line_numbers(self) -> tuple[list[int], list[int], list[int]]:
        """Return the evidence's line numbers: in the bug report (dmesg, journal, inxi), ry-verify's, ry-install's."""
        return (
            [m.no for m in self.matches if m.stream not in JSONL_STREAMS],
            [m.no for m in self.matches if m.stream == "verify"],
            [m.no for m in self.matches if m.stream == "install"],
        )

    def first_line(self) -> str:
        """Return the first evidence line reference, as BR 12, VJ 7, or IJ 30."""
        return next((f"{tag} {min(nos)}" for tag, nos in zip(LOG_TAGS, self.line_numbers(), strict=True) if nos), "")

    def lines(self) -> str:
        """Return the evidence line references as ranges: BR 12, 40-41 · VJ 7 (the dash is an en dash)."""
        logs = zip(LOG_TAGS, self.line_numbers(), strict=True)
        return f"{NBSP}· ".join(f"{tag} {cell_ranges(nos)}" for tag, nos in logs if nos)  # no line opens with ·


@dataclass
class Action:
    """An action the findings call for, with its commands and completion test."""

    aid: str
    title: str
    why: str
    commands: list[str]
    done_when: str
    findings: list[str] = field(default_factory=list)  # the IDs of the findings the action answers
    reboots: bool = False  # whether it asks for a reboot, past which journalctl -b no longer means the captured boot


Estimate = tuple[dt.datetime, float]  # the kernel start as estimated, and the estimate's half-width in seconds


class Foreign(NamedTuple):
    """One pairing check that differs: where a ry-verify or ry-install log comes from, as the report words it."""

    words: str  # the verdict's, as house markup: another machine (VJ 4: Intel CPU, not AMD)
    fact: str  # the key fact's: run on another machine (VJ 4: Intel CPU, not AMD)
    line: int  # the log record that shows it; the one that dates the run for a start before the captured boot


class Clocks(NamedTuple):
    """The clocks that can have stamped a run, in seconds since the kernel start by the last of them, the capture's."""

    # that start: the messages' estimate, else the capture time less inxi's uptime; else, with half infinite, no start
    # but the first stamp since that clock's last step
    zero: dt.datetime = dt.datetime.min
    timed: bool = False  # whether it is the messages', so that a stamp of that clock gives a time since it
    half: float = 0.0  # its half-width; a time nearer to it than that can lie on either side of it
    sure: bool = False  # whether the date line states that clock's UTC offset, and inxi's uptime bears its start out
    window: tuple[float, float] = (-math.inf, math.inf)  # the earliest and latest it can be, a second's margin added
    early: tuple[tuple[float, float, float], ...] = ()  # the same by each earlier clock, and how long it ran at most
    prior: float = -math.inf  # the previous boot's last entry
    # whether dmesg has lost the boot and lags inxi's uptime: a sleep lost with it stopped dmesg's clock, or the
    # journal's was set back since the last message, which looks the same
    lags: bool = False
    gone: tuple[float, float] | None = None  # the previous boot's first and last stamp before its clock was set back

    @property
    def odd(self) -> bool:
        """Return whether the previous boot ended on yet another clock, one ahead of the captured boot's."""
        return all(self.prior > clock[1] for clock in (self.window, *self.early))


class Placed(NamedTuple):
    """Where a run lies against the captured boot, as far as the logs settle it: the one answer the report states."""

    # "before" its kernel start, "during" it, or "after" where it is stamped after the capture and a later boot can hold
    # it; "" where one reading puts it before the start and another in the boot, or where inxi's uptime alone, for want
    # of the date line, puts it after the capture
    side: str = ""
    start: float | None = None  # seconds since the kernel start, negative before it; None where the logs leave it open
    end: float | None = None
    sole: bool = True  # whether the clock at the capture alone gave the stamp that places it
    split: bool = False  # whether its own two stamps show two clocks: set back as it ran, or either side of the start
    why: str = ""  # what leaves it without a start
    key: tuple[int, float] = (2, 0.0)  # its place in the timeline: row_key()
    late: float = 0.0  # seconds from the capture to its first stamp, for one stamped after it

    @property
    def lead(self) -> str:
        """Return how long before the kernel start it started, as 20 min before; before alone where that is open."""
        return "before" if self.start is None else f"{duration_text(-self.start)} before"


@dataclass
class Model:
    """Everything the report shows, derived from the inputs."""

    br: BugReport
    vj: VerifyLog
    findings: list[Finding]
    others: list[Finding]  # WATCH, SETTING, NOTE
    milestones: dict[str, float]
    quiet_gap: tuple[float, float] | None
    kernel_start: Estimate | None
    verify_sections: list[tuple[str, str, dict[str, int]]]
    facts: dict[str, str]
    health: list[tuple[str, str, str, str]]
    keyword_entries: dict[str, int]  # journal entries with failure keywords per boot
    actions: list[Action]
    foreign: list[Foreign]  # why the ry-verify log is not this boot's: foreign_log(), [] when it is
    cmdline: tuple[int, list[VerifyItem]] = field(default_factory=lambda: (0, []))  # cmdline_rows()
    ij: InstallLog | None = None  # the ry-install log, when the command line names one
    install_foreign: list[Foreign] = field(default_factory=list)  # why it is not this system's: install_foreign()
    clocks: Clocks = field(default_factory=Clocks)  # boot_clocks()
    verify_at: Placed = field(default_factory=Placed)  # the ry-verify run: place_run()
    install_at: Placed = field(default_factory=Placed)  # the ry-install run
    install_order: str = ""  # its side
    install_first: bool | None = None  # whether ry-install ended before ry-verify started: install_first()
    captures: dict[str, float] = field(default_factory=dict)  # seconds since the kernel start: capture_points()


def consecutive_runs(numbers: Iterable[int]) -> list[tuple[int, int]]:
    """Return the distinct numbers as (first, last) runs of consecutive values, in ascending order."""
    out: list[tuple[int, int]] = []
    for n in sorted(set(numbers)):
        if out and n == out[-1][1] + 1:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


LINE_RUNS = 40  # line ranges a table cell lists per log: about eight lines in a card's column, 43 in the watch table's
RECORD_RUNS = 26  # and a Record cell: 29 lines, so a section's heading and two rows, which stay together, fit a page


def ranges(numbers: Iterable[int], limit: int = 0) -> str:
    """Return numbers as compact ranges: 1, 3 to 5, 9 reads 1, 3-5, 9 (the dash is an en dash)."""
    runs = consecutive_runs(numbers)
    shown = runs[:limit] if limit else runs
    text = ", ".join(f"{a}–{b}" if b > a else str(a) for a, b in shown)
    rest = len(runs) - len(shown)
    return f"{text} and {plural(rest, 'more range')}" if rest else text


def cell_ranges(numbers: Sequence[int], limit: int = LINE_RUNS, digits: int = 6) -> str:
    """Return numbers as up to limit ranges for a cell; past digits digits, where one takes two lines, half as many."""
    return ranges(numbers, limit if max(numbers) < 10**digits else limit // 2)


def plural(n: int, noun: str, nouns: str = "") -> str:
    """Return a count with its noun in the right number: 1 line, 2 lines; nouns gives an irregular plural."""
    return f"{n:,} {noun if n == 1 else nouns or noun + 's'}"


def series(items: Sequence[str]) -> str:
    """Return items as running text: A; A and B; A, B, and C."""
    return " and ".join(items) if len(items) < 3 else f"{', '.join(items[:-1])}, and {items[-1]}"


def secs(t: float) -> str:
    """Return seconds as the report prints them: hundredths with thousands separators, as 1,203.92 s."""
    return f"{t:,.2f} s"


def secs_span(a: float, b: float) -> str:
    """Return a span of seconds as secs() prints them, as 1.25-2.65 s (the dash is an en dash)."""
    return f"{a:,.2f}–{b:,.2f} s"


def not_read(lines: Sequence[int], log: str, *, lead: bool = False) -> str:
    """Return how many lines of a log the parser could not read, as "3 journal lines could not be read"."""
    count = f"{len(lines):,}{NBSP}{log} {'line' if len(lines) == 1 else 'lines'}"
    return f"The parser could not read {count}" if lead else f"{count} could not be read"


def no_journal(m: Model, *, lead: bool = False) -> str:
    """Return how many journal lines the parser could not read, or "no journal entries" when it read every line."""
    if m.br.journal_unparsed:
        return not_read(m.br.journal_unparsed, "journal", lead=lead)
    return "No journal entries" if lead else "no journal entries"


def unread_dmesg(m: Model) -> str:
    """Return the clause that counts the dmesg lines the parser could not read; "" without one."""
    return f"; {not_read(m.br.dmesg_unparsed, 'dmesg')}" if m.br.dmesg_unparsed else ""


def unread_lines(m: Model, boot: str) -> int:
    """Return how many lines of a boot's journal section the parser could not read."""
    first, last = m.br.sections.get(f"journal-{boot}", (1, 0))
    return sum(1 for n in m.br.journal_unparsed if first <= n <= last)


def unread_clause(m: Model, boots: Iterable[str]) -> str:
    """Return the clause that counts the journal lines of these boots the parser could not read; "" without one."""
    lost = [f"{plural(n, 'journal line')} of the {boot} boot" for boot in boots if (n := unread_lines(m, boot))]
    return f"; {series(lost)} could not be read" if lost else ""


def lacks_boot(br: BugReport, boot: str) -> bool:
    """Return whether the bug report holds no log of a journal boot: no line, or the capture script's notice of that."""
    first, last = br.sections.get(f"journal-{boot}", (1, 0))
    head = next((line for n in range(first, last + 1) if (line := br.lines[n - 1]).strip()), "")
    return not head or (JOURNAL_NOTICE.match(head) is not None and not head.startswith("-- "))  # not -- No entries --


def unread_boots(m: Model) -> list[str]:
    """Return the journal boots without an entry read, for an unread line or want of a log: counts say not read."""
    lost = [b for b in ("current", "previous") if unread_lines(m, b) or lacks_boot(m.br, b)]
    return [b for b in lost if not any(e.boot == b for e in m.br.journal)]


def with_login(text: str) -> str:
    """Return a bug-report text with the redacted login put back, as patterns read it; quotes keep the placeholder."""
    return LOGIN_HIDDEN.sub(STATE.login, text) if STATE.login else text


def as_logged(text: str) -> str:
    """Return a text that with_login() completed with the login's placeholder in its place again, for display."""
    return re.sub(rf"\b{re.escape(STATE.login)}\b", "<username-redacted>", text) if STATE.login else text


def has_keyword(text: str) -> bool:
    """Return whether a bug-report text holds a failure keyword, read with the login put back."""
    return KEYWORD_RE.search(with_login(text)) is not None


def match_rule(stream: str, text: str, ident: str = "", *, shutdown: bool = False) -> Rule | None:
    """Return the first rule matching a line of a stream, honoring process and shutdown-window limits."""
    text = with_login(text)
    for rule in RULES:
        if stream not in rule.streams or (rule.window == "shutdown" and not shutdown):
            continue
        if rule.idents and not IDENT_RES[rule.key].fullmatch(ident):
            continue
        if any(p.search(text) for p in COMPILED[rule.key]):
            return rule
    return None


CONTEXT_SPAN = 3  # lines after a match, or after a line claimed with it, that can belong to the same event
TRACE_SPAN = 50  # lines from the one that heads a call trace down to it: modules, registers, other processes' entries
TRACE_TASK = re.compile(r"CPU: \d+ (?:UID: \d+ )?PID: \d+ Comm: ")  # the line above a call trace on its process
# The lines the kernel prints right above any call trace: the process, its registers, and, for a splat or a lockup, the
# modules, whose list can run over into an indented line.
TRACE_ABOVE = re.compile(
    r"Modules linked in:| (?!\S+\+0x)\w|CPU: \d|Tainted: \[|Hardware name: |(?:Workqueue|Stopper|Sched_ext|Code|rcu"
    r"|R(?:[ISB]P|[A-D]X|[SD]I|\d\d)|[CF]S|CR2|DR[03]|PKRU): "
)
TRACE_BURST = 5  # s; a journal entry further above a call trace is not of its event
# A pattern with a gap (amdgpu.*timeout) rescans a message once per keyword, so a message is read up to a limit.
SCAN_LIMIT = 4096  # characters of a message the rules read: four times the kernel's longest record
Event = tuple[Rule, str, int, bool]  # an open event: its rule, source, last line's index, whether a lead can follow it


def event_source(text: str) -> str:
    """Return the device or driver a kernel line names first: amdgpu 0000:c5:00.0 in "amdgpu 0000:c5:00.0: …"."""
    return text.split(": ", 1)[0]


def event_rule(event: Event | None, index: int, text: str) -> Rule | None:
    """Return the open event's rule when a line no rule matches belongs to it, else None."""
    if event is None or index - event[2] > CONTEXT_SPAN or event_source(text) != event[1]:
        return None
    rule, _, _, leads = event
    return rule if any(p.search(text) for p in CONTEXT[rule.key] + (LEAD[rule.key] if leads else [])) else None


def claim(event: Event | None, index: int, text: str) -> tuple[Rule | None, Event | None]:
    """Return the rule that claims a kernel line, by its patterns or as the open event's, and the event after it."""
    text = with_login(text)
    hit = match_rule("dmesg", text)
    rule = hit or event_rule(event, index, text)
    if rule and (rule.context or rule.lead):
        leads = hit is not None and not any(p.search(text) for p in CONTEXT[rule.key])
        event = (rule, event_source(text), index, leads)
    return rule, event


def failed_starts(br: BugReport) -> dict[int, str]:
    """Return, by line, each "Failed to start" entry right after a unit's result, with that unit's name put in."""
    # systemd logs "<unit>: Failed with result '…'", then "Failed to start <description>.", which names no unit.
    units: dict[tuple[str, str], str] = {}  # (boot, PID) -> the unit whose result that manager's last entry gives
    out = {}
    for j in br.journal:
        if j.process == "systemd":
            text = with_login(j.text)
            unit, hit = units.get((j.boot, j.pid)), UNIT_RESULT.match(text, 0, SCAN_LIMIT)
            units[j.boot, j.pid] = hit[1] if hit else ""
            if unit and text.startswith("Failed to start "):
                out[j.no] = text.replace("Failed to start ", f"Failed to start {unit} - ", 1)
    return out


def cut_trace(br: BugReport, boot: str) -> int:
    """Return the line of the call trace whose event a boot's journal section opens inside, as its lines show, or 0."""
    entries = [e for e in br.journal if e.boot == boot]
    inside = True
    for e in entries:
        if abs((e.when - entries[0].when).total_seconds()) > TRACE_BURST:
            break
        if not e.from_kernel:
            continue
        text = with_login(e.text[:SCAN_LIMIT])
        if text.startswith("Call Trace:"):
            return e.no if inside else 0
        # an event that lists the modules opens with a line the rules know, so any other above the list is its own, too
        inside = text.startswith("Modules linked in:") or (inside and TRACE_ABOVE.match(text) is not None)
    return 0


def dmesg_texts(br: BugReport) -> list[DmesgEntry]:
    """Return the dmesg messages in log order, including those whose stamp a redacted name hides, at the time nan."""
    hits = [(n, HIDDEN_STAMP.match(br.lines[n - 1])) for n in br.dmesg_unparsed]
    hidden = [DmesgEntry(n, math.nan, hit["msg"]) for n, hit in hits if hit]
    return sorted([*br.dmesg, *hidden], key=lambda e: e.no)


def dmesg_line(br: BugReport, e: DmesgEntry) -> str:
    """Return a dmesg message as quoted in the report: stamp, text; as logged where a redacted name hides the stamp."""
    return br.lines[e.no - 1] if math.isnan(e.t) else f"[{e.t:12.6f}] {e.text}"


def attribute(br: BugReport) -> dict[str, Finding]:
    """Attribute the dmesg lines, journal entries, and inxi lines a rule knows to that rule's finding."""
    found: dict[str, Finding] = {}
    # A dmesg that lost the boot can have lost a line that heads a call trace, the nearest right above its first one.
    lost = br.dmesg[0].no - 1 if br.dmesg and not holds_boot(br) else -math.inf
    heads: dict[tuple[str, str], float] = {  # per log and boot, the last such line
        ("dmesg", ""): lost,
        # journald drops its oldest files, so the first trace of a boot's section can have lost that line as well
        **{("journal", boot): cut_trace(br, boot) - TRACE_SPAN for boot in ("current", "previous")},
    }
    # per process line in dmesg, how far below such a line each copy stands, and whether dmesg shows that one
    depths: dict[str, list[tuple[float, bool]]] = {}

    def add(rule: Rule, match: Match) -> None:
        """Add one evidence line to its rule's finding, a call trace under no line that heads one to LONE_TRACE's."""
        log = (match.stream, match.boot)
        if rule.key in TRACE_HEADS and "Call Trace:" not in with_login(match.logged):
            heads[log] = match.no
        if rule.key == "call-trace" and match.no - heads.get(log, -math.inf) > TRACE_SPAN:
            rule = LONE_TRACE
        f = found.setdefault(
            rule.key, Finding(rule.key, rule.title, rule.area, rule.severity, rule.explanation, rule.action)
        )
        f.matches.append(match)

    event: Event | None = None
    for k, e in enumerate(dmesg_texts(br)):
        rule, event = claim(event, k, e.text[:SCAN_LIMIT])
        if rule:
            add(rule, Match("dmesg", e.no, quote(dmesg_line(br, e)), logged=e.text[:SCAN_LIMIT]))
        if TRACE_TASK.match(with_login(e.text)):
            head = heads["dmesg", ""]
            depths.setdefault(e.text, []).append((e.no - head, head > lost))
    # The current journal can lack a trace's first line, so a trace that dmesg holds too stands as far below one as it
    # does there; where dmesg shows none, the journal's own counts if it is further up. Of equal process lines the last
    # goes with the last, as dmesg drops the oldest.
    in_dmesg = {
        j.no: depths[j.text].pop()
        for j in reversed(br.journal)
        if j.boot == "current" and j.from_kernel and depths.get(j.text)
    }
    previous = [e for e in br.journal if e.boot == "previous"]
    # A clock set back during that boot left the stamps before it running ahead of its shutdown.
    stepped = clock_step(previous)
    previous = [e for e in previous if e.no >= stepped]  # the entries after its clock last went back
    last_prev = max((e.when for e in previous), default=None)
    window = [e for e in previous if last_prev and (last_prev - e.when).total_seconds() <= SHUTDOWN_WINDOW]
    stops = any(SHUTDOWN_MARK.search(with_login(e.text), 0, SCAN_LIMIT) for e in window)
    tail = {e.no for e in window} if stops else set()
    event, kernel, boot = None, 0, ""  # in the journal, an event's lines are counted among the kernel's entries
    starts = failed_starts(br)
    for j in br.journal:
        if j.boot != boot:  # an event of the current boot's last entries never claims the previous boot's first
            event, boot = None, j.boot
        if j.no in in_dmesg:
            depth, shown = in_dmesg[j.no]
            own = math.inf if shown else heads.get(("journal", "current"), -math.inf)
            heads["journal", "current"] = min(j.no - depth, own)
        head = starts.get(j.no, j.text)[:SCAN_LIMIT]
        rule = match_rule("journal", head, j.process, shutdown=j.no in tail)
        if rule is None and j.from_kernel:  # kernel warnings repeat in the journal; dmesg rules know them
            rule, event = claim(event, kernel, head)
        if rule:
            add(rule, Match("journal", j.no, quote(j.line), j.boot, j.when, head))
        # beside the rule that claims it as a failed unit
        if j.process == "systemd" and OOM_RESULT.search(with_login(head)):
            add(OOM_RULE, Match("journal", j.no, quote(j.line), j.boot, j.when, head))
        kernel += j.from_kernel
    for n, line in br.inxi:
        head = line[:SCAN_LIMIT]
        if rule := match_rule("inxi", head):
            at, text = inxi_line_at(br, n, head, rule)
            add(rule, Match("inxi", at, quote(text)))
    return found


def inxi_line_at(br: BugReport, start: int, joined: str, rule: Rule) -> tuple[int, str]:
    """Return the line of a joined inxi line where the rule's match ends, as (line number, text stripped)."""
    hit = next((h for p in COMPILED[rule.key] if (h := p.search(with_login(joined)))), None)
    end = 0
    for n, part in br.inxi_parts.get(start, []):
        end += len(with_login(part)) + 1  # the part and the space that joins the next one
        if hit is None or hit.end() < end:
            return n, part.strip()
    return start, joined.strip()


def apply_mitigations(found: dict[str, Finding], vj: VerifyLog) -> None:
    """Lower a finding to INFO when ry-verify reports its mitigation in place, citing the record."""
    for rule in RULES:
        f = found.get(rule.key)
        if not f or not rule.mitigated_by or SEVERITY_RANK[f.severity] > SEVERITY_RANK["LOW"]:
            continue
        related = [i for i in vj.items if re.search(rule.mitigated_by, i.text)]
        if any(i.counted in ("FAIL", "GEN_FAIL", "WARN") for i in related):
            continue
        devices = evidence_devices(f) if rule.covers else set()
        if devices is None:
            continue
        # the devices each heading leaves its records to name; one can stand over thousands of them
        left = {h: devices - named_devices(h) for h in {i.heading for i in related}}
        if ok := [i for i in related if i.status == "OK" and left[i.heading] <= named_devices(i.text)]:
            hit = ok[-1]
            under = f" under {clip(quote(hit.heading), 60)}" if not devices <= named_devices(hit.text) else ""
            f.severity = "INFO"
            f.notes.append(
                f"ry-verify reports the mitigation in place (VJ {hit.no}{under}: {clip(quote(hit.text), QUOTE_CLIP)})."
            )


def cite_records(found: dict[str, Finding], vj: VerifyLog) -> None:
    """Note, for each rule that cites ry-verify, its last record about the same setting, whatever its status."""
    for rule in RULES:
        f = found.get(rule.key)
        if f and rule.cites and (hits := [i for i in vj.items if re.search(rule.cites, i.text)]):
            hit = hits[-1]
            f.notes.append(f"ry-verify's record: VJ {hit.no}, {hit.status}: {clip(quote(hit.text), QUOTE_CLIP)}.")


USB_ID = re.compile(r"\b[0-9A-Fa-f]{4}:([0-9A-Fa-f]{4}):([0-9A-Fa-f]{4})\.")  # a HID device: bus:vendor:product.N
# A device as SDL_GAMECONTROLLER_IGNORE_DEVICES names it, lowercased; a lookahead, as two names can share a part.
DEVICE_NAME = re.compile(r"(?<![a-z0-9])(?=(0x[0-9a-f]{4}/0x[0-9a-f]{4})(?![a-z0-9]))")


def evidence_devices(f: Finding) -> set[str] | None:
    """Return the names a mitigation must give the evidence lines' devices, lowercased; None when a line has none."""
    out = set()
    for mt in f.matches:
        if (ids := USB_ID.search(with_login(mt.logged))) is None:
            return None
        out.add(f"0x{ids.group(1)}/0x{ids.group(2)}".lower())
    return out


def named_devices(text: str) -> set[str]:
    """Return the devices text names, each as a whole word, lowercased."""
    return set(DEVICE_NAME.findall(text.lower()))


def hardware_mismatch(log: JsonlLog) -> VerifyItem | None:
    """Return the record in which ry-verify's preamble or ry-install reports a profile for other hardware, if any."""
    return next((i for i in log.items if i.phase in ("preamble", "install") and "Hardware mismatch" in i.text), None)


def actionable(vj: VerifyLog) -> list[VerifyItem]:
    """Return the records that count as FAIL, GEN_FAIL, or WARN, which a fix can clear, the hardware mismatch aside."""
    mismatch = hardware_mismatch(vj)
    return [i for i in vj.items if i.counted in ("FAIL", "GEN_FAIL", "WARN") and i is not mismatch]


CPU_VENDORS = (
    ("AMD", re.compile(r"\b(?:AMD|Ryzen|EPYC|Athlon|Threadripper)\b", re.IGNORECASE)),
    ("Intel", re.compile(r"\b(?:Intel|Xeon|Celeron|Pentium)\b|\bCore\(TM\)", re.IGNORECASE)),
)


def cpu_vendor(cpu: str) -> str:
    """Return the vendor a CPU model string names, AMD or Intel, or "" when it names neither."""
    return next((name for name, pattern in CPU_VENDORS if pattern.search(with_login(cpu))), "")


def detected_cpu(log: JsonlLog) -> tuple[int, str] | None:
    """Return the line and CPU model of the record in which the run names the CPU it detected, or None without one."""
    item = hardware_mismatch(log)
    if item and (warned := re.search(r"\bdetected: ([^—]+)", item.text)):  # up to the dash before the remark
        return item.no, warned[1].strip()
    line, text = log.events.get("HARDWARE_MATCH", (0, ""))
    matched = re.search(r"\bdetected=(.+)", text)
    return (line, matched[1]) if matched else None


def other_machine(log: JsonlLog, cpu: str) -> tuple[int, str, str] | None:
    """Return the line of the run's CPU record with its CPU vendor and the bug report's when the two vendors differ."""
    if (found := detected_cpu(log)) is None:
        return None
    theirs, ours = cpu_vendor(found[1]), cpu_vendor(cpu)
    return (found[0], theirs, ours) if theirs and ours and theirs != ours else None


def verify_findings(vj: VerifyLog) -> list[Finding]:
    """Group ry-verify FAIL, GEN_FAIL, and WARN records into findings by status, phase, and section."""
    groups: dict[tuple[str, str, str], list[VerifyItem]] = {}
    for item in actionable(vj):
        groups.setdefault((item.counted, item.phase, section_key(item.section)), []).append(item)
    out = []
    for (status, phase, name), items in groups.items():
        severity = "LOW" if status == "WARN" else "MED"
        section = items[0].section  # the first of those that read alike once masked
        title = f"ry-verify {status}: {section_title(section)} ({phase})"
        f = Finding(f"verify-{status}-{phase}-{name}", title, "ry-verify", severity, "", "")
        f.matches = [Match("verify", i.no, quote(f"{i.status}: {i.text}")) for i in items]
        f.anchor = verify_anchor(phase, section)
        f.checks = list(dict.fromkeys(map(check_name, items)))
        out.append(f)
    return out


VERIFY_SCRIPT = "~/src/ry-verify/ry-verify.fish"  # where its README clones it, for a header with no usable path


def verify_script(vj: VerifyLog) -> str:
    """Return the ry-verify script that wrote the log as one fish word, a home directory as ~."""
    return script_word(vj.header, VERIFY_SCRIPT, " --verify")


def pasteable(text: str) -> bool:
    """Return whether text copied from the page is the text: unmasked, no white space but single spaces, no U+FFFD."""
    printed = sanitize(text).translate({k: c for k, (c, _) in stand_ins(text, "PlexM").items()})
    return printed == text and not re.search(rf"[^\S ]|  |{FFFD}", text)


def script_word(header: Mapping[str, Any], default: str, flag: str) -> str:
    """Return the script a JSONL header's argv names first as one fish word, a home directory as ~; else default."""
    argv = header.get("argv")
    path = argv[0] if isinstance(argv, list) and argv and isinstance(argv[0], str) else ""
    home = re.fullmatch(r"/home/[^/]+/(.+)", path)
    shown = home.group(1) if home else path
    word = f"~/{fish_quote(shown)}" if home else fish_quote(shown)
    unfit = not path.startswith("/") or not pasteable(shown)
    return default if unfit or len(f"{word}{flag}") > COMMAND_WIDTH else word


def section_title(section: str) -> str:
    """Return a ry-verify or ry-install section name masked, in sentence case (WIFI STATE -> Wi-Fi state), and cut."""
    # masked as logged (past SCAN_LIMIT, its head: SECTION_CLIP is all it shows); placeholders keep their case
    parts = re.split(f"({PLACEHOLDER.pattern})", sanitized_head(section, SECTION_CLIP))
    text = "".join(p if i % 2 else p.lower() for i, p in enumerate(parts))
    text = re.sub(r"^wifi", "wi-Fi", re.sub(r"^preamble", "before the checks", text))
    return clip(sanitize(text[:1].upper() + text[1:]), SECTION_CLIP)  # again: a login lowercased past the first word


def section_key(section: str) -> str:
    """Return a ry-verify section name as a finding's key holds it: as read, or as its title when that masks it."""
    title = section_title(section)
    return title if PLACEHOLDER.search(title) else section


def check_name(item: VerifyItem) -> str:
    """Return what a ry-verify record checks, masked: its sub-heading or, without one, the words it opens with."""
    return quote(item.heading) or re.split(r": | \(", quote(item.text))[0]


def verify_anchor(phase: str, name: str) -> str:
    """Return the link target of a ry-verify section's row in Section 8.2, such as ryv-runtime-wifi-state."""
    return f"ryv-{phase}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"


def kernel_options(br: BugReport) -> list[str]:
    """Return the words of the bug report's command line that the kernel reads: those before a bare --, if one shows."""
    words = br.cmdline.split()
    return words[: words.index("--")] if "--" in words else words


def root_uuid(br: BugReport) -> str:
    """Return the root filesystem's UUID from the kernel command line, or "" without one (or with the nil UUID)."""
    # the last one counts, one behind a bare -- too: systemd reads root= from the whole line, in the initramfs as well
    roots = [word for word in br.cmdline.split() if word.startswith("root=")]
    root = re.match(rf"root=UUID=(?!{NIL_UUID})({UUID})", roots[-1]) if roots else None
    return root.group(1) if root else ""


def other_root(br: BugReport, vj: VerifyLog) -> int | None:
    """Return the line of ry-verify's root UUID record when it names another root filesystem than the bug report's."""
    ours, theirs = root_uuid(br).lower(), vj.root_uuid
    return vj.events["ROOT_UUID_OK"][0] if ours and theirs and ours != theirs else None


KERNEL_FIELD = r"Kernel:\s*(\S+)"  # the kernel release in inxi's System block, which INXI_FACTS reads too


def kernel_release(br: BugReport) -> str:
    """Return the kernel release the bug report names, as written: inxi's, else the uname line's; "" without one."""
    found = re.search(KERNEL_FIELD, inxi_blocks(br).get("System", "")) or re.match(r"Linux \S+ (\S+)", br.uname)
    return as_logged(found[1]) if found else ""


def fits_redacted(parts: Sequence[str], text: str) -> bool:
    """Return whether text is the parts in order with some text between each two, where a placeholder hid it."""
    if len(parts) == 1:
        return text == parts[0]
    if not (text.startswith(parts[0]) and text.endswith(parts[-1])):
        return False
    at, end = len(parts[0]), len(text) - len(parts[-1])
    for part in parts[1:-1]:
        found = text.find(part, at + 1, end)
        if found < 0:
            return False
        at = found + len(part)
    return at < end


def other_kernel(br: BugReport, vj: VerifyLog) -> tuple[int, str, str] | None:
    """Return the line of ry-verify's kernel release record with its release and the bug report's when they differ."""
    ours, theirs = kernel_release(br), vj.kernel
    if not (ours and theirs):
        return None
    return None if fits_redacted(PLACEHOLDER.split(ours), theirs) else (vj.events["KERNEL_RELEASE"][0], theirs, ours)


# ry-verify's /proc/cmdline rows, one per managed token; the last form names another token that is on the line too
CMDLINE_ROW = re.compile(r"(\S+): (active|NOT in cmdline|another value follows in cmdline \((\S+)\))")


LAST_COUNTS = (7, 313, 0)  # from this ry-verify on, a token reads active only if no other value of its key follows it


def option_parts(word: str) -> tuple[str, str]:
    """Return a kernel option's key, in which - and _ are alike, and its value, "" for a flag; ro and rw set one key."""
    key, _, value = (f"rw={word}" if word in ("ro", "rw") else word).partition("=")
    return key.replace("-", "_"), value


def last_option(words: Sequence[str], option: str, managed: Sequence[str]) -> str:
    """Return the word of the line that settles a managed option, as ry-verify reads it: the option or another value."""
    key, value = option_parts(option)
    said = [(w, theirs) for w in words for name, theirs in [option_parts(w)] if name == key and theirs]
    own = {value, *(option_parts(t)[1] for t in managed if option_parts(t)[0] == key)}  # a key can have several
    return said[-1][0] if value and said and said[-1][1] not in own else option


def cmdline_rows(br: BugReport, vj: VerifyLog) -> tuple[int, list[VerifyItem]]:
    """Return how many command line tokens ry-verify checked and its rows the bug report's command line contradicts.

    The line is read whole and in order, past a bare -- as ry-verify 7.313.0 reads it, or up to one as the kernel does.
    """
    here = [i for i in vj.items if (i.phase, i.section, i.heading) == ("runtime", "KERNEL CMDLINE", "")]
    rows = [(i, hit) for i in here if (hit := CMDLINE_ROW.fullmatch(i.text))]
    if not br.cmdline.strip():
        return 0, []
    managed, ordered = [hit[1] for _, hit in rows], (vj.version or (0, 0, 0)) >= LAST_COUNTS

    def fits(words: list[str], token: str, state: str, other: str | None) -> bool:
        """Return whether these words bear out a row, or can, behind a placeholder."""
        if state == "NOT in cmdline":
            return token not in words
        hidden = [PLACEHOLDER.split(w) for w in words if PLACEHOLDER.search(w)]  # each redacted word's parts
        if not all(t in words or any(fits_redacted(parts, t) for parts in hidden) for t in (token, other or token)):
            return False
        last = last_option(words, token, managed) if ordered else other or token
        return last == (other or token) or PLACEHOLDER.search(last) is not None

    lines = (br.cmdline.split(), kernel_options(br))
    return len(rows), [i for i, hit in rows if not any(fits(words, hit[1], hit[2], hit[3]) for words in lines)]


class Reading(NamedTuple):
    """Where a log's stamp lies against the captured boot's kernel start, by every clock that can have given it."""

    side: str  # as Placed.side
    since: float | None  # seconds since the kernel start; None where the readings differ or no message dates it
    sole: bool  # whether only the clock at the capture can have given it
    past: bool | None  # whether it follows the previous boot's last entry, if one shows; None where its readings differ
    how: str  # how the reading that puts it in the boot takes it, where another puts it before
    why: str  # what parts its readings


def stated_zone(date_text: str) -> dt.tzinfo | None:
    """Return the zone the bug report's date line states as an offset or as UTC/GMT; None for an abbreviation."""
    if offset := re.search(r"(?:(?<=:\d\d)|(?<=\s)|^)([+-])(\d\d)(?::?(\d\d))?(?=\s|$)", date_text):
        hours, minutes = int(offset.group(2)), int(offset.group(3) or 0)
        if hours > 23 or minutes > 59:
            return None
        return dt.timezone((-1 if offset.group(1) == "-" else 1) * dt.timedelta(hours=hours, minutes=minutes))
    return dt.UTC if re.search(r"\b(?:UTC|GMT)\b(?![+-])", date_text) else None


ZONE_SPAN = dt.timedelta(hours=1)  # daylight saving time moves a zone's UTC offset no further; a change of zone can
VERIFY_LATE = 300.0  # s; ry-verify usually runs right after the capture: one that starts within this is the boot's


def wall_stamps(br: BugReport, when: dt.datetime, verify: dt.datetime | None = None) -> tuple[dt.datetime, ...]:
    """Return a log's stamp as the wall-clock times the journal can have for it, the one as at the capture last."""
    # journalctl prints every entry in the zone in force at the capture, whose UTC offset the bug report's date line can
    # state; where it does not, the later run's stands in for it with a ry-install stamp. An entry from before a
    # daylight saving change keeps the offset of its day there, as the log does; after a change of zone, none does.
    own, zone = when.replace(tzinfo=None), stated_zone(br.date_text)
    there = when.astimezone(zone or (verify or when).tzinfo).replace(tzinfo=None)
    if zone and abs(there - own) > ZONE_SPAN:
        return (there,)
    return (there, own) if verify and not zone and verify < when else (own, there)


def previous_stamps(br: BugReport) -> list[dt.datetime]:
    """Return the previous boot's stamps since its clock last went back: those before ran ahead of its shutdown."""
    entries = [e for e in br.journal if e.boot == "previous"]
    back = clock_step(entries)
    return [e.when for e in entries if e.no >= back]


def joined(spans: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """Return spans in order, those that overlap or touch joined."""
    out: list[tuple[float, float]] = []
    for start, end in sorted(spans):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def within(spans: Sequence[tuple[float, float]], t: float) -> bool:
    """Return whether t lies in one of the spans joined() gives."""
    at = bisect.bisect(spans, t, key=lambda span: span[0]) - 1  # the last one to begin by then
    return at >= 0 and t <= spans[at][1]


def boot_clocks(br: BugReport, start: Estimate | None) -> Clocks:
    """Return the clocks that the journal, the capture, and inxi's uptime show the captured boot on."""
    step, stated, ends = kernel_step(br), uptime_start(br), previous_stamps(br)
    stamps = [(e.no, e.when) for e in br.journal if e.boot == "current"]
    if br.captured:
        stamps.append((len(br.lines) + 1, br.captured))  # the boot's last stamp
    if not br.dated or not (stamps or ends):
        return Clocks()
    if start and br.captured and (br.captured - start[0]).total_seconds() < -start[1] - 1:
        start, step = None, len(br.lines) + 1  # the clock was set back before the capture, by how much no log tells
    after = [when for no, when in stamps if no >= step]
    zero, half = start or stated or (min(after or ends), math.inf)
    lo, hi, shared = -half - 1, half + 1, pairable(br)
    # Daylight saving time can have changed since, which a date line without a UTC offset does not tell. A message in
    # both logs tells that it has not begun, and that it has not ended either, save where the boot's first stamp lies an
    # hour late; a step accounts for that hour.
    late = any((when - zero).total_seconds() > 3600 - half - 2 for _, when in stamps[:1])
    if start is None and stated_zone(br.date_text) is None and not (step if late else shared):
        lo, hi = lo if shared else lo - 3600, hi + 3600

    def seconds(when: dt.datetime) -> float:
        """Return a wall-clock time in seconds since zero."""
        return (when - zero).total_seconds()

    # on one clock, the kernel start follows the previous boot's end and no stamp of the boot, each cut to the second
    prior = max(map(seconds, ends), default=-math.inf)
    hi = min([hi, *(seconds(when) + 1 for when in after)])
    if prior <= hi:
        lo = max(lo, prior)
    elif not (start or stated):  # on two, these lie less than a day apart, as one set for the wrong zone does
        lo = min(seconds(when) for _, when in stamps) - 86400

    def reach(until: float, high: float, low: float | None = None) -> tuple[float, float, float]:
        """Return a clock before a step as Clocks.early has it, by the bounds of its kernel start."""
        if low is None:  # no further back than the clock ran, nor than the previous boot's last entry
            low = max(high - until, prior if prior <= high else -math.inf)
        return min(low, high) - 1, max(low, high) + 1, until

    early: list[tuple[float, float, float]] = []
    lags = False
    if step:
        turn, clocks = seconds(after[0]) - lo, by_clock([pair for pair in pairable(br) if pair[0] < step])
        # the messages' kernel start, which kernel_step() drops where inxi's uptime contradicts it; zero is the uptime's
        implied = start_estimate([pair for _, pair in clocks[-1]]) if clocks and step > len(br.lines) else None
        lags = bool(implied and stated and seconds(implied[0]) > stated[1] + implied[1] + 1) and not holds_boot(br)
        above = [seconds(when) for no, when in stamps if no < step]
        for k, pairs in enumerate(clocks or [[]]):  # without a message above the step, the boot's first entry bounds it
            low, high = kernel_bounds([pair for _, pair in pairs])
            until = clocks[k + 1][0][1][0] * (1 + DRIFT) if k + 1 < len(clocks) else turn  # the next's first message
            early.append(reach(until, seconds(high) if high else above[0], seconds(low) if low else None))
        # an entry above the step that none of these clocks can have stamped, nor the last one, shows another
        found = joined((a, b + until) for a, b, until in ((lo, hi, turn), *early))
        rest = [t for t in above if not within(found, t)]
        early += [reach(turn, t) for t in rest[:1]]
    sure = stated is not None and stated_zone(br.date_text) is not None
    entries = [e for e in br.journal if e.boot == "previous"]
    old = [seconds(e.when) for e in entries if e.no < clock_step(entries)]
    gone = (min(old), max(old) + 1) if old else None  # an entry is cut to the second
    return Clocks(zero, start is not None, half, sure, (lo, hi), tuple(early), prior, lags, gone)


def read_stamp(br: BugReport, clocks: Clocks, when: dt.datetime, verify: dt.datetime | None = None) -> Reading:
    """Return where a log's stamp lies, read on each clock and in each UTC offset that can have given it."""
    stamps = [(stamp - clocks.zero).total_seconds() for stamp in wall_stamps(br, when, verify)]
    late, (lo, hi), early = stamps[-1:] if clocks.sure else stamps, clocks.window, clocks.early
    shift = stamps[0] - stamps[-1]
    # a step that is, to a small one, the daylight saving change between the two
    if any(abs(a + b - 2 * shift) < abs(shift) for a, b, _ in early):
        late, stamps, ended = stamps[-1:], stamps[:1], clocks.prior - shift  # the previous boot's end by the last clock
        lo = max(lo, ended) if ended <= hi else lo
    elif clocks.timed and clocks.sure and (shift or not stamps[1:]):
        # in another UTC offset than the capture's: the journal, which bounds the start in the offset of its day, can
        # have had another then too, by an hour that hides in the ± of an estimate, so that ± alone bounds it
        lo, hi = -clocks.half - 1, clocks.half + 1
    # A clock before a step gave stamps in the boot up to that step. It gave some before the boot only if the boot
    # before ran on it: past the first stamp known to follow the step, the previous boot's end has to show that.
    inside = any(a < t < b + until for a, b, until in early for t in stamps)
    outside = any(t < b and (t < until + lo or clocks.prior > hi) for _, b, until in early for t in stamps)
    odd = clocks.odd and min(late) < clocks.prior + 86400  # two clocks lie less than a day apart
    # The previous boot gave such a stamp, too, if its clock ran that far ahead before it was set back.
    ahead = clocks.gone is not None and any(clocks.gone[0] <= t <= clocks.gone[1] for t in stamps)
    before, during = outside or odd or ahead or min(late) < hi, inside or max(late) > lo
    sole, parted, how = not (inside or outside or odd or ahead), len(set(late)) > 1, ""
    if min(late) < lo and max(late) > hi:
        how = "in the bug report's UTC offset" if late[-1] > hi else "in its own UTC offset"
    elif inside and max(late) < lo:
        how = "as stamped before the journal's clock stepped forward"
    elif min(late) > hi and (outside or odd or ahead):
        own = odd or not outside
        how = "on the captured boot's clock" if own else "as stamped after the journal's clock stepped back"
    elif before and during:
        how = "within the estimate's ±"
    side = "" if before and during else "before" if before else "during"
    since = late[0] if clocks.timed and sole and not parted else None
    later = {t > clocks.prior for t in (stamps if early else late)}
    past = side == "during" or (later.pop() if len(later) == 1 else None)
    return Reading(side, since, sole, past, how, "its log's UTC offset" if parted else "a step of the journal's clock")


def place_run(
    br: BugReport,
    clocks: Clocks,
    run: tuple[dt.datetime | None, dt.datetime | None],
    verify: dt.datetime | None = None,
    *,
    by_end: bool = False,
) -> Placed:
    """Return where a run lies against the captured boot, by both its stamps; by_end: its end is the one that counts."""
    if not (whens := [when for when in run if when]):
        return Placed()
    first, last = (read_stamp(br, clocks, when, verify) for when in (whens[0], whens[-1]))
    side, back = first.side or last.side, whens[-1] < whens[0]
    # No run outlives its boot, so one stamp places both. Two that lie on either side of the kernel start place neither,
    # nor does an end before it once the clock was set back as the run went.
    crossed = first.side == "before" and last.side == "during"
    if crossed or (back and last.side == "before" and first.side != "before"):
        side = ""
    start, end, split, why = first.since, last.since, crossed or back, first.why
    near = clocks.half + 1  # s; a time nearer to the estimate than this can lie on either side of the kernel start
    # over a daylight saving change, only the date line can tell which of the run's two UTC offsets the journal has
    shifted = whens[-1].utcoffset() != whens[0].utcoffset() and stated_zone(br.date_text) is None
    if split or shifted:
        start, end, why = None, None, why if split or start is None else "a change of its UTC offset"
    elif start is not None:  # what follows a stamp of the last clock is of that clock too
        end = start + (whens[-1] - whens[0]).total_seconds()
        if not side or (start > -near if side == "before" else start < 0):
            start, why = None, "the kernel start's ±"
    if run[1] is None or (end is not None and abs(end) <= near):
        end = None
    sole = (last if by_end else first).sole and not split
    lo, hi = clocks.window
    # The logs show the boot up to the capture alone, so a later one can hold a run stamped after that. The date line is
    # cut to the second; where it is not read, the latest kernel start and inxi's uptime, cut to the minute, date it.
    taken = (br.captured - clocks.zero).total_seconds() + 1 if br.captured else hi + 60 + (inxi_uptime(br) or math.inf)
    # ry-verify's UTC offset stands in for the capture's. Where that run itself came well after the capture, daylight
    # saving time can have changed in between: a run in the boot by both offsets is then held against it as logged.
    verify_late = verify and (verify.replace(tzinfo=None) - clocks.zero).total_seconds() > taken + VERIFY_LATE
    walls = sorted(wall_stamps(br, when, None if verify_late and side == "during" else verify)[-1] for when in whens)
    late = (walls[0] - clocks.zero).total_seconds() - taken
    if side == "during" and late > (0 if by_end else VERIFY_LATE):
        start = end = None
        # without the date line, a run of the boot itself looks the same once its clock was set forward
        side, why = ("after", "its stamp after the capture") if br.captured else ("", "its stamp past inxi's uptime")
    wall = next((w for w in walls if (w - clocks.zero).total_seconds() >= lo), walls[0])
    at = (wall - clocks.zero).total_seconds()
    key = row_key(wall, max(at, 0.0) if clocks.timed else None)
    if side == "before" or (by_end and clocks.timed and at < lo):  # the boot before keeps the UTC offset of its day
        key = row_key(min(wall_stamps(br, when)[0] for when in whens), before=True)
    return Placed(side, start, end, sole, split, why, key, late)


def install_first(clocks: Clocks, vj: VerifyLog, ij: InstallLog, verify_at: Placed, install_at: Placed) -> bool | None:
    """Return whether ry-install ended before a ry-verify run of the captured boot started; None where that is open."""
    if not (ij.ended and vj.started):
        return None
    gap, sole = (vj.started - ij.ended).total_seconds(), verify_at.sole and install_at.sole
    unsure = verify_at.split and not verify_at.side  # its own stamps leave open whether it is the captured boot's
    if install_at.side == "before" and not (sole or unsure):
        return True
    if verify_at.split or install_at.split:  # by a step that need not show in the journal, so of any size
        return None
    # the UTC offsets order two stamps of one clock, and two of different clocks that lie further apart than those
    known = (clocks.window, *clocks.early)
    apart = max(clock[1] for clock in known) - min(clock[0] for clock in known)
    if gap >= 0 and not ij.finished and install_at.side != "before":  # it can have gone on past its last record
        return None
    return gap >= 0 if sole or (abs(gap) > apart and not clocks.odd) else None


def capture_points(m: Model) -> dict[str, float]:
    """Return the capture times as seconds since the kernel start, where the logs settle them: Model.clocks."""
    start, end = (None, None) if m.foreign else m.verify_at[1:3]
    captured = (m.br.captured - m.clocks.zero).total_seconds() if m.clocks.timed and m.br.captured else None
    out = {"ry-verify starts": start, "ry-verify ends": None if start is None else end, "bug report": captured}
    return {k: v for k, v in out.items() if v is not None and v >= 0}


def foreign_log(
    br: BugReport, vj: VerifyLog, cpu: str, placed: Placed, contradicted: Sequence[VerifyItem]
) -> list[Foreign]:
    """Return why ry-verify's records say nothing of the captured boot, one Foreign per pairing check that differs."""
    out = []
    if machine := other_machine(vj, cpu):
        cite = f"VJ {machine[0]}: {machine[1]} CPU, not {machine[2]}"
        out.append(Foreign(f"another machine ({cite})", f"run on another machine ({cite})", machine[0]))
    if (line := other_root(br, vj)) is not None:
        fact = f"run on another root filesystem than the bug report's (VJ {line})"
        out.append(Foreign(f"another root filesystem (VJ {line})", fact, line))
    if kernel := other_kernel(br, vj):
        theirs, ours = (lit(clip(sanitize(release, fact=True), RELEASE_LIMIT)) for release in kernel[1:])
        words = f"another boot or machine (VJ {kernel[0]}: kernel {theirs}, not {ours})"
        fact = f"run on another kernel than the bug report's (VJ {kernel[0]}: {theirs})"
        out.append(Foreign(words, fact, kernel[0]))
    if row := next(iter(contradicted), None):  # the first row the bug report's command line contradicts
        fact = f"run on another kernel command line than the bug report's (VJ {row.no})"
        out.append(Foreign(f"another boot or machine (VJ {row.no}: kernel command line)", fact, row.no))
    if placed.side == "before":
        fact = f"started {placed.lead} the kernel start of the boot the bug report captures"
        out.append(Foreign(f"an earlier boot (started {placed.lead} this boot's kernel start)", fact, vj.start_no))
    return out


PAIRING = "verify-pairing"  # the key of the finding a foreign ry-verify log makes
UNFINISHED = "verify-unfinished"  # the key of the finding a ry-verify run that did not finish makes
UNLOGGED = "verify-unlogged"  # the key of the finding a ry-verify log that lacks records of its run makes
LOG_ANCHOR = "sec-8"  # where the register links each: Section 8, which opens with the sentence on the log


def pairing_finding(vj: VerifyLog, foreign: Sequence[Foreign]) -> Finding:
    """Return the LOW finding a foreign ry-verify log makes in place of its records' own, titled by its first reason."""
    lines = text_lines(vj.raw)
    f = Finding(PAIRING, f"ry-verify log from {foreign[0].words.partition(' (')[0]}", "ry-verify", "LOW", "", "")
    f.matches = [Match("verify", r.line, quote(lines[r.line - 1])) for r in foreign]
    f.anchor = LOG_ANCHOR
    return f


def unfinished(vj: VerifyLog) -> str:
    """Return how a ry-verify run failed to finish, as running text: interrupted, or logged without a footer or exit."""
    state, why = vj.status
    if state == "interrupted":
        return f"the run was interrupted ({why})"
    return f"the log has {why}" if state == "unknown" else ""


def unfinished_finding(vj: VerifyLog) -> Finding | None:
    """Return the LOW finding of a ry-verify run that did not finish (unfinished()), or None for one that did."""
    if not unfinished(vj):
        return None
    state, lacks = vj.status  # as ("unknown", "no footer"): the title names what the log lacks
    title = f"ry-verify log with {lacks}" if state == "unknown" else "ry-verify run interrupted"
    line = vj.footer_no or vj.last_no
    f = Finding(UNFINISHED, title, "ry-verify", "LOW", "", "")
    f.matches = [Match("verify", line, quote(text_lines(vj.raw)[line - 1]))]
    f.anchor = LOG_ANCHOR
    return f


def unlogged(vj: VerifyLog) -> str:
    """Return what a ry-verify log lacks, as running text: results its run counted, or all of a phase; or ""."""
    if lost := vj.unlogged:
        return f"{lost} the run counted"
    if unfinished(vj) or vj.status[0] == "PREFLIGHT":
        return ""
    bare = [p for p in ("static", "runtime") if not any(i.phase == p for i in vj.items)]  # a finished run checks both
    return f"every result of its {series(bare)} phase{'s' if len(bare) > 1 else ''}" if bare else ""


def unlogged_finding(vj: VerifyLog) -> Finding | None:
    """Return the finding of a ry-verify log that lacks results of its run, as severe as they are, or None."""
    if not (lost := unlogged(vj)):
        return None
    line, severity = vj.footer_no or vj.last_no, "MED" if "FAIL" in lost else "LOW"
    f = Finding(UNLOGGED, f"ry-verify log lacks {lost}", "ry-verify", severity, "", "")
    f.matches = [Match("verify", line, quote(text_lines(vj.raw)[line - 1]))]
    f.anchor = LOG_ANCHOR
    return f


def duration_text(seconds: float) -> str:
    """Return a duration in the largest unit it holds two of: 45 s, 12 min, 3 h, or 2 d."""
    units = ((86400, "d"), (3600, "h"), (60, "min"), (1, "s"))
    for (size, unit), (lower, _) in itertools.pairwise(units):
        if round(seconds / lower) * lower >= 2 * size:  # as the lower unit prints it: 7,199 s reads 2 h, not 120 min
            return f"{seconds / size:,.0f}{NBSP}{unit}"
    return f"{seconds:,.0f}{NBSP}s"


INSTALL_SCRIPT = "~/src/ry-install/ry-install.fish"  # where its README clones it, for a header with no usable path
INSTALL_PAIRING = "install-pairing"  # the key of the finding a ry-install log of another system makes
INSTALL_PAIR = "install-pair"  # the key of the finding a ry-install log that does not pair with ry-verify's makes
PAIR_ORDER = "ry-verify started before ry-install ended"  # its reason when their order is wrong, which its action tests
INSTALL_UNFINISHED = "install-unfinished"  # the key of the finding a ry-install run that did not finish makes
INSTALL_CRITICAL = "install-boot-critical"  # the key of the finding a boot-critical ry-install failure makes
# The findings of a run that can have left the boot images or entries half written: a reboot waits until a rerun passes.
REBOOT_HOLDS = (INSTALL_CRITICAL, INSTALL_UNFINISHED)
INSTALL_CONFLICT = "install-conflict"  # the key of the finding a ry-install log that contradicts its verdict makes
# The finding a status's records make without a whole run summary, by the results of the rows they can stand for. A step
# now marked SKIP can have warned, not failed: ry-install skips one that can fail only beside a FAIL row. The exception
# is its fstab step, which it skips where no /etc/fstab is left to fail on.
INSTALL_RECORDS = {
    "FAIL": "install-FAIL-records",
    "WARN": "install-WARN-records",
    "DEFER": "install-WARN-records",
    "SKIP": "install-WARN-records",
}
# ry-install's _RY_BOOT_CRITICAL_DSTS: an --install-file rerun reruns their boot cascade even with the bytes unchanged
BOOT_CASCADE = ("/boot/loader/loader.conf", "/etc/kernel/cmdline", "/etc/sdboot-manage.conf", "/etc/mkinitcpio.conf")
OWED_RERUN = (7, 311, 0)  # from this ry-install on, an --install-file rerun in the same boot retries what it owes
# The files whose live-apply ry-install's pending-apply list keeps while it is owed (_pending_apply_save), by name,
# under the version that lists them first, each with the step of a full install that applies it as well, "" for none.
# Enabling its unit is one: that starts a unit which is off or has failed, and the unit reads the file as it starts.
OWED_APPLY = {
    OWED_RERUN: {
        "/99-cachyos-resolved.conf": "Services: resolved restart",
        "/99-cachyos-nm.conf": "Finalize: NetworkManager restart",
        "/10-environment.conf": "Finalize: PowerDevil env re-apply",
        "/51-ry-bluez-roles.conf": "Finalize: WirePlumber restart",
    },
    (7, 312, 0): {
        "/NetworkManager-dispatcher.service.d/logging.conf": "",
        "/iw-regdomain": "Services: regulatory domain",
        "/bluetooth/main.conf": "Services: enable units",
        "/nftables.conf": "Services: enable units",
        "/cpupower-service.conf": "Services: enable units",
        "/95-ry-overrides.conf": "",
        "/99-ry-perf.rules": "",
    },
}
RETRY_KEEPS = "restart deferred"  # what that retry leaves as it was: a NetworkManager restart, over Wi-Fi once more
UNIT_MASKED = r"\b(?:masked|unmask)\b"  # and one of a masked unit, as its record says, or the command it quotes
UNIT_GONE = r"\(\S+ is not installed\)"  # or of one whose file is gone, as ry-install 7.313.0 says of nftables.service
NAMES_COMMAND = re.compile(r"\bsudo (?!cache\b)\S|\s--install-file ")  # a ry-install record with a command to run
FINALIZE_KEEPS = (7, 314, 0)  # the first ry-install whose Finalize keeps a failed restart on the pending-apply list
OWED_UNSAVED = "PENDING_APPLY_SAVE_FAIL"  # ry-install's event for a pending-apply list it could not write: none owed
OWED_DROPPED = "PENDING_APPLY_DROPPED"  # its event for a file it strikes from the list: applied, or nothing to restart
NOT_AT_BOOT = "not applied at boot"  # how a record says that no boot applies a file: the unit that reads it is off
# A ry-install post-hook record that leaves its change to the next boot or login; not "live until reboot only".
LEFT_TO_BOOT = re.compile(r"\bnext (?:boot|login)\b|\bdeferred\b|\breboot, or\b")
# The same of a full install: the row, or without a run summary the record, of a restart it could not make or see the
# end of, or of a regulatory domain it could not set, which its file sets at boot; not of an absent drop-in, which a
# rerun deploys again, nor of a unit that is not enabled.
LEFT_RESTART = re.compile(
    rf"WARN: (?!.*\b(?:drop-in absent|unit not enabled|{NOT_AT_BOOT})\b).*"
    r"(?:\b(?:restart (?:failed|did not finish)|applies (?:(?:at )?next boot|via /etc/iw-regdomain))"
    r"|(?<!reload) — not finished in)\b"
)
# One of a unit that is not enabled, which neither a rerun nor the next boot restarts, or of a systemd-resolved that did
# restart but cannot read its drop-ins (7.313.0), which a rerun takes for done; a deferred one stays owed.
UNIT_OFF = re.compile(
    rf"WARN: (?!.*\b(?:drop-in absent|deferred)\b).*\b(?:unit not enabled|{NOT_AT_BOOT}|restarted, but cannot read)\b"
)
# The evidence of PowerDevil's row when a user daemon-reload that failed, did not finish, or never ran, whose own row
# or record (USER_RELOAD) reads WARN, kept a changed environment.d from it.
RELOAD_SKIPPED = re.compile(r"(?:user daemon-)?reload (?:failed|not finished|not run)\b")
USER_RELOAD = re.compile(r"WARN: (?:Finalize: )?systemctl --user (?:daemon-)?reload\b")
FILE_BEGAN = "=== INSTALL-FILE START ==="  # the marker an --install-file run logs past its lock, before its first step
HOOK_ENDED = "=== INSTALL-FILE END ==="  # the marker an --install-file run logs past its post-hook, if any ran
HOOK_SKIPPED = {  # how an --install-file run came to run no post-hook, by the event ry-install logs then
    "POST_HOOK_SKIP_UNCHANGED": "found its file unchanged and skipped the post-hook",
    "INSTALL_FILE_WRITE_FAIL": "could not write its file and ran no post-hook",
}
SWAP_CHECK = "Packages: conflict swap"  # the one check that a run summary lists only where the step ran
SWAP_FAILED, UPGRADE_FAILED = "install-FAIL-packages-conflict-swap", "install-FAIL-packages-pacman-syu"  # as keys
MODULES_GONE = "NFT_PREVALIDATE_ENV_FAIL"  # ry-install's event for an nft -c that fails until the upgraded kernel runs
# The packages whose unit the full install enables but which it does not add: without one it warns on every run.
NOT_ADDED = {"cpupower": "cpupower.service", "bluez": "bluetooth.service", "networkmanager": "NetworkManager.service"}
# How a record of an --install-file run names what it leaves undone, and the commands that enable each unit it can name.
# They stand in for the full install, which runs unattended, upgrades the system, and rewrites every managed file.
FULL_INSTALL = "the full install "
# a record on a unit that only the full install, or the command it names since 7.314.0, enables
ENABLE_UNIT = re.compile(rf"{FULL_INSTALL}|\bsudo systemctl enable (?:--now )?[\w@.-]+\.service\b")
ENABLES = {unit: f"sudo systemctl enable --now {unit}" for unit in NOT_ADDED.values()} | {
    "nftables.service": "sudo nft -c -f /etc/nftables.conf && sudo systemctl enable --now nftables.service"
}
INSTALL_ANCHOR = "sec-9"  # where the register links a ry-install finding that is no run-summary row or record count
ROW_SEVERITY = {"FAIL": "MED", "WARN": "LOW", "DEFER": "LOW"}  # a row's finding; INFO if the captured boot applied it
DEFER_MEANING = {  # by Model.install_order: what a DEFER row means for the captured boot
    "before": "ry-install deferred the step to the next boot; the captured boot started after the install ended, so "
    "the step applied there.",
    "during": "ry-install deferred the step to the next boot, and the captured boot started before the install "
    "ended: the step has not applied yet.",
    "after": "ry-install deferred the step to the next boot; the install is stamped after the capture, and the logs do "
    "not tell whether the system has booted since.",
    "": "ry-install deferred the step to the next boot; the logs do not tell whether the system has booted since the "
    "install ended.",
}
RESTART_MEANING = (  # the WARN row of a restart left to the next boot or login, in a run the captured boot followed
    "ry-install could not make or confirm the step; the captured boot started after the install ended, so the change "
    "applied there."
)


def install_root(br: BugReport, vj: VerifyLog, *, foreign_verify: bool) -> tuple[str, str]:
    """Return the root UUID a ry-install log should name, and whose: the bug report's, else a paired ry-verify's."""
    if root := root_uuid(br).lower():
        return root, "the bug report's"
    return (vj.root_uuid, "ry-verify's") if vj.root_uuid and not foreign_verify else ("", "")


def install_foreign(br: BugReport, vj: VerifyLog, ij: InstallLog, cpu: str, *, foreign_verify: bool) -> list[Foreign]:
    """Return why the ry-install log describes another system, one Foreign per check that differs; [] when none does."""
    out = []
    if machine := other_machine(ij, cpu):
        cite = f"IJ {machine[0]}: {machine[1]} CPU, not {machine[2]}"
        out.append(Foreign(f"another machine ({cite})", f"run on another machine ({cite})", machine[0]))
    root, whose = install_root(br, vj, foreign_verify=foreign_verify)
    if root and ij.root_uuid and ij.root_uuid != root:
        line = ij.events["ROOT_UUID_OK"][0]
        fact = f"run on another root filesystem than {whose} (IJ {line})"
        out.append(Foreign(f"another root filesystem (IJ {line})", fact, line))
    return out


def install_pair(vj: VerifyLog, ij: InstallLog, *, first: bool | None) -> list[tuple[str, int]]:
    """Return how the ry-install log fails to pair with ry-verify's, each reason with the IJ line that shows it."""
    out = []
    for key in ("version", "profile"):
        ours, theirs = ij.header.get(key), vj.header.get(key)
        if ours is not None and theirs is not None and str(ours) != str(theirs):
            out.append((f"ry-install {key} {ij.meta(key)}, ry-verify {vj.meta(key)}", ij.header_no))
    if first is False:
        out.append((PAIR_ORDER, ij.footer_no or ij.last_no))
    return out


def check_key(check: str) -> str:
    """Return a ry-install check's name as a finding's key holds it: its words in lower case, joined by hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", sanitized_head(check, 60).lower()).strip("-") or "step"


def install_findings(
    ij: InstallLog, order: str, foreign: Sequence[Foreign], pair: Sequence[tuple[str, int]]
) -> list[Finding]:
    """Return the ry-install log's findings: a FAIL, WARN, or DEFER row each, a boot-critical verdict, and LOW ones."""
    lines = text_lines(ij.raw)
    said = {i.no: f"{i.status}: {i.text}" for i in ij.items}  # a result record reads as its text

    def make(key: str, title: str, severity: str, cited: Sequence[int], anchor: str = INSTALL_ANCHOR) -> Finding:
        """Return a ry-install finding whose evidence is the cited log lines: a record's text, else the line."""
        f = Finding(key, title, "ry-install", severity, "", "")
        f.matches = [Match("install", n, quote(said.get(n) or lines[n - 1])) for n in dict.fromkeys(cited)]
        f.anchor = anchor
        return f

    if foreign:
        title = f"ry-install log from {foreign[0].words.partition(' (')[0]}"
        return [make(INSTALL_PAIRING, title, "LOW", [r.line for r in foreign])]
    out: list[Finding] = []
    # the rows of the restarts left to the next boot or login, whichever boot the run lies in
    left = {mt.no for mt in left_restarts(ij, [Match("install", r.no, "") for r in ij.rows], "")[0]}
    keys: Counter[str] = Counter()  # a check named twice gets a numbered key, so --compare keeps them apart
    rows = ij.rows if ij.whole else []
    for row in (r for r in rows if r.result in ROW_SEVERITY):
        applied = order == "before" and (row.result == "DEFER" or row.no in left)  # the captured boot made up for it
        severity = "INFO" if applied else ROW_SEVERITY[row.result]
        key = f"install-{row.result}-{check_key(row.check)}"
        keys[key] += 1
        title = f"ry-install {row.result}: {clip(sanitized_head(row.check, 60), 60)}"
        f = make(f"{key}-{keys[key]}" if keys[key] > 1 else key, title, severity, [row.no], f"ryi-{row.no}")
        f.matches[0].text = quote(f"{row.result}: {row.check} — {row.evidence}")
        f.explanation = DEFER_MEANING[order] if row.result == "DEFER" else RESTART_MEANING if applied else ""
        out.append(f)
    (state, why), stops = ij.status, ij.stops
    if not rows:  # no whole run summary (--install-file): a finding per status counted, citing that status's records
        counts, mismatch = ij.counts, hardware_mismatch(ij)
        aside = mismatch if mismatch and mismatch.counted == "WARN" else None  # the override's; a refusal fails
        counts["WARN"] -= aside is not None  # ry-install counts it; like ry-verify's, it makes no finding
        counts["FAIL"] = counts["FAIL"] or int(state in ("FAIL", "PREFLIGHT"))  # a failing exit is a finding too
        for status in (s for s in ("FAIL", "WARN") if counts[s] > 0):
            records = [i for i in ij.items if i.counted == status and i.no not in stops and i is not aside]
            # each counted one logs a record, but so does each uncounted continuation line of a message: the footer
            # stands for those lost, as many as the difference at least
            lost = counts[status] - len(records)
            cited = [*(i.no for i in records), *([ij.footer_no] if lost > 0 else [])]
            title = f"ry-install {status} {'record' if max(len(records), counts[status]) == 1 else 'records'}"
            f = make(INSTALL_RECORDS[status], title, ROW_SEVERITY[status], cited, "sub-9.2")
            if lost > 0:
                lacks = plural(lost, f"{status} record") if ij.counts[status] else "a FAIL record"  # a failing exit's
                lacks = f"at least {lacks}" if records else lacks
                f.matches[-1].text = f"the log lacks {lacks}; its footer states {why}, {ij.counts[status]:,} {status}"
            out.append(f)
    out += [make(*found) for found in run_findings(ij)]
    if pair:
        out.append(make(INSTALL_PAIR, f"ry-install log unpaired: {pair[0][0]}", "LOW", [n for _, n in pair]))
    return out


def run_findings(ij: InstallLog) -> list[tuple[str, str, str, list[int]]]:
    """Return the findings on a ry-install run as a whole, each as its key, title, severity, and the lines it cites."""
    out: list[tuple[str, str, str, list[int]]] = []
    (state, why), stops, end = ij.status, ij.stops, ij.footer_no or ij.last_no
    # an interrupted run can log DO NOT REBOOT too, with no such verdict; a log cut below its run summary still has it
    if (critical := "FAIL-BOOT-CRITICAL" in (state, ij.matrix)) or stops:
        what = "reported a boot-critical failure" if critical else "said DO NOT REBOOT"
        out.append((INSTALL_CRITICAL, f"ry-install {what}", "HIGH", stops or [end]))
    if state in ("interrupted", "unknown"):
        title = "ry-install run interrupted" if state == "interrupted" else f"ry-install log with {why}"
        out.append((INSTALL_UNFINISHED, title, "LOW", [end]))
    if conflicts := ij.conflicts:
        severity = "MED" if state in ("FAIL", "PREFLIGHT") and not ij.tally["FAIL"] else "LOW"  # a failure no row shows
        title = f"ry-install's verdict {ij.matrix} contradicts its {series(conflicts)}"
        out.append((INSTALL_CONFLICT, title, severity, [ij.events["MATRIX_RENDERED"][0], end]))
    return out


def register_order(f: Finding) -> tuple[int, int, int, str]:
    """Return a finding's place in the register: severity, then the first line its First line column shows."""
    log, first = next(((k, min(nos)) for k, nos in enumerate(f.line_numbers()) if nos), (len(LOG_TAGS), 0))
    return SEVERITY_RANK[f.severity], log, first, f.key


MILESTONES = (
    ("initrd starts", r"Run /init as init process"),
    ("init starts", r"Run (?!/init )\S+ as init process"),  # without an initramfs: /sbin/init, say
    ("Switching root", r"systemd\[1\]: Switching root"),
    ("Root mounted", (r"EXT4-fs \([^)]+\): mounted filesystem|XFS \([^)]+\): Ending (?:clean mount|recovery)"
                      r"|BTRFS info .*: (?:first mount|enabling ssd)|F2FS-fs \([^)]+\): Mounted")),
    ("Wi-Fi associated", rf"^{NETDEV}: associated$"),
)  # fmt: skip
SYSTEMD_BANNER = re.compile(r"systemd\[1\]: systemd \S+ running in system mode")  # PID 1's first line in a root


def switch_stop(br: BugReport) -> list[DmesgEntry]:
    """Return the stop of the initrd's journald, when systemd starts again after it: the root switch as dmesg has it."""
    for k, e in enumerate(br.dmesg):
        if (hit := JOURNALD_LINE.match(with_login(e.text[:SCAN_LIMIT]))) and hit[2]:
            later = (with_login(x.text[:SCAN_LIMIT]) for x in br.dmesg[k + 1 :])
            return [e] if any(SYSTEMD_BANNER.match(text) for text in later) else []
    return []


QUIET_MIN = 1.0  # s; a shorter stretch without output before the root mount is no quiet gap (pauses: PAUSE_MIN)
BOOT_FIRST = 1.0  # s; a ring buffer whose first line comes later has lost the start of the boot


def holds_boot(br: BugReport) -> bool:
    """Return whether dmesg still holds the boot: its first line comes within BOOT_FIRST of the kernel start."""
    return bool(br.dmesg) and br.dmesg[0].t <= BOOT_FIRST


def holds_all(br: BugReport) -> bool:
    """Return whether dmesg still holds its first line, which the kernel stamps 0 s; a full ring buffer drops it."""
    return bool(br.dmesg) and br.dmesg[0].t == 0


def boot_unread(m: Model) -> list[str]:
    """Return the BOOT_ONLY classes dmesg shows no line of and leaves open."""
    seen = {f.key for f in [*m.findings, *m.others] if f.count("dmesg")}
    # Only all of the boot's lines rule a hardware error out, as one can print before BOOT_FIRST, and only a stated
    # reason an abnormal reset: the kernel gives none in a virtual machine, before 6.16, or if the platform kept none.
    clean = {"reset-abnormal": "reset-reason" in seen, "machine-check": holds_all(m.br)}
    return [k for k in BOOT_ONLY if k not in seen and not clean[k]]


def neighbors(br: BugReport, until: float) -> list[tuple[DmesgEntry, DmesgEntry]]:
    """Return each two dmesg messages up to a time that follow one another, with no unread line between them."""
    lines, lost = sorted((e for e in br.dmesg if e.t <= until), key=lambda e: (e.t, e.no)), br.dmesg_unparsed
    return [(a, b) for a, b in itertools.pairwise(lines) if bisect.bisect(lost, a.no) == bisect.bisect(lost, b.no)]


def timeline(br: BugReport) -> tuple[dict[str, float], tuple[float, float] | None]:
    """Return boot milestones (seconds since kernel start) and the longest quiet gap up to the root mount."""
    marks: dict[str, float] = {}
    if not holds_boot(br):
        return marks, None
    root, untimed = root_uuid(br), [e for e in dmesg_texts(br) if math.isnan(e.t)]
    for name, pattern in MILESTONES:
        hits = [e for e in br.dmesg if re.search(pattern, with_login(e.text[:SCAN_LIMIT]))]
        if name == "Switching root" and not hits:
            hits = switch_stop(br)
        if name == "Root mounted":
            own = [e for e in hits if root and root in e.text[:SCAN_LIMIT]]
            switch = marks.get("Switching root", math.inf)
            hits = own or [e for e in hits if e.t <= switch and not (root and re.search(UUID, e.text[:SCAN_LIMIT]))]
        # no line stands in for one above it that has no time
        if hits and not any(re.search(pattern, with_login(e.text[:SCAN_LIMIT])) for e in untimed if e.no < hits[0].no):
            marks[name] = hits[0].t
    limit = marks.get("Root mounted", marks.get("Switching root", 0.0))
    best = max(((b.t - a.t, a.t, b.t) for a, b in neighbors(br, limit)), default=None)
    quiet = (best[1], best[2]) if best and best[0] >= QUIET_MIN else None
    return marks, quiet


# A journald instance's line in dmesg, by PID; group 2 marks the signal that stops it, group 3 the line of its start.
JOURNALD_LINE = re.compile(r"systemd-journald\[(\d+)\]: (?:(Received SIG(?:TERM|INT)\b)|(Collecting audit messages ))?")
# The kernel's line as the system goes to sleep: group 1 is set for a hibernation, group 2 names a suspend's mode.
SLEEP_LINE = re.compile(r"PM: (?:suspend|(?:hibernation: )?(hibernation)) entry(?: \((\w+)\))?")
SLEEP_EXIT = re.compile(r"PM: (?:suspend|(?:hibernation: )?(hibernation)) exit")
SLEEP_FAILED = re.compile(  # the lines between the two by which the kernel says that it did not sleep
    r"PM: (?:hibernation: )?(?:Some (?:system )?devices failed to |(?:late|noirq) suspend of devices failed"
    r"|Error -?\d+ creating image|Wakeup event detected during hibernation|Cannot find swap device"
    r"|Cannot get swap writer|Not enough free swap|Image saving failed)|Freezing [\w ]{1,60} (?:failed|aborted) after "
)
# While no clock steps, the journal's and dmesg's still part: dmesg's is the CPU's own, which no time server corrects.
SLEW = 0.4  # s; systemd-timesyncd slews an offset below this and steps the clock by a larger one (NTP_MAX_ADJUST)
DRIFT = 1e-4  # s per s of dmesg time, 8.6 s a day: the drift a comment in systemd's journald gives as observed
SLEW_FREE = 5.0  # s of dmesg time; a message further from the first one can have seen the clock slewed


class Sleep(NamedTuple):
    """One sleep of the system in dmesg: the line and time of its entry, its kind, and whether dmesg time stopped."""

    no: int
    t: float
    kind: str  # "suspend", "hibernation", or "" for a suspend whose mode dmesg has lost: it can have stopped that time
    stops: bool


def only_idles(br: BugReport) -> bool:
    """Return whether inxi lists s2idle as the one mode a suspend can have here, so that none stops dmesg's clock."""
    return re.search(r"\bsuspend: s2idle\b(?! avail:)", inxi_blocks(br).get("Info", "")) is not None


def sleeps(br: BugReport) -> list[Sleep]:
    """Return the sleeps dmesg logs, in log order, without those the kernel gave up."""
    out: list[Sleep] = []
    pending = not holds_boot(br)  # past an entry line, before its exit: dmesg can have lost one before its first line
    # and past the freezer's lines: before them, a wakeup (6.19 and later) or a driver can end it without a line on it
    frozen = pending
    for e in dmesg_texts(br):
        text = with_login(e.text)
        if hit := SLEEP_LINE.match(text):
            # x86 restores dmesg's clock after deep sleep (S3) and hibernation as it was; s2idle does not stop it
            out.append(Sleep(e.no, e.t, hit[1] or "suspend", bool(hit[1]) or hit[2] == "deep"))
            pending, frozen = True, False
        elif pending and (hit := SLEEP_EXIT.match(text)):
            if not frozen:
                del out[-1:]
            elif br.dmesg and not out and (hit[1] or not only_idles(br)):
                # the entry line, which names a suspend's mode, is lost
                out.append(Sleep(br.dmesg[0].no, br.dmesg[0].t, hit[1] or "", stops=True))
            pending = False
        elif pending and SLEEP_FAILED.match(text):
            del out[-1:]
            pending = False
        elif text.startswith("Freezing "):
            frozen = True
    return out


def journald_spans(br: BugReport) -> list[tuple[float, float]] | None:
    """Return when a journald read kmsg, by dmesg time, overlaps joined and in order; None when dmesg names none."""
    spans: dict[str, tuple[float, float]] = {}  # each instance from its start to the signal that ends it
    held, at = holds_all(br), 0.0  # where dmesg has lost lines, one that shows no start was reading before those left
    for e in dmesg_texts(br):
        at = math.nextafter(at, math.inf) if math.isnan(e.t) else e.t  # without a time, right after the line above
        if hit := JOURNALD_LINE.match(with_login(e.text[:SCAN_LIMIT])):
            start, end = spans.get(hit[1], (at if held else 0.0, math.inf))
            spans[hit[1]] = (at if hit[3] else start, min(end, at) if hit[2] else end)
    # a line out of time order can end one early
    return joined(s for s in spans.values() if s[0] <= s[1]) if spans else None


def clock_step(entries: Sequence[JournalEntry]) -> int:
    """Return the line of the first entry after the clock last went back by more than a minute; 0 when it did not."""
    # A clock set back during the boot (an RTC kept in local time, stepped by NTP; the end of daylight saving time)
    # left the stamps before it running ahead; a minute's slack keeps stamps a second or so out of order from counting.
    return max((b.no for a, b in itertools.pairwise(entries) if (a.when - b.when).total_seconds() > 60), default=0)


Pair = tuple[int, tuple[float, dt.datetime, bool]]  # a kernel message in both logs, by its journal line: pairable()


def pairable(br: BugReport) -> list[Pair]:
    """Return the kernel messages logged once in dmesg and the current journal before the first sleep, by line."""
    kernel, lines = [e for e in br.journal if e.boot == "current" and e.from_kernel], dmesg_texts(br)
    in_dmesg, in_journal = Counter(e.text for e in lines), Counter(e.text for e in kernel)
    # Pairs stop at the first sleep's entry. Where dmesg has lost that line and an exit comes first, they begin past it,
    # or there are none if that sleep can have stopped dmesg's clock.
    begin, end, lone = 0.0, math.inf, None
    for e in lines:
        if SLEEP_LINE.match(text := with_login(e.text)):
            end = e.no
            break
        if hit := SLEEP_EXIT.match(text):
            begin, lone = e.no, hit
    if lone and (lone[1] or not only_idles(br)):
        begin = math.inf
    offsets = {e.text: e.t for e in br.dmesg if in_dmesg[e.text] == 1 and begin < e.no < end}
    reading = journald_spans(br)
    pairs = []
    for e in kernel:
        t = offsets.get(e.text)
        if in_journal[e.text] != 1 or t is None:
            continue
        pairs.append((e.no, (t, e.when, reading is None or within(reading, t))))
    return pairs


def inxi_uptime(br: BugReport) -> int | None:
    """Return the uptime inxi states, in seconds, sleeps included; None without one."""
    found = re.search(r"\b[Uu]ptime:\s*((?:\d{1,6}[dhms]\b\s*)+)", inxi_blocks(br).get("Info", ""))
    size = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return sum(int(n) * size[unit] for n, unit in re.findall(r"(\d+)([dhms])", found[1])) if found else None


def uptime_start(br: BugReport) -> Estimate | None:
    """Return the kernel start by the clock at the capture, its time less inxi's uptime; None with either unread."""
    if br.captured is None or (stated := inxi_uptime(br)) is None:
        return None
    lasted = min(stated, (br.captured - dt.datetime.min).total_seconds())
    # inxi runs up to a minute after the date line's date(1), and uptime(1), which it prints, cuts the last minute off
    return br.captured - dt.timedelta(seconds=lasted), 60.0


def by_clock(pairs: Sequence[Pair]) -> list[list[Pair]]:
    """Return paired messages by the clock that stamped them, a list for each, in log order."""
    # A step that no two entries show (forward, back by a minute or less, or back while nothing was logged) moves
    # the start the paired messages imply: a message whose bounds lie further from those of the messages since the
    # last step than a slew and the drift between them explain marks another.
    clocks: list[list[Pair]] = []
    lo, hi = dt.datetime.min, dt.datetime.max
    for no, (t, when, below) in pairs:
        late, early = (when - dt.timedelta(seconds=t * rate) for rate in (1 - DRIFT, 1 + DRIFT))
        stepped = late + dt.timedelta(seconds=1 + SLEW) < lo or (below and early - dt.timedelta(seconds=SLEW) > hi)
        if stepped or not clocks:
            clocks.append([])
            lo, hi = dt.datetime.min, dt.datetime.max
        clocks[-1].append((no, (t, when, below)))
        lo, hi = max(lo, late) if below else lo, min(hi, early + dt.timedelta(seconds=1))
    return clocks


def kernel_step(br: BugReport) -> int:
    """Return the line of the first current-journal entry known to follow its clock's last step.

    It is 0 without a step, and one past the bug report's last line where no entry is known to follow it.
    """
    current = [e for e in br.journal if e.boot == "current"]
    first = clock_step(current)
    clocks = by_clock([pair for pair in pairable(br) if pair[0] >= first])
    kept = clocks[-1] if clocks else []
    if clocks[1:]:
        first = kept[0][0]
    # inxi's uptime shows one that no message follows: no entry is known to follow it either, so it counts as past them.
    # A sleep that stopped dmesg's clock, and that dmesg has lost, looks the same: Clocks.lags.
    past, stated, start = len(br.lines) + 1, uptime_start(br), start_estimate([pair for _, pair in kept])
    if start and stated and abs((start[0] - stated[0]).total_seconds()) > stated[1] + start[1] + 1:
        return past
    # No entry precedes its kernel start: one stamped before that is followed by a step forward, where it stands above
    # the messages that date the start, and follows a step back, where it stands below them.
    if known := start or stated:
        top, end = (kept[0][0], kept[-1][0]) if start else (past, past)
        slack = known[1] + 1 + SLEW
        since = {e.no: (e.when - known[0]).total_seconds() for e in current if e.no >= first}
        early = [no for no, t in since.items() if t < -slack]
        if above := [no for no in early if no < top]:
            # The clock before that step lags by at least as much. It can have stamped later entries past the start, but
            # none that so much more would put past the next one known to follow the step.
            lag, until = -since[above[-1]] - slack, since.get(top, inxi_uptime(br) or 0)
            for no in reversed([no for no in since if above[-1] < no < top]):
                if since[no] + lag > until + slack:
                    top, until = no, since[no]
            return top
        # The end of daylight saving time while nothing was logged: by the start the messages give, the boot before
        # ended up to an hour after it, and the entries above them came past that hour. A message that bounds the start
        # from above alone does not give it: one from before the change can stand above those that do. By the start that
        # inxi's uptime gives, all entries came past it; a date line with a UTC offset needs no step to place a run.
        top = next((no for no, (_, _, below) in kept if below), top)
        held, hour = [t for no, t in since.items() if no < top], ZONE_SPAN.total_seconds()
        ended = max(((when - known[0]).total_seconds() for when in previous_stamps(br)), default=0.0)
        hidden = held and min(held) >= hour - slack and slack < ended <= hour + slack
        if hidden and not first and (start or stated_zone(br.date_text) is None):
            return top
        first = next((no for no in early if no > end), first)
    return first


def kernel_bounds(pairs: Sequence[tuple[float, dt.datetime, bool]]) -> tuple[dt.datetime | None, dt.datetime | None]:
    """Return the earliest and latest kernel start the pairs allow; None for a side no pair bounds."""
    starts = [(when - dt.timedelta(seconds=t), below) for t, when, below in pairs]
    lo = max((start for start, below in starts if below), default=None)
    hi = min((start + dt.timedelta(seconds=1) for start, _ in starts), default=None)
    return lo, hi


def start_estimate(pairs: Sequence[tuple[float, dt.datetime, bool]]) -> Estimate | None:
    """Return the kernel start that pairs without a step between share: their window's middle, ± half its width.

    The ± adds dmesg's drift up to the first of them that bounds the start from below, and a slew where bounds cross.
    """
    # Those near the first one that bounds the start from below hold it, as a later one can have seen the clock slewed.
    first = next((t for t, _, below in pairs if below), 0.0)
    lo, hi = kernel_bounds([pair for pair in pairs if abs(pair[0] - first) <= SLEW_FREE])
    if lo is None or hi is None:
        return None
    parted = DRIFT * first + (SLEW if hi < lo else 0.0)  # near ones that contradict each other saw the slew after all
    half = (hi - lo).total_seconds() / 2
    return lo + dt.timedelta(seconds=half), half + parted


def kernel_start(br: BugReport) -> Estimate | None:
    """Estimate the wall-clock kernel start from the messages both logs hold once, after the journal's clock stepped."""
    stepped = kernel_step(br)
    return start_estimate([pair for no, pair in pairable(br) if no >= stepped])


def verify_sections(vj: VerifyLog) -> list[tuple[str, str, dict[str, int]]]:
    """Return per-section status counts in log order, phase by phase."""
    order: dict[tuple[str, str], dict[str, int]] = {}
    for item in vj.items:
        if item.phase == "preamble":
            continue
        counts = order.setdefault((item.phase, item.section), dict.fromkeys(STATUS_ORDER, 0))
        counts[item.counted] += 1
    return [(phase, section, counts) for (phase, section), counts in order.items()]


CELSIUS = "\u00a0°C"  # an inxi temperature's unit, bound to its number by a no-break space
# One pass per line: atomic groups try a key only where a line first names it, and no value opens or ends with spaces.
INXI_FACTS = (  # (key, inxi block, pattern, template); patterns run on the block's logical lines joined by newlines
    (  # inxi leaves System out where the board names the same machine, as on the GTR9 Pro: "Mobo: AZW model: GTR Pro"
        "machine", "Machine",
        (r"^(?>.*?\b(?:System|Mobo):)\s*+(?>(.+?)(?<!\s)\s+(?:product|model):)"
         r"\s*+(.+?)(?<!\s)\s+(?:v:|serial:)"), "{0} {1}"),
    (  # inxi 3.3.40 prints "Firmware: UEFI vendor: … v: … date: …", older releases "UEFI: … v: … date: …"
        "firmware", "Machine",
        (r"^(?>.*?\b(UEFI-\[Legacy\]|UEFI|BIOS)(?:\s+vendor)?:)"
         r"\s*+(?>(.+?)(?<!\s)\s+v:)\s*+(.+?)(?<!\s)(?:\s+rev:\s*\S+)?\s+date:\s*(\S+)"), "{0}: {1} {2} ({3})"),
    ("cpu", "CPU", r"^(?>.*?\bmodel:)\s*+(.+?)(?<!\s)\s+(?:socket|bits):", "{0}"),  # -a adds the socket first
    ("kernel", "System", KERNEL_FIELD, "{0}"),
    ("distro", "System", r"Distro:\s*+(.+?)(?<!\s)(?:\s+base:.*)?\s*$", "{0}"),
    ("desktop", "System", r"^(?>.*?Desktop:)\s*+(.+?)(?<!\s)\s+v:\s*(\S+)", "{0} {1}"),
    ("gpu", "Graphics", r"^(?>.*?Device-1:)\s*+(.+?)(?<!\s)\s+(?:vendor|driver):", "{0}"),  # -x adds the vendor first
    ("mesa", "Graphics", r"\bmesa v:\s*(\S+)", "{0}"),
    ("pipewire", "Audio", r"PipeWire v:\s*(\S+)", "{0}"),
    ("memory", "Info", r"Memory:\s*total:\s*([\d.]+ \w+)(?:.*?available:\s*([\d.]+ \w+))?", "{0} total, {1} available"),
    ("swap", "Swap", r"type:\s*zram\s+size:\s*([\d.]+ \w+)", "zram {0}"),
    ("temperatures", "Sensors", r"System Temperatures:\s*(.+)$", "{0}"),
    ("fans", "Sensors", r"Fan Speeds \(rpm\):\s*(.+)$", "{0}"),
    ("drive", "Drive-1",
     rf"ID-\d+:\s*/{DEV}/(\w+)\s.*?model:\s*+(.+?)(?<!\s)(?=\s+(?:drive vendor|drive model|family|size):|\s*$)",
     "{0} {1}"),
    ("smart", "Drive-1", r"health:\s*(\w+)", "{0}"),
    ("drive-temp", "Drive-1", r"\btemp:\s*([\d.]+) C\b", "{0}" + CELSIUS),
    ("written", "Drive-1", r"written(?:-units)?:\s*(?:[\d,]+\s+\[)?([\d.]+ \w+)", "{0} written"),  # NVMe: units [size]
)  # fmt: skip


def inxi_blocks(br: BugReport) -> dict[str, str]:
    """Return inxi's top-level blocks (System, CPU, …) and its drives (Drive-1, …) as newline-joined logical lines."""
    blocks: dict[str, list[str]] = {}
    name = ""
    for line in (with_login(text) for _, text in br.inxi):
        if re.match(r"^[A-Z][A-Za-z]+:\s*$", line):
            name = line.strip(": ")
            blocks.setdefault(name, [])
        elif name:
            blocks[name].append(line.strip()[:SCAN_LIMIT])
    out = {k: "\n".join(v) for k, v in blocks.items()}
    drives = re.findall(r"^ID-\d+:.*?(?=^ID-\d+:|\Z)", out.get("Drives", ""), re.MULTILINE | re.DOTALL)
    return out | {f"Drive-{n}": drive for n, drive in enumerate(drives, 1)}


class Drive(NamedTuple):
    """A drive inxi lists, each read from its own rows alone."""

    device: str  # as nvme0n1, which can name another drive in the next boot
    model: str  # masked; tells one drive from another across runs
    health: str  # PASSED or FAILED, or "" where inxi states neither: unknown, never healthy
    fixed: bool  # not on USB, nor a card, which need not state a health


def drives(br: BugReport) -> list[Drive]:
    """Return the drives inxi lists, in its order."""
    out = []
    for block in (text for name, text in inxi_blocks(br).items() if name.startswith("Drive-")):
        device = hit[1] if (hit := re.match(rf"ID-\d+: /{DEV}/(\S+)", block)) else ""
        model = hit[1] if (hit := re.search(r"\bmodel: (.+?)(?= (?:drive vendor|drive model|family|size): |$)",
                                            block, re.MULTILINE)) else ""  # fmt: skip
        health = hit[1] if (hit := re.search(r"\bhealth: (PASSED|FAILED)\b", block)) else ""
        fixed = not (device.startswith("mmcblk") or re.search(r"\btype: USB\b", block))
        out.append(Drive(mask(as_logged(device), fact=True), mask(as_logged(model), fact=True), health, fixed))
    return out


def unread_drives(br: BugReport) -> list[str]:
    """Return the fixed drives without a SMART health, by device; another drive's stands for none of them."""
    return [d.device or "a drive without a name" for d in drives(br) if d.fixed and not d.health]


def inxi_facts(br: BugReport) -> dict[str, str]:
    """Return the facts inxi reports, keyed by name; absent facts are left out. Firmware dates read as ISO dates."""
    blocks = inxi_blocks(br)
    more = [name.removeprefix("Drive") for name in blocks if name.startswith("Drive-") and name != "Drive-1"]
    further = [(k + n, f"Drive{n}", p, t) for n in more for k, block, p, t in INXI_FACTS if block == "Drive-1"]
    facts = {}
    for key, block, pattern, template in (*INXI_FACTS, *further):  # the second drive's keys end in -2, as smart-2
        if m := re.search(pattern, blocks.get(block, ""), re.MULTILINE):
            text = template.format(*(g or "?" for g in m.groups())).replace(", ? available", "")
            if key == "firmware":
                text = re.sub(r"\((\d{2})/(\d{2})/(\d{4})\)$", r"(\3-\1-\2)", text)  # inxi prints DMI's MM/DD/YYYY
            # without the parts inxi does not state: N/A, with a sensor's label before it or parentheses around it
            text = re.sub(r"(?:^|\s+)(?:[a-z][\w-]*: )?\(?N/A\b\)?", "", text).strip(" :")
            if text:
                facts[key] = mask(as_logged(text), fact=True)
    if vuln := vulnerability_counts(blocks.get("CPU", "")):
        facts["vulnerabilities"] = vuln
    return facts


def vulnerability_counts(cpu_block: str) -> str:
    """Return inxi's CPU vulnerability rows as counts, or "" when the block has none."""
    row = r"Type:\s*(\S+)\s+(status|mitigation):\s*+(.+?)(?<!\s)(?=\s+Type:\s|\s*$)"  # a run of spaces is read once
    if not (rows := re.findall(row, cpu_block, re.MULTILINE)):
        return ""
    counts = {"not affected": 0, "mitigated": 0, "partly vulnerable": 0, "vulnerable": 0, "unknown": 0}
    partly = []
    for name, kind, value in rows:
        # inxi drops the first "Mitigation: ", so "KVM: Mitigation: VMX disabled" reads "KVM: VMX disabled"
        kvm, text = value.startswith("KVM: "), value.removeprefix("KVM: ")
        if kind == "mitigation" or text.startswith("Mitigation") or (kvm and not text.startswith("Vulnerable")):
            weak = re.findall(r"(?<![\w-])([\w-]*\w):? [Vv]ulnerable\b", text)  # BHI: Vulnerable, SMT vulnerable
            weak += ["module"] if "vulnerable module loaded" in text else []  # spectre_v2's last words, after a dash
            if re.search(r"(?i)\bvulnerable\b", text):  # a weak spot, or the whole mitigation, reads vulnerable
                counts["partly vulnerable"] += 1
                partly.append(f"{name}: {', '.join(weak)}" if weak else name)
            else:
                counts["mitigated"] += 1
        elif text.startswith("Not affected"):
            counts["not affected"] += 1
        elif text.startswith(("Vulnerable", "Processor vulnerable")):
            counts["vulnerable"] += 1
        else:
            counts["unknown"] += 1
    named = {"partly vulnerable": f" ({'; '.join(partly)})"} if partly else {}
    listed = ("not affected", "mitigated", "vulnerable")  # shown even at zero
    return ", ".join(f"{n}{NBSP}{k}{named.get(k, '')}" for k, n in counts.items() if n or k in listed)


def dmesg_facts(br: BugReport) -> dict[str, str]:
    """Return firmware, memory, and boot facts the kernel ring buffer states in a line's first SCAN_LIMIT characters."""
    text = "\n".join(with_login(e.text[:SCAN_LIMIT]) for e in dmesg_texts(br))
    out = {}
    probes = (
        ("microcode", r"microcode: (?:updated early|Current revision):? (?:0x[0-9a-f]+ -> )?(0x[0-9a-f]+)"),
        ("vram", r"(?<!\d)(\d{1,9})M of VRAM memory ready"),  # MiB the report prints as numbers: 9 digits at most
        ("gtt", r"(?<!\d)(\d{1,9})M of GTT memory ready"),
        ("dmub", r"DMUB firmware.*version[=:]\s*(0x[0-9a-fA-F]+)"),
        ("vcn", r"VCN firmware Version ENC: ([\d.]+) DEC: (\d+)"),
        ("secure-boot", SECURE_BOOT),
    )
    for key, pattern in probes:
        if m := re.search(pattern, text):
            out[key] = " / ".join(m.groups())
    out["smu"] = "initialized" if "SMU is initialized" in text else ""
    # one line per reason bit; the text after the register is the platform's word on how the previous boot ended
    out["reset"] = "; ".join(dict.fromkeys(re.findall(rf"{RESET_REASON}(.+)", text)))
    if hit := re.search(r"smp: Brought up (\d+) nodes?, (\d+) CPUs", text):
        out["numa"] = f"{plural(int(hit[1]), 'node')}, {plural(int(hit[2]), 'CPU')}"
    return {k: v for k, v in out.items() if v}


SCHED_PROBES = (  # the bug report's scheduler section: /sys/kernel/sched_ext, then the kernel lines naming a scheduler
    ("bore", r"\bBORE (?:\(.+?\) )?CPU Scheduler modification (\S+)"),  # no parenthesis in the 6.12, 6.18, 7.3 patches
    ("ext-ops", r"^/sys/kernel/sched_ext/root/ops:(\S+)$"),
    ("ext-state", r"^/sys/kernel/sched_ext/state:(\w+)$"),
    ("ext-absent", f"^({own_words('sched_ext not available')})$"),
)


def scheduler_facts(br: BugReport) -> dict[str, str]:
    """Return what the scheduler section states, keyed "bore" (its version) and "sched-ext" (scheduler and state)."""
    text = "\n".join(line.strip()[:SCAN_LIMIT] for _, line in section_slice(br.lines, br.sections, "sched"))
    found = {}
    for reading in (with_login(text), text):  # and as logged, as the last probe takes any placeholder
        found |= {key: hit[1] for key, pattern in SCHED_PROBES if (hit := re.search(pattern, reading, re.MULTILINE))}
    out = {"bore": found["bore"]} if "bore" in found else {}
    ops, state = found.get("ext-ops", ""), found.get("ext-state", "")
    if ops or state:
        out["sched-ext"] = f"{ops} ({state})" if ops and state else ops or state
    elif "ext-absent" in found:
        out["sched-ext"] = "not available"
    return out


def verify_summary(vj: VerifyLog) -> str:
    """Return ry-verify's totals as one line, or where a run that never reached its checks stopped."""
    if stop := vj.stopped:
        return f"stopped before its checks; VJ {stop.no}: {clip(quote(stop.text), QUOTE_CLIP)}"
    totals = vj.totals
    static, runtime = vj.phase_results.get("static", {}), vj.phase_results.get("runtime", {})
    by_phase = (static.get("ok", 0), runtime.get("ok", 0))
    split = ""
    if static and runtime and sum(by_phase) == totals["ok"]:
        split = f" ({by_phase[0]:,}{NBSP}static, {by_phase[1]:,}{NBSP}runtime)"
    gen = f", {totals['gen_fail']:,}{NBSP}GEN_FAIL" if totals["gen_fail"] else ""
    info = sum(1 for i in vj.items if i.status == "INFO")
    counts = f"{totals['ok']:,}{NBSP}OK{split}; {totals['fail']:,}{NBSP}FAIL, {totals['warn']:,}{NBSP}WARN{gen}"
    outside = f"; {', '.join(left)} in the preamble, outside the totals" if (left := vj.outside_totals) else ""
    stops = "".join(
        f"; the {i.phase} phase stopped before its checks (VJ {i.no}: {clip(quote(i.text), QUOTE_CLIP)})"
        for i in vj.phase_stops
    )
    return f"{counts}; {info:,}{NBSP}INFO{outside}{stops}"


def verify_health(m: Model) -> list[tuple[str, str, str, str]]:
    """Return the ry-verify health row: check, result, detail, source; the detail names a foreign log as such."""
    verdict_, exit_ = m.vj.status
    detail = verify_summary(m.vj) + (f"; its log comes from {m.foreign[0].words}" if m.foreign else "")
    return [(f"ry-verify {m.vj.meta('version')}", f"{verdict_}, {exit_}", detail, "ry-verify log")]


def entry_health(m: Model) -> list[tuple[str, str, str, str]]:
    """Return the row of the boot entry systemd-boot started, as ry-verify's RUN_IDENTITY record has it, if any."""
    entry = "" if m.foreign else m.vj.identity.get("entry", "")
    return [("Boot entry", clip(sanitize(entry), 60), "", "ry-verify log")] if entry else []


def run_summary(log: JsonlLog) -> dict[str, str]:
    """Return what a run names of itself as the JSON summary holds it: masked, and without the boot ID."""
    return {key: sanitize(value) for key, value in log.identity.items() if key != "boot_id"}


def install_tally(ij: InstallLog) -> str:
    """Return a run's results, as 4 PASS, 1 WARN, 1 FAIL, zeros left out; or that its log has no run-summary row."""
    return ", ".join(f"{n:,}{NBSP}{k}" for k, n in ij.results.items() if n) if ij.rows else "no run-summary row"


def install_when(m: Model) -> str:
    """Return when ry-install ended, or its last record without a footer, against the boot as place_run() places it."""
    if m.ij is None or (ended := m.ij.ended) is None:
        return "its end is not stamped"
    end, what = wall_stamps(m.br, ended)[-1], "ended" if m.ij.finished else "its end is not logged; last record"
    if m.install_order and m.install_at.end is not None:
        side = "before the kernel start of the captured boot" if m.install_order == "before" else "into the boot"
        return f"{what} {duration_text(abs(m.install_at.end))} {side}"
    sides = {
        "before": ", before the captured boot",
        "during": ", during the captured boot",
        "after": ", stamped after the capture",
    }
    return f"{what} {end:%Y-%m-%d %H:%M:%S}{sides.get(m.install_order, '')}"


def install_health(m: Model) -> list[tuple[str, str, str, str]]:
    """Return the ry-install health row when the report reads a ry-install log: verdict, results, and when it ended."""
    if (ij := m.ij) is None:
        return []
    detail = f"{install_tally(ij)}; {install_when(m)}"
    detail += f"; its log comes from {m.install_foreign[0].words}" if m.install_foreign else ""
    return [(f"ry-install {ij.meta('version')}", ", ".join(ij.status), detail, "ry-install log")]


def unit_failures(m: Model) -> list[tuple[str, str]] | None:
    """Return (boot, covering finding ID) per unit failure in the journal, or None when it holds no entries."""
    if not m.br.journal:
        return None
    owner = {mt.no: f.fid for f in m.findings for mt in f.matches if mt.stream == "journal"}
    lines = [e for e in m.br.journal if e.process == "systemd" and UNIT_RESULT.match(e.text)]
    return [(e.boot, owner.get(e.no, "")) for e in lines]


def gpu_health(m: Model) -> list[tuple[str, str, str, str]]:
    """Return the GPU memory and amdgpu firmware health rows."""
    d, rows = m.facts, []
    if "vram" in d:
        gtt = f"GTT {int(d['gtt']):,} MiB" if "gtt" in d else "GTT not logged"
        rows.append(("GPU memory", f"VRAM {int(d['vram']):,} MiB", gtt, "dmesg"))
    labels = (("smu", "SMU {}"), ("dmub", "DMUB {}"), ("vcn", "VCN ENC/DEC {}"))
    if fw := [label.format(d[key]) for key, label in labels if key in d]:
        rows.append(("amdgpu firmware", fw[0], ", ".join(fw[1:]), "dmesg"))
    return rows


SENSOR_NAMES = {"cpu": "CPU", "mobo": "board", "gpu": "GPU"}  # inxi's sensor labels, as the report names them


def sensor_temps(text: str) -> list[str]:
    """Return inxi's CPU, board, and GPU temperatures as "CPU 49.6 °C", in the order inxi prints them."""
    found = re.findall(r"\b(cpu|mobo|gpu)\S*:(?:\s+\S+\s+temp:)?\s+([\d.]+) C\b", with_login(text))
    return [f"{SENSOR_NAMES[name]} {value}{CELSIUS}" for name, value in found]


DMESG_ROWS = ("microcode", "secure-boot", "cmdline", "reset", "numa")  # hardware_health()'s rows that dmesg states


def hardware_health(m: Model) -> list[tuple[str, str, str, str]]:
    """Return the firmware, CPU, scheduler, memory, sensor, and drive health rows."""
    f, rows = m.facts, []
    labels = (
        ("firmware", "Firmware"), ("secure-boot", "Secure Boot"),
        ("reset", "Previous boot ended by"), ("numa", "Memory nodes"),
        ("microcode", "CPU microcode"),
        ("vulnerabilities", "CPU vulnerabilities"), ("scheduler", "CPU scheduler"), ("memory", "Memory"),
        ("swap", "Swap"), ("temperatures", "Temperatures"), ("fans", "Fan speeds (rpm)"),
    )  # fmt: skip
    for key, label in labels:
        if key == "scheduler":
            rows += scheduler_health(f, label)
        elif key in f:
            value = (", ".join(sensor_temps(f[key])) or f[key]) if key == "temperatures" else f[key]
            rows.append((label, value, "", "dmesg" if key in DMESG_ROWS else "inxi"))
    for n in [key.removeprefix("drive") for key in f if re.fullmatch(r"drive(?:-\d+)?", key)]:  # "", -2, -3, …
        detail = " · ".join(x for x in (f.get(f"drive-temp{n}", ""), f.get(f"written{n}", "")) if x)
        rows.append((f"Drive {f[f'drive{n}']}", f.get(f"smart{n}", "") or "no SMART data", detail, "inxi"))
    return rows


def scheduler_health(facts: Mapping[str, str], label: str) -> list[tuple[str, str, str, str]]:
    """Return the CPU scheduler row when the scheduler section names BORE or sched_ext: BORE first, sched_ext beside."""
    ext = f"sched_ext {facts['sched-ext']}" if "sched-ext" in facts else ""
    if "bore" in facts:
        return [(label, f"BORE {facts['bore']}", ext, "scheduler")]
    return [(label, ext, "", "scheduler")] if ext else []


def note_lines(found: Iterable[Finding]) -> set[int]:
    """Return the lines that NOTE rules claim: boilerplate, which the failure-keyword counts leave out."""
    return {mt.no for f in found if f.severity == "NOTE" for mt in f.matches}


def keyword_entries(br: BugReport, boilerplate: set[int]) -> dict[str, int]:
    """Count each boot's journal entries holding a failure keyword, NOTE lines aside; a continuation is its entry's."""
    hits = Counter(e.boot for e in br.journal if e.no not in boilerplate and has_keyword(e.text))
    return {boot: hits[boot] for boot in ("current", "previous")}


# dmesg subsystems: the first whose pattern matches a message's whole prefix, lowercased, claims it; else Other.
SUBSYSTEMS = (
    ("GPU", ("amdgpu", "drm", "radeon", "i915", "xe", "nouveau", r"nvidia[\w-]*", "simpledrm", "simple-framebuffer",
             "efifb", "fbcon", "vgaarb", "kfd")),
    ("USB and input", (r"usb[\w-]*", "hub", r"[eox]hci[\w-]*", r"hid\w*", r"hid-[\w-]+", "input",
                       r"i2c_hid\w*", "i8042", "psmouse", "atkbd", "mousedev", r"serio\d*", "uas", r"typec[\w-]*",
                       r"ucsi\w*", "thunderbolt")),
    ("Storage", (r"nvme\d*(?:n\d+)?", r"ata\d*(?:\.\d+)?", "scsi", "sd", "sr", "block", "ext4-fs", "xfs", "btrfs",
                 "f2fs-fs", "fat-fs", "exfat-fs", "squashfs", r"zram\d*", r"dm-\d+", "device-mapper", r"md\d*",
                 "virtio_blk", r"[sv]d[a-z]+", "fuse", "blk_update_request", "print_req_error", "io", "adaptive",
                 "raid6", "libata", "ahci", "ntfs3?", "jbd2", r"loop\d*")),
    ("Network", (r"r81\d\d", "igc", "igb", "ixgbe", "e1000e?", r"mt7\w+", "iwlwifi", r"ath\d+k\w*", r"rtw\w+",
                 "brcmfmac", "cfg80211", "mac80211", r"wl[\w.-]+", r"en[opsx][\w.-]+", r"eth\d[\w.-]*", "net", "ipv6",
                 "netlabel", r"nf_\w+", r"xt_\w+", "bridge", "tun", "wireguard", "virtio_net", "tcp", r"tcp_\w+",
                 "udp", "udp-lite", "ip", "mptcp", "table-perturb", "mctp", "drop_monitor", r"thunderbolt[-_]net")),
    ("Bluetooth", ("bluetooth", r"bt\w+", r"hci\d+")),
    ("ACPI and platform", ("acpi", r"acpi[-_](?!cpufreq)[\w-]+", "dmi", "smbios", "secure", "secureboot", "pnp",
                           "system", "platform", r"thermal\w*", "button", "battery", "ac", "amd_pmc", r"amd[-_]pmf",
                           r"sp5100[-_]tco", "efi", "efivars", r"tpm\w*", "ccp", "rtc_cmos",
                           r"i2c[-_]designware[\w-]*", "piix4_smbus", "pinctrl", "pm")),
    ("Audio", (r"snd[\w-]*", r"acp(?!i)\w*", r"soundwire\w*", r"sof-audio[\w-]*")),
    ("PCI and IOMMU", (r"pci[\w-]*", "acpiphp", "amd-vi", "amd_iommu", "iommu", r"dmar(?:-ir)?", "virtio-pci")),
    ("CPU and memory", ("x86", r"cpu\d*", "smpboot", "smp", "microcode", r"spectre v\d", "speculative", "mitigations",
                        "mds", "taa", "mmio", "srbds", "gds", "its", "register", "bhi", "ssb", "l1tf", "tsa",
                        "transient", "vmscape", "retbleed", "rcu", "clocksource", "tsc", "apic", "ioapic", "x2apic",
                        "e820", "bios-e820", "bios-provided", "memory", "numa", "percpu", "pcpu-alloc", "setup_percpu",
                        "hugetlb", r"kvm[\w-]*", "hypervisor", "amd[-_]pstate", "intel_pstate", "acpi[-_]cpufreq",
                        "cpufreq", "cpuidle", "zswap", "mce", r"edac\w*", "perf", "performance", "rapl", "virt", "pv",
                        "calibrating", "mtrr", "nx", "using", "last", "zone", "dma", "dma32", "normal", "device", "on",
                        "node", "node_data", "initmem", "early", "movable", "fallback", "built", "policy", "mem", "gap",
                        "slub", "last_pfn", "ramdisk", "faking", "dentry", "inode-cache", "mount-cache",
                        "mountpoint-cache", "workingset", "free", "demotion", "kfence", "lvt", "process", r"hpet\d*",
                        "resctrl", "ras", "amd_atl", r"intel_rapl\w*", "adding")),
    ("systemd and audit", (r"systemd(?:-[\w-]+)?", "audit", r"kauditd\w*")),
    ("Kernel core", ("linux", "command", "kernel", "booting", "console", "printk", "random", "ftrace", "lsm",
                     "landlock", "selinux", "apparmor", "yama", "bpf", "key", "vfs", "devtmpfs", "pid_max",
                     "signal", "timer", "posixtimers", "dynamic", "nr_irqs", "run", "write", "freeing",
                     "workqueue", "clk", "sched_clock", "integrity", "ima", "evm", "deferred_init", "pps_core", "ptp",
                     "clockevents", "hrtimer", "watchdog", "nmi", "trace", "rodata_test", "futex", "unpacking",
                     "pvm-pv", "kprobes", r"ledtrig-\w+", "loaded", "trying", "non-volatile", "mc")),
)  # fmt: skip
SUBSYSTEM_RES = tuple((name, re.compile("|".join(patterns))) for name, patterns in SUBSYSTEMS)
OTHER = "Other"
COMM = r".{1,60}"  # a process's name in dmesg: up to 15 bytes, also spaces (Isolated Web Co), each \xNN at its longest
SPLAT_LINE = re.compile(
    r"(?:BUG|Oops|WARNING|UBSAN):|general protection fault|Call Trace:|RIP: |Code: |Modules linked in:|Hardware name: "
    r"|---\[ end trace|INFO: task .+ blocked|-+\[ cut here \]|CPU: \d+ (?:UID: \d+ )?PID: |Tainted: \["
    rf"|(?:R[A-D]X|R[SD]I|R[SB]P|R(?:0[89]|1[0-5])|[CDEFGS]S|CR[0-4]|DR[0-7]|PKRU): |task:{COMM} +state:|\"echo 0 > "
)  # a kernel splat's lines, matched from their start: banner, task, registers, trace
# Shared by DMESG_WORDING and SOURCE_WORDING: the OOM killer's lines and a machine-check report's, from their start.
OOM_KILL = rf"Out of memory|oom-kill:|oom_reaper:|Memory cgroup out of memory|{COMM} invoked oom-killer:"
MACHINE_CHECK = r"(?:\{\d+\})?\[Hardware Error\]"
# The kernel's line on a disk's partitions, as " nvme0n1: p1 p2" or " sda: unable to read partition table": a message of
# its own, though it opens with a blank.
PARTITION_LINE = re.compile(r" (?:nvme\d+n\d+|(?:[hsv]|xv)d[a-z]+|(?:loop|md|mmcblk|nbd|pmem|ublkb)\d\w*):(?: |$)")
# Messages whose first word names no subsystem, known by their wording: error classes, kernel splats, setup lines.
DMESG_WORDING = (
    (PARTITION_LINE, "Storage"),
    (re.compile(r"\[drm:"), "GPU"),  # [drm:amdgpu_job_timedout [amdgpu]] *ERROR* …
    (re.compile(rf"(?:Buffer )?I/O error\b|[\w ]+ error, {DEV} \S+, sector "), "Storage"),  # the block layer's errors
    (re.compile(f"{OOM_KILL}|{MACHINE_CHECK}"), "CPU and memory"),  # OOM kills and machine-check reports
    (re.compile(r"No NUMA configuration found|\.\.\.\. node +#\d+, CPUs:|software IO TLB|IPI shorthand broadcast"
                rf"|page_reporting|{COMM} \(\d+\): drop_caches: "), "CPU and memory"),  # memory setup and cache drops
    (re.compile(r"Initiali[sz]e system trusted keyrings|Asymmetric key parser|Loading compiled-in X\.509"
                r"|registered taskstats|Serial: 8250|\S+: ttyS\d+ "), "Kernel core"),  # keys, accounting, serial
    (re.compile(r"Mirror/redirect action on|u32 classifier|Actions configured|Initializing XFRM netlink socket"
                rf"|warning: `{COMM}' uses wireless extensions"), "Network"),  # traffic control, IPsec setup, and wext
    (re.compile(rf"{NETDEV}: (?:authenticated$|associated$|(?:authenticate|associate) with |send auth to "
                r"|RX (?:A|Rea)ssocResp from |(?:deauthenticat|disassociat)(?:ed|ing) from |Connection to AP "
                r"|Limiting TX power to )"), "Network"),  # mac80211 on a link, after a device of any name
    (SPLAT_LINE, "Kernel core"),  # a splat and its lines: banner, task, registers
)  # fmt: skip
DMESG_PREFIXES = (
    re.compile(r"\[(mem|gap) "),  # [mem 0x…-0x…] available for PCI devices, [gap …] since 7.0: the memory map
    re.compile(r"\[(\w+)\]"),  # [drm] …
    re.compile(r"platform (acp)_"),  # platform acp_asoc_acp70.0: …, the audio co-processor's machine device
    re.compile(r"([\w.-]+?)(?:/[\w.-]+)?(?:\[\d+\])?:\s"),  # ACPI: …, x86/fpu: …, systemd[1]: …
    re.compile(r"([\w.-]+) [\w.:/-]+(?: [\w.-]+)?:\s"),  # amdgpu 0000:c5:00.0: …, usb 1-1: …, r8169 … enp193s0: …
    re.compile(r"([\w-]+) \([^)]*\):\s"),  # EXT4-fs (nvme0n1p2): …
    re.compile(r"(Spectre V\d|Speculative)\b[\w ]*?\s?:"),  # CPU mitigation lines, a space before the colon
    re.compile(r"([\w.-]+)"),  # else the first word: ACPI BIOS Warning …, TSC deadline timer …
)


def subsystem(text: str) -> str:
    """Return the subsystem a dmesg message belongs to by its wording or the prefix it starts with, or Other."""
    text = with_login(text)
    if known := next((name for pattern, name in DMESG_WORDING if pattern.match(text)), None):
        return known
    hit = next((m for pattern in DMESG_PREFIXES if (m := pattern.match(text))), None)
    prefix = hit.group(1).lower() if hit else ""
    return next((name for name, pattern in SUBSYSTEM_RES if pattern.fullmatch(prefix)), OTHER)


def continues(text: str) -> bool:
    """Return whether a dmesg line belongs to the message above: an indented one, but for a disk's partition line."""
    return text[:1].isspace() and not PARTITION_LINE.match(with_login(text))


def subsystem_lines(br: BugReport) -> dict[str, list[DmesgEntry]]:
    """Return the dmesg lines per subsystem in order of their first line (by time, then line), Other last."""
    groups: dict[str, list[DmesgEntry]] = {}
    name = OTHER
    for e in br.dmesg:
        name = name if continues(e.text) else subsystem(e.text)
        groups.setdefault(name, []).append(e)
    order = sorted(groups, key=lambda k: (k == OTHER, min((e.t, e.no) for e in groups[k])))
    return {k: groups[k] for k in order}


def journal_processes(br: BugReport) -> list[tuple[str, int, int]]:
    """Return (process, current-boot entries, previous-boot entries) per journal process, most entries first."""
    counts: dict[str, list[int]] = {}
    for e in br.journal:
        counts.setdefault(e.ident, [0, 0])[e.boot == "previous"] += 1
    return sorted(((k, c, p) for k, (c, p) in counts.items()), key=lambda r: (-(r[1] + r[2]), r[0]))


FISH_SAFE = re.compile(r"[\w@+=:,./-]+")  # characters fish reads literally in a bare word (% opens %self)


def fish_quote(text: str) -> str:
    """Return text as one fish word: bare when safe, else single-quoted with backslashes and quotes escaped."""
    return text if FISH_SAFE.fullmatch(text) else "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


# The unit a systemd entry names, in "<unit>: Failed with result '…'" or "Failed to start <unit> - <description>".
FAILED_WITH = rf"(.+?){UNIT_FAILED}"
FAILED_UNIT = re.compile(rf"(?:{FAILED_WITH}|{own_words('Failed to start')} (\S+\.[a-z]+) - )")
UNIT_RESULT = re.compile(rf"{FAILED_WITH}([^']+)'")
CORE_PID = re.compile(rf"(?<!\w){own_words('Process')} (\d+) \(")  # systemd-coredump names the crashed process by PID
MAX_LISTED = 6  # commands or comments an action lists of a kind (units, crashes, suggestions); the rest counted
COMMENT_RUNS = 8  # VJ or IJ line ranges a command-block comment lists before it counts the rest


class FailedUnit(NamedTuple):
    """A unit whose failure systemd logged."""

    shown: str  # its name, masked
    boot: str
    user: bool  # logged by a user manager; which one, or in which login of one user, its PID does not tell
    name: str  # as logged, never shown: it tells units apart that read alike once masked


def failed_units(m: Model) -> list[FailedUnit]:
    """Return the units whose failures the unit-failed finding holds, current boot first."""
    entries = {e.no: e for e in m.br.journal}
    found = set()
    for f in m.findings:
        if f.key != "unit-failed":
            continue
        for mt in f.matches:
            e = entries.get(mt.no)
            if e and (hit := FAILED_UNIT.match(e.text)):
                name = hit.group(1) or hit.group(2)
                found.add(FailedUnit(sanitize(name), e.boot, bool(e.pid) and e.pid != "1", name))
    return sorted(found, key=lambda u: (u.boot != "current", u.user, u))


def unit_commands(units: Sequence[FailedUnit]) -> list[str]:
    """Return systemctl --failed (and --user --failed after a user unit failed), then journalctl for each unit."""
    cmds = ["systemctl --failed", *(["systemctl --user --failed"] if any(u.user for u in units) else [])]
    lines = list(dict.fromkeys(unit_search(u) for u in units))  # one line for units that read alike masked
    cmds += lines[:MAX_LISTED]
    if len(lines) > MAX_LISTED:
        cmds.append(f"# {len(lines) - MAX_LISTED:,} more: {section_ref('sub-7.6')}")
    return cmds


def unit_search(unit: FailedUnit) -> str:
    """Return the journalctl command that finds a failed unit in its boot, a user unit in any user's manager."""
    head = f"journalctl {'-b -1' if unit.boot == 'previous' else '-b'} "
    if not unit.user:
        return f"{head}-u {unit_glob(unit.shown, COMMAND_WIDTH - len(head) - 3)}"
    # --user-unit matches these fields and the caller's UID, so it misses another user's units, as the login greeter's
    name, fields = fish_quote(unit.shown), "USER_UNIT={0} + _SYSTEMD_USER_UNIT={0}"
    search = f"; {head}{fields.format('$u')}"
    for line in (head + fields.format(name), f"set -l u {name}{search}"):
        if len(line) <= COMMAND_WIDTH and not PLACEHOLDER.search(unit.shown):
            return line
    # no field takes a pattern, as a masked or cut name is: the names the journal holds that fit it
    names = "set -l u (journalctl -F USER_UNIT | string match "
    pattern = unit.shown.replace("\\", "*")  # string match reads \\* as an asterisk
    return f"{names}{unit_glob(pattern, COMMAND_WIDTH - len(names) - 1 - len(search))}){search}"


def unit_glob(name: str, room: int) -> str:
    """Return a unit, as the report quotes it, as a journalctl pattern: one fish word of at most room characters."""
    pattern = PLACEHOLDER.sub("*", name)
    for keep in range(min(len(pattern), room), 0, -1):  # quoting only lengthens a cut: none past room fits
        cut = (
            pattern if keep == len(pattern) else f"{pattern[: keep // 2]}*{pattern[len(pattern) - keep + keep // 2 :]}"
        )
        if len(word := fish_quote(cut)) <= room:
            return word
    return "'*'"


def tip_comments(vj: VerifyLog, stop: VerifyItem | None) -> list[str]:
    """Return ry-verify's fixes and notes as command comments in log order: the first MAX_LISTED, the rest counted."""
    under = vj.hint_records
    tips = sorted({i.no: i for i in (*vj.hints, *vj.fixes)}.values(), key=lambda i: i.no)
    if stop:
        tips = [t for t in tips if t.status != "INFO" or RUN_HINT.search(t.text) or under.get(t.no) is not stop]
    cited = {stop.no} if stop else set()
    out: list[str] = []
    for tip in tips[:MAX_LISTED]:
        hint = tip.text.removeprefix("↳").lstrip()  # the arrow ties a hint to its record, which the comment names
        named = tip.status != "INFO" or RUN_HINT.search(tip.text)
        most = QUOTE_LIMIT if named and tip.status == "INFO" else QUOTE_CLIP
        whole = sanitized_tail(hint, most) if named else ""
        text = clip_start(whole, most) if named else clip(quote(hint), most)
        fix = fix_start(text)  # found in the tip's own words: the comment's (VJ n) would read as a fix's parenthesis
        # a fix longer than the clip keeps its start, the first command, though the clip may show a later one
        if (at := fix_start(whole)) >= 0 and not text.endswith(whole[at:]):
            text, fix = f"…{clip(whole[at:], most - 1)}", -1
        lines, record = f"{tip.no}", under.get(tip.no)
        if record is not None and record.no not in cited:
            about = clip(quote(record.text), max(HINT_RECORD, QUOTE_CLIP - len(text)))
            lines, text = ranges([record.no, tip.no]), f"{about} ↳ {text}"
            fix += len(about) + 3 if fix >= 0 else 0  # past the record and the arrow
        cited.add(tip.no)
        head = f"ry-verify {'suggests' if named else 'notes'} (VJ {lines}): "
        out += comment(head + text, len(head) + fix if fix >= 0 else -1)
    if rest := tips[MAX_LISTED:]:
        out += comment(f"{len(rest):,} more from ry-verify: VJ {ranges([h.no for h in rest], COMMENT_RUNS)}")
    return out


def verify_action(m: Model) -> Action | None:
    """Return the action for ry-verify's failures and warnings: its own fixes and notes as comments, then a rerun."""
    if m.foreign:  # another boot's or machine's failures: pairing_action() has the run that shows this boot's
        return None
    found = [f for f in m.findings if f.key.startswith("verify-")]
    if not found:
        return None
    fails = [f for f in found if f.anchor != LOG_ANCHOR]  # the records' own; the others concern the log
    how = {UNFINISHED: unfinished(m.vj), UNLOGGED: f"the log lacks {unlogged(m.vj)}"}
    sections = {(i.phase, i.section) for i in actionable(m.vj)}
    stop = m.vj.stopped
    cmds = comment(f"ry-verify stopped (VJ {stop.no}): {clip(quote(stop.text), QUOTE_CLIP)}") if stop else []
    if unlogged(m.vj):
        cmds += comment("after a failed write, as on a full disk, ry-verify logs only its footer: make room for it")
    cmds += tip_comments(m.vj, stop)
    if lapses := m.vj.lapses:
        lines = ranges([i.no for i in lapses], COMMENT_RUNS)
        cmds += comment(f"ry-verify skipped checks once its sudo cache lapsed: VJ {lines}")
    gates = [s for s in (stop, *m.vj.phase_stops) if s and re.search(r"\bsudo\b", s.text)]
    if any(SUDO_UNCACHED.search(s.text) for s in gates):
        note = "sudo -v caches nothing under verifypw, but a command authenticates; "
        note += "nothing caches under timestamp_timeout=0"
        cmds += [*comment(note), "sudo true"]
    elif gates or lapses:
        cmds.append("sudo -v")
    cmds.append(f"{verify_script(m.vj)} --verify")
    gen = "GEN_FAIL" in m.vj.unlogged or any(i.counted == "GEN_FAIL" for i in m.vj.items)
    kinds = "FAIL, GEN_FAIL, or WARN" if gen else "FAIL or WARN"
    reasons = [f"{plural(len(fails), 'finding')} in {plural(len(sections), 'ry-verify section')} with {kinds}"]
    reasons = [*(reasons if fails else []), *[f"{f.fid}, {how[f.key]}" for f in found if f.key in how]]
    done = f"ry-verify exits 0 and logs no {kinds}"
    if hardware_mismatch(m.vj):
        done += ", the hardware-mismatch warning aside"
    title = "Run ry-verify to its end" if how[UNFINISHED] else "Run ry-verify again, with room for its log"
    title = "Fix what ry-verify flagged" if fails else title
    return Action("", title, "; ".join(reasons), cmds, done, fids(found))


def pairing_action(m: Model) -> Action | None:
    """Return the action for a foreign ry-verify log: a run in the captured boot, which a new report then reads."""
    if not (found := [f for f in m.findings if f.key == PAIRING]):
        return None
    why = f"{found[0].fid}, its log comes from {m.foreign[0].words}"
    note = "after a reboot, capture the bug report again first (sudo cachyos-bugreport.sh)"
    cmds = [*comment(note), f"{verify_script(m.vj)} --verify", *comment("then build the report anew")]
    done = "A new report no longer shows the finding"
    return Action("", "Run ry-verify in the captured boot", why, cmds, done, fids(found))


def install_rerun(ij: InstallLog) -> list[str]:
    """Return the command that runs ry-install again as its log ran: the install, or the same --install-file.

    Only the log of an install gets the bare command, which starts the unattended install. A run under the hardware
    override gets the override again, without which ry-install refuses this hardware.
    """
    mismatch, unread = hardware_mismatch(ij), "HARDWARE_MODEL_UNREADABLE_OVERRIDE" in ij.events
    override = "RY_INSTALL_SKIP_HARDWARE_CHECK=1 " if unread or (mismatch and mismatch.counted == "WARN") else ""
    script = f"{override}{script_word(ij.header, INSTALL_SCRIPT, override)}"
    if (mode := ij.header.get("mode")) == "install":
        return [*comment("unattended: it upgrades packages, redeploys files, and rebuilds the boot images"), script]
    if mode is None:
        return comment(f"run {script} with the options in the log's header (IJ {ij.header_no}): bare, it is an install")
    argv = ij.header.get("argv")
    args = argv[1:] if isinstance(argv, list) and all(isinstance(a, str) for a in argv[1:]) else []
    line = " ".join([script, *(fish_quote(a) for a in args)])
    if any(re.match(r"--?i", a) for a in args) and all(map(pasteable, args)) and len(line) <= COMMAND_WIDTH:
        return [line]
    return comment(f"run {script} --install-file with the file the log's header names (IJ {ij.header_no})")


def package_commands(ij: InstallLog) -> list[str]:
    """Return the command that installs the packages a ry-install log misses and its rerun does not add, if any."""
    said = [i.text for i in ij.items]
    absent = [
        package
        for package, unit in NOT_ADDED.items()
        if any(t.startswith(f"{unit}: not installed") or f"; install {package}, then " in t for t in said)
    ]
    absent += ["nftables"] if any(f"{FULL_INSTALL}adds nftables " in t for t in said) else []
    return [f"sudo pacman -Syu {' '.join(absent)}"] if absent else []


def remedy_commands(ij: InstallLog, enabling: Sequence[Match], *, rerun: bool) -> list[str]:
    """Return the commands that add a missing package, enable the units of these records, and run ry-install again."""
    said = "\n".join(ij.logged[mt.no] for mt in enabling)
    hand = [*package_commands(ij), *(command for unit, command in ENABLES.items() if unit in said)]
    return [*(hand if rerun or enabling else []), *(["sudo -v", *install_rerun(ij)] if rerun else [])]


def left_restarts(ij: InstallLog, said: Sequence[Match], order: str) -> tuple[list[Match], list[Match]]:
    """Return the rows or records of the restarts a full install did not make and a rerun skips.

    Finalize, the last step, drops the pending-apply list: a run cut before its run summary still owes them, and the
    rerun retries them, but only in the boot of the run (order "during"), as the next one drops the list. From 7.314.0
    Finalize keeps those that failed, so that rerun retries all but a deferred one. Those left to the next boot or login
    come first, save in a run the captured boot followed (order "before"), as that boot applied them; those of a unit
    that is not enabled come second.
    """
    if order == "during" and not ij.matrix and ij.status[0] in ("interrupted", "unknown"):
        return [], []
    text = ij.logged  # not the quote, which masks a login that is one of the words matched, as user
    skipped = any(RELOAD_SKIPPED.match(r.evidence) for r in ij.rows)  # a rerun reloads, but restarts no PowerDevil
    left = [mt for mt in said if LEFT_RESTART.match(text[mt.no]) or (skipped and USER_RELOAD.match(text[mt.no]))]
    if order == "during" and (ij.version or (0, 0, 0)) >= FINALIZE_KEEPS:
        left = [mt for mt in left if "deferred" in text[mt.no]]
    return ([] if order == "before" else left), [mt for mt in said if UNIT_OFF.match(text[mt.no])]


def post_hook_records(ij: InstallLog, noted: Sequence[Match], order: str) -> tuple[list[Match], list[Match]]:
    """Return the records an --install-file run's post-hook logged that a rerun of the unchanged file does not settle.

    The rerun skips the post-hook; from ry-install 7.311.0, but only in the boot of the run (order "during"), as the
    next one drops the pending-apply list, it retries the live-apply that list owes for a file it keeps, if the run
    could write the list and did not strike the file from it, which settles all but RETRY_KEEPS, UNIT_MASKED, and
    UNIT_GONE. Those that left their change to the next boot or login come first, save in a run the captured boot
    followed (order "before"), as that boot applied it; those that left none, or whose unit no boot starts, come
    second. Where the log ends within the post-hook, the file's own record stands for what the hook did not do.
    """
    wrote = next((i for i in ij.items if i.status == "OK" and i.text.startswith("→ ")), None)
    kept = tuple(f for since, files in OWED_APPLY.items() if (ij.version or (0, 0, 0)) >= since for f in files)
    owes = wrote is not None and wrote.text.removesuffix(" (unchanged)").endswith(kept)
    owes = owes and OWED_UNSAVED not in ij.events  # a list the run could not write owes nothing: a rerun skips
    if wrote is None or wrote.text[2:] in BOOT_CASCADE or (wrote.text.endswith(" (unchanged)") and not owes):
        return [], []  # nothing landed, or a rerun does as this run did: the bytes were current, or the cascade reruns
    # a live-apply left owed: a rerun in the same boot retries it
    retries = owes and OWED_DROPPED not in ij.events and order == "during"
    boots = not any(NOT_AT_BOOT in i.text for i in ij.items)  # whether a boot applies the file
    # records only: not a footer that a bare count cites
    after = {i.no: f"{i.status}: {i.text}" for i in ij.items if i.no > wrote.no}
    mine = [mt for mt in noted if mt.no in after]
    if retries:  # an INFO record is the note on why no boot makes the restart that the one above it deferred
        mine = [mt for mt in mine if re.search(rf"^INFO|{RETRY_KEEPS}|{UNIT_MASKED}|{UNIT_GONE}", after[mt.no])]
    left = [mt for mt in mine if boots and LEFT_TO_BOOT.search(after[mt.no])]
    hooked = [mt for mt in mine if not (boots and LEFT_TO_BOOT.search(after[mt.no]))]
    if boots and not (left or owes or any(r.get("data") == HOOK_ENDED for r in ij.records)):
        left = [Match("install", wrote.no, quote(f"OK: {wrote.text}"))]
    return ([] if order == "before" else left), hooked


def reboot_first(m: Model) -> str:
    """Return the note that a ry-install rerun fails until a reboot, as the replaced kernel still runs; or ""."""
    gone = m.ij.events.get(MODULES_GONE) if m.ij and m.install_order != "before" else None
    # after a boot-critical failure, a run that ended early, perhaps in its boot rebuild, or a log that does not settle
    # how it ended, a reboot waits for a rerun
    if gone is None or any(f.key in (*REBOOT_HOLDS, INSTALL_CONFLICT) for f in m.findings):
        return ""
    return f"reboot first: an upgrade removed the running kernel's modules (IJ {gone[0]}), which nft -c needs"


def reboot_hold(m: Model) -> Finding | None:
    """Return the finding for which the next reboot waits until a ry-install rerun passes, or None.

    A boot-critical failure is one, and so is a log without a result, as its run can have stopped in the boot rebuild.
    An interrupted run is none: ry-install logs DO NOT REBOOT itself where the signal hit pacman or the boot rebuild.
    Nor is a run that the captured boot followed, as that boot shows that its entry still starts.
    """
    if m.ij is None or m.install_order == "before":
        return None
    keys = (INSTALL_CRITICAL,) if m.ij.interrupted else REBOOT_HOLDS
    return next((f for f in m.findings if f.key in keys), None)


def rerun_passes(ij: InstallLog) -> str:
    """Return the test a ry-install rerun passes before a reboot is safe, as the report words it."""
    if ij.header.get("mode") == "install-file":  # it prints no run summary or verdict
        return "a rerun exits 0"
    return "a rerun's verdict reads PASS or PASS-WITH-WARNINGS"


def reboot_notes(
    m: Model, waiting: Sequence[InstallRow], owed: Sequence[Match], *, rerun: bool
) -> tuple[list[str], list[str]]:
    """Return the comments above and below a ry-install rerun: the reboot it needs first, and what a reboot applies."""
    steps = []
    if waiting:
        lines, verb = ranges([r.no for r in waiting], COMMENT_RUNS), "applies" if len(waiting) == 1 else "apply"
        steps.append(f"{plural(len(waiting), 'deferred step')} (IJ {lines}) {verb} at the next boot")
    if owed:
        lines = ranges([mt.no for mt in owed], COMMENT_RUNS)
        steps.append(f"ry-install left {plural(len(owed), 'change')} (IJ {lines}) to the next boot or login")
    after = f"{'capture the bug report and ' if waiting else ''}run ry-verify again"
    if first := reboot_first(m):  # that boot applies the steps too
        return comment("; ".join([first, *steps])), comment(f"then {after}")
    then = "then reboot" if rerun else "reboot"
    return [], comment(f"{then}: {' and '.join(steps)}; {after} after it") if steps else []


def by_hand(m: Model, hooked: Sequence[Match], step: str) -> list[str]:
    """Return the comment on the rows or records that no ry-install rerun settles, and the ry-verify run after them."""
    again, text = f"skips the {step} a file it finds unchanged", m.ij.logged if m.ij else {}
    if any(RETRY_KEEPS in text[mt.no] for mt in hooked):
        again = "leaves the restart deferred"
    elif any(re.search(UNIT_MASKED, text[mt.no]) for mt in hooked):
        again = "leaves the unit masked"
    elif any(re.search(UNIT_GONE, text[mt.no]) for mt in hooked):
        again = "finds no unit to restart"
    lines = ranges([mt.no for mt in hooked], COMMENT_RUNS)
    note = f"a rerun {again}: act on IJ {lines} by hand, then run ry-verify"
    return [*comment(note), f"{verify_script(m.vj)} --verify"]


def rerun_title(found: Sequence[Finding]) -> str:
    """Return the title of an action that only runs ry-install again: its run was cut short or its log is in doubt."""
    cut = any(f.key == INSTALL_UNFINISHED for f in found)
    return "Run ry-install to its end" if cut else "Run ry-install again, as its log contradicts itself"


def install_action(m: Model) -> Action | None:
    """Return the action for ry-install's FAIL, WARN, and pending DEFER rows, a boot-critical failure, or a cut run.

    Without a run summary, the log's FAIL and WARN records stand in for its rows.
    """
    if m.ij is None or m.install_foreign:  # a log of another system: install_pairing_action()
        return None
    found = [f for f in m.findings if f.key.startswith("install-") and f.key != INSTALL_PAIR and f.severity != "INFO"]
    if not found:
        return None
    rows, text = {r.no: r for r in m.ij.rows}, m.ij.logged
    acting = [rows[f.matches[0].no] for f in found if f.anchor.startswith("ryi-")]  # a row's own finding only
    fixing, waiting = [r for r in acting if r.result != "DEFER"], [r for r in acting if r.result == "DEFER"]
    critical = [f for f in found if f.key == INSTALL_CRITICAL]
    summary_ = m.ij.header.get("mode") != "install-file"  # an --install-file run prints no run summary or verdict
    cmds: list[str] = []
    if held := next((f for f in found if f.key in REBOOT_HOLDS), None):  # the HIGH one where there are both
        cmds += comment(f"{held.fid}: reboot only once {rerun_passes(m.ij)}")
    for r in fixing[:MAX_LISTED]:
        row = f"{clip(quote(r.check), 60)} — {clip(quote(r.evidence), 90)}"
        cmds += comment(f"ry-install {r.result} (IJ {r.no}): {row}")
    if rest := fixing[MAX_LISTED:]:
        cmds += comment(f"{plural(len(rest), 'more row')}: IJ {ranges([r.no for r in rest], COMMENT_RUNS)}")
    noted = [mt for f in found if f.anchor == "sub-9.2" for mt in f.matches]  # a run without a summary: its records
    noted += [  # and the INFO one below a deferred restart's WARN that says why no boot makes it
        Match("install", i.no, quote(f"INFO: {i.text}"))
        for i in m.ij.items
        if i.status == "INFO" and NOT_AT_BOOT in i.text
    ]
    for mt in noted[:MAX_LISTED]:
        cmds += comment(
            f"ry-install (IJ {mt.no}): {clip(mt.text, QUOTE_LIMIT if NAMES_COMMAND.search(mt.text) else QUOTE_CLIP)}"
        )
    if more := noted[MAX_LISTED:]:
        cmds += comment(f"{plural(len(more), 'more record')}: IJ {ranges([mt.no for mt in more], COMMENT_RUNS)}")
    said = [*(mt for f in found if f.anchor.startswith("ryi-") for mt in f.matches), *noted]  # each row, each record
    # a unit or package only the full install enables or adds: an --install-file rerun leaves it off and passes
    enabling = [mt for mt in said if not summary_ and ENABLE_UNIT.search(text[mt.no])]
    # a rerun of the unchanged file skips the post-hook and passes, save one from 7.311.0 that retries an owed
    # live-apply (post_hook_records()), and one of the install skips the restarts it left (left_restarts()): a change
    # left to the next boot or login waits for a reboot, as a DEFER row's does, and any other post-hook record, or a
    # restart no boot makes up for, wants acting on by hand, then ry-verify
    skips = left_restarts if summary_ else post_hook_records
    owed, hooked = ([], []) if critical else skips(m.ij, [mt for mt in said if mt not in enabling], m.install_order)
    aside = {mt.no for mt in (*owed, *hooked, *enabling)}
    acted = [mt for mt in said if mt.no not in aside and not text[mt.no].startswith("DEFER")]
    rerun = bool(critical or acted or any(f.key in (INSTALL_UNFINISHED, INSTALL_CONFLICT) for f in found))
    before, after = reboot_notes(m, waiting, owed, rerun=rerun)
    cmds += [*before, *remedy_commands(m.ij, enabling, rerun=rerun), *after]
    if hooked:
        cmds += by_hand(m, hooked, "restart for" if summary_ else "post-hook of")
    elif enabling:
        cmds.append(f"{verify_script(m.vj)} --verify")
    # as ry-verify's test reads; from 7.311.0 a rerun in the same boot retries the NetworkManager restart a deferral
    # left owed (RETRY_KEEPS) and, over Wi-Fi, defers it again
    clean = "ry-install exits 0 and logs no FAIL or WARN" + (
        ", the NetworkManager restart-deferred warning aside"
        if (m.ij.version or (0, 0, 0)) >= OWED_RERUN and any(RETRY_KEEPS in text[mt.no] for mt in owed)
        else ""
    )
    if hardware_mismatch(m.ij):  # a rerun on this hardware logs it again
        clean += ", the hardware-mismatch warning aside"
    verified = "ry-verify logs no FAIL or WARN" + (
        ", the hardware-mismatch warning aside" if hardware_mismatch(m.vj) else ""
    )
    tests = [("ry-install's run summary shows no FAIL or WARN row" if summary_ else clean)] if rerun else []
    tests += ["a report of a later boot lists no deferred step as LOW"] if waiting else []
    tests += [f"after a reboot, {verified}"] if owed else []
    tests += [verified] if (hooked or enabling) and not owed else []
    # a sentence opens with a capital, a tool's name aside; capitalize() would lower FAIL and WARN too
    done = j if (j := "; ".join(tests)).startswith("ry-") else j[:1].upper() + j[1:]
    title = "Fix what ry-install flagged" if fixing or critical or noted else rerun_title(found)
    title = title if rerun or hooked or enabling else "Reboot to apply what ry-install deferred"
    # Section 9.1 lists the rows, 9.2 the records; findings on the run itself, or of both kinds, are in Section 9.
    places = {"sub-9.1" if f.anchor.startswith("ryi-") else f.anchor for f in found}
    where = places.pop() if len(places) == 1 else INSTALL_ANCHOR
    why = f"{', '.join(fids(found))} in {section_ref(where)}"
    return Action("", title, why, cmds, done, fids(found), reboots=bool(before or after))


def install_pairing_action(m: Model) -> Action | None:
    """Return the action for a ry-install log of another system, or one that does not pair with ry-verify's."""
    if m.ij is None or not (found := [f for f in m.findings if f.key in (INSTALL_PAIRING, INSTALL_PAIR)]):
        return None
    if m.install_foreign:
        why = f"{found[0].fid}, its log comes from {m.install_foreign[0].words}"
        note = "build the report with this system's newest ry-install log, which this lists last"
        cmds = [*comment(note), "path sort ~/ry-install/logs/*/install-2*.jsonl"]
        return Action("", "Use this system's ry-install log", why, cmds, "A new report reads this system's log",
                      fids(found))  # fmt: skip
    reason = install_pair(m.vj, m.ij, first=m.install_first)[0][0]  # the first, as the finding's title has it
    why = f"{found[0].fid}, {lit(reason)}"
    timing = reason == PAIR_ORDER  # the order alone
    note = f"{first}; then " if (first := "" if timing else reboot_first(m)) else ""
    note += "run ry-install and ry-verify of one version and profile: ry-install before "
    note += f"{'another' if first else 'the'} reboot, ry-verify after it"
    cmds = [*comment(note), "sudo -v", *install_rerun(m.ij)]
    if timing:  # ry-verify ran in the captured boot, which began before the install ended: pairing_action()'s rerun
        # sudo -v opens install_action()'s ry-install rerun, which would end after this run: this run goes after it
        rerun = (act := install_action(m)) is not None and "sudo -v" in act.commands
        note = f"after {'the ry-install rerun and ' if rerun else ''}a reboot, capture the bug report again first "
        note += "(sudo cachyos-bugreport.sh)"
        cmds = [*comment(note), f"{verify_script(m.vj)} --verify", *comment("then build the report anew")]
    title, done = "Pair ry-install with ry-verify", "A new report shows no pairing finding"
    return Action("", title, why, cmds, done, fids(found), reboots=True)


def oom_result(match: Match) -> bool:
    """Return whether a line of evidence is systemd's OOM_RESULT entry on a unit, and no line of the kernel's."""
    return OOM_RESULT.search(with_login(match.logged)) is not None


def kernel_actions(m: Model) -> list[Action]:
    """Return the actions for the KERNEL_ERRORS findings: the kernel's journal, and systemd-oomd's for a unit's kill."""
    acts, cause, found = [], "The cause is identified", [f for f in m.findings if f.key in KERNEL_ERRORS]
    killed = {mt.boot for f in found for mt in f.matches if oom_result(mt)}
    oomd = [
        f"journalctl {which} -u systemd-oomd"
        for which, boot in (("-b", "current"), ("-b -1", "previous"))
        if boot in killed
    ]
    alone = [f for f in found if all(oom_result(mt) for mt in f.matches)]  # the kills no kernel line shows
    if kernel := [f for f in found if f not in alone]:
        # "" for dmesg lines, which are the current boot's
        boots = {mt.boot for f in kernel for mt in f.matches if not oom_result(mt)}
        level = "notice" if any(f.key == "kernel-taint" for f in kernel) else "warning"  # some taints are notices
        texts = [with_login(mt.logged) for f in kernel for mt in f.matches]
        level = next((low for low, words in QUIET_ERRORS if any(words.search(t) for t in texts)), level)
        cmds = [
            f"journalctl -k {which} -p {level} -o short-monotonic"
            for which, wanted in (("-b", bool(boots - {"previous"})), ("-b -1", "previous" in boots))
            if wanted
        ]
        why = f"{', '.join(f.fid for f in kernel)} in {section_ref('sub-2.1')}"
        if not alone:
            cmds += oomd  # for the units of a finding on kills that has kernel lines too
        lines = [(mt.stream, mt.boot or "current", mt.logged) for f in kernel for mt in f.matches if not oom_result(mt)]
        # both logs can show one error; a message that one log repeats word for word is another error each time
        one = len({line[1:] for line in lines}) == 1 and len(set(lines)) == len(lines)
        title = f"Investigate the kernel error{'' if one else 's'}"
        acts.append(Action("", title, why, cmds, cause, fids(kernel)))
    if alone:
        title = f"Investigate the out-of-memory kill{'s' if len(alone[0].matches) > 1 else ''}"
        acts.append(Action("", title, f"{alone[0].fid} in {section_ref('sub-2.1')}", oomd, cause, fids(alone)))
    return acts


def failure_actions(m: Model) -> list[Action]:
    """Return the actions for the ry-install and ry-verify logs, then those for the findings with their own look-ups.

    These are kernel errors, an abnormal reset, crashes, and failed units; rule_actions() answers the others.
    """
    logs = [pairing_action(m), verify_action(m), install_pairing_action(m)]
    # a ry-install rerun goes before ry-verify's run, which pairs only with an install that ended before it, and so do
    # the commands that enable a unit, which that run checks
    first = (act := install_action(m)) is not None and any(c.startswith("sudo ") for c in act.commands)
    acts = [a for a in ([act, *logs] if first else [*logs, act]) if a]
    acts += kernel_actions(m)
    cause = "The cause is identified"
    if reset := [f for f in m.findings if f.key == "reset-abnormal"]:
        why = f"{reset[0].fid} in {section_ref('sub-2.1')}"
        acts.append(Action("", "Find why the previous boot ended", why, ["journalctl -b -1 -e"], cause, fids(reset)))
    cores = [f for f in m.findings if f.key == "core-dump"]
    if crashes := {(mt.boot, int(pid)) for f in cores for mt in f.matches for pid in CORE_PID.findall(mt.logged)}:
        pids = sorted({pid for _, pid in crashes})  # coredumpctl info shows the crashes of a PID in either boot
        cmds = ["coredumpctl list", *[f"coredumpctl info {pid}" for pid in pids[:MAX_LISTED]]]
        if len(pids) > MAX_LISTED:
            cmds.append(f"# {len(pids) - MAX_LISTED:,} more: coredumpctl list names them all")
        why = f"{plural(len(crashes), 'process', 'processes')} crashed"
        done = "The crashing program is identified" if len(crashes) == 1 else "The crashing programs are identified"
        title = "Inspect the crash" if len(crashes) == 1 else "Inspect the crashes"
        acts.append(Action("", title, why, cmds, done, fids(cores)))
    if units := failed_units(m):
        cur, prev = (sum(1 for u in units if u.boot == boot) for boot in ("current", "previous"))
        both, one = cur and prev, len({(u.name, u.user) for u in units}) == 1
        where = "both boots" if both else f"the {units[0].boot} boot"
        name = lit(clip(units[0].shown, QUOTE_LIMIT))  # cut as a quote is; unit_search() takes the whole name
        failed = f"`{name}` failed" if one else f"{plural(len(units), 'unit')} failed"
        why = f"{failed} in {where}"
        if both and not one:  # each boot's units: "in both boots" would say that every unit failed in both
            why = f"{plural(cur, 'unit')} failed in the current boot and {prev:,} in the previous"
        title = "Inspect the failed unit" if one else "Inspect the failed units"
        owners = fids(f for f in m.findings if f.key == "unit-failed")
        acts.append(Action("", title, why, unit_commands(units), "No unit stays failed", owners))
    elif unnamed := [f for f in m.findings if f.key == "unit-failed"]:  # its lines name no unit
        why = f"{unnamed[0].fid} in {section_ref('sub-2.1')}"
        title = f"Inspect the failed unit{'s' if len({mt.logged for mt in unnamed[0].matches}) > 1 else ''}"
        acts.append(Action("", title, why, unit_commands([]), "No unit stays failed", fids(unnamed)))
    return acts


def id_order(label: str) -> tuple[int, int]:
    """Return the sort key of a finding ID (H-1 before I-10) or a rule kind (WATCH, SETTING, NOTE), kinds last."""
    if label in SEVERITY_RANK:
        return (10 + SEVERITY_RANK[label], 0)
    level, _, number = label.partition("-")
    return ("HMLI".find(level), int(number) if number.isdigit() else 0)


def fids(findings: Iterable[Finding]) -> list[str]:
    """Return the IDs of findings, in register order."""
    return sorted((f.fid for f in findings), key=id_order)


def id_ranges(ids: Sequence[str]) -> str:
    """Return finding IDs as an action's Findings cell: a run of one level as its first and last ID, en-dash joined."""
    runs: list[list[tuple[str, int]]] = []
    for level, number in ((i.partition("-")[0], int(i.partition("-")[2])) for i in sorted(ids, key=id_order)):
        if runs and runs[-1][-1][0] == level and runs[-1][-1][1] == number - 1:
            runs[-1].append((level, number))
        else:
            runs.append([(level, number)])
    return ", ".join(f"{r[0][0]}-{r[0][1]}" + (f"–{r[-1][0]}-{r[-1][1]}" if len(r) > 1 else "") for r in runs) or "—"


def redacted_unit_commands(_m: Model, f: Finding) -> list[str]:
    """Return a journal search per boot of the finding's entries, of every manager; it names the unit redacted here."""
    return [
        f"journalctl {which} -p warning -g 'Failed with result'"
        for boot, which in (("current", "-b"), ("previous", "-b -1"))
        if any(mt.boot == boot for mt in f.matches)
    ]


def p2p_commands(_m: Model, f: Finding) -> list[str]:
    """Return a restart and the state check of each P2P device in the evidence, under the drop-in that unmanages it."""
    # as every such name opens
    texts = (re.sub(rf"p2p-{HIDDEN}-", "p2p-dev-", with_login(mt.logged)) for mt in f.matches)
    # the name runs on to a blank, a bracket, a slash, a quote, or a mark that ends or parts words
    names = (d for text in texts for d in re.findall(r"""\bp2p-dev-([^\s()\[\]/'":;,]+)""", text))
    found = {sanitize(as_logged(d.rstrip("."))) for d in names}
    devices = sorted(d for d in found if not re.search(r"[\[<]", d))  # a masked part, as [MAC], names no device
    return [
        *comment("a conf.d drop-in unmanages it: a [device-*] section with match-device=type:wifi-p2p and managed=0"),
        "sudo systemctl restart NetworkManager.service",
        *[f"nmcli -g GENERAL.STATE device show {fish_quote(f'p2p-dev-{d}')}" for d in devices[:MAX_LISTED]],
        *([f"# {len(devices) - MAX_LISTED:,} more: nmcli device lists them all"] if len(devices) > MAX_LISTED else []),
        *(["nmcli -g DEVICE,TYPE,STATE device | string match '*:wifi-p2p:*'"] if len(devices) < len(found) else []),
    ]


def joystick_commands(_m: Model, f: Finding) -> list[str]:
    """Return the session-environment check under the evidence's device IDs, written as SDL lists them."""
    found = [ids for mt in f.matches for ids in USB_ID.findall(with_login(mt.logged))]
    ids = list(dict.fromkeys(f"0x{vendor}/0x{product}".lower() for vendor, product in found))
    lead = "SDL_GAMECONTROLLER_IGNORE_DEVICES takes vendor/product IDs, comma-separated"
    more = f" and {len(ids) - MAX_LISTED:,} more" if len(ids) > MAX_LISTED else ""
    named = f"{lead}; the evidence names {','.join(ids[:MAX_LISTED]) if ids else 'none'}{more}"
    return [
        *comment(named, len(lead) + 2 if ids else -1),
        "systemctl --user show-environment | string match 'SDL_GAMECONTROLLER_IGNORE_DEVICES=*'",
    ]


def drive_commands(m: Model, f: Finding) -> list[str]:
    """Return the SMART report of each failing drive, which inxi names on the ID line above the drive's SMART line."""
    drives, name = [], ""
    for line in (with_login(text) for _, text in m.br.inxi):
        name = hit[1] if (hit := re.match(rf"\s*ID-\d+: /{DEV}/(\S+)", line)) else name
        if name and any(p.search(line) for p in COMPILED[f.key]):
            drives.append(name)
    more = [f"# {len(drives) - MAX_LISTED:,} more: sudo inxi -Da lists them all"] if len(drives) > MAX_LISTED else []
    return [*(f"sudo smartctl -a /dev/{fish_quote(name)}" for name in drives[:MAX_LISTED]), *more]


def unread_commands(m: Model, f: Finding) -> list[str]:
    """Return the package smartctl comes in, where inxi misses it, and the SMART report of each drive not read."""
    missing = any("smartctl not installed" in mt.text for mt in f.matches)
    names = [name for name in unread_drives(m.br) if re.fullmatch(r"[\w-]+", name)]
    return [
        *(["sudo pacman -Syu smartmontools"] if missing else []),
        *(f"sudo smartctl -a /dev/{name}" for name in names[:MAX_LISTED]),
    ]


def jack_commands(_m: Model, _f: Finding) -> list[str]:
    """Return the package swap; pacman asks to remove jack2 or jack, which conflicts with pipewire-jack."""
    return [*comment("pacman asks to remove jack2 or jack, which conflicts"), "sudo pacman -Syu pipewire-jack"]


def fixed_commands(*commands: str) -> Callable[[Model, Finding], list[str]]:
    """Return a task's command builder for commands that no evidence changes."""
    return lambda _m, _f: list(commands)


# The commands of each rule's task, built from its finding's evidence; a task without an entry has none.
RULE_COMMANDS: dict[str, Callable[[Model, Finding], list[str]]] = {
    "redacted-unit": redacted_unit_commands, "nm-p2p": p2p_commands, "drive-health": drive_commands,
    "hid-joystick": joystick_commands, "jack-server": jack_commands, "drive-unread": unread_commands,
    "cpu-vulnerable": fixed_commands("grep -ri vulnerable /sys/devices/system/cpu/vulnerabilities",
                                     "grep -m1 microcode /proc/cpuinfo"),
    "clocksource": fixed_commands("cat /sys/devices/system/clocksource/clocksource0/{current,available}_clocksource",
                                  "journalctl -k -b -g 'clocksource|TSC'"),
    "cpu-ceiling": fixed_commands("grep . /sys/devices/system/cpu/cpufreq/policy*/{scaling,cpuinfo}_max_freq",
                                  "cpupower frequency-info"),
    "gfx-second-ring": fixed_commands("uname -r", "journalctl -k -b -g 'ring gfx_0'"),
}  # fmt: skip
NO_TASK = "The finding no longer shows"  # the completion test of a finding whose rule names no task


def rule_actions(m: Model, answered: set[str]) -> list[Action]:
    """Return an action for each finding that calls for one and whose ID is not in answered, in register order."""
    rules = {r.key: r for r in RULES}
    acts = []
    for f in m.findings:
        if f.severity == "INFO" or f.fid in answered:
            continue
        rule = rules.get(f.key)
        task = rule.task if rule and rule.task else f"Act on {f.fid} as its card says"
        commands = RULE_COMMANDS.get(f.key)
        why = f"{f.fid} in {section_ref('sub-2.1')}"
        done = (rule.done if rule else "") or NO_TASK
        acts.append(Action("", task, why, commands(m, f) if commands else [], done, [f.fid]))
    return acts


def plan_actions(m: Model) -> list[Action]:
    """Return the actions the findings call for, each with its commands, if any, and a completion test."""
    acts = failure_actions(m)
    acts += rule_actions(m, {fid for a in acts for fid in a.findings})
    failing = {f.fid for f in m.findings if f.key == "drive-health"}  # its backup first: a rerun writes to the drive
    # a reboot last: the others' look-ups count boots from the running one
    acts.sort(key=lambda a: (a.reboots, failing.isdisjoint(a.findings)))
    for n, a in enumerate(acts, 1):
        a.aid = f"A-{n}"
    return acts


# What a reset reason of a data fabric sync flood, 0x08000800 on this chip, adds to the card of an abnormal reset.
SYNC_FLOOD = "data fabric sync flood"
SYNC_FLOOD_NOTE = (
    "A data fabric sync flood names no cause. On this chip, one has followed the moment all displays powered off "
    "(drm/amd #6342). If the previous boot ended right after the screens went dark, set Turn off screen to Never for a "
    "test and keep the screen lock on. Add no amdgpu.dcdebugmask without such a match."
)
# The flags that a warning (W), an oops (D), a soft lockup (L), or a bad page (B) leaves; G names no proprietary module.
SPLAT_TAINT = re.compile(r"\bTainted: (?:G[ BDLW]+\d|(?:\[[BDLW]\]=\w+(?:, )?)+$)")


def fold_taints(found: dict[str, Finding]) -> None:
    """Move the taint lines that only show the flags of an earlier splat of their boot to the NOTE on call traces."""
    taint, splat = found.get("kernel-taint"), found.get("kernel-splat")
    if taint is None or splat is None:
        return
    first = {mt.boot or "current": mt.no for mt in reversed(splat.matches)}  # per boot, the line of its first splat
    own, rest = [], []
    for mt in taint.matches:
        below = mt.no > first.get(mt.boot or "current", math.inf)
        (own if below and SPLAT_TAINT.search(with_login(mt.logged)) else rest).append(mt)
    taint.matches = rest
    if not rest:
        del found["kernel-taint"]
    if own:
        rule = next(r for r in RULES if r.key == "call-trace")
        f = Finding(rule.key, rule.title, rule.area, rule.severity, rule.explanation, rule.action)
        found.setdefault(rule.key, f).matches += own


def annotate(found: dict[str, Finding], br: BugReport) -> dict[str, Finding]:
    """Return the findings, one per event, with what their evidence adds: a note, or the failing drives' models."""
    fold_taints(found)
    if (f := found.get("reset-abnormal")) and any(SYNC_FLOOD in with_login(mt.logged) for mt in f.matches):
        f.notes.append(SYNC_FLOOD_NOTE)
    if f := found.get("drive-health"):
        f.checks = [d.model for d in drives(br) if d.health == "FAILED"]
    return found


def claim_records(found: dict[str, Finding], vj: VerifyLog) -> None:
    """Attribute ry-verify's records that a rule of the "verify" stream knows to that rule's finding."""
    for item in vj.items:
        if rule := match_rule("verify", item.text[:SCAN_LIMIT]):
            f = Finding(rule.key, rule.title, rule.area, rule.severity, rule.explanation, rule.action)
            found.setdefault(rule.key, f).matches.append(Match("verify", item.no, quote(f"{item.status}: {item.text}")))


UNIT_RULES = ("unit-failed", "redacted-unit", "redacted-dbus-unit")  # the rules on a unit that failed


def note_later_failures(found: dict[str, Finding], br: BugReport, vj: VerifyLog, run: Placed) -> None:
    """Note the unit failures of the captured boot that came after ry-verify's run, whose unit checks missed them."""
    if run.side != "during" or not run.sole or vj.finished is None:
        return
    ended, step = wall_stamps(br, vj.finished)[-1], kernel_step(br)
    for f in (found[k] for k in UNIT_RULES if k in found):
        late = [mt for mt in f.matches if mt.boot == "current" and mt.no >= step and mt.when and mt.when > ended]
        if late and late[0].when:
            first = duration_text((late[0].when - ended).total_seconds())
            lines = ranges([mt.no for mt in late], COMMENT_RUNS)
            f.notes.append(f"ry-verify had ended {first} before BR {lines}: its unit checks say nothing of that.")


def use_records(found: dict[str, Finding], br: BugReport, vj: VerifyLog, run: Placed) -> None:
    """Let a paired ry-verify run's records lower the findings that they answer, then cite and add them."""
    claim_records(found, vj)
    apply_mitigations(found, vj)
    cite_records(found, vj)
    note_later_failures(found, br, vj, run)


def analyze(br: BugReport, vj: VerifyLog, ij: InstallLog | None) -> Model:
    """Run every analysis step and return the report's model; ij is the ry-install log, if any.

    Raise InputError past LOGINS_MAX home directories.
    """
    STATE.root_uuid = root_uuid(br) or vj.root_uuid  # ry-verify's, where the bug report redacts it
    # unlike those mask() hides, a login of any length, as the capture script redacts it; no rule's word is over 32 long
    said = "\n".join(json.dumps(log.records, ensure_ascii=False) for log in (vj, ij) if log)  # repr() escapes a joiner
    homes = Counter(re.findall(rf"/home/(?!<)([{WORD}.+-]{{1,32}})", said))
    STATE.login = homes.most_common(1)[0][0] if homes else ""
    names = set(HOME_LOGIN.findall(said))
    if len(names) > LOGINS_MAX:
        msg = f"the JSONL logs name {len(names):,} home directories; a ry-verify or ry-install log names a few"
        raise InputError(msg)
    # each as it is and as a unit name spells it
    logins = "|".join(sorted(map(re.escape, names | {n.replace("-", r"\x2d") for n in names}), reverse=True))
    # not \b, which does not hold past a login's closing hyphen or before its opening dot
    STATE.logins = re.compile(rf"({PLACEHOLDER.pattern})|{LOGIN_BEFORE}(?:{logins})(?!\w)") if names else None
    facts = {**inxi_facts(br), **dmesg_facts(br), **scheduler_facts(br)}
    if "kernel" not in facts and (release := kernel_release(br)):
        facts["kernel"] = release  # the bug report's uname line stands in for a missing inxi block
    # Shown on the cover, in the health table, and in every running header; cut so a table row fits a page.
    facts = {k: clip(sanitize(v, fact=True), QUOTE_LIMIT) for k, v in facts.items()}
    found = annotate(attribute(br), br)
    start = kernel_start(br)
    cmdline = cmdline_rows(br, vj)
    clocks = boot_clocks(br, start)
    verify_at = place_run(br, clocks, (vj.started, vj.finished))
    foreign = foreign_log(br, vj, facts.get("cpu", ""), verify_at, cmdline[1])
    # another system's or boot's records say nothing of this one, nor does their root where this one's is redacted
    STATE.root_uuid = root_uuid(br) or ("" if foreign else vj.root_uuid)
    if not foreign:
        use_records(found, br, vj, verify_at)
    findings = [f for f in found.values() if f.severity in FINDING_LEVELS]
    findings += [pairing_finding(vj, foreign)] if foreign else verify_findings(vj)
    if not foreign:  # a foreign log's rerun answers these too
        findings += [f for f in (unfinished_finding(vj), unlogged_finding(vj)) if f]
    alien = install_foreign(br, vj, ij, facts.get("cpu", ""), foreign_verify=bool(foreign)) if ij else []
    install_at, first = Placed(), None
    if ij is not None:
        install_at = place_run(br, clocks, (ij.started, ij.ended), None if foreign else vj.started, by_end=True)
        install_at = Placed(key=install_at.key) if alien else install_at  # another system's run
        first = None if alien or foreign else install_first(clocks, vj, ij, verify_at, install_at)
        # nothing to pair with in a foreign ry-verify log: its rerun shows the version and profile to compare
        findings += install_findings(
            ij, install_at.side, alien, [] if alien or foreign else install_pair(vj, ij, first=first)
        )
    findings.sort(key=register_order)
    counters: dict[str, int] = {}
    for f in findings:
        level = f.severity[0]
        counters[level] = counters.get(level, 0) + 1
        f.fid = f"{level}-{counters[level]}"
    rest = [f for f in found.values() if f.severity not in FINDING_LEVELS]
    others = sorted(rest, key=lambda f: SEVERITY_RANK[f.severity])
    marks, quiet = timeline(br)
    keywords = keyword_entries(br, note_lines(others))
    m = Model(br, vj, findings, others, marks, quiet, start, verify_sections(vj), facts, [], keywords, [], foreign)
    m.cmdline, m.ij, m.install_foreign, m.install_first = cmdline, ij, alien, first
    m.clocks, m.verify_at, m.install_at, m.install_order = clocks, verify_at, install_at, install_at.side
    m.captures = capture_points(m)
    # Each health row holds a check, its result, a detail, and the source.
    m.health = [*verify_health(m), *install_health(m), *entry_health(m), *gpu_health(m), *hardware_health(m)]
    m.actions = plan_actions(m)
    return m


# ── FIGURES ───────────────────────────────────────────────────────────
# Navy-tone vector charts: matplotlib, text as paths, through svglib, which drops hatching: tones, outlines, stripes.
C_INK, C_DARK, C_MID, C_LIGHT = "#1a2b4c", "#3b4f73", "#8796b0", "#c8d1df"  # navy tones, each its own gray in print
CW = 7.1  # chart width in inches: the 512 pt text frame
FIG_MAX_HEIGHT = 7.5  # inches; a row-scaled chart stops growing here so it fits a page with headings, lead, and caption


def fig_height(base: float, per_row: float, rows: int) -> float:
    """Return a row-scaled figure height in inches, capped at FIG_MAX_HEIGHT."""
    return min(base + per_row * rows, FIG_MAX_HEIGHT)


MPL_FONTS = ("IBMPlexSans-Regular", "IBMPlexSans-SemiBold")  # the faces the charts use: labels and titles
MPL_STYLE: dict[str, Any] = {
    "font.family": "IBM Plex Sans", "font.size": 7.6, "svg.fonttype": "path", "svg.hashsalt": "gtr9-postboot",
    "axes.linewidth": 0.6, "axes.edgecolor": "#3a3a3a", "xtick.major.width": 0.5, "ytick.major.width": 0,
    "xtick.major.size": 2.5, "axes.labelcolor": "#222", "xtick.color": "#333", "ytick.color": "#222",
    "axes.titlesize": 8.2, "axes.titleweight": "semibold", "axes.titlelocation": "left", "legend.frameon": False,
    "legend.fontsize": 7.2, "axes.labelsize": 7.2, "timezone": "UTC", "date.epoch": "1970-01-01T00:00:00",
}  # fmt: skip
CHART_NOTE = 6.4  # pt, text inside a chart: bar values, the lane and pause labels, and the uptime strip's labels
STATUS_ORDER = ("OK", "FAIL", "GEN_FAIL", "WARN", "INFO")  # as the ry-verify chart stacks and its caption names them
# The bar looks that keep apart in black and white, which ry-verify statuses and boot phases share.
SOLID: dict[str, Any] = {"color": C_INK}
STRIPED: dict[str, Any] = {"facecolor": "white", "edgecolor": C_INK, "lw": 0.4}  # outlined white, then striped
PALE: dict[str, Any] = {"color": C_LIGHT}
STATUS_STYLE: dict[str, dict[str, Any]] = {
    "OK": PALE, "INFO": {"facecolor": "white", "edgecolor": C_INK, "lw": 0.6},
    "WARN": STRIPED, "GEN_FAIL": SOLID, "FAIL": SOLID,
}  # fmt: skip
STRIPES = {"WARN": C_INK, "GEN_FAIL": "white", "initrd": C_INK}  # striped bars and their stripes' color
STRIPE_STEP, STRIPE_WIDTH = 1.8, 0.45  # pt between stripe centers, and a stripe's width
BAR_HEIGHT = 0.62  # a row's bar in the boot phase band and the ry-verify chart, stripes included
BAR_FILL = 0.84  # the share of its bin a bar fills in the boot chart and the journal timeline


def unit_points(fig: Figure, ax: Axes) -> float:
    """Return the points one x unit spans (a decade on a log axis) once the figure is laid out; layout runs first."""
    fig.draw_without_rendering()
    lo, hi = ax.get_xlim()
    if ax.get_xscale() == "log":
        lo, hi = math.log10(lo), math.log10(hi)
    return ax.get_window_extent().width * 72 / fig.dpi / (hi - lo)


def stripes(ax: Axes, span: tuple[float, float], y: float, height: float, color: str, per: float) -> None:
    """Draw vertical stripes STRIPE_STEP apart across a bar from span[0] to span[1] at y, inside its ends."""
    log = ax.get_xscale() == "log"
    a, b = (math.log10(v) for v in span) if log else span
    step = STRIPE_STEP / per
    xs = [a + (k + 0.5) * step for k in range(int((b - a) / step))]
    ax.vlines([10**x for x in xs] if log else xs, y - height / 2, y + height / 2, colors=color, lw=STRIPE_WIDTH)


def striped_key(color: str) -> object:
    """Return a legend handler that draws a key as its striped bar: outlined white, stripes in color, or reversed."""
    from matplotlib.legend_handler import HandlerBase
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle

    class Striped(HandlerBase):
        """A legend key drawn as a striped bar."""

        def create_artists(
            self, legend: object, orig_handle: object, xdescent: float, ydescent: float, width: float, height: float,
            fontsize: float, trans: Transform,
        ) -> list[Artist]:  # fmt: skip
            """Return the key's box and its stripes; the legend, the handle, and the font size play no part."""
            del legend, orig_handle, fontsize
            x0, y0 = -xdescent, -ydescent
            face = C_INK if color == "white" else "white"
            box = Rectangle((x0, y0), width, height, facecolor=face, edgecolor=C_INK, lw=STRIPED["lw"], transform=trans)
            n = max(1, int(width / STRIPE_STEP))
            lines = [Line2D([x, x], [y0, y0 + height], color=color, lw=STRIPE_WIDTH, transform=trans)
                     for x in (x0 + (k + 0.5) * width / n for k in range(n))]  # fmt: skip
            return [box, *lines]

    return Striped()


def striped_legend(fig: Figure, handles: Sequence[Any], names: Sequence[str]) -> None:
    """Add a figure's legend below it, one column per key; the key of a striped look, as names gives it, is striped."""
    keys = {h: striped_key(STRIPES[n]) for h, n in zip(handles, names, strict=True) if n in STRIPES}
    fig.legend(handles=handles, loc="outside lower center", ncol=len(handles), handler_map=keys)


@contextlib.contextmanager
def no_matplotlibrc() -> Generator[None]:
    """Run the block without MPLBACKEND and out of reach of any matplotlibrc: matplotlib applies both as it loads."""
    kept, here = {k: os.environ.get(k) for k in ("MPLBACKEND", "MATPLOTLIBRC")}, -1
    try:
        with interrupts_deferred():  # a signal waits until all of it is set, and below, until all of it is back
            os.environ.update(MPLBACKEND="", MATPLOTLIBRC=os.devnull)  # as good as unset, and an empty file
            with contextlib.suppress(OSError):  # a working directory it cannot search shows matplotlib no file either
                here = os.open(".", os.O_PATH)  # leads back to a removed directory too, which has no path
                os.chdir(STATE.chart_dir)  # matplotlib looks in the working directory first
        yield
    finally:
        DEFERRING.append(True)
        with interrupts_deferred(begun=True):
            for key, value in kept.items():
                os.environ.pop(key, None)
                if value is not None:
                    os.environ[key] = value
            if here >= 0:
                os.fchdir(here)
                os.close(here)


def _mpl() -> ModuleType:
    """Import matplotlib on first use (after the preflight), register the fonts, and apply the house style."""
    if STATE.mpl is not None:
        return STATE.mpl
    with no_matplotlibrc():
        import matplotlib as mpl

    config_dir, names = mpl.get_configdir, vars(mpl)
    try:
        names.update(get_configdir=lambda: os.devnull)  # matplotlib.style, loading, looks there for style files
        mpl.rcdefaults()  # leaves timezone and date.epoch, which MPL_STYLE sets
        mpl.use("svg")
        import matplotlib.pyplot as plt
    finally:
        names.update(get_configdir=config_dir)  # the block's one call, so a signal comes after it
    from matplotlib import font_manager

    fm = font_manager.fontManager
    known = len(fm.ttflist)
    for stem in MPL_FONTS:
        fm.addfont(str(STATE.font_dir / f"{stem}.ttf"))
    ours = fm.ttflist[known:]
    names = {font.name for font in ours}
    fm.ttflist = [font for font in fm.ttflist[:known] if font.name not in names] + ours
    for key, value in MPL_STYLE.items():
        plt.rcParams[key] = value  # ty: ignore[invalid-assignment]  # the stubs take only known names as keys
    STATE.mpl = plt
    return plt


def clean(ax: Axes, *, grid: bool = True) -> None:
    """Hide the top, right, and left spines and the y ticks, and add a light vertical grid behind the bars."""
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(b=False)
    ax.tick_params(axis="y", which="both", length=0)  # a log axis has minor ticks too
    if grid:
        ax.xaxis.grid(visible=True, color="#dde3ec", lw=0.5)
        ax.set_axisbelow(b=True)


def log_counts(ax: Axes, peak: int) -> float:
    """Put a count axis on a log scale, from 0.8 to a top of 1.8 times the peak, and return that top."""
    from matplotlib.ticker import FuncFormatter, NullFormatter

    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))  # 1, 10, 100, as the uptime strip reads
    ax.yaxis.set_minor_formatter(NullFormatter())  # a range under a decade would label its minor ticks too
    top = peak * 1.8
    ax.set_ylim(0.8, top)
    return top


def row_limits(ax: Axes, rows: int) -> None:
    """Set a row chart's y range: one unit per row, with room for the first and last rows' bars and ticks."""
    ax.set_ylim(-0.6, rows - 0.4)


def comma_ticks(ax: Axes) -> None:
    """Print the ticks of an x axis that reaches 1,000 with thousands commas, as the report's text has them."""
    if ax.get_xlim()[1] >= 1000:  # a shorter axis keeps matplotlib's own labels: equal decimals and no offset
        ax.xaxis.set_major_formatter("{x:,.10g}")


def value_label(ax: Axes, x: float, y: float, text: str) -> None:
    """Write a bar's value 3 pt past its end, whatever the axis scale, boxed in white over the grid lines."""
    ax.annotate(
        text, (x, y), xytext=(3, 0), textcoords="offset points", va="center", fontsize=CHART_NOTE,
        bbox={"boxstyle": "square,pad=0.1", "facecolor": "white", "edgecolor": "none"},
    )  # fmt: skip


def status_text(counts: dict[str, int]) -> str:
    """Return status counts in STATUS_ORDER without the zeros, as 10 OK, 3 FAIL, 1 WARN, 4 INFO."""
    return ", ".join(f"{counts[k]:,} {k}" for k in STATUS_ORDER if counts.get(k)) or "no records"


@contextlib.contextmanager
def errors_named(path: Path) -> Generator[None]:
    """Run the block; an OSError that names no file, as that of a write to a full disk, then names path."""
    try:
        yield
    except OSError as exc:
        if exc.errno is not None and exc.filename is None:  # without a number, the name would replace the message
            exc.filename = str(path)
        raise


FIG_PAD = 0.04  # inches of white around a saved figure


def save(fig: Figure, name: str, *, full_width: bool = False) -> str:
    """Write one figure as SVG into the build's chart directory, close it, and return its name."""
    box: Any = "tight"
    if full_width:
        from matplotlib.transforms import Bbox

        tight = fig.get_tightbbox()
        box = Bbox.from_extents(0, tight.y0 - FIG_PAD, fig.get_figwidth(), tight.y1 + FIG_PAD)
    path = STATE.chart_dir / f"{name}.svg"
    with errors_named(path):
        fig.savefig(path, format="svg", bbox_inches=box, pad_inches=FIG_PAD, metadata={"Date": None})
    _mpl().close(fig)
    return name


def align_x(figs: Sequence[Figure]) -> None:
    """Give every axes of the figures one left and one right edge, so time charts on one scale line up."""
    for fig in figs:
        fig.draw_without_rendering()  # runs the figure's constrained layout
        fig.set_layout_engine("none")
    boxes = [ax.get_position() for fig in figs for ax in fig.axes]
    left, right = max(b.x0 for b in boxes), min(b.x1 for b in boxes)
    for _ in range(8):
        for fig in figs:
            for ax in fig.axes:
                box = ax.get_position()
                ax.set_position((left, box.y0, right - left, box.height))
        spill = max(fig.get_tightbbox().x1 + FIG_PAD - fig.get_figwidth() for fig in figs)  # inches
        if spill <= 0:
            break
        right -= (spill + 0.01) / CW


BOOT_SPAN = 600.0  # seconds of the ring buffer the boot chart covers at most
BOOT_MIN_SPAN = 1.0  # s, the least it covers, so lines all stamped near 0 s still draw a chart
BOOT_PAUSE = 30.0  # s; the boot's dmesg burst ends at the first pause this long after the last milestone
# Milestones of the boot whenever they come (a slow disk passphrase); Wi-Fi associating past the burst's window is not.
BOOT_MARKS = ("initrd starts", "init starts", "Root mounted", "Switching root")
BOOT_BARS = 120  # most bars the boot chart draws
BAR_WIDTHS = (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0)  # s, the bar widths the boot chart picks from
PAUSE_MIN = 0.5  # s; a shorter stretch without dmesg output during the boot is no pause the pause table lists
PAUSE_QUOTE = 90  # characters of each line the pause table quotes: with its BR prefix, three lines of its column
PAUSES = 5  # longest pauses the pause table lists


def boot_bin(xmax: float) -> float:
    """Return the boot chart's bar width: the narrowest that draws at most BOOT_BARS bars up to xmax."""
    return next((w for w in BAR_WIDTHS if xmax / w <= BOOT_BARS), BAR_WIDTHS[-1])


def quiet_span(gap: tuple[float, float], xmax: float) -> tuple[float, float] | None:
    """Return the stretch of the boot chart shaded for the quiet gap: the bars wholly inside it, up to xmax."""
    step = round(boot_bin(xmax) * 1e6)
    a = (round(gap[0] * 1e6) // step + 1) * step / 1e6
    b = min(round(gap[1] * 1e6) // step * step / 1e6, xmax)
    return (a, b) if b > a else None


def burst_end(m: Model) -> tuple[float, bool] | None:
    """Return when the boot's burst of dmesg lines ends and whether it was cut; None once dmesg lost the boot."""
    if not holds_boot(m.br):
        return None
    late = max((v for k, v in m.milestones.items() if k in BOOT_MARKS), default=0.0)  # init, root mount, root switch
    window = late + BOOT_SPAN  # a full window after the last of them, however close to BOOT_SPAN it comes
    last = max((v for v in m.milestones.values() if v < window), default=0.0)  # Wi-Fi associating past it is none
    times = sorted(e.t for e in m.br.dmesg)
    end, cut = times[0], False
    for t in times[1:]:
        if t - end >= BOOT_PAUSE and end >= last:
            break  # what follows the pause is the running system, not the boot
        if t >= window:
            cut = True  # the window ends before a pause does
            break
        end = t
    else:  # dmesg ends first: its last line ends the burst only if the capture comes a pause later
        capture = m.captures.get("bug report", inxi_uptime(m.br))
        # the capture's time counts a sleep that stopped dmesg's clock, so it shows no pause then
        cut = capture is None or capture - end < BOOT_PAUSE or any(s.stops for s in sleeps(m.br))
    return end, cut


def boot_burst(m: Model) -> float | None:
    """Return when the boot's burst of dmesg lines ends, or None when dmesg no longer holds the boot."""
    burst = burst_end(m)
    return None if burst is None else burst[0]


def boot_phases(m: Model) -> list[tuple[str, float, float]]:
    """Return the boot phases dmesg bounds, as (name, start, end) in seconds since kernel start."""
    marks = m.milestones
    init = marks.get("initrd starts", marks.get("init starts"))
    initrd = "initrd starts" in marks or "Switching root" in marks
    spans = (
        ("Kernel", 0.0, init),
        ("initrd", init if initrd else None, marks.get("Switching root")),
        ("Userspace", marks.get("Switching root") if initrd else init, boot_burst(m)),
    )
    return [(name, a, b) for name, a, b in spans if a is not None and b is not None and b > a]


def phase_duration(name: str, a: float, b: float, *, cut: bool) -> str:
    """Return a phase's duration as the report prints it; a userspace whose burst was cut lasts at least that."""
    return ("≥" if cut and name == "Userspace" else "") + secs(gap_seconds(a, b))


def boot_axis(m: Model) -> tuple[float, dict[str, float]] | None:
    """Return the boot chart's x range and the capture points it draws, or None when dmesg no longer holds the boot."""
    if (burst := boot_burst(m)) is None:
        return None
    points, reach = m.captures, max(burst, BOOT_MIN_SPAN)  # the chart covers BOOT_MIN_SPAN at least
    captures = {k: v for k, v in points.items() if v <= min(2 * reach, BOOT_SPAN)}
    xmax = min(max([reach, *captures.values()]) * 1.06, BOOT_SPAN)
    if "ry-verify starts" in captures and "ry-verify ends" in points:
        captures["ry-verify ends"] = points["ry-verify ends"]
    return xmax, captures


def run_span(a: float, b: float) -> str:
    """Return a run's span in seconds to tenths, as 12.3-15.8 (the dash is an en dash); one time if both round alike."""
    first, last = f"{a:,.1f}", f"{b:,.1f}"
    return first if first == last else f"{first}–{last}"


def capture_marks(points: dict[str, float], xmax: float) -> dict[str, float]:
    """Return the chart labels for the capture points: one mark per capture, the ry-verify run at its middle."""
    marks = {}
    if "ry-verify starts" in points and "ry-verify ends" in points:
        a, b = points["ry-verify starts"], points["ry-verify ends"]
        marks[f"ry-verify {run_span(a, b)} s"] = (a + min(b, xmax)) / 2
    elif "ry-verify starts" in points:
        marks[f"ry-verify from {points['ry-verify starts']:,.1f} s"] = points["ry-verify starts"]
    if "bug report" in points:
        marks[f"bug report {points['bug report']:,.1f} s"] = points["bug report"]
    return marks


def gap_seconds(a: float, b: float) -> float:
    """Return the time from a to b as the report prints both: rounded to hundredths first, so the three agree."""
    return round(b, 2) - round(a, 2)


MILESTONE_GAP = 0.12  # share of the axis two milestone labels need between them on one level (about 0.7 in)
CAPTURE_GAP = 0.16  # the same for the wider capture labels


def label_levels(points: dict[str, float], gap: float) -> dict[str, int]:
    """Return a stacking level per label, left to right: the lowest level whose last label lies at least gap away."""
    last: list[float] = []
    out = {}
    for label, x in sorted(points.items(), key=lambda kv: (kv[1], kv[0])):
        level = next((i for i, prev in enumerate(last) if x - prev >= gap), len(last))
        if level == len(last):
            last.append(x)
        else:
            last[level] = x
        out[label] = level
    return out


PHASE_STYLE: dict[str, dict[str, Any]] = {"Kernel": SOLID, "initrd": STRIPED, "Userspace": PALE}  # darkest first
Lane = tuple[dict[str, float], str, dict[str, int]]  # a lane's labels at their x, its marker, each label's level


def draw_boot(m: Model) -> tuple[Figure, Callable[[], None] | None] | None:
    """Draw the boot chart: dmesg lines per bar width with the quiet gap, the boot phases, milestones, and captures.

    Return the figure and what phase_band() returned, or None for that where no phase is drawn.
    """
    if (axis := boot_axis(m)) is None:
        return None  # the ring buffer no longer holds the boot; there is no chart to draw
    plt = _mpl()
    xmax, captures = axis
    width = boot_bin(xmax)
    step = round(width * 1e6)  # whole microseconds, as dmesg stamps lines, so no line falls into the wrong bar
    counts = [0] * (round(xmax * 1e6) // step + 1)
    for e in m.br.dmesg:
        if e.t < xmax:
            counts[round(e.t * 1e6) // step] += 1
    phases = [p for p in boot_phases(m) if p[1] < xmax]  # a phase that starts past the chart is not drawn
    lanes: dict[int, Lane] = {}  # row 1, the milestones, labeled above; row 0, the captures, labeled below
    if boot := {f"{k}\n{secs(v)}": v for k, v in m.milestones.items() if v <= xmax}:
        lanes[1] = (boot, "v", label_levels(boot, xmax * MILESTONE_GAP))
    if marks := capture_marks(captures, xmax):
        lanes[0] = (marks, "s", label_levels(marks, xmax * CAPTURE_GAP))
    ratios, height = [1.6], 1.9
    if phases:
        ratios.append(0.3)
        height += 0.3
    low = high = 0.0
    if lanes:
        up = max(lanes[1][2].values()) + 1 if 1 in lanes else 0  # label levels above the milestones
        down = max(lanes[0][2].values()) + 1 if 0 in lanes else 0  # and below the captures
        low = -0.55 - 0.75 * down if down else 0.4
        high = 1.45 + 1.35 * up if up else 0.6
        ratios.append(0.3 * (high - low))
        height += 0.22 * (high - low) - 0.15
    fig, axs = plt.subplots(
        len(ratios), 1, figsize=(CW, height), sharex=True, squeeze=False, height_ratios=ratios, layout="constrained"
    )
    axes = [row[0] for row in axs]
    boot_bars(axes[0], m, xmax, counts, width)
    clean(axes[0])
    stripe = phase_band(fig, axes[1], phases, xmax, cut=bool((burst := burst_end(m)) and burst[1])) if phases else None
    if lanes:
        boot_lanes(axes[-1], lanes, captures)
        axes[-1].set_ylim(low, high)
    axes[-1].set_xlim(0, xmax)
    axes[-1].set_xlabel("Seconds since kernel start")
    return fig, stripe


def phase_band(
    fig: Figure, band: Axes, phases: Sequence[tuple[str, float, float]], xmax: float, *, cut: bool
) -> Callable[[], None]:
    """Draw the boot phases as one band up to the chart's edge, with a legend that names each phase drawn.

    Return the function that stripes the band's striped phases, to be called once the layout is final.
    """
    from matplotlib.patches import Patch

    for name, a, b in phases:
        band.barh(0, min(b, xmax) - a, left=a, height=BAR_HEIGHT, **PHASE_STYLE[name])
    band.set_ylim(-0.5, 0.5)
    band.set_yticks([0], ["Phases"])
    band.spines["bottom"].set_visible(b=False)
    band.tick_params(axis="x", length=0)
    clean(band, grid=False)
    band.set_xlim(0, xmax)  # the chart's final range, so the stripes space evenly
    handles = [Patch(label=f"{n} {phase_duration(n, a, b, cut=cut)}", **PHASE_STYLE[n]) for n, a, b in phases]
    striped_legend(fig, handles, [n for n, _, _ in phases])

    def stripe() -> None:
        """Stripe the band's striped phases, measured as the figure is laid out now."""
        per = unit_points(fig, band)
        for name, a, b in phases:
            if name in STRIPES:
                stripes(band, (a, min(b, xmax)), 0, BAR_HEIGHT, STRIPES[name], per)

    return stripe


def boot_lanes(ax: Axes, lanes: Mapping[int, Lane], captures: dict[str, float]) -> None:
    """Draw the milestone lane and the capture lane, each label at its stacking level."""
    if has_run := "ry-verify starts" in captures and "ry-verify ends" in captures:
        span = [captures["ry-verify starts"], captures["ry-verify ends"]]
        ax.plot(span, [0, 0], color=C_INK, lw=3, solid_capstyle="butt")
        ax.plot(span, [0, 0], marker="|", ms=7, mew=1.0, ls="none", color=C_INK)  # the caps; one past the edge is cut
    for row, (marks, marker, levels) in lanes.items():
        for label, x in marks.items():
            if row or not (has_run and label.startswith("ry-verify ")):
                face: dict[str, Any] = {"mfc": "white", "mew": 0.9} if row == 0 else {}
                ax.plot([x], [row], marker=marker, ms=5, color=C_INK, ls="none", clip_on=False, zorder=3, **face)
            y = row + 0.25 + 1.35 * levels[label] if row else row - 0.3 - 0.75 * levels[label]
            ax.text(x, y, label, ha="center", va="bottom" if row else "top", fontsize=CHART_NOTE)
    rows = sorted(lanes, reverse=True)
    ax.set_yticks(rows, ["Boot" if row else "Captures" for row in rows])
    clean(ax, grid=False)


def boot_bars(ax: Axes, m: Model, xmax: float, counts: Sequence[int], width: float) -> None:
    """Draw the boot chart's bars on a log scale, with the quiet gap shaded and named when it is wide enough."""
    ax.bar([(i + 0.5) * width for i in range(len(counts))], counts, width=width * BAR_FILL, color=C_DARK)
    top = log_counts(ax, max([*counts, 1]))
    ax.set_ylabel(f"dmesg lines\nper {width:g} s")
    if m.quiet_gap and (span := quiet_span(m.quiet_gap, xmax)):
        a, b = span
        ax.axvspan(a, b, color=C_LIGHT, zorder=0)
        if b - a >= 0.1 * xmax:  # a narrower stretch is named in the caption only
            label = f"pause\n{secs(gap_seconds(*m.quiet_gap))}"
            ax.text((a + b) / 2, (0.8 * top) ** 0.5, label, ha="center", va="center", fontsize=CHART_NOTE, clip_on=True)


def chart_sections(m: Model) -> list[tuple[str, str, dict[str, int]]]:
    """Return the sections the ry-verify chart draws, in log order: those with the most FAIL, GEN_FAIL, and WARN."""
    acting = [s[2]["FAIL"] + s[2]["GEN_FAIL"] + s[2]["WARN"] for s in m.verify_sections]
    kept = sorted(sorted(range(len(acting)), key=lambda i: -acting[i])[:VERIFY_SECTIONS])  # a tie keeps log order
    return [m.verify_sections[i] for i in kept]


def verify_phases(m: Model) -> list[str]:
    """Return the phases the ry-verify chart draws a panel for: those with sections drawn, static first."""
    return [p for p in ("static", "runtime") if any(s[0] == p for s in chart_sections(m))]


def fig_verify(m: Model) -> str | None:
    """Draw ry-verify results per section, one panel per phase on a shared scale, stacked by status."""
    if not (phases := verify_phases(m)):
        return None
    plt = _mpl()
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator

    sections = chart_sections(m)  # VERIFY_SECTIONS at most; the caption counts the rest
    per_phase = [[s for s in sections if s[0] == p][::-1] for p in phases]
    fig, axs = plt.subplots(
        len(phases), 1, figsize=(CW, fig_height(0.95, 0.19, sum(len(rows) for rows in per_phase))), sharex=True,
        squeeze=False, height_ratios=[len(rows) + 1.2 for rows in per_phase], layout="constrained",
    )  # fmt: skip
    peak = max(sum(s[2].values()) for s in sections)
    striped: list[tuple[Axes, float, float, int, str]] = []  # (axes, left, width, row, status), striped once laid out
    for (ax,), phase, rows in zip(axs, phases, per_phase, strict=True):
        left = [0] * len(rows)
        for status in STATUS_ORDER:
            vals = [s[2][status] for s in rows]
            drawn = [i for i, v in enumerate(vals) if v]  # a zero-width bar would still draw its edge as a hairline
            bars = [vals[i] for i in drawn]
            ax.barh(drawn, bars, left=[left[i] for i in drawn], height=BAR_HEIGHT, **STATUS_STYLE[status])
            striped += [(ax, left[i], vals[i], i, status) for i in drawn if status in STRIPES]
            left = [a + b for a, b in zip(left, vals, strict=True)]
        for i, s in enumerate(rows):
            value_label(ax, left[i], i, status_text(s[2]))
        ax.set_yticks(range(len(rows)), [chart_text(section_title(s[1])) for s in rows])
        row_limits(ax, len(rows))
        totals = {k: sum(s[2][k] for s in m.verify_sections if s[0] == phase) for k in STATUS_ORDER}  # drawn or not
        ax.set_title(f"{phase.capitalize()} phase: {status_text(totals)}")
        clean(ax)
    axs[0][0].set_xlim(0, peak * 1.3 + 1)  # room for the value labels on the shared scale
    axs[0][0].xaxis.set_major_locator(MaxNLocator(integer=True))
    comma_ticks(axs[0][0])
    axs[-1][0].set_xlabel("Records")
    present = [k for k in STATUS_ORDER if any(s[2][k] for s in sections)]  # the legend keys those drawn
    striped_legend(fig, [Patch(label=k, **STATUS_STYLE[k]) for k in present], present)
    per = {ax: unit_points(fig, ax) for (ax,) in axs}
    for ax, a, width, row, status in striped:
        stripes(ax, (a, a + width), row, BAR_HEIGHT, STRIPES[status], per[ax])
    return save(fig, "verify")


UPTIME_MIN = 0.1  # s, the uptime strip's left edge, as a log axis cannot reach the kernel start itself
UPTIME_PAD = 3.0  # pt kept clear between two uptime-strip labels (findings, captures, phases) and a label and a tick
UPTIME_BAR = 0.6  # the uptime strip's phase band, bars and stripes
UPTIME_WIDE = 150.0  # pt a finding label may take; a wider one names its first findings and counts the rest
Label = tuple[float, str, float, float]  # an uptime label: its tick, text, and left and right edges, in decades


def late_times(br: BugReport, stopped: float, stamps: Mapping[str, float]) -> dict[int, float]:
    """Return the uptime of the dmesg lines past a sleep that stopped its clock, by the journal's stamps, given by text.

    A line has its own stamp or that of the next one with a stamp, less the dmesg time between the two. One before a
    sleep takes none from past it, nor does one within a sleep, as that clock stops somewhere between entry and exit.
    """
    out: dict[int, float] = {}
    after, asleep = None, False
    for e in reversed(dmesg_texts(br)):
        if e.no < stopped:
            break
        timed = not math.isnan(e.t)  # a redacted name can hide its stamp, also that of a sleep's line
        if (entry := SLEEP_LINE.match(text := with_login(e.text))) or SLEEP_EXIT.match(text):
            after, asleep = None, entry is None
        elif timed and e.text in stamps:
            after = e.t, stamps[e.text]
        if timed and after and not asleep:
            out[e.no] = after[1] - (after[0] - e.t)
    return out


def uptime_events(m: Model) -> dict[str, float]:
    """Return when each bug-report finding that calls for action first shows, in seconds since kernel start, by ID."""
    # from the first sleep that stopped dmesg's clock on, its time is no uptime: the journal's stamps alone give one
    stopped = 0 if m.clocks.lags else next((s.no for s in sleeps(m.br) if s.stops), math.inf)
    times, (start, half) = {e.no: e.t for e in m.br.dmesg if e.no < stopped}, m.kernel_start or (None, 0.0)
    lag = 1 + half  # s a stamp can read early: it is cut to the second, and the start is known to ± half
    current = [e for e in m.br.journal if e.boot == "current"]
    stepped = kernel_step(m.br)  # the current journal's stamps before it keep another clock than the kernel start
    known = [(e, (e.when - start).total_seconds()) for e in current if start and e.no >= stepped]
    stamped = {e.no: t for e, t in known if t >= -lag}
    lines = dmesg_texts(m.br)  # with those whose stamp a redacted name hides
    each = Counter(e.text for e in lines)
    most = each | Counter(e.text for e in current if e.from_kernel)
    stamps = {e.text: stamped[e.no] for e in current if e.from_kernel and e.no in stamped and most[e.text] == 1}
    late = late_times(m.br, stopped, stamps)
    # the lines without a time: the journal's, but for the kernel's that dmesg holds, and dmesg's that no stamp times
    whole, twins = holds_all(m.br), Counter(e.text for e, _ in known if e.from_kernel)
    copies, held = Counter(e.text for e in m.br.dmesg), set()
    for e in reversed(current):  # of equal texts, dmesg holds the last ones, as it drops the oldest
        if e.from_kernel and copies[e.text]:
            copies[e.text] -= 1
            held.add(e.no)
    blind = {e.no for e in current if e.no not in stamped and not (e.from_kernel and (whole or e.no in held))}
    lost = {e.no for e in m.br.dmesg if e.no not in times and e.no not in late and e.text not in twins}
    # where the journal has fewer stamps for a text than dmesg has lines, they can be later ones', not a hidden one's
    lost |= {e.no for e in lines if math.isnan(e.t) and twins[e.text] < each[e.text]}
    # The journal lists lines as they came, so none is earlier than the kernel messages above it: floor has the latest
    # time that dmesg gives one of those, by the texts that neither log repeats.
    once = {e.text: e.t for e in m.br.dmesg if e.no in times and most[e.text] == 1}
    above = itertools.accumulate((once.get(e.text, -math.inf) if e.from_kernel else -math.inf for e in current), max)
    floor = dict(zip((e.no for e in current), above, strict=True))
    out = {}
    for f in m.findings:
        nos = {mt.no for mt in f.matches if mt.stream in ("dmesg", "journal")}
        head = min((mt.no for mt in f.matches if mt.stream == "dmesg"), default=0)  # its first line in dmesg
        ts = [times[n] for n in nos if n in times]
        untimed = any(floor[n] < min(ts, default=math.inf) for n in nos & blind) or head in lost
        if f.severity == "INFO" or f.key.startswith("verify-") or untimed:
            continue  # its first line can be one without a time
        # dmesg's time is exact, but for a drift: a stamp counts only for a line dmesg has lost
        first = min((t - lag - SLEW - DRIFT * t for t in ts), default=math.inf)
        ts += [stamped[n] for n in nos if n in stamped and stamped[n] < first]
        ts += [late[head]] if head in late else []
        if ts:
            out[f.fid] = max(min(ts), UPTIME_MIN)
    return out


UPTIME_MARKERS = {"ry-verify": ("D", 3.8), "bug report": ("s", 4.5)}  # marker and size: a diamond spans its diagonal


def uptime_captures(m: Model) -> dict[str, float]:
    """Return the uptime strip's captures in seconds since kernel start: the ry-verify run and the bug report."""
    points, out = m.captures, {}
    if (start := points.get("ry-verify starts")) is not None:
        out["ry-verify"] = (start + points.get("ry-verify ends", start)) / 2
    if (capture := points.get("bug report")) is not None:
        out["bug report"] = capture
    return {name: max(x, UPTIME_MIN) for name, x in out.items()}


def label_edges(center: float, text: str, span: tuple[float, float], per: float) -> tuple[float, float]:
    """Return an uptime-strip label's edges in decades: centered on center, or flush with an axis end it would cross."""
    width = text_points(text, CHART_NOTE) / per
    left = min(max(center - width / 2, span[0]), span[1] - width)
    return left, left + width


def capture_labels(marks: dict[str, float], span: tuple[float, float], per: float) -> list[tuple[float, str]]:
    """Return the uptime strip's capture labels, as (center in decades, text), each kept within the axis."""
    spots = sorted((math.log10(x), name) for name, x in marks.items())
    edges = [label_edges(c, name, span, per) for c, name in spots]
    if len(spots) == 2 and edges[1][0] < edges[0][1] + UPTIME_PAD / per:
        text = f"{spots[0][1]} · {spots[1][1]}"
        a, b = label_edges((spots[0][0] + spots[1][0]) / 2, text, span, per)
        return [((a + b) / 2, text)]
    return [((a + b) / 2, name) for (a, b), (_, name) in zip(edges, spots, strict=True)]


def strip_phases(phases: Sequence[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """Return the phases the uptime strip draws, from UPTIME_MIN on; one that ends by that edge is left out."""
    return [(name, max(a, UPTIME_MIN), b) for name, a, b in phases if b > UPTIME_MIN]


def phase_names(
    shown: Sequence[tuple[str, float, float]], span: tuple[float, float], per: float
) -> list[tuple[float, str]]:
    """Return the uptime strip's phase names, as (center in decades, text): under their bars, each clear of the last."""
    out, clear = [], span[0]  # clear: where a name can start
    for k, (name, lo, b) in enumerate(shown):
        rest = sum(text_points(n, CHART_NOTE) + UPTIME_PAD for n, _, _ in shown[k + 1 :]) / per  # the later names' room
        a, z = label_edges(math.log10(lo * b) / 2, name, (clear, span[1] - rest), per)
        out.append(((a + z) / 2, name))
        clear = z + UPTIME_PAD / per
    return out


def captures_drop(caps: Sequence[tuple[float, str]], names: Sequence[tuple[float, str]], per: float) -> int:
    """Return 1 when a capture label would meet a phase name on the row they share under the band, else 0."""

    def edges(center: float, text: str) -> tuple[float, float]:
        """Return the left and right edge, in decades, of text centered on center."""
        half = text_points(text, CHART_NOTE) / per / 2
        return center - half, center + half

    taken = [edges(c, t) for c, t in names]
    pad = UPTIME_PAD / per
    return int(any(a < q + pad and p < b + pad for a, b in (edges(c, t) for c, t in caps) for p, q in taken))


def fig_uptime(m: Model) -> str | None:
    """Draw the cover's uptime strip on a log axis: the boot phases, each finding's first line, and the captures."""
    phases, events, marks = strip_phases(boot_phases(m)), uptime_events(m), uptime_captures(m)
    if not phases and not events:
        return None
    plt = _mpl()
    from matplotlib.ticker import FuncFormatter, NullFormatter

    xmax = max([*(b for _, _, b in phases), *events.values(), *marks.values(), 1.0]) * 1.8
    fig, ax = plt.subplots(figsize=(CW, 0.84), layout="constrained")
    ax.set_xscale("log")  # before the formatters, which it resets
    ax.set_xlim(UPTIME_MIN, xmax)
    clean(ax, grid=False)
    ax.set_yticks([])
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f} s" if v >= 1 else f"{v:g} s"))
    ax.xaxis.set_minor_formatter(NullFormatter())  # an axis under two decades would label its minor ticks too
    ax.set_xlabel("Seconds since kernel start, log scale")
    per = unit_points(fig, ax)  # on the axis as saved: the height set below leaves its width as it is
    span = (math.log10(UPTIME_MIN), math.log10(xmax))
    labels, levels = uptime_labels(events, span, per)
    rows = max(levels, default=-1) + 1
    names, caps = phase_names(phases, span, per), capture_labels(marks, span, per)
    drop = captures_drop(caps, names, per)  # rows the capture labels stand below the phase names: 0 or 1
    fig.set_size_inches(CW, 0.7 + 0.14 * (rows + drop))
    ax.set_ylim(-1.3 - 0.55 * drop, 0.75 + 0.55 * rows)
    uptime_phases(fig, ax, phases, names)
    if marks:
        end, last = phases[-1][2] if phases else UPTIME_MIN, max(marks.values())
        if last > end:  # a run can end within the band, and be the last capture where no other has a time
            ax.plot([end, last], [0, 0], color=C_MID, lw=0.9, zorder=1)
        look = {"mfc": "white", "mew": 0.8, "color": C_INK, "ls": "none", "clip_on": False, "zorder": 3}
        # the run's diamond goes over the bug report's square, whose corners still show; a square on top would hide it
        for name, x in reversed(marks.items()):  # unclipped, so a mark at the strip's edge is drawn whole
            marker, size = UPTIME_MARKERS[name]
            ax.plot([x], [0], marker=marker, ms=size, **look)
        for center, text in caps:
            ax.text(10**center, -0.55 - 0.55 * drop, text, ha="center", va="top", fontsize=CHART_NOTE)
    for (x, text, a, b), level in zip(labels, levels, strict=True):
        top = 0.62 + 0.55 * level
        ax.plot([10**x, 10**x], [0.36, top], color=C_INK, lw=0.6)
        ax.text(10 ** ((a + b) / 2), top + 0.04, text, ha="center", va="bottom", fontsize=CHART_NOTE)
    STATE.uptime_shared = len(labels) < len(events)
    return save(fig, "uptime", full_width=True)


def text_points(text: str, size: float) -> float:
    """Return how wide text is at a size, in points, in the charts' face, IBM Plex Sans, without the charts' kerning."""
    return stringWidth(text, "Plex", size)


def uptime_labels(events: dict[str, float], span: tuple[float, float], per: float) -> tuple[list[Label], list[int]]:
    """Return the uptime strip's labels, left to right, and the level each stands on."""
    pad = UPTIME_PAD / per
    groups = [(math.log10(t), [fid]) for fid, t in sorted(events.items(), key=lambda kv: (kv[1], id_order(kv[0])))]
    while True:
        labels = [uptime_label(x, sorted(ids, key=id_order), span, per) for x, ids in groups]
        covers = [
            {j for j, other in enumerate(labels) if j != i and a - pad < other[0] < b + pad}
            for i, (_, _, a, b) in enumerate(labels)
        ]
        if not (cycle := sorted(tick_cycle(covers))):
            return labels, stack_labels(labels, covers, pad)
        for k in reversed(cycle[1:]):  # into the earliest, whose tick the merged label keeps
            groups[cycle[0]][1].extend(groups.pop(k)[1])


def uptime_label(x: float, ids: list[str], span: tuple[float, float], per: float) -> Label:
    """Return one uptime label at tick x (decades): its text, cut to UPTIME_WIDE, and its edges within the span."""
    text, shown = id_ranges(ids), len(ids)
    while shown > 1 and text_points(text, CHART_NOTE) > UPTIME_WIDE:
        shown -= 1
        text = f"{id_ranges(ids[:shown])} +{len(ids) - shown}"
    return x, text, *label_edges(x, text, span, per)


def tick_cycle(covers: Sequence[set[int]]) -> list[int]:
    """Return labels that each reach the next one's tick, the last the first's, by index; [] when no labels do."""
    state = [0] * len(covers)  # 0 not seen, 1 on the path, 2 done
    path: list[int] = []

    def visit(i: int) -> list[int]:
        """Return the cycle found on a walk from label i along the ticks each label reaches, or [] without one."""
        state[i] = 1
        path.append(i)
        for j in sorted(covers[i]):
            if state[j] == 1:
                return path[path.index(j) :]
            if state[j] == 0 and (found := visit(j)):
                return found
        state[i] = 2
        path.pop()
        return []

    return next((found for i in range(len(covers)) if state[i] == 0 and (found := visit(i))), [])


def stack_labels(labels: Sequence[Label], covers: Sequence[set[int]], pad: float) -> list[int]:
    """Return each label's level: above every label whose tick it reaches, and pad clear of the others on its level."""
    levels: dict[int, int] = {}
    placed: list[list[tuple[float, float]]] = []
    while len(levels) < len(labels):
        i = next(k for k in range(len(labels)) if k not in levels and covers[k] <= levels.keys())
        _, _, a, b = labels[i]
        level = max((levels[j] + 1 for j in covers[i]), default=0)
        while level < len(placed) and any(a < end + pad and start < b + pad for start, end in placed[level]):
            level += 1
        placed += [[] for _ in range(level + 1 - len(placed))]
        placed[level].append((a, b))
        levels[i] = level
    return [levels[k] for k in range(len(labels))]


def uptime_phases(
    fig: Figure, ax: Axes, shown: Sequence[tuple[str, float, float]], names: Sequence[tuple[float, str]]
) -> None:
    """Draw the phases strip_phases() keeps as the uptime strip's band, named below it, in the boot chart's styles."""
    for (name, lo, b), (center, _) in zip(shown, names, strict=True):
        ax.barh(0, b - lo, left=lo, height=UPTIME_BAR, **PHASE_STYLE[name])
        ax.text(10**center, -0.55, name, ha="center", va="top", fontsize=CHART_NOTE)
    per = unit_points(fig, ax)
    for name, lo, b in shown:
        if name in STRIPES:
            stripes(ax, (lo, b), 0, UPTIME_BAR, STRIPES[name], per)


TICKS = 2000  # tick positions a row draws at most across its axis: four per point at full width
FIGURE_TICKS = 6000  # tick positions a figure draws at most over all its rows, each an element for svglib to convert


def tick_limit(counts: Sequence[int]) -> int:
    """Return the tick positions each row of a figure may draw, given how many each row holds."""
    low, high = 1, TICKS
    while low < high:
        middle = (low + high + 1) // 2
        if sum(min(n, middle) for n in counts) <= FIGURE_TICKS:
            low = middle
        else:
            high = middle - 1
    return low


def tick_positions(times: Sequence[float], lo: float, hi: float, limit: int) -> list[float]:
    """Return a row's tick positions; past limit lines, they fall on limit places across the axis, each drawn once."""
    if len(times) <= limit:
        return list(times)
    step = (hi - lo) / max(limit - 1, 1) or 1.0
    return sorted({lo + round((t - lo) / step) * step for t in times})


def tick_times(marks: Sequence[dt.datetime], limit: int) -> list[dt.datetime]:
    """Return a journal row's tick times, given in order; past limit, they fall on limit places across their span."""
    if len(marks) <= limit:
        return list(marks)
    step = (marks[-1] - marks[0]) / max(limit - 1, 1)
    return sorted({marks[0] + round((t - marks[0]) / step) * step for t in marks})


def draw_subsystems(m: Model) -> Figure | None:
    """Draw dmesg activity per subsystem over the boot: tick_positions() ticks on a span from first line to last."""
    if (axis := boot_axis(m)) is None:
        return None
    xmax = axis[0]
    rows = [(name, [e.t for e in lines if e.t < xmax]) for name, lines in subsystem_lines(m.br).items()]
    rows = [(name, times) for name, times in rows if times][::-1]  # the first subsystem on top
    fig, ax = _mpl().subplots(figsize=(CW, fig_height(0.7, 0.2, len(rows))), layout="constrained")
    limit = tick_limit([len(times) for _, times in rows])
    for y, (_name, times) in enumerate(rows):
        ax.barh(y, max(times) - min(times), left=min(times), height=0.56, color=C_LIGHT, lw=0)
        ticks = tick_positions(times, 0.0, xmax, limit)
        ax.plot(ticks, [y] * len(ticks), marker="|", ms=6.5, mew=0.7, ls="none", color=C_INK)
    ax.set_yticks(range(len(rows)), [f"{name} ({len(times):,})" for name, times in rows])
    row_limits(ax, len(rows))
    ax.set_xlim(0, xmax)
    ax.set_xlabel("Seconds since kernel start")
    clean(ax)
    return fig


TIME_UNITS = ((7200.0, 3600.0, "Hours"), (300.0, 60.0, "Minutes"), (0.0, 1.0, "Seconds"))  # from, divisor, unit


def after_lines(m: Model) -> list[DmesgEntry]:
    """Return the dmesg lines after the boot's burst; none when dmesg no longer holds the boot."""
    burst = boot_burst(m)
    return [] if burst is None else [e for e in m.br.dmesg if e.t > burst]


def time_unit(span: float) -> tuple[float, str]:
    """Return the unit of a time axis that spans this many seconds, as (seconds per unit, name)."""
    return next((div, name) for start, div, name in TIME_UNITS if span >= start)


def after_span(m: Model) -> tuple[float, float] | None:
    """Return the after-boot chart's span, from the burst's end to the last line, or None when it has no line."""
    lines, burst = after_lines(m), boot_burst(m)
    return (burst, max(e.t for e in lines)) if lines and burst is not None else None


def after_sleeps(m: Model) -> list[Sleep]:
    """Return the sleeps of the system after the boot's burst, which the after-boot chart marks at their dmesg time."""
    burst = boot_burst(m)
    return [] if burst is None else [s for s in sleeps(m.br) if s.t > burst]


def fig_after(m: Model) -> str | None:
    """Draw the dmesg lines after the boot: tick_positions() ticks, a row per subsystem, by time since kernel start."""
    if (span := after_span(m)) is None:
        return None
    plt = _mpl()
    div, unit = time_unit(span[1] - span[0])
    after = {e.no for e in after_lines(m)}
    rows = [(name, [e.t / div for e in group if e.no in after]) for name, group in subsystem_lines(m.br).items()]
    rows = [(name, times) for name, times in rows if times][::-1]  # the first subsystem on top
    fig, ax = plt.subplots(figsize=(CW, fig_height(0.7, 0.2, len(rows))), layout="constrained")
    slept = [sleep.t / div for sleep in after_sleeps(m)]
    lo, hi = span[0] / div, span[1] / div
    limit = tick_limit([len(slept), *(len(times) for _, times in rows)])
    for x in tick_positions(slept, lo, hi, limit):
        ax.axvline(x, color=C_DARK, lw=0.8, ls=(0, (3, 2)), zorder=1)
    for y, (_name, times) in enumerate(rows):
        ticks = tick_positions(times, lo, hi, limit)
        ax.plot(ticks, [y] * len(ticks), marker="|", ms=7, mew=1.0, ls="none", color=C_INK)
    ax.set_yticks(range(len(rows)), [f"{name} ({len(times):,})" for name, times in rows])
    row_limits(ax, len(rows))
    ax.set_xlim(lo, hi + max((hi - lo) * 0.03, 0.5 / div))
    comma_ticks(ax)
    ax.set_xlabel(f"{unit} since kernel start")
    clean(ax)
    return save(fig, "after")


def boot_figures(m: Model) -> dict[str, str | None]:
    """Draw the boot chart and the boot activity by subsystem, with their time axes aligned."""
    boot = draw_boot(m)
    figs = {"boot": boot[0] if boot else None, "subsystems": draw_subsystems(m)}
    drawn = [fig for fig in figs.values() if fig is not None]
    if len(drawn) > 1:
        align_x(drawn)
    if boot and boot[1]:
        boot[1]()  # the phase band's stripes, on the band's final width
    return {key: save(fig, key, full_width=len(drawn) > 1) if fig else None for key, fig in figs.items()}


def chart_text(text: str) -> str:
    """Return input text for a matplotlib label: masked, with each dollar sign escaped so it never opens math text."""
    return quote(text).replace("$", r"\$")


def journal_timeline_rows(m: Model) -> list[tuple[str, list[dt.datetime], list[dt.datetime]]]:
    """Return (label, current-boot times, previous-boot times) per finding or message class with journal entries."""
    rows = []
    for f in [*m.findings, *m.others]:
        cur = sorted({x.when for x in f.matches if x.stream == "journal" and x.boot == "current" and x.when})
        prev = sorted({x.when for x in f.matches if x.stream == "journal" and x.boot == "previous" and x.when})
        if cur or prev:
            rows.append((f.fid or f.title, cur, prev))
    return rows


JOURNAL_BARS = 60  # most bars a journal timeline panel draws, unless even day-wide bars take more: then up to TICKS
JOURNAL_LOG = 20  # entries in the fullest bar from which the activity bars take a log scale; below, a linear one
DATE_PAD = 3.0  # pt kept clear between two dates on a panel's wall-clock axis, and between its label and the date
JOURNAL_WIDTHS = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400)  # s


def journal_bin(first: float, last: float) -> int:
    """Return a journal panel's bar width in seconds: the narrowest that draws at most JOURNAL_BARS bars, else days.

    That is one day, or as many as keep the bars to TICKS.
    """
    day = JOURNAL_WIDTHS[-1]
    days = (w for w in itertools.count(day, day) if last // w - first // w < TICKS)
    return next((w for w in JOURNAL_WIDTHS if last // w - first // w < JOURNAL_BARS), 0) or next(days)


def width_text(seconds: float) -> str:
    """Return a bar width as a caption names it: 5 s, 2 min, or 1 h."""
    if seconds >= 3600 and seconds % 3600 == 0:
        return f"{seconds / 3600:g} h"
    if seconds >= 60 and seconds % 60 == 0:
        return f"{seconds / 60:g} min"
    return f"{seconds:g} s"


def journal_boots(m: Model) -> list[str]:
    """Return the boots the journal timeline draws a panel for: those with entries, current first."""
    return [boot for boot in ("current", "previous") if any(e.boot == boot for e in m.br.journal)]


def journal_times(m: Model, boot: str) -> tuple[list[dt.datetime], dt.datetime | None]:
    """Return a boot's journal entry times and its panel's clock: the kernel start, or None for the wall clock."""
    # A clock stepped during the boot left the stamps before the step on another clock than the kernel start's.
    start = m.kernel_start[0] if boot == "current" and m.kernel_start and not kernel_step(m.br) else None
    times = [e.when for e in m.br.journal if e.boot == boot]
    # No entry precedes its kernel start: a stamp before the estimate, as stamps are cut to the second, reads as it.
    return ([max(t, start) for t in times] if start else times), start


def journal_unit(m: Model, boot: str) -> tuple[float, str] | None:
    """Return the unit of a boot's panel timed from the kernel start, by its entries' span; None on the wall clock."""
    times, start = journal_times(m, boot)
    if start is None or not times:
        return None
    seconds = [(t - start).total_seconds() for t in times]
    return time_unit(max(seconds) - min(seconds))


def journal_bars(times: Sequence[dt.datetime], start: dt.datetime | None) -> tuple[list[tuple[Any, int]], int]:
    """Return a panel's bars, (center, entries), and their width in seconds."""
    base = start or min(times).replace(hour=0, minute=0, second=0, microsecond=0)
    seconds = [(t - base).total_seconds() for t in times]
    width = journal_bin(min(seconds), max(seconds))
    counts = Counter(int(s // width) for s in seconds)
    if start:
        return [((k + 0.5) * width, n) for k, n in sorted(counts.items())], width
    return [(base + dt.timedelta(seconds=(k + 0.5) * width), n) for k, n in sorted(counts.items())], width


def journal_axis(ax: Axes, xs: Sequence[Any], width: int, unit: tuple[float, str] | None, *, dated: bool) -> None:
    """Label a panel's time axis; a span under two bars (a minute at least by wall clock) widens by up to one a side."""
    import matplotlib.dates as mdates

    if unit:
        div, name = unit
        if max(xs) - min(xs) < 2 * width / div:
            # no entry precedes the kernel start: the axis opens just left of it, so that a tick at 0 is drawn whole
            ax.set_xlim(max(min(xs) - width / div, -0.05 * width / div), max(xs) + width / div)
        comma_ticks(ax)
        ax.set_xlabel(f"{name} since kernel start")
        return
    loc = mdates.AutoDateLocator(minticks=3, maxticks=7)
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(day_formatter(ax, loc, dated=dated))
    pad = dt.timedelta(seconds=max(width, 60))
    if max(xs) - min(xs) < 2 * pad:
        ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_xlabel("Wall clock (local)")


def day_formatter(ax: Axes, loc: AutoDateLocator, *, dated: bool) -> ConciseDateFormatter:
    """Return the wall-clock tick formatter: ConciseDateFormatter in the house formats, with midnight dated."""
    import matplotlib.dates as mdates

    class DayFormatter(mdates.ConciseDateFormatter):
        """ConciseDateFormatter that also dates a midnight on minute and second ticks and keeps dates apart."""

        def format_ticks(self, values: Any) -> list[str]:  # noqa: ANN401  # an array, where the stub says list[float]
            """Return the tick labels: a midnight reads as its date, a date that would meet another is blank."""
            labels = super().format_ticks(values)
            whens = [mdates.num2date(v) for v in values]
            labels = [
                f"{w:%m-%d}" if ":" in label and (w.hour, w.minute, w.second, w.microsecond) == (0, 0, 0, 0) else label
                for w, label in zip(whens, labels, strict=True)
            ]
            # A month's date is wider than a day's, and ticks every 2 or 4 days start over on each 1st, nearer the day
            # before than a step: each 1st keeps its date, then the others do, in order, where they have room.
            at = ax.transData.transform([(v, 0) for v in values])[:, 0] * 72 / ax.figure.dpi  # each tick's place, in pt
            dates, size = [k for k, label in enumerate(labels) if ":" not in label], MPL_STYLE["font.size"]
            shown: list[int] = []
            for k in sorted(dates, key=lambda k: (whens[k].day != 1, k)):
                if all(abs(at[k] - at[j]) >= text_points(labels[k] + labels[j], size) / 2 + DATE_PAD for j in shown):
                    shown.append(k)
                else:
                    labels[k] = ""
            return labels

        def get_offset(self) -> str:
            """Return the last tick's date, or "" where it would meet the axis label."""
            label = text_points(ax.get_xlabel(), MPL_STYLE["axes.labelsize"])
            free = (ax.bbox.width * 72 / ax.figure.dpi - label) / 2 - DATE_PAD  # pt beside the label, which is centered
            date = super().get_offset()
            return date if text_points(date, MPL_STYLE["font.size"]) <= free else ""

    year, month, day = ("%Y", "%Y-%m", "%Y-%m-%d") if dated else ("%m-%d",) * 3  # an undated one's year is not known
    return DayFormatter(
        loc,
        formats=[year, month, "%m-%d", "%H:%M", "%H:%M", "%H:%M:%S"],
        zero_formats=["", year, month, "%m-%d", "%H:%M", "%H:%M"],
        offset_formats=["", *((year, month) if dated else ("", "")), day, day, day],
    )


def fig_journal(m: Model) -> str | None:
    """Draw the journal timeline per boot: entries per bar, then one row per finding or message class."""
    if not (boots := journal_boots(m)):
        return None
    plt = _mpl()
    rows = journal_timeline_rows(m)
    ratios = [1.0, 0.17 * len(rows) + 0.25] if rows else [1.0]
    height = fig_height(1.8 if rows else 1.5, 0.17, len(rows))
    fig, axs = plt.subplots(
        len(ratios), len(boots), figsize=(CW, height), sharex="col", sharey="row", squeeze=False,
        height_ratios=ratios, layout="constrained",
    )  # fmt: skip
    y = list(range(len(rows)))[::-1]
    limit = tick_limit([len(marks) for row in rows for marks in row[1:]])
    peak = 1
    for col, boot in enumerate(boots):
        times, start = journal_times(m, boot)
        bars, width = journal_bars(times, start)
        unit = journal_unit(m, boot)
        scale = unit[0] if unit else 86400  # the panel's unit, or days on a date axis
        xs = [x / scale for x, _ in bars] if unit else [x for x, _ in bars]
        hist = axs[0][col]
        hist.bar(xs, [n for _, n in bars], width=width / scale * BAR_FILL, color=C_DARK)
        lost = f"; {plural(unread, 'line')} unread" if (unread := unread_lines(m, boot)) else ""
        sep = "\n" if lost and len(boots) > 1 else " "  # beside the other panel, the longer title takes two lines
        hist.set_title(f"{boot.capitalize()} boot{sep}({plural(len(times), 'entry', 'entries')}{lost})")
        peak = max([peak, *(n for _, n in bars)])
        clean(hist)
        if rows:
            ticks = axs[1][col]
            for level, row in zip(y, rows, strict=True):
                if marks := tick_times(row[1] if boot == "current" else row[2], limit):
                    at = [max((t - start).total_seconds(), 0.0) / scale for t in marks] if start else marks
                    ticks.plot(at, [level] * len(at), marker="|", ms=7, mew=1.2, ls="none", color=C_INK)
            clean(ticks)
        journal_axis(axs[-1][col], xs, width, unit, dated=m.br.dated)
    journal_scale(axs[0][0], peak)
    if rows:
        axs[1][0].set_yticks(y, [r[0] for r in rows])
        row_limits(axs[1][0], len(rows))
    return save(fig, "journal")


def journal_scale(hist: Axes, peak: int) -> None:
    """Scale the journal timeline's activity bars, shared by its panels: log once the fullest holds JOURNAL_LOG."""
    from matplotlib.ticker import MaxNLocator

    if peak >= JOURNAL_LOG:
        log_counts(hist, peak)
    else:
        hist.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
        hist.set_ylim(0, peak * 1.15)
    hist.set_ylabel("Entries per bar")


# ── LAYOUT ────────────────────────────────────────────────────────────
# ReportLab platypus: styles, references, flowables, sections, page templates.
# The report's colors: markup takes the hex strings, drawing code the colors below. Text keeps to grays, navy and its
# tints carry the structure, and the cover sets its upper part on a navy ground. Each prints as a gray of its own, so a
# black-and-white copy keeps every distinction; a severity reads from its mark or chip, never from a hue.
PALETTE = {
    "ink": "#1b1b1b", "soft": "#3a3a3a", "mute": "#5a5a5a",  # text, darkest first
    "navy": "#1a2b4c", "slate": "#56688a", "line": "#c2ccda", "tint": "#e8eef6", "mist": "#f3f6fa",  # structure
    "ground": "#13213b", "panel": "#213761", "edge": "#3a5179", "steel": "#9eb1cf", "frost": "#d7e0ee",  # the cover
    "gold": "#d8a23f",  # the cover's accent
}  # fmt: skip
INK, SOFT, MUTE, NAVY, SLATE, LINE, TINT, MIST, GROUND, PANEL, EDGE, STEEL, FROST, GOLD = (
    HexColor(PALETTE[k]) for k in (
        "ink", "soft", "mute", "navy", "slate", "line", "tint", "mist", "ground", "panel", "edge", "steel", "frost",
        "gold",
    )
)  # fmt: skip
WHITE = colors.white
HAIR, FINE, FIRM, BAND, BAR = 0.25, 0.6, 1.0, 2.0, 3.2  # pt: separators, inner rules, frames, bands, bars
PW, PH = letter
LM = RM = 50  # pt, left and right page margins
TOPM, BOTM = 58, 54  # pt, top and bottom page margins (the running header and footer sit inside them)
FW = PW - LM - RM
EVIDENCE_LINES = 8  # evidence lines quoted per card; the Lines row gives their ranges, LINE_RUNS per log
CODE_SIZE = 7.3  # monospace size of command blocks
CODE_MIN_SIZE = 6.0  # smallest size a command block shrinks to before a line wraps
MONO_ADVANCE = 0.6  # em; IBM Plex Mono advances 600 units a character, 0 for its combining marks and invisible ones
CODE_ROOM = FW - 16  # pt a command block's line takes: the frame less 7 pt padding left, 6 right, and 3 to spare
COMMAND_WIDTH = int((CODE_ROOM - 0.5) / (CODE_MIN_SIZE * MONO_ADVANCE))  # characters a block line holds unwrapped
VERIFY_RECORDS = 20  # rows the ry-verify and ry-install failures tables list per section; a last row counts the rest
ROW_HINTS = 3  # hints a ry-verify failure's row carries, so it fits a page; the notes list the rest
NOTE_ROWS = UNIT_ROWS = 40  # rows the ry-verify notes and the unit failures tables list; a last row counts the rest
PROCESS_ROWS = 20  # journal processes the process table lists; one more row counts the rest
VERIFY_SECTIONS = 40  # sections the ry-verify chart draws and the failures tables list; the rest are counted
HOLD_ROWS = 2  # data rows a page split leaves on each side of a table, or it moves whole; one where no page fits that
WHOLE_TABLE = 220.0  # pt; a table no taller than this moves to the next page whole instead of splitting
SECTION_ROOM = 160.0  # pt a section or appendix needs left on a page to start there
COVER_TOP = 58  # pt from the page top to the cover's frame: its label row and rule above
ACCENT_W, ACCENT_H = 40.0, 3.0  # pt, the cover's gold accent above the title
SHEET_INSET = 16.0  # pt the cover's white sheet reaches past the text frame on either side
SHEET_PAD = 14.0  # pt of white between the sheet's upper edge and its first flowable, as below its last
SHEET_FOOT = 40.0  # pt from the page bottom to the sheet's lower edge; the cover's footer sits on the ground below it
SHEET_RADIUS = 7.0  # pt, the sheet's corners
H1_SIZE = 16.0  # pt, a section heading's title
H1_BOX = 20.0  # pt, the side of the navy square that carries a section's number or letter
H1_GAP = 9.0  # pt between that square and the section's title
CHECKLIST_PAGES = "Action checklist"  # the running header of a page the cover's checklist runs onto
UNKNOWN_MACHINE = "Unknown machine"  # the cover's and the running header's name for a machine inxi does not name
# A Paragraph sets the en space as a plain word space; only text drawn directly, as the running header, keeps it.
NBSP, EN_SPACE = "\u00a0", "\u2002"  # no-break space, en space; a \N{} name would load unicodedata at compile time


def style(name: str, parent: ParagraphStyle | None = None, **kw: object) -> ParagraphStyle:
    """Return a paragraph style: the parent's settings, else the house defaults (Plex 9/12.8, ink), plus kw."""
    if parent is not None:
        return ParagraphStyle(name, parent=parent, **kw)
    base: dict[str, object] = {
        "fontName": "Plex", "fontSize": 9, "leading": 12.8, "textColor": INK, "bulletFontName": "Plex",
        "bulletFontSize": 9, "allowWidows": 0,
    }  # fmt: skip
    base.update(kw)
    return ParagraphStyle(name, **base)


sty_body = style("body", spaceAfter=5.5)
sty_lead = style("lead", parent=sty_body, keepWithNext=1)  # introduces what follows
sty_action = style("action", parent=sty_body, spaceAfter=2.5)  # an action's title, nearer its commands than those above
sty_bullet = style("bullet", leftIndent=12, bulletIndent=2, spaceAfter=3.2)
sty_bullet_lead = style("bullet-lead", parent=sty_bullet, keepWithNext=1)  # a list's first bullet, kept with the next
sty_h1 = style(
    "h1", fontName="Plex-SB", fontSize=H1_SIZE, leading=20, textColor=NAVY, spaceBefore=18, spaceAfter=11,
    keepWithNext=1, leftIndent=H1_BOX + H1_GAP,
)  # fmt: skip
sty_h2 = style("h2", fontName="Plex-SB", fontSize=10.6, leading=14, spaceBefore=11, spaceAfter=4.5, keepWithNext=1)
sty_table_title = style("ttl", fontName="Plex-SB", fontSize=8.1, leading=10.8)
sty_caption = style("cap", fontName="Plex-It", fontSize=7.5, leading=10, textColor=MUTE, spaceBefore=3, spaceAfter=11)
sty_cover_caption = style("ccap", parent=sty_caption, spaceAfter=0)
TH_FONT, TH_SIZE = "PlexC-SB", 7.6  # the face and size of a table's header row
sty_th = style("th", fontName=TH_FONT, fontSize=TH_SIZE, leading=9.5, textColor=WHITE)  # on the navy header row
sty_th_right = style("th-right", parent=sty_th, alignment=TA_RIGHT)
TD_FONT, TD_SIZE, TD_LEADING = "PlexC", 7.8, 9.9  # the face, size, and leading of table cells
sty_td = style("td", fontName=TD_FONT, fontSize=TD_SIZE, leading=TD_LEADING)
sty_td_right = style("tdr", parent=sty_td, alignment=TA_RIGHT)
TD_MONO = 6.9  # pt, the monospace size of table cells and card evidence
sty_td_mono = style("tdm", fontName="PlexM", fontSize=TD_MONO, leading=9.1)
sty_code = style("code", fontName="PlexM", fontSize=CODE_SIZE)  # code_block() sets the leading for its size
sty_label = style("lab", fontName="PlexC-SB", fontSize=7.4, leading=9.6, textColor=MUTE)
CARD_LABEL = 6.8  # pt, a card's row labels, set in capitals; card_style() drops each to its value's first baseline
sty_card_label = style("clab", parent=sty_label, fontSize=CARD_LABEL, leading=9.2, textColor=SLATE)
CARD_SIZE = 8.0  # pt, a card's value text, in which card() fits a cited record
sty_card_value = style("cv", parent=sty_td, fontSize=CARD_SIZE, leading=10.6)
sty_card_meta = style("meta", fontName="PlexC", fontSize=7.4, leading=9.4, textColor=MUTE)
sty_card_id = style("cid", fontName="PlexM-SB", fontSize=11, leading=13, textColor=NAVY)
sty_card_title = style("ctt", fontName="Plex-SB", fontSize=9.4, leading=12)
CHIP_FONT, CHIP_SIZE = "PlexC-SB", 6.8  # a chip's label, which chip_width() measures
sty_chip = style("chip", fontName=CHIP_FONT, fontSize=CHIP_SIZE, leading=8, alignment=TA_CENTER)
sty_code_label = style("cbl", fontName="PlexC-SB", fontSize=6.8, leading=8.5, textColor=WHITE)
INFO_SIZE = 7.3  # pt, the meaning text of Appendix A, whose notes break to fit their column
sty_info_meaning = style("im", parent=sty_td, fontSize=INFO_SIZE, leading=9.4, textColor=MUTE)
# The cover: its title, verdict, and counts in light tones on the navy ground; its tiles on the white sheet.
# Running text on the ground sets in Plex Medium: light strokes on a dark ground thin out in print.
sty_cover_title = style("ct", fontName="Plex-SB", fontSize=30, leading=34, textColor=WHITE, spaceAfter=7)
sty_cover_line = style("cs", fontName="Plex-Md", fontSize=10.8, leading=14, textColor=FROST)
sty_cover_date = style("cs2", parent=sty_cover_line, fontSize=9.4, leading=12.5, textColor=STEEL, spaceAfter=18)
LABEL_FONT, LABEL_SIZE, LABEL_LEADING = "PlexC-SB", 6.6, 8.6  # the cover's labels
sty_cover_label = style("cl", fontName=LABEL_FONT, fontSize=LABEL_SIZE, leading=LABEL_LEADING, textColor=STEEL)
sty_sheet_label = style("cl2", parent=sty_cover_label, textColor=MUTE)  # a tile's label, on the sheet
sty_verdict_head = style("vh", fontName="Plex-SB", fontSize=13.5, leading=17, spaceAfter=3, textColor=WHITE)
sty_verdict = style("vb", fontName="Plex-Md", fontSize=8.6, leading=11.8, textColor=FROST)
sty_hold_head = style("hh", parent=sty_verdict_head, spaceAfter=2, textColor=GROUND)  # the reboot banner's, on gold
sty_hold = style("hb", parent=sty_verdict, textColor=GROUND)
sty_kpi_group = style("kg", parent=sty_cover_label, textColor=FROST, alignment=TA_CENTER)
KPI_FONT, KPI_SIZE = "Plex-SB", 17.0  # the cover counts' face; their size while the widest fits the narrowest column
sty_kpi_value = style("kb", fontName=KPI_FONT, fontSize=KPI_SIZE, leading=19, alignment=TA_CENTER, textColor=WHITE)
sty_kpi_label = style("ks", parent=sty_cover_label, alignment=TA_CENTER)
sty_tile_value = style("hv", fontName="Plex-SB", fontSize=10.5, leading=13, textColor=NAVY)
sty_tile_detail = style("hs", fontName="PlexC", fontSize=6.6, leading=8.2, textColor=SOFT)
sty_contents = style("cth", fontName="Plex-SB", fontSize=16, leading=20, textColor=NAVY, spaceAfter=14)
sty_toc0 = style("tc0", fontName="Plex-SB", fontSize=8.8, leading=11.4)
sty_toc1 = style("tc1", fontSize=8.2, leading=10.6, leftIndent=16)
sty_toc0_page = style("tp0", parent=sty_toc0, alignment=TA_RIGHT)
sty_toc1_page = style("tp1", parent=sty_toc1, leftIndent=0, alignment=TA_RIGHT)
sty_side_head = style("fh", fontName="Plex-SB", fontSize=9.5, leading=12, spaceAfter=4, textColor=NAVY)
sty_fig_entry = style("tf", fontSize=7.6, leading=9.8)
sty_fig_page = style("tfp", parent=sty_fig_entry, alignment=TA_RIGHT)
sty_guide = style("g", fontSize=7.6, leading=10.2, spaceAfter=4)
LEVEL_FACE = ("PlexC-SB", 7.4, 10.2)  # the contents page's severity names: font, size, leading
sty_level = style("sl", fontName=LEVEL_FACE[0], fontSize=LEVEL_FACE[1], leading=LEVEL_FACE[2])
sty_level_meaning = style("sm", parent=sty_guide, spaceAfter=0)


def model() -> Model:
    """Return the model of the current build."""
    if STATE.model is None:
        msg = "no model"
        raise RuntimeError(msg)
    return STATE.model


def page_of(key: str) -> str:
    """Return an anchor's page from the previous pass; until it is known, "?" (recorded as unresolved)."""
    if key in STATE.ref:
        return str(STATE.ref[key])
    STATE.unresolved.add(key)
    return "?"


def link(key: str, text: str, color: str = PALETTE["navy"]) -> str:
    """Return markup linking text to an anchor, in navy unless another color is given."""
    return f'<a href="#{key}" color="{color}">{text}</a>'


def pref(key: str) -> str:
    """Return a linked "p. N" reference to an anchor; a brief names the full report for one it leaves out."""
    return link(key, f"p.{NBSP}{page_of(key)}") if in_report(key) else f"full{NBSP}report"


REF_KEYS = re.compile(r"\{p:((?:sec|sub|card|fig|tab|ryv|ryi|act)-[\w.-]+)\}")  # the anchors the report defines
SEC_KEYS = re.compile(r"\{s:([\w.-]+)\}")  # section names in rule and guide text; an unknown key raises
LITERAL = {ord(c): chr(0xE000 + i) for i, c in enumerate("`*{")}  # private-use stand-ins for the markup characters
HOUSE_MARKUP = re.compile(r"`|\*\*|\{[ps]:")  # what fmt() expands; input data passes through lit() and never matches
UNLITERAL = {ord(v): chr(k) for k, v in LITERAL.items()}


def escape(text: str) -> str:
    """Return text with &, <, and > escaped for Paragraph markup, as xml.sax.saxutils does without its slow import."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def lit(text: object) -> str:
    """Return input data for house-markup text: fmt() prints its backticks, asterisks, and braces as written."""
    return str(text).translate(LITERAL)


def stand_ins(text: str, font: str) -> dict[int, tuple[str, str]]:
    """Return how each character of text that font lacks is set, as (character, face): in Plex Sans, else as U+FFFD."""
    if text.isascii():
        return {}
    own, sans = (pdfmetrics.getFont(f).face.charToGlyph for f in (font, "Plex"))
    # neither white space, which a Paragraph sets as a space, nor lit()'s characters, which fmt() turns back, are lost
    lost = {c for c in text if not (ord(c) in own or ord(c) in UNLITERAL or c.isspace())}
    mark = (FFFD, font if ord(FFFD) in own else "Plex")
    return {ord(c): (c, "Plex") if ord(c) in sans else mark for c in lost}


def esc(text: str, font: str = TD_FONT) -> str:
    """Escape text for a Paragraph in font, by default a table cell's; stand_ins() says how what it lacks is set."""
    shown = {k: f'<font name="{face}">{c}</font>' for k, (c, face) in stand_ins(text, font).items()}
    return escape(text).translate(shown)


def mono_esc(text: str, size: float) -> str:
    """Escape a monospace line of size for a Paragraph; a stand-in takes at most the 0.6 em cell the lines count."""
    shown = {}
    for k, (c, face) in stand_ins(text, "PlexM").items():
        fitted = size * MONO_ADVANCE / max(stringWidth(c, face, 1), MONO_ADVANCE)
        shown[k] = f'<font name="{face}" size="{fitted:.3f}">{c}</font>'
    return escape(text).translate(shown)


def fmt(text: str, st: ParagraphStyle | None = None) -> str:
    """Escape text for a Paragraph and apply the house markup: `code`, **bold**, {p:key} links, {s:key} names."""
    font, mono_size = getattr(st, "fontName", "Plex"), getattr(st, "fontSize", 9) - 0.7  # Plex 9 without a style
    out = "".join(  # the split leaves the code spans at the odd places
        f'<font name="PlexM" size="{mono_size:.1f}">{mono_esc(p, mono_size)}</font>' if i % 2 else esc(p, font)
        for i, p in enumerate(re.split(r"`([^`]+)`", text))
    )
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = SEC_KEYS.sub(lambda m: section_ref(m.group(1)), out)  # an unknown key raises
    return REF_KEYS.sub(lambda m: pref(m.group(1)), out).translate(UNLITERAL)


def line_cut(text: str, limit: int) -> tuple[int, int]:
    """Return where a line of at most limit characters of text ends, and where the next line starts."""
    cut = text.rfind(" ", len(text) - len(text.lstrip(" ")) + 1, limit + 1)
    if cut > 0:
        return cut, cut + 1
    ends = (max(text.rfind(c, 0, limit) for c in marks) + 1 for marks in ("–", "/,;:=&"))  # a range's dash first
    cut = next((end for end in ends if end > limit // 3), limit)
    return cut, cut


def mono_markup(text: str, width: float, size: float) -> str:
    """Return text as monospace Paragraph markup broken into lines that fit width, keeping runs of spaces."""
    limit = max(8, int((width - 0.5) / (size * MONO_ADVANCE)))
    lines = []
    while len(text) > limit:
        end, start = line_cut(text, limit)
        lines.append(text[:end])
        text = text[start:]
    lines.append(text)

    def keep(line: str) -> str:
        """Escape a line; a run of spaces turns into no-break spaces but its last, and leading spaces all."""
        line = re.sub(r"^ +", lambda m: NBSP * len(m.group(0)), mono_esc(line, size))
        return re.sub(r" {2,}", lambda m: NBSP * (len(m.group(0)) - 1) + " ", line)

    return "<br/>".join(keep(line) for line in lines)


def fit_markup(text: str, width: float, font: str, size: float) -> str:
    """Return plain text escaped for a Paragraph line of its own, broken by line_cut() when a word is too wide."""
    room, shown = width - 0.5, stand_ins(text, font)

    def wide(part: str) -> float:
        """Return part's width as esc() sets it: a stand-in in its face, the rest in font."""
        own = stringWidth(part.translate(dict.fromkeys(shown)), font, size)
        return own + sum(stringWidth(*shown[ord(c)], size) for c in part if ord(c) in shown)

    if all(wide(word) <= room for word in text.split(" ")):  # where line_cut() breaks
        return esc(text, font)
    lines = []
    while wide(text) > room:
        fits = sum(1 for w in itertools.accumulate(wide(c) for c in text) if w <= room)
        end, start = line_cut(text, max(1, fits))
        lines.append(text[:end])
        text = text[start:]
    lines.append(text)
    return "<br/>".join(esc(line, font) for line in lines)


UNIT_SPACE = re.compile(r"(?<=\d) (?=(?:ms|s|min|h)\b)")  # the space between a number and its time unit


def prose(text: str) -> str:
    """Return house-markup prose with each number bound to its time unit by a no-break space, as 30 s."""
    return UNIT_SPACE.sub(NBSP, text)


def para(text: str, st: ParagraphStyle = sty_body) -> Paragraph:
    """Return a Paragraph from house-markup text."""
    return Paragraph(fmt(prose(text), st), st)


def bullet_paragraphs(texts: Iterable[str], *, keep: bool = False) -> list[Flowable]:
    """Return bulleted body paragraphs from house-markup texts."""
    return [
        Paragraph(fmt(prose(t)), sty_bullet_lead if keep and i == 0 else sty_bullet, bulletText="•")
        for i, t in enumerate(texts)
    ]


STRUCT = (
    ("sec-1", 0, "1", "Summary"),
    ("sub-1.1", 1, "1.1", "Key facts"),
    ("sub-1.2", 1, "1.2", "Findings register"),
    ("sec-2", 0, "2", "Findings"),
    ("sub-2.1", 1, "2.1", "Action needed"),
    ("sub-2.2", 1, "2.2", "Watch items and settings"),
    ("sec-3", 0, "3", "Actions"),
    ("sec-4", 0, "4", "System health"),
    ("sub-4.1", 1, "4.1", "Checks"),
    ("sub-4.2", 1, "4.2", "Error classes"),
    ("sec-5", 0, "5", "Boot"),
    ("sub-5.1", 1, "5.1", "Boot chart"),
    ("sub-5.2", 1, "5.2", "Milestones and captures"),
    ("sub-5.3", 1, "5.3", "Pauses"),
    ("sec-6", 0, "6", "dmesg"),
    ("sub-6.1", 1, "6.1", "Overview"),
    ("sub-6.2", 1, "6.2", "By source"),
    ("sub-6.3", 1, "6.3", "Repeated warnings"),
    ("sec-7", 0, "7", "Journal"),
    ("sub-7.1", 1, "7.1", "Overview"),
    ("sub-7.2", 1, "7.2", "Timeline"),
    ("sub-7.3", 1, "7.3", "By process"),
    ("sub-7.4", 1, "7.4", "Repeated warnings"),
    ("sub-7.5", 1, "7.5", "Boot comparison"),
    ("sub-7.6", 1, "7.6", "Unit failures"),
    ("sec-8", 0, "8", "ry-verify"),
    ("sub-8.1", 1, "8.1", "Results by section"),
    ("sub-8.2", 1, "8.2", "Failures and warnings"),
    ("sub-8.3", 1, "8.3", "Notes"),
    ("sec-9", 0, "9", "ry-install"),  # with a ry-install log only
    ("sub-9.1", 1, "9.1", "Run summary"),
    ("sub-9.2", 1, "9.2", "Failures and warnings"),
    ("sub-9.3", 1, "9.3", "Manual steps"),
    ("sec-A", 0, "A", "Explained messages"),
    ("sec-B", 0, "B", "Inputs and method"),
    ("sub-B.1", 1, "B.1", "Inputs"),
    ("sub-B.2", 1, "B.2", "Parser cross-checks"),
    ("sub-B.3", 1, "B.3", "Method"),
)
SD = {key: (level, number, title) for key, level, number, title in STRUCT}
# The section, card, and action anchors a --brief build holds; no reference names its table anchors.
BRIEF_KEYS = ("sec-1", "sub-1.", "sec-2", "sub-2.", "sec-3", "card-", "act-")


def in_report(key: str) -> bool:
    """Return whether this build holds an anchor as far as --brief goes: a brief holds the cover and Sections 1 to 3."""
    return not STATE.brief or key.startswith(BRIEF_KEYS)


def hidden(m: Model) -> set[str]:
    """Return the STRUCT entries a report leaves out: an empty log's subsections, Section 9 without a ry-install log.

    A brief also leaves out Sections 4 to 9 and the appendices, the entries in_report() rejects.
    """
    out = {key for key, *_ in STRUCT if not in_report(key)}
    if m.ij is None:
        out |= {key for key, *_ in STRUCT if key == "sec-9" or key.startswith("sub-9.")}
    if not m.br.dmesg:
        out |= {key for key, *_ in STRUCT if key.startswith("sub-6.")}
    if not m.br.journal:
        out |= {key for key, *_ in STRUCT if key.startswith("sub-7.")}
    return out


def section_ref(key: str) -> str:
    """Return how running text names a STRUCT entry, Section 2.2 or Appendix B.2; raise ValueError for another key."""
    if key not in SD:
        msg = f"no section {key}"
        raise ValueError(msg)
    number = SD[key][1]
    name = f"Appendix{NBSP}{number}" if number[0].isalpha() else f"Section{NBSP}{number}"
    return name if in_report(key) else f"{name} of the full report"


class HPara(Paragraph):
    """Numbered section heading that records its page, bookmark, and outline entry."""

    def __init__(self, key: str) -> None:
        """Compose a STRUCT key's heading: a section's number goes in its square, a subsection's before the title."""
        level, number, title = SD[key]
        self.key, self.level, self.number, self.toc = key, level, number, f"{number}  {title}"
        if level == 0:
            super().__init__(escape(title), sty_h1)
        else:
            super().__init__(f'<font color="{PALETTE["navy"]}">{number}</font>{EN_SPACE}{escape(title)}', sty_h2)

    def draw(self) -> None:
        """Record the page, add the bookmark and outline entry, and draw; a level-0 heading adds its square and rule."""
        canvas = self.canv
        STATE.anchors[self.key] = canvas.getPageNumber()
        canvas.bookmarkHorizontal(self.key, 0, self.height + 6)  # a link lands just above the heading
        canvas.addOutlineEntry(self.toc, self.key, level=self.level, closed=False)
        super().draw()
        if self.level == 0:
            heading_square(canvas, self.number, self.height - H1_SIZE)  # the first line's baseline
            heading_rule(canvas)


class PageTitle(Paragraph):
    """An unnumbered page title, as Contents, ruled as a section heading is; the running header names its pages."""

    def __init__(self, text: str) -> None:
        """Compose the title in the contents style."""
        self.label = text
        super().__init__(escape(text), sty_contents)

    def draw(self) -> None:
        """Draw the title and its rule."""
        super().draw()
        heading_rule(self.canv)


def heading_square(canvas: Canvas, label: str, baseline: float) -> None:
    """Draw a section's number or letter in white on a navy square, centered on the capitals of the heading's line."""
    middle, size = baseline + CAP_HEIGHT * H1_SIZE / 2, 11.5
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.roundRect(0, middle - H1_BOX / 2, H1_BOX, H1_BOX, 2.5, stroke=0, fill=1)
    canvas.setFillColor(WHITE)
    canvas.setFont("Plex-SB", size)
    canvas.drawCentredString(H1_BOX / 2, middle - CAP_HEIGHT * size / 2, label)
    canvas.restoreState()


def heading_rule(canvas: Canvas) -> None:
    """Draw the rule under a section heading or page title: a line across the frame, navy and heavier at its start."""
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(FINE)
    canvas.line(0, -4.5, FW, -4.5)
    canvas.setStrokeColor(NAVY)
    canvas.setLineWidth(BAND)
    canvas.line(0, -4.5, H1_BOX, -4.5)
    canvas.restoreState()


class Anchor(Flowable):
    """Zero-size flowable marking a link target, optionally with an outline entry."""

    def __init__(self, key: str, outline: str | None = None, level: int = 1) -> None:
        """Store the target and, when an outline text is given, its outline entry and level."""
        super().__init__()
        self.key, self.outline, self.level = key, outline, level
        self.width = self.height = 0

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:  # noqa: ARG002, N803
        """Take no space."""
        return 0, 0

    def draw(self) -> None:
        """Record the page and add the bookmark, plus the outline entry when one is set."""
        canvas = self.canv
        STATE.anchors[self.key] = canvas.getPageNumber()
        canvas.bookmarkHorizontal(self.key, 0, 4)  # a link lands here, not at the top of the page
        if self.outline:
            canvas.addOutlineEntry(self.outline, self.key, level=self.level, closed=True)


def table_style(head: int) -> list[tuple[object, ...]]:
    """Return the house grid commands: a navy header at row `head` (0, or 1 under a title row), banded rows below."""
    return [
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, head), (-1, head), NAVY),
        ("LINEBELOW", (0, head + 1), (-1, -1), HAIR, LINE), ("ROWBACKGROUNDS", (0, head + 1), (-1, -1), [WHITE, MIST]),
        ("LEFTPADDING", (0, head), (-1, -1), CELL_PAD / 2), ("RIGHTPADDING", (0, head), (-1, -1), CELL_PAD / 2),
        ("TOPPADDING", (0, head), (-1, -1), CELL_TOP), ("BOTTOMPADDING", (0, head), (-1, -1), CELL_BOTTOM),
        ("TOPPADDING", (0, head), (-1, head), 3.4), ("BOTTOMPADDING", (0, head), (-1, head), 3.4),
        ("LINEBELOW", (0, -1), (-1, -1), FINE, NAVY),
    ]  # fmt: skip


TITLE_ROW_STYLE = (
    ("SPAN", (0, 0), (-1, 0)), ("LEFTPADDING", (0, 0), (-1, 0), 0), ("RIGHTPADDING", (0, 0), (-1, 0), 0),
    ("TOPPADDING", (0, 0), (-1, 0), 0), ("BOTTOMPADDING", (0, 0), (-1, 0), 3.5),
)  # fmt: skip
ZERO_PAD = tuple((f"{side}PADDING", (0, 0), (-1, -1), 0) for side in ("LEFT", "RIGHT", "TOP", "BOTTOM"))
CELL_PAD = 7.2  # pt, a house table cell's left and right padding together
NUMBER_GAP = 7.0  # pt more on the left of a text column that follows a right-aligned one, so that the two read apart
CELL_TOP, CELL_BOTTOM = 2.6, 2.9  # pt, its padding above and below
Cell = tuple[int, int]


class HouseTable(Table):
    """A Table that moves whole when short, and otherwise splits leaving HOLD_ROWS data rows per side if a page can."""

    rest: Callable[[int], Flowable] | None = None  # a grouped table's data rows from an index on, as a new table
    body = 1  # a grouped table's rows above its first data row: the header, and the title row if it has one
    above = 0.0  # pt that the headings kept with the table take above it, which HeadingGroup sets

    def split(self, availWidth: float, availHeight: float) -> list[Flowable]:  # noqa: N803
        """Return the parts, or none for a table short enough to move to the next page whole."""
        if self.wrap(availWidth, availHeight)[1] <= WHOLE_TABLE:
            return []
        repeat = self.repeatRows  # a count, or the indexes of the rows to repeat
        held = max(repeat) + 1 if isinstance(repeat, (tuple, list)) else repeat
        parts: list[Flowable] = []
        for hold in range(HOLD_ROWS, 0, -1):  # fewer rows only where a whole page has no room for the split either
            self._rowSplitRange = (held + hold, -hold)
            parts = super().split(availWidth, availHeight)
            if parts or super().split(availWidth, PH - TOPM - BOTM - self.above):
                break
        if len(parts) == 2 and self.rest is not None and isinstance(parts[0], Table):
            parts[1] = self.rest(len(parts[0]._cellvalues) - self.body)
        return parts


class HeadingGroup(KeepTogether):
    """The keepWithNext group: headings and lead paragraphs stay with what follows; a table may split under them."""

    def split(self, aW: float, aH: float) -> list[Flowable]:  # noqa: N803
        """Return the content to flow, or defer to KeepTogether."""
        if (aW, aH) != getattr(self, "_wrapInfo", None):
            self.wrap(aW, aH)
        last = self._content[-1]
        if aH < self._H and isinstance(last, HouseTable):
            last.above = self._H - last.wrap(aW, aH)[1]  # the headings and the table's space before
            room = aH - last.above - 2
            if room > 0 and last.split(aW, room):
                return list(self._content)
        return super().split(aW, aH)


def cell(value: object, column: int, mono_cols: Sequence[int], right: Sequence[int], width: float) -> object:
    """Return a table cell: flowables and lists of them pass through; text becomes a Paragraph in the column style."""
    if isinstance(value, (Flowable, list)):
        return value
    if column in mono_cols:
        return Paragraph(mono_markup(str(value), width - CELL_PAD, TD_MONO), sty_td_mono)
    text, st = str(value), sty_td_right if column in right else sty_td
    if HOUSE_MARKUP.search(text):
        return Paragraph(fmt(text, sty_td), st)
    text = prose(text) if column in right else text  # a time with its unit, as number_widths() measures it
    return Paragraph(fit_markup(text.translate(UNLITERAL), width - CELL_PAD, TD_FONT, TD_SIZE), st)


def number_widths(rows: Sequence[Sequence[object]], widths: Sequence[float], right: Sequence[int]) -> list[float]:
    """Return a table's column widths: a right-aligned one grows to its widest number, out of the widest one of text.

    A column that holds a flowable or a list gives nothing: the caller may have broken its lines for its width.
    """
    out = list(widths)
    texts = [[str(row[j]) for row in rows if not isinstance(row[j], (Flowable, list))] for j in range(len(out))]
    givers = [j for j, column in enumerate(texts) if j not in right and len(column) == len(rows)]
    for j in right:  # a line can end at a space, but for the one before a time's unit, and after a span's dash
        numbers = [n for text in texts[j] if not HOUSE_MARKUP.search(text) for n in re.split(r" |(?<=–)", prose(text))]
        need = max((stringWidth(n, TD_FONT, TD_SIZE) for n in numbers), default=0.0) + CELL_PAD + 1
        if givers and need > out[j]:
            out[max(givers, key=out.__getitem__)] -= need - out[j]
            out[j] = need
    return out


def table(
    head: Sequence[str], rows: Sequence[Sequence[object]], widths: Sequence[float], *,
    title: str = "", mono: Sequence[int] = (), right: Sequence[int] = (), spans: Sequence[tuple[Cell, Cell]] = (),
    groups: Mapping[int, str] | None = None,
) -> list[Flowable]:  # fmt: skip
    """Return a house table: an optional numbered title, a navy-headed banded grid, and a repeated header."""
    groups = groups or {}
    check_table(title or "untitled table", head, rows, widths)
    if not rows:
        rows = [["—", *[""] * (len(head) - 1)]]
    widths = number_widths(rows, widths, right)
    after = [j + 1 for j in right if j + 1 < len(head) and j + 1 not in right]  # the text columns that follow a number
    rooms = [width - NUMBER_GAP * (j in after) for j, width in enumerate(widths)]
    data: list[list[object]] = [
        [
            Paragraph(fit_markup(h, rooms[j] - CELL_PAD, TH_FONT, TH_SIZE), sty_th_right if j in right else sty_th)
            for j, h in enumerate(head)
        ]
    ]
    data += [[cell(value, j, mono, right, rooms[j]) for j, value in enumerate(row)] for row in rows]
    first = 0  # the header row
    commands: list[tuple[object, ...]] = []
    if title:
        STATE.tables += 1
        number = f'<font color="{PALETTE["navy"]}">Table {STATE.tables}</font>{EN_SPACE}'
        caption = Paragraph(number + escape(title), sty_table_title)
        data.insert(0, [[Anchor(f"tab-{STATE.tables}"), caption], *[""] * (len(head) - 1)])
        first = 1
        commands += TITLE_ROW_STYLE
    commands += table_style(first)
    commands += [("LEFTPADDING", (j, first), (j, -1), CELL_PAD / 2 + NUMBER_GAP) for j in after]
    commands += baseline_commands(data, first)
    commands += [
        ("SPAN", (c0, r0 + first if r0 >= 0 else r0), (c1, r1 + first if r1 >= 0 else r1))
        for (c0, r0), (c1, r1) in spans
    ]
    commands += group_commands(groups, first, len(rows))
    grid = HouseTable(
        data, colWidths=list(widths), repeatRows=(first,), hAlign="LEFT", spaceBefore=7 if title else 0, spaceAfter=6
    )
    grid.setStyle(TableStyle(commands))
    if groups:
        grid.rest, grid.body = continuation(head, rows, widths, groups, mono, right), first + 1
    return [grid]


def check_table(label: str, head: Sequence[str], rows: Sequence[Sequence[object]], widths: Sequence[float]) -> None:
    """Raise ValueError when the column widths do not fill the text frame or a row has the wrong number of cells."""
    if len(widths) != len(head) or abs(sum(widths) - FW) > 0.5:
        msg = f"{label}: {len(widths)} widths summing to {sum(widths):g} pt for {len(head)} columns, frame {FW:g} pt"
        raise ValueError(msg)
    if any(len(row) != len(head) for row in rows):
        msg = f"{label}: every row needs {len(head)} cells"
        raise ValueError(msg)


def baseline_commands(data: Sequence[Sequence[object]], first: int) -> list[tuple[object, ...]]:
    """Return the commands that lower text smaller than TD_SIZE, as monospace is, onto its row's first baseline."""
    commands: list[tuple[object, ...]] = []
    for r, row in enumerate(data[first + 1 :], first + 1):
        for j, value in enumerate(row):
            if isinstance(value, Paragraph) and (drop := TD_SIZE - value.style.fontSize):
                pads = (("TOPPADDING", CELL_TOP + drop), ("BOTTOMPADDING", CELL_BOTTOM - drop))  # no row grows
                commands += [(side, (j, r), (j, r), pad) for side, pad in pads]
    return commands


def group_commands(groups: Mapping[int, str], first: int, rows: int) -> list[tuple[object, ...]]:
    """Return a grouped table's commands: each heading spans the table, shaded and ruled, and keeps the row below."""
    last = first + rows
    commands: list[tuple[object, ...]] = []
    heads = sorted(groups)
    for i, r in enumerate(heads):
        row = r + first + 1
        end = (heads[i + 1] if i + 1 < len(heads) else rows) + first  # the group's last row
        commands += [
            ("SPAN", (0, row), (-1, row)), ("BACKGROUND", (0, row), (-1, row), TINT),
            ("LINEABOVE", (0, row), (-1, row), FINE, NAVY), ("NOSPLIT", (0, row), (-1, min(row + 1, last))),
        ]  # fmt: skip
        if end - 1 > row:  # so a page never opens with the group's last record alone
            commands.append(("NOSPLIT", (0, end - 1), (-1, end)))
    return commands


def continuation(
    head: Sequence[str], rows: Sequence[Sequence[object]], widths: Sequence[float], groups: Mapping[int, str],
    mono: Sequence[int], right: Sequence[int],
) -> Callable[[int], Flowable]:  # fmt: skip
    """Return the builder of a grouped table's second part: its data rows from index k on, as an untitled table."""

    def rest(k: int) -> Flowable:
        """Return the data rows from k on, under their group's heading when k falls inside a group."""
        above = max((g for g in groups if g < k), default=None)
        lead: list[list[object]] = []
        moved = {g - k: text for g, text in groups.items() if g >= k}
        if above is not None and k not in groups:
            lead = [[Paragraph(f"{groups[above]} (cont.)", sty_td), *[""] * (len(head) - 1)]]
            moved = {0: groups[above]} | {g + 1: text for g, text in moved.items()}
        return table(head, [*lead, *rows[k:]], widths, mono=mono, right=right, groups=moved)[0]

    return rest


# A chip's fill, text, and edge: filled navy, filled slate, or open, as the marks are filled, half-filled, or open.
CHIP_COLORS = {"HIGH": (NAVY, WHITE, NAVY), "MED": (SLATE, WHITE, SLATE), "LOW": (WHITE, NAVY, NAVY)}
MARKED = tuple(CHIP_COLORS)  # the severities that call for action, each drawn with its mark
CAP_HEIGHT = 0.698  # em, the capital height of the Plex faces
MARK_SIZE = 5.0  # pt, a severity mark's side: a filled square for HIGH, a half-filled one for MED, an open one for LOW
MARK_GAP = 2.5  # pt between a mark and its text


def draw_mark(canvas: Canvas, x: float, y: float, severity: str, color: Color = INK) -> None:
    """Draw a severity's mark with its lower left corner at (x, y), in ink or another color; INFO has none."""
    if severity not in MARKED:
        return
    canvas.saveState()
    canvas.setStrokeColor(color)
    canvas.setFillColor(color)
    canvas.setLineWidth(FINE)
    if severity == "MED":
        canvas.rect(x, y, MARK_SIZE / 2, MARK_SIZE, stroke=0, fill=1)
    canvas.rect(x, y, MARK_SIZE, MARK_SIZE, stroke=1, fill=int(severity == "HIGH"))
    canvas.restoreState()


class MarkLabel(Flowable):
    """A severity's mark beside its name, left-aligned or centered, on the baseline a one-line Paragraph would use."""

    def __init__(
        self, text: str, face: tuple[str, float, float], color: Color, *, centered: bool = False, mark: Color = INK
    ) -> None:
        """Store the label, its face as (font, size, leading), its color, its alignment, and its mark's color."""
        super().__init__()
        self.text, (self.font, self.size, self.leading), self.color, self.centered = text, face, color, centered
        self.mark = mark

    def label_width(self) -> float:
        """Return the width of the mark, the gap, and the text."""
        return MARK_SIZE + MARK_GAP + stringWidth(self.text, self.font, self.size)

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:  # noqa: ARG002, N803
        """Take the label's width, or the width available when centered, and one line."""
        self.width = availWidth if self.centered else self.label_width()
        return self.width, self.leading

    def draw(self) -> None:
        """Draw the mark centered on the capitals, then the text, on a Paragraph's first baseline (leading - size)."""
        x, base = (self.width - self.label_width()) / 2 if self.centered else 0, self.leading - self.size
        draw_mark(self.canv, x, base + (CAP_HEIGHT * self.size - MARK_SIZE) / 2, self.text, self.mark)
        self.canv.setFont(self.font, self.size)
        self.canv.setFillColor(self.color)
        self.canv.drawString(x + MARK_SIZE + MARK_GAP, base, self.text)


def chip_width(text: str) -> float:
    """Return a chip's width: its label in CHIP_FONT at CHIP_SIZE plus 9 pt of padding."""
    return stringWidth(text, CHIP_FONT, CHIP_SIZE) + 9


def chip(text: str) -> Table:
    """Return a severity label as a small filled or bordered one-cell table."""
    fill, ink, border = CHIP_COLORS[text]
    box = Table([[Paragraph(f'<font color="{ink.hexval()}">{text}</font>', sty_chip)]], colWidths=[chip_width(text)],
                rowHeights=[11])  # fmt: skip
    commands = [
        ("BACKGROUND", (0, 0), (-1, -1), fill), ("BOX", (0, 0), (-1, -1), FINE, border), *ZERO_PAD[:2],
        ("TOPPADDING", (0, 0), (-1, -1), 1.4), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]  # fmt: skip
    box.setStyle(TableStyle(commands))
    return box


def card(f: Finding) -> KeepTogether:
    """Return a finding card: ID, title, and severity chip; area and a register link; then the rows."""
    cw = chip_width(f.severity)
    header = Table(
        [[Paragraph(f.fid, sty_card_id), Paragraph(escape(f.title), sty_card_title), chip(f.severity)]],
        colWidths=[46, FW - 10 - 46 - cw, cw],  # the card's padding leaves FW - 10 for the spanned header
    )
    header.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), *ZERO_PAD, ("RIGHTPADDING", (1, 0), (1, 0), 8)])
    )
    meta = escape(f"{f.area} · Register, ") + pref("sub-1.2")
    quotes = [m.text for m in f.matches if m.text]
    shown = [Paragraph(mono_markup(q, FW - 72, TD_MONO), sty_td_mono) for q in quotes[:EVIDENCE_LINES]]
    if len(quotes) > EVIDENCE_LINES:
        shown.append(Paragraph(f"… and {len(quotes) - EVIDENCE_LINES:,} more (Lines row)", sty_label))
    kinds = (
        (f.count("journal", "current"), ("current-boot journal entry", "current-boot journal entries")),
        (f.count("journal", "previous"), ("previous-boot journal entry", "previous-boot journal entries")),
        (f.count("dmesg"), ("dmesg line",)),
        (f.count("inxi"), ("inxi line",)),
        (f.count("verify"), ("ry-verify record",)),
        (f.count("install"), ("ry-install record",)),
    )
    counts = ", ".join(plural(n, *noun) for n, noun in kinds if n)
    lines = escape(f.lines()) + (f' <font color="{PALETTE["mute"]}">({counts})</font>' if counts else "")
    data: list[list[object]] = [[header, ""], [Paragraph(meta, sty_card_meta), ""]]
    if shown:
        data.append([Paragraph("EVIDENCE", sty_card_label), shown])
    data.append([Paragraph("LINES", sty_card_label), Paragraph(lines, sty_td)])
    rows = [("EXPLANATION", fmt(f.explanation, sty_card_value))] if f.explanation else []  # rule text: house markup
    rows.append(("ACTION", fmt(f.action, sty_card_value)))
    if f.notes:  # input text: no house markup
        rows.append(("NOTE", "<br/>".join(fit_markup(n, FW - 72, TD_FONT, CARD_SIZE) for n in f.notes)))
    data += [[Paragraph(k, sty_card_label), Paragraph(v, sty_card_value)] for k, v in rows]
    body = Table(data, colWidths=[62, FW - 62], spaceAfter=9)
    body.setStyle(TableStyle(card_style(f.severity, has_evidence=bool(shown))))
    return KeepTogether([Anchor(f"card-{f.fid}", f"{f.fid}  {f.title}", 2), body])


def card_style(severity: str, *, has_evidence: bool) -> list[tuple[object, ...]]:
    """Return a card's table commands: a tinted head, box and left bar weighted by severity, rules, and padding."""
    heavy = severity in ("HIGH", "MED")
    lines = 3 if has_evidence else 2  # the Lines row; the Explanation, Action, and Note rows follow it
    commands: list[tuple[object, ...]] = [
        ("SPAN", (0, 0), (-1, 0)), ("SPAN", (0, 1), (-1, 1)), ("BACKGROUND", (0, 0), (-1, 1), TINT),
        ("LINEBELOW", (0, 1), (-1, 1), FINE, LINE), ("LINEBELOW", (0, 2), (-1, -2), HAIR, LINE),  # below the navy lines
        ("BOX", (0, 0), (-1, -1), FIRM if heavy else FINE, NAVY),
        ("LINEBEFORE", (0, 0), (0, -1), BAR if heavy else BAND, NAVY, "butt"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
        ("TOPPADDING", (0, 0), (-1, 0), 4.5), ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
        ("TOPPADDING", (0, lines), (0, lines), 3 + TD_SIZE - CARD_LABEL),  # a label on its value's first baseline
        ("TOPPADDING", (0, lines + 1), (0, -1), 3 + CARD_SIZE - CARD_LABEL),
    ]  # fmt: skip
    if has_evidence:
        commands += [("BACKGROUND", (1, 2), (1, 2), MIST), ("TOPPADDING", (0, 2), (0, 2), 3 + TD_MONO - CARD_LABEL)]
    return commands


class ConverterLog(logging.Handler):
    """A handler that keeps what svglib logs while it converts a figure; with none, logging prints it on stderr."""

    def __init__(self) -> None:
        """Take warnings and errors."""
        super().__init__(logging.WARNING)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Keep the record."""
        self.records.append(record)


def svg_drawing(name: str) -> Drawing:
    """Return a rendered SVG as a drawing scaled to the frame width."""
    if (converted := STATE.drawings.get(name)) is not None:
        return copy.copy(converted)
    from svglib import svglib

    caps = {k: v for k in ("MAX_USE_EXPANSIONS", "MAX_USE_CLONED_ELEMENTS") if (v := vars(svglib).get(k)) is not None}
    heard, logger = ConverterLog(), logging.getLogger("svglib")
    try:
        logger.addHandler(heard)
        vars(svglib).update(MAX_USE_EXPANSIONS=sys.maxsize, MAX_USE_CLONED_ELEMENTS=sys.maxsize)
        chart = STATE.chart_dir / f"{name}.svg"
        drawing = svglib.svg2rlg(io.BytesIO(chart.read_bytes()))  # lxml takes no path that is not UTF-8
    finally:
        DEFERRING.append(True)
        with interrupts_deferred(begun=True):
            logger.removeHandler(heard)
            vars(svglib).update(caps)  # a program that imported the script keeps svglib's own <use> caps
    errors = [r.getMessage() for r in heard.records if r.levelno >= logging.ERROR]
    STATE.figure_notes.update(f"{name}.svg: {r.getMessage()}" for r in heard.records if r.levelno < logging.ERROR)
    unread = drawing is None or min(drawing.width, drawing.height) <= 0
    if unread or errors:
        why = f" (svglib: {clip(errors[0], 120)})" if errors else ""
        msg = f"{'unreadable' if unread else 'incomplete'} figure {name}.svg{why}"
        raise RuntimeError(msg)
    scale = FW / drawing.width
    drawing.width, drawing.height = drawing.width * scale, drawing.height * scale
    drawing.scale(scale, scale)
    STATE.drawings[name] = drawing
    return copy.copy(drawing)


def cover_strip(m: Model) -> list[Flowable]:
    """Return the cover's uptime strip with a caption naming what it draws; nothing when no phase or finding shows."""
    if (name := STATE.charts.get("uptime")) is None:
        return []
    marks, events = uptime_captures(m), uptime_events(m)
    shared = " (findings close together share a label)" if STATE.uptime_shared else ""
    parts = (
        ("the boot phases", strip_phases(boot_phases(m))),
        (f"where each bug-report finding that calls for action first shows{shared}", events),
        ("the ry-verify run (diamond)", "ry-verify" in marks),
        ("the bug report (square)", "bug report" in marks),
    )
    drawn = [what for what, shown in parts if shown]
    caption = f"Uptime: {series(drawn)}; seconds since kernel start on a log scale."
    acting = [f.fid for f in m.findings if f.severity != "INFO" and not f.key.startswith(("verify-", "install-"))]
    # inxi's, the previous boot's, and those whose first line can be one without a time
    if left := [fid for fid in acting if fid not in events]:
        caption += f" Without a time since kernel start, the strip leaves out {id_ranges(left)}."
    return [Spacer(1, 10), svg_drawing(name), Paragraph(fmt(prose(caption), sty_caption), sty_cover_caption)]


def svgfig(name: str | None, title: str, caption: str) -> list[Flowable]:
    """Return a numbered figure from a rendered SVG (scaled to the frame width) with its caption, or nothing."""
    if name is None:
        return []
    drawing = svg_drawing(name)
    num = len(STATE.figures) + 1
    STATE.figures.append((num, title))
    head = f'<font name="Plex-SBIt" color="{PALETTE["navy"]}">Figure {num}</font>{EN_SPACE}'
    text = Paragraph(head + fmt(prose(caption), sty_caption), sty_caption)
    return [KeepTogether([Anchor(f"fig-{num}"), Spacer(1, 2), drawing, text])]


def code_block(label: str, lines: Sequence[str]) -> list[Flowable]:
    """Return a labeled command block, one monospace line per command."""
    longest = max((stringWidth(line, "PlexM", CODE_SIZE) for line in lines), default=0)
    size = CODE_SIZE if longest <= CODE_ROOM - 1 else max(CODE_MIN_SIZE, CODE_SIZE * (CODE_ROOM - 1) / longest)
    code = style("code-fit", parent=sty_code, fontSize=size, leading=size * 1.45)
    head = [Paragraph(escape(label), sty_code_label)]
    rows = [head, *[[Paragraph(mono_markup(line, CODE_ROOM, size), code)] for line in lines]]
    block = Table(rows, colWidths=[FW], spaceAfter=7)
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("BACKGROUND", (0, 1), (-1, -1), MIST),
        ("BOX", (0, 0), (-1, -1), FINE, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, 0), 2.5), ("BOTTOMPADDING", (0, 0), (-1, 0), 2.5),
        ("TOPPADDING", (0, 1), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 1), (-1, -1), 1.6),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 5), ("TOPPADDING", (0, 1), (-1, 1), 5),
    ]  # fmt: skip
    block.setStyle(TableStyle(commands))
    return [block]


def file_name(path: Path) -> str:
    """Return an input's file name as the report shows it: bytes that are not UTF-8 as U+FFFD, then sanitized."""
    return sanitize(os.fsencode(path.name).decode("utf-8", "replace"))


def severity_counts(m: Model) -> dict[str, int]:
    """Return the number of findings per severity."""
    return {s: sum(1 for f in m.findings if f.severity == s) for s in FINDING_LEVELS}


def verify_run_text(m: Model) -> str:
    """Return ry-verify's result as one house-markup sentence: its totals, or where it stopped before its checks."""
    vj = m.vj
    name = f"ry-verify {lit(vj.meta('version'))}"
    if stop := vj.stopped:
        return f"{name} stopped before its checks (VJ {stop.no}: {lit(clip(quote(stop.text), QUOTE_CLIP))})"
    t = vj.totals
    counts = f"{t['ok']:,}{NBSP}OK, {t['fail']:,}{NBSP}FAIL, {t['warn']:,}{NBSP}WARN"
    counts += f", {t['gen_fail']:,}{NBSP}GEN_FAIL" if t["gen_fail"] else ""
    extra = "".join(f"; the {i.phase} phase stopped before its checks, VJ {i.no}" for i in vj.phase_stops)
    return f"{name}: {counts} ({'interrupted, ' if vj.interrupted else ''}{vj.status[1]}{extra})"


def unread_logs(m: Model) -> str:
    """Return what the report could not read of the bug report, as sentences that open others; "" for nothing."""
    logs = (("dmesg", m.br.dmesg_unparsed), ("journal", m.br.journal_unparsed))
    lost = [plural(len(lines), f"{log} line") for log, lines in logs if lines]
    dmesg, current = m.br.dmesg or m.br.dmesg_unparsed, "journal-current" in m.br.sections
    none = ["" if m.br.inxi else "hardware data from inxi", "" if dmesg else "dmesg line"]
    none += ["log of the current boot"] if current and lacks_boot(m.br, "current") else []
    said = "".join(f"The bug report holds no {what}. " for what in none if what)
    said += f"inxi states no SMART health for {series(blind)}. " if (blind := unread_drives(m.br)) else ""
    said += "inxi lists no drive. " if m.br.inxi and not drives(m.br) else ""
    said += "".join(f"inxi no longer lists {name}, a drive of the compared run. " for name in lost_drives(m))
    # a file cut short lacks what follows dmesg from some section on, and can have lost lines of the one it ends in
    cut = [SECTION_LABELS[k] for k in ("journal-current", "journal-previous", "packages") if k not in m.br.sections]
    said += f"The bug report lacks its {series(cut)}. " if cut else ""
    said += f"The parser left out {plural(len(m.br.repeats), 'later section')}. " if m.br.repeats else ""
    return said + (f"The parser could not read {series(lost)}. " if lost else "")


def verdict(m: Model) -> tuple[str, str]:
    """Return the cover verdict: a head line and a summary, both from the model."""
    c, low, lost = severity_counts(m), "", unread_logs(m)
    if n := c["HIGH"] + c["MED"]:
        levels = " and ".join(f"{c[k]:,} {k}" for k in ("HIGH", "MED") if c[k])
        head = f"Attention — {levels} finding{'s' if n != 1 else ''}."
        if more := c["LOW"]:
            low = f"Another {more:,} LOW findings need action" if more > 1 else "Another LOW finding needs action"
    elif lost:  # a log not read in full gets no verdict of health
        head = "No HIGH, MED, or LOW findings in the lines read."
        if c["LOW"]:
            head = f"No HIGH or MED findings in the lines read; {plural(c['LOW'], 'LOW finding')} to act on."
    elif c["LOW"]:
        head = f"Healthy, with {plural(c['LOW'], 'LOW finding')} to act on."
        if reboot_hold(m):  # no word of health beside the banner that a reboot has to wait
            head = f"No HIGH or MED findings; {plural(c['LOW'], 'LOW finding')} to act on."
    else:
        head = "Healthy — no HIGH, MED, or LOW findings."
    info = f"{plural(c['INFO'], 'INFO finding')} explained" if c["INFO"] else ""
    if info and not low:  # a sentence opens with a word, not a count
        info = f"{{s:sec-A}} explains {plural(c['INFO'], 'INFO finding')}"
    findings = "; ".join(x for x in (low, info) if x)
    since = ""
    if STATE.compare is not None:
        acting = {f.fid for f in m.findings if f.severity != "INFO"}
        new = sum(1 for k, v in changes(m).items() if v == "new" and k in acting)
        since = f" Since {compare_day(m)}: {new:,} new, {len(resolved(m)):,} resolved."
    runs = f"{verify_run_text(m)}.{verify_target(m)}{install_text(m)}"
    # neither bars Healthy, as on a first boot or long after the boot, but the reader has to know of both
    if "journal-previous" in m.br.sections and lacks_boot(m.br, "previous"):
        lost += "The bug report holds no log of the previous boot. "
    if m.br.dmesg and not holds_all(m.br) and (unchecked := boot_unread(m)):
        lost += f"dmesg has lost its first lines, so {series([BOOT_ONLY[k] for k in unchecked])} went unchecked. "
    return head, lost + (f"{findings}. " if findings else "") + f"{runs}{since}"


def install_text(m: Model) -> str:
    """Return the verdict's sentence on the ry-install run, and on a log that is not this system's; "" without one."""
    if (ij := m.ij) is None:
        return ""
    verdict_, exit_ = ij.status
    text = f" ry-install {lit(ij.meta('version'))}: {lit(verdict_)} ({exit_}), {install_tally(ij)}."
    if m.install_foreign:
        fid = next(f.fid for f in m.findings if f.key == INSTALL_PAIRING)
        text += f" {fid}: its log comes from {m.install_foreign[0].words}, so none of its rows or records makes "
        text += "a finding."
    return text


def verify_target(m: Model) -> str:
    """Return the verdict's sentence on a ry-verify log of another boot or system, or for other hardware, else ""."""
    if m.foreign:
        fid = next(f.fid for f in m.findings if f.key == PAIRING)
        return f" {fid}: its log comes from {m.foreign[0].words}, so none of its records makes or lowers a finding."
    mismatch = hardware_mismatch(m.vj)
    return f" Its {lit(m.vj.meta('profile'))} profile targets other hardware (VJ {mismatch.no})." if mismatch else ""


def hold_banner(m: Model) -> list[Flowable]:
    """Return the cover's banner that a reboot has to wait, in navy on gold above the verdict; nothing without one."""
    if m.ij is None or (f := reboot_hold(m)) is None:
        return []
    why = f"{lit(f.title)} (IJ {f.matches[0].no})"
    if f.key == INSTALL_UNFINISHED:
        why += ", so the run can have stopped while it rebuilt the boot images"
    where = next((f": {a.aid}, {{p:act-{a.aid}}}" for a in m.actions if f.fid in a.findings), "")
    text = f"{f.fid}: {why}. Reboot only once {rerun_passes(m.ij)}{where}."
    body = [Paragraph("DO NOT REBOOT", sty_hold_head), Paragraph(fmt(text, sty_hold), sty_hold)]
    banner = Table([[body]], colWidths=[FW])
    commands = [
        ("BACKGROUND", (0, 0), (-1, -1), GOLD), ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]  # fmt: skip
    banner.setStyle(TableStyle(commands))
    return [banner, Spacer(1, 8)]


def verdict_panel(m: Model) -> Table:
    """Return the cover's verdict box on the ground: a gold bar beside the verdict head and summary, on lighter navy."""
    head, text = verdict(m)
    body = [
        Paragraph("VERDICT", sty_cover_label),
        Paragraph(fmt(head), sty_verdict_head),
        Paragraph(fmt(text, sty_verdict), sty_verdict),
    ]
    panel = Table([["", body]], colWidths=[4, FW - 4])
    commands = [
        ("BACKGROUND", (0, 0), (0, 0), GOLD), ("BACKGROUND", (1, 0), (1, 0), PANEL),
        ("LEFTPADDING", (1, 0), (1, 0), 12), ("RIGHTPADDING", (1, 0), (1, 0), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]  # fmt: skip
    panel.setStyle(TableStyle(commands))
    return panel


KPI_PAD = 5.0  # pt either side of a cover count, so that two wide neighbors still read as two
KPI_MIN_SIZE = 8.0  # pt; the cover counts shrink together until the widest fits the narrowest column, down to this size


def kpi_style(values: Sequence[str], width: float) -> ParagraphStyle:
    """Return the cover counts' style: sty_kpi_value, or one smaller size for all, down to KPI_MIN_SIZE, that fits."""
    widest = max(stringWidth(v, KPI_FONT, 1) for v in values)
    size = int(min(KPI_SIZE, (width - 2 * KPI_PAD) / widest) * 10) / 10  # tenths of a point, rounded down
    if size >= KPI_SIZE:
        return sty_kpi_value
    size = max(KPI_MIN_SIZE, size)  # a count wider than width at this size has a wider column: kpi_widths()
    return style("kb-fit", parent=sty_kpi_value, fontSize=size, leading=size + 2, splitLongWords=0)  # never 123,46|5


KPI_LABEL_PAD = 12.5  # pt a count's label needs beside its text: ReportLab's default 6 pt of cell padding a side


def kpi_widths(labels: Sequence[str], values: Sequence[str], lone: Sequence[str]) -> list[float]:
    """Return the count strip's column widths: an even share of the frame, wider where a label or count needs more.

    lone holds, per column, the name of a group over that column alone (WATCH), else "": the name must fit it too,
    unless the labels and counts alone pass the frame; then the columns share it by those needs, as without lone.
    """
    own = [
        max(
            stringWidth(k, LABEL_FONT, LABEL_SIZE) + (MARK_SIZE + MARK_GAP if k in MARKED else 0) + KPI_LABEL_PAD,
            stringWidth(v, KPI_FONT, KPI_MIN_SIZE) + 2 * KPI_PAD,  # the count at the smallest size kpi_style() sets
        )
        for k, v in zip(labels, values, strict=True)
    ]
    need = [max(n, stringWidth(g, LABEL_FONT, LABEL_SIZE) + KPI_LABEL_PAD) for n, g in zip(own, lone, strict=True)]
    wide: set[int] = set()
    while free := [i for i in range(len(need)) if i not in wide]:
        share = (FW - sum(need[i] for i in wide)) / len(free)
        if not (grow := [i for i in free if need[i] > share]):
            return [need[i] if i in wide else share for i in range(len(need))]
        wide.update(grow)
    basis = need if sum(own) <= FW else own  # past the frame on their own, a group's name gives way first
    return [FW * n / sum(basis) for n in basis]


def kpi_strip(m: Model) -> Table:
    """Return the cover's count strip, on the ground: findings, watch items, log lines, and the two runs' results."""
    c, t = severity_counts(m), m.vj.totals
    groups: tuple[tuple[str, list[tuple[str, int]]], ...] = (
        ("FINDINGS", [("HIGH", c["HIGH"]), ("MED", c["MED"]), ("LOW", c["LOW"]), ("INFO", c["INFO"])]),
        ("WATCH", [("ITEMS", sum(1 for f in m.others if f.severity == "WATCH"))]),
        ("LOGS", [("DMESG", len(m.br.dmesg)), ("JOURNAL", len(m.br.journal))]),
        ("RY-VERIFY", [("FAIL", t["fail"]), ("WARN", t["warn"]), ("GEN_FAIL", t["gen_fail"])]),
    )
    if (ij := m.ij) is not None:  # the results that call for a look
        groups += (("RY-INSTALL", [(k, ij.results[k]) for k in ("FAIL", "WARN", "DEFER")]),)
    items = [i for _, g in groups for i in g]
    unread = {"DMESG": not m.br.dmesg and bool(m.br.dmesg_unparsed)}  # a log of which no line could be read
    unread["JOURNAL"] = not m.br.journal and bool(unread_boots(m))
    values = ["—" if unread.get(k) else f"{v:,}" for k, v in items]  # a dash, never 0, as in Sections 1.2 and 4.2
    lone = [name if len(g) == 1 else "" for name, g in groups for _ in g]  # a one-column group's name, as WATCH's
    widths = kpi_widths([k for k, _ in items], values, lone)
    row0: list[object] = []
    for name, g in groups:
        row0 += [Paragraph(name, sty_kpi_group), *[""] * (len(g) - 1)]
    value = kpi_style(values, min(widths))
    face = (LABEL_FONT, LABEL_SIZE, LABEL_LEADING)
    labels = [
        MarkLabel(k, face, STEEL, centered=True, mark=WHITE) if k in MARKED else Paragraph(k, sty_kpi_label)
        for k, _ in items
    ]
    strip = Table([row0, [Paragraph(v, value) for v in values], labels], colWidths=widths, rowHeights=[13, 22, 12])
    commands: list[tuple[object, ...]] = [
        ("LINEBELOW", (0, 0), (-1, 0), HAIR, EDGE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("LEFTPADDING", (0, 1), (-1, 1), KPI_PAD), ("RIGHTPADDING", (0, 1), (-1, 1), KPI_PAD),
    ]  # fmt: skip
    col = 0
    for name, g in groups:
        end = col + len(g) - 1
        commands += [("SPAN", (col, 0), (end, 0)), ("BOX", (col, 0), (end, -1), FINE, EDGE)]
        if name == "WATCH":
            commands.append(("BACKGROUND", (col, 0), (end, -1), PANEL))
        col = end + 1
    strip.setStyle(TableStyle(commands))
    return strip


def tile_rows(m: Model) -> list[tuple[str, str, str]]:
    """Return the cover's system tiles (label, value, detail), each short enough for its box."""
    d, errors = m.facts, [f for f in m.findings if f.key in ERROR_RULES]
    known = len(ERROR_RULES) if m.br.journal else sum(1 for r in RULES if r.key in ERROR_RULES and "dmesg" in r.streams)
    known -= len(boot_unread(m))
    unread = {"dmesg": len(m.br.dmesg_unparsed), "journal": len(m.br.journal_unparsed) if m.br.journal else 0}
    checked = f"{known} classes checked" if m.br.journal else f"{known} classes, dmesg only"
    if not m.br.journal and unread["dmesg"]:  # dmesg only: its own unread lines, which need no name
        checked += f"; {plural(unread['dmesg'], 'line')} unread"
    elif logs := [log for log, n in unread.items() if n]:  # one log's unread lines by its name, both logs' as log lines
        noun = f"{logs[0] if len(logs) == 1 else 'log'} line"
        checked = f"{known} classes; {plural(sum(unread.values()), noun)} unread"
    seen = (plural(len(errors), "finding"), ", ".join(f.fid for f in errors)) if errors else ("None seen", checked)
    if not (m.br.dmesg or m.br.journal):  # no dmesg line or journal entry read: a dash, as in Section 4.2's table
        lost = m.br.dmesg_unparsed
        seen = ("—", not_read(lost, "dmesg") if lost else "no dmesg line or journal entry read")
    tiles = [("error classes", *seen)]
    if "Root mounted" in m.milestones:
        quiet = f"longest pause {secs(gap_seconds(*m.quiet_gap))}" if m.quiet_gap else "dmesg"
        tiles.append(("boot to root mount", secs(m.milestones["Root mounted"]), quiet))
    if (failed := unit_failures(m)) is None:
        tiles.append(("unit failures", "—", no_journal(m)))
    elif "current" in unread_boots(m):
        tiles.append(("unit failures", "—", "current boot not read"))
    else:
        current = [fid for boot, fid in failed if boot == "current"]
        owners = ", ".join(sorted(dict.fromkeys(fid for fid in current if fid), key=id_order))
        lost = f"; {plural(n, 'line')} unread" if (n := unread_lines(m, "current")) else ""
        detail = f"current boot{lost}{f' · {owners}' if owners else ''}"  # the IDs last, as a cut takes the end
        tiles.append(("unit failures", f"{len(current):,}", detail))
    if "vram" in d:
        gtt = f"VRAM · GTT {int(d['gtt']):,} MiB" if "gtt" in d else "VRAM"
        tiles.append(("GPU memory", f"{int(d['vram']):,} MiB", gtt))
    if temps := sensor_temps(d.get("temperatures", "")):
        tiles.append(("temperatures", temps[0], " · ".join(temps[1:3])))
    return tiles


TILE_CLIP = 52  # characters of a tile's detail: two lines where five tiles share the page's width


def health_tiles(m: Model) -> Table:
    """Return the cover's health tiles, on the sheet; there are always at least the error-class and unit tiles."""
    cells = [
        [Paragraph(escape(c.upper()), sty_sheet_label), Paragraph(escape(r), sty_tile_value),
         Paragraph(esc(prose(clip(e, TILE_CLIP))), sty_tile_detail)] for c, r, e in tile_rows(m)
    ]  # fmt: skip
    tiles = Table([cells], colWidths=[FW / len(cells)] * len(cells))
    commands = [
        ("LINEBEFORE", (1, 0), (-1, -1), HAIR, LINE), ("LINEABOVE", (0, 0), (-1, 0), BAND, NAVY, "butt"),  # on top
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]  # fmt: skip
    tiles.setStyle(TableStyle(commands))
    return tiles


def machine_line(m: Model) -> str:
    """Return the cover's machine line from inxi and the ry-verify header, as house-markup text."""
    f = m.facts
    parts = [
        f.get("machine", UNKNOWN_MACHINE), f.get("distro", ""),
        f"Linux {f['kernel']}" if "kernel" in f else "", f"ry-verify {m.vj.meta('version')}",
    ]  # fmt: skip
    return " · ".join(lit(p) for p in parts if p)


TOC_W = FW * 0.62  # pt, the sections column of the contents page; the side column takes the rest
TOC_GAP = 16  # pt between each column and the rule that divides them


def toc_sections(m: Model) -> Table:
    """Return the sections column of the contents page, with page numbers."""
    gone = hidden(m)
    shown = [entry for entry in STRUCT if entry[0] not in gone]
    rows = []
    for key, level, number, title in shown:
        st, page_st = (sty_toc0, sty_toc0_page) if level == 0 else (sty_toc1, sty_toc1_page)
        text = f'<font color="{PALETTE["navy"]}">{number}</font>{EN_SPACE}{escape(title)}'  # an ink title, navy number
        entry = Paragraph(link(key, text, PALETTE["ink"]), st)
        rows.append([entry, Paragraph(link(key, page_of(key)), page_st)])
    sections = Table(rows, colWidths=[TOC_W - TOC_GAP - 40, 40])
    rules = [("LINEABOVE", (0, i), (-1, i), HAIR, LINE) for i, s in enumerate(shown) if s[1] == 0 and i]
    padding = [("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2)]
    sections.setStyle(TableStyle([*ZERO_PAD[:2], *padding, *rules]))
    return sections


READING_GUIDE = (
    "**IDs** — H, M, L, I: HIGH, MED, LOW, and INFO findings, numbered by severity and first line.",
    "**Lines** — BR: a bug-report line; VJ: a ry-verify log line{ij}; quotes are masked.",  # {ij}: toc_side()
    "**Cur., Prev.** — a finding's journal entries in the current and the previous boot.",
)
SEVERITY_SCALE = (
    ("HIGH", "Data loss, a kernel fault, hardware at risk, or a broken function."),
    ("MED", "Degraded function, a crash or reset, a failed ry-verify check or ry-install step, or a kernel taint."),
    ("LOW", "Limited or conditional impact; a quick action clears it."),
    ("INFO", "Explained and harmless."),
    ("WATCH", "A limit, a link state, or a sign to watch; not a finding."),
    ("SETTING", "A configuration choice the logs show; not a finding."),
    ("NOTE", "Boilerplate, or a call trace under a known event; neither a finding nor a keyword line."),
)


def toc_side(m: Model) -> list[Flowable]:
    """Return the side column of the contents page: the figure list, the reading guide, and the severity levels."""
    width = FW - TOC_W - TOC_GAP
    padding = [("TOPPADDING", (0, 0), (-1, -1), 1.3), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.3)]  # both tables'
    side: list[Flowable] = []
    if STATE.fig_ref:
        figs = [
            [Paragraph(link(f"fig-{n}", f'<font color="{PALETTE["navy"]}">Figure {n}</font>{EN_SPACE}{escape(t)}',
                            PALETTE["ink"]), sty_fig_entry),
             Paragraph(link(f"fig-{n}", page_of(f"fig-{n}")), sty_fig_page)]
            for n, t in STATE.fig_ref
        ]  # fmt: skip
        fig_list = Table(figs, colWidths=[width - 22, 22])
        fig_list.setStyle(TableStyle([*ZERO_PAD[:2], *padding, ("LINEBELOW", (0, 0), (-1, -2), HAIR, LINE)]))
        side += [Paragraph("Figures", sty_side_head), fig_list, Spacer(1, 14)]
    side.append(Paragraph("How to read this report", sty_side_head))
    tag = "; IJ: a ry-install log line" if m.ij else ""  # a tag only a ry-install log's lines carry
    side += [Paragraph(fmt(g.replace("{ij}", tag), sty_guide), sty_guide) for g in READING_GUIDE]
    levels = [
        [MarkLabel(k, LEVEL_FACE, INK) if k in MARKED else Paragraph(k, sty_level),
         Paragraph(fmt(v, sty_level_meaning), sty_level_meaning)] for k, v in SEVERITY_SCALE
    ]  # fmt: skip
    scale = Table(levels, colWidths=[44, width - 44])
    grid = [*ZERO_PAD[:2], *padding, ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), HAIR, LINE)]
    scale.setStyle(TableStyle(grid))
    return [*side, Spacer(1, 10), Paragraph("Severity levels", sty_side_head), scale]


def toc(m: Model) -> Table:
    """Return the contents page: sections with pages beside the figure list, the reading guide, and the levels."""
    sections: list[Flowable] = [toc_sections(m)]
    if STATE.brief:
        logs = "ry-verify, ry-install," if m.ij else "ry-verify,"
        rest = f"The full report adds system health, the boot, dmesg, the journal, {logs} and the appendices."
        sections += [Spacer(1, 8), Paragraph(rest, sty_guide)]
    outer = Table([[sections, toc_side(m)]], colWidths=[TOC_W, FW - TOC_W])
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"), *ZERO_PAD,
        ("RIGHTPADDING", (0, 0), (0, 0), TOC_GAP), ("LEFTPADDING", (1, 0), (1, 0), TOC_GAP),
        ("LINEBEFORE", (1, 0), (1, 0), HAIR, LINE),
    ]  # fmt: skip
    outer.setStyle(TableStyle(commands))
    return outer


class Sheet(Flowable):
    """The cover's white sheet: from here to the foot of the page, under the flowables that follow it there."""

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:  # noqa: ARG002, N803
        """Take the frame's width and the sheet's upper padding."""
        self.width = availWidth
        return availWidth, SHEET_PAD

    def draw(self) -> None:
        """Draw the sheet from this flowable's top down to SHEET_FOOT above the page bottom."""
        canvas = self.canv
        bottom = SHEET_FOOT - canvas.absolutePosition(0, 0)[1]  # the page's coordinate, in the flowable's
        canvas.saveState()
        canvas.setFillColor(WHITE)
        canvas.roundRect(-SHEET_INSET, bottom, FW + 2 * SHEET_INSET, SHEET_PAD - bottom, SHEET_RADIUS, stroke=0, fill=1)
        canvas.restoreState()


def _story_cover(m: Model) -> list[Flowable]:
    """Return the cover, its title, verdict, and counts on the ground above the white sheet, and the contents page."""
    captured = capture_text(m)
    return [
        Spacer(1, 24),
        Paragraph("Post-Boot Log Analysis", sty_cover_title),
        para(machine_line(m), sty_cover_line),
        para(f"Captured {lit(captured)}" if captured else "Capture time not stated", sty_cover_date),
        *hold_banner(m),
        verdict_panel(m),
        Spacer(1, 12),
        kpi_strip(m),
        Spacer(1, 18),
        Sheet(),
        health_tiles(m),
        *cover_strip(m),
        Spacer(1, 12),
        *cover_checklist(m),
        NextPageTemplate("body"),
        PageBreak(),
        PageTitle("Contents"),
        toc(m),
        PageBreak(),
    ]


def journal_span(br: BugReport, entries: Sequence[JournalEntry]) -> str:
    """Return the wall-clock span of journal entries, as clock_span() writes it."""
    # Its end comes after the clock last went back by more than a minute: the stamps before ran ahead (clock_step()).
    stepped = clock_step(entries)
    return clock_span(min(e.when for e in entries), max(e.when for e in entries if e.no >= stepped), br.day)


def clock_span(first: dt.datetime, last: dt.datetime, day: str = "%Y-%m-%d") -> str:
    """Return a wall-clock span to the second: one time when both ends read alike, the end's date only if it differs."""
    start = f"{first:{day} %H:%M:%S}"
    if f"{last:{day} %H:%M:%S}" == start:
        return start
    end = f"{last:%H:%M:%S}" if last.date() == first.date() else f"{last:{day} %H:%M:%S}"
    return f"{start} – {end}"


def key_facts(m: Model) -> list[str]:
    """Return the key-fact bullets as house-markup text, each built from the inputs."""
    f = m.facts
    gpu = re.sub(r"^Advanced Micro Devices \[AMD(?:/ATI)?\]", "AMD", f.get("gpu", ""))  # inxi's PCI vendor name
    hardware = [f.get("machine", ""), f"CPU {f['cpu']}" if "cpu" in f else "", f"GPU {gpu}" if gpu else ""]
    hw = "; ".join(lit(x) for x in hardware if x)
    missing = "inxi lists nothing" if "inxi" in m.br.sections else "inxi block not found"
    missing = "not stated in the inxi block" if m.br.inxi else missing
    out = [f"Hardware: {hw or missing}."]
    software = [
        f"kernel {f['kernel']}" if "kernel" in f else "", f.get("desktop", ""),
        f"Mesa {f['mesa']}" if "mesa" in f else "", f"PipeWire {f['pipewire']}" if "pipewire" in f else "",
    ]  # fmt: skip
    named = [lit(s) for s in software if s]
    out += [f"Software: {', '.join(named)}." if named else "Software: not stated in the bug report.", verify_fact(m)]
    out += [install_fact(m, ij)] if (ij := m.ij) else []
    cur = sum(1 for e in m.br.journal if e.boot == "current")
    prev = [e for e in m.br.journal if e.boot == "previous"]
    if m.br.journal:
        span, unread = f" ({journal_span(m.br, prev)})" if prev else "", unread_boots(m)
        if "current" in unread:
            journal = (
                f"the current boot not read, {plural(len(prev), 'journal entry', 'journal entries')} in the previous"
            )
        else:
            journal = f"{plural(cur, 'journal entry', 'journal entries')} in the current boot, "
            none = "the previous boot not read" if unread_lines(m, "previous") else "no log of the previous boot"
            journal += none if "previous" in unread else f"{len(prev):,} in the previous"
        journal += span + (f"; {no_journal(m)}" if m.br.journal_unparsed else "")
    else:
        journal = no_journal(m)
    lost = not_read(m.br.dmesg_unparsed, "dmesg") if m.br.dmesg_unparsed else ""
    dmesg = "" if lost and not m.br.dmesg else plural(len(m.br.dmesg), "dmesg line")  # all unread: no "0 dmesg lines"
    out.append(f"Logs: {'; '.join(part for part in (dmesg, lost, journal) if part)}.")
    early = [(name.lower(), a, b) for name, a, b in boot_phases(m) if name != "Userspace"]
    phases = ", ".join(f"{name} {secs(gap_seconds(a, b))}" for name, a, b in early)
    boot = [phases] if phases else []
    if "Root mounted" in m.milestones:
        root = f"root mounted at {secs(m.milestones['Root mounted'])}"
        if m.quiet_gap:
            a, b = m.quiet_gap
            root += f", the longest pause before it {secs(gap_seconds(a, b))} ({secs_span(a, b)})"
        boot.append(root)
    if (wifi := m.milestones.get("Wi-Fi associated")) is not None:
        boot.append(f"Wi-Fi associated at {secs(wifi)}")
    if boot:
        out.append(f"Boot: {'; '.join(boot)}.")
    return out


def verify_fact(m: Model) -> str:
    """Return the ry-verify key fact: version, profile, mode, and result, then its notes."""
    vj = m.vj
    verdict_, exit_ = vj.status
    result = f"stopped before its checks (VJ {vj.stopped.no})" if vj.stopped else f"result {verdict_} ({exit_})"
    result += "".join(f"; its {i.phase} phase stopped before its checks (VJ {i.no})" for i in vj.phase_stops)
    ryv = f"ry-verify {lit(vj.meta('version'))}: profile {lit(vj.meta('profile'))}, mode {lit(vj.meta('mode'))}; "
    ryv += result + "".join(f"; {reason.fact}" for reason in m.foreign)
    preamble = [i for i in vj.items if i.phase == "preamble" and i.counted in ("FAIL", "WARN")]
    if preamble and preamble != [vj.stopped]:  # not a startup gate's ERR alone, which the result names
        logged = Counter(i.status for i in preamble)
        counts = ", ".join(f"{logged[s]:,} {s}" for s in ("FAIL", "ERR", "WARN") if logged[s])
        ryv += f"; preamble: {counts} (VJ {ranges([i.no for i in preamble], LINE_RUNS)}, {{s:sub-8.2}})"
    return f"{ryv}."


def install_fact(m: Model, ij: InstallLog) -> str:
    """Return the ry-install key fact: version, profile, mode, verdict, results, and when it ended."""
    verdict_, exit_ = ij.status
    text = f"ry-install {lit(ij.meta('version'))}: profile {lit(ij.meta('profile'))}, mode {lit(ij.meta('mode'))}; "
    text += f"result {lit(verdict_)} ({exit_}); {install_tally(ij)}; {install_when(m)}"
    text += "".join(f"; {reason.fact}" for reason in m.install_foreign)
    if any(f.key == INSTALL_PAIR for f in m.findings):
        text += f"; {lit(install_pair(m.vj, ij, first=m.install_first)[0][0])}"
    return f"{text}."


def jcounts(m: Model, f: Finding) -> tuple[str, str]:
    """Return a finding's journal entries in the current and the previous boot: a dash for none, or a boot not read."""
    if not f.count("journal"):
        return "—", "—"
    return boot_counts(m, f.count("journal", "current"), f.count("journal", "previous"))


def boot_counts(m: Model, current: int, previous: int) -> tuple[str, str]:
    """Return journal counts of the two boots as cells: a dash, never 0, for one that unread_boots() names."""
    unread = unread_boots(m)
    cur, prev = ("—" if b in unread else f"{n:,}" for b, n in (("current", current), ("previous", previous)))
    return cur, prev


def changes(m: Model) -> dict[str, str]:
    """Return each finding's change since the --compare run, by ID: new, worse, better, or same; {} without one."""
    if STATE.compare is None:
        return {}
    before = {f["key"]: f["severity"] for f in STATE.compare["findings"] if f["severity"] != "INFO"}
    apart = {f["key"] for f in unjudged(m)}  # this run's own under such a key is another file's or kind of run's
    out = {}
    for f in m.findings:
        old = None if f.key in apart else before.get(f.key)
        rank = SEVERITY_RANK[f.severity] - SEVERITY_RANK[old] if old else 0
        out[f.fid] = "new" if old is None else ("worse" if rank < 0 else "better" if rank > 0 else "same")
    return out


def resolved(m: Model) -> list[dict[str, Any]]:
    """Return the --compare run's findings that called for action and no longer do, in its register order."""
    if STATE.compare is None:
        return []
    now = {f.key for f in m.findings if f.severity != "INFO"} | {f["key"] for f in unjudged(m)}
    return [f for f in STATE.compare["findings"] if f["severity"] != "INFO" and f["key"] not in now]


def unjudged(m: Model) -> list[dict[str, Any]]:
    """Return the --compare run's findings this run cannot judge, or whose lines were all in logs it lacks.

    A foreign, absent, cut-short, older, or one-file log leaves its findings unjudged, a full install the WARN records
    of a one-file run whose file it did not deploy and apply, a ry-install SKIP row, or the want of the conflict swap's
    row, its step's, a one-file run that ran no post-hook its file's, an unsettled order of the two runs the pairing
    finding, and a check ry-verify skipped its section's.
    """
    if STATE.compare is None:
        return []
    old = [f for f in STATE.compare["findings"] if f["severity"] != "INFO"]
    shown = {g.key for g in m.findings}
    left = [f for f in old if m.foreign and f["key"].startswith("verify-") and f["key"] != PAIRING]
    cut = tuple(f"verify-{s}-{p}-" for s in ("FAIL", "GEN_FAIL", "WARN") for p in cut_phases(m))  # verify_findings()
    cut += (UNLOGGED,) if cut else ()  # the records that run's log lacks can be of such a phase
    skipped = skipped_checks(m)
    left += [f for f in old if (f["key"].startswith(cut) or f["key"] in skipped) and f["key"] not in shown]
    blind = m.ij is None or m.install_foreign  # no ry-install log, or one of another system
    own = INSTALL_PAIRING if m.install_foreign else ""  # a foreign log's own finding, which the earlier one matches
    left += [f for f in old if blind and f["key"].startswith("install-") and f["key"] != own]
    if install_cut(m):  # the steps past its gate or its last record did not run, or their rows are lost
        left += [f for f in old if f["key"].startswith("install-") and f["key"] not in shown]
    else:
        # a one-file redeploy runs no step of a full install, nor another file's, nor its own where it logs why not; an
        # older run settles nothing of a later one, not even by a step of its own that a boot has applied since (INFO)
        if install_file(m) or other_file(m) or hook_skipped(m) or older_install(m):
            judged = {INSTALL_PAIR, INSTALL_PAIRING, *(g.key for g in m.findings if g.severity != "INFO")}
            left += [f for f in old if f["key"].startswith("install-") and f["key"] not in judged]
        elif m.ij is not None and not m.install_foreign:  # a step its run summary marks SKIP did not run
            checks = [r.check for r in m.ij.rows if r.result == "SKIP"]
            if not any(r.check == SWAP_CHECK for r in m.ij.rows):  # nor did this one without a row
                checks.append(SWAP_CHECK)
            steps = {check_key(c) for c in checks}
            row = re.compile(rf"install-(?:{'|'.join(ROW_SEVERITY)})-(?:{'|'.join(map(re.escape, steps))})(?:-\d+)?")
            # the upgrade's row settles a failed swap: it fails as long as the package that was to come in is missing
            settled = set() if UPGRADE_FAILED in shown else {SWAP_FAILED}
            left += [f for f in old if steps and f["key"] not in shown | settled and row.fullmatch(f["key"])]
            unnamed = {INSTALL_RECORDS.get(r.result) for r in m.ij.rows}  # records name no step: it can be a row's here
            if full_install(m):  # those of a one-file run are of its file
                unnamed = open_records(m.ij.rows)
            left += [f for f in old if f["key"] in unnamed]
        if m.install_first is None and not blind:  # install_pair() skips the time order then,
            # and install_root() a foreign ry-verify log's root
            keys = {INSTALL_PAIR, INSTALL_PAIRING} if m.foreign and not root_uuid(m.br) else {INSTALL_PAIR}
            left += [f for f in old if f["key"] in keys - shown]
    if other_file(m):  # the keys name no file: one this run makes too is of its own file, the pairing findings aside
        both = shown - {INSTALL_PAIR, INSTALL_PAIRING}
        left += [f for f in old if f["key"].startswith("install-") and f["key"] in both]
    elif install_file(m) or full_install(m):  # nor do they tell one file's records from those of a cut full install
        both = shown & {*INSTALL_RECORDS.values()}
        left += [f for f in old if f["key"] in both and f not in left]
    return left + [f for f in old if unseen(m, f)]


def cut_phases(m: Model) -> set[str]:
    """Return the phases a paired ry-verify log does not show whole: the run stopped or was cut, or records are lost."""
    vj = m.vj
    if m.foreign:
        return set()
    if stop := vj.stopped:  # a gate before any check; one in the preamble cuts that short as well
        return {"static", "runtime", stop.phase}
    cut = {i.phase for i in vj.phase_stops}
    # a phase ends with its VERIFY_RESULT record, the preamble where a phase's records begin
    if unfinished(vj) or unlogged(vj):
        began = bool(vj.phase_results) or any(i.phase != "preamble" for i in vj.items)
        cut |= {"preamble", "static", "runtime"} - {*vj.phase_results, *(["preamble"] if began else [])}
    return cut


def absent_sections(m: Model) -> set[str]:
    """Return the keys of the --compare run's ry-verify findings of a section that this paired run logged nothing of."""
    held = {f"{i.phase}-{section_key(i.section)}" for i in m.vj.items} | {"preamble-PREAMBLE"}  # logged only on trouble
    keys = [f["key"] for f in (STATE.compare or {}).get("findings", []) if not m.foreign]
    return {k for k in keys if (hit := re.match(r"verify-(?:FAIL|GEN_FAIL|WARN)-(.+)", k)) and hit[1] not in held}


def skipped_checks(m: Model) -> set[str]:
    """Return the ry-verify findings' keys, per status it can have, of sections where a paired run left a check out."""
    says = {} if m.foreign else {"FAIL": UNCHECKED, "WARN": UNCHECKED, "INFO": UNKNOWN, "OK": UNKNOWN}
    left = [i for i in m.vj.items if i.status in says and says[i.status].search(i.text)]
    here = {(i.phase, section_key(i.section)) for i in left}
    if any(ROOT_UNMATCHED in i.text for i in left):
        here.add(("static", "BOOT CONFIGURATION"))
    # one of LEFT_OUT only warns: it leaves open the section's WARN finding alone, and that only if its summary names
    # this check or, as an older one, none
    idle = [
        (f"verify-WARN-{i.phase}-{section_key(i.section)}", quote(check))
        for i in m.vj.items
        for words, check in LEFT_OUT.items()
        if says and words in i.text
    ]
    old = STATE.compare["findings"] if STATE.compare else []
    away = {f["key"] for f in old for key, check in idle if f["key"] == key and check in f.get("checks", [check])}
    away |= {f"verify-{s}-{phase}-{section}" for s in ("FAIL", "GEN_FAIL", "WARN") for phase, section in here}
    return away | absent_sections(m)


def install_cut(m: Model) -> bool:
    """Return whether this system's ry-install run stopped early, at a gate or the lock too, or its log is in doubt.

    In doubt is a log that lost its end to a failed write, or that contradicts its own verdict.
    """
    if m.ij is None or m.install_foreign:
        return False
    early = m.ij.status[0] in ("PREFLIGHT", "interrupted", "unknown") or m.ij.footer.get("exit_code") == INSTALL_LOCKED
    return early or bool(m.ij.rows_cut or m.ij.conflicts)


def install_file(m: Model) -> bool:
    """Return whether this system's ry-install log is of an --install-file run and the --compare run's of an install."""
    full = STATE.compare is not None and (STATE.compare.get("ry_install") or {}).get("mode") == "install"
    return full and m.ij is not None and not m.install_foreign and m.ij.header.get("mode") == "install-file"


def full_install(m: Model) -> bool:
    """Return whether this system's ry-install log is of an install and the --compare run's of an --install-file run."""
    one = STATE.compare is not None and (STATE.compare.get("ry_install") or {}).get("mode") == "install-file"
    return one and m.ij is not None and not m.install_foreign and m.ij.header.get("mode") == "install"


def older_install(m: Model) -> bool:
    """Return whether this system's ry-install run began before the --compare run's; False where a start is unknown."""
    theirs = parse_iso(((STATE.compare or {}).get("ry_install") or {}).get("started"))  # an older summary has none
    ours = m.ij.started if m.ij and not m.install_foreign else None
    return bool(theirs and ours and ours < theirs)


def open_records(rows: Sequence[InstallRow]) -> set[str]:
    """Return which record findings of the --compare run's --install-file log a full install leaves open, as keys.

    A row of their status can be the same failure, as records name no step. A WARN also takes a PASS of the file
    deployment and, for a file that its post-hook applies live, of the step that applies the file here: some files have
    none, and ry-install skips a step that has nothing to apply.
    """
    keys = {INSTALL_RECORDS[r.result] for r in rows if r.result in ROW_SEVERITY}
    file = ((STATE.compare or {}).get("ry_install") or {}).get("file")
    steps = {name: step for files in OWED_APPLY.values() for name, step in files.items()}
    wrote = "Configuration: file deployment"
    step = next((s for name, s in steps.items() if str(file).endswith(name)), wrote if file else "")
    applied = {wrote, step} <= {r.check for r in rows if r.result == "PASS"}
    return keys if applied else keys | {INSTALL_RECORDS["WARN"]}


def other_file(m: Model) -> str:
    """Return how the --compare run's --install-file log and this system's differ in their file, as text; else ""."""
    before = (STATE.compare or {}).get("ry_install") or {}
    if m.ij is None or m.install_foreign or not before.get("mode") == m.ij.header.get("mode") == "install-file":
        return ""
    theirs, ours = before.get("file"), m.ij.target
    if not (theirs and ours):  # an older summary, or a header that names no file
        return "not known to be of the same file"
    return "" if theirs == ours else "of another file"


def hook_skipped(m: Model) -> str:
    """Return how this system's --install-file run came to run no post-hook, as text; "" where it is no such run."""
    events = m.ij.events if m.ij and not m.install_foreign else {}
    return next((how for event, how in HOOK_SKIPPED.items() if event in events), "")


# The bug-report logs a finding's lines come from, with the counts a summary gives of them.
SUMMARY_LOGS = {"dmesg": ("dmesg",), "inxi": ("inxi",), "journal": ("journal_current", "journal_previous")}


def unread_healths(br: BugReport, f: dict[str, Any]) -> list[str]:
    """Return the drives behind an earlier drive-health finding whose health this run does not state, by model.

    A summary before 7.44.0 names none: every drive that inxi lists then has to state one.
    """
    now = drives(br)
    if wanted := Counter(map(str, f.get("checks", []))):
        return list((wanted - Counter(d.model for d in now if d.health)).elements())
    return [d.model or d.device for d in now if not d.health] or ([] if now else ["any drive"])


def lost_drives(m: Model) -> list[str]:
    """Return the drives of the --compare run that inxi lists no more, by model as the report prints it."""
    old = [d for d in (STATE.compare or {}).get("drives") or [] if isinstance(d, dict)]
    before = Counter(d["model"] for d in old if isinstance(d.get("model"), str))
    gone = before - Counter(d.model for d in drives(m.br)) if m.br.inxi else Counter()
    return [lit(clip(sanitize(model, fact=True), 60)) for model in gone.elements()]


def unseen(m: Model, f: dict[str, Any]) -> list[str]:
    """Return the bug-report logs that held all of an earlier finding's lines when this run lacks them all, else [].

    A dmesg or journal with a line the parser could not read counts as lacking: the finding can stand there still.
    """
    if f["key"] in {g.key for g in m.findings}:  # shown now, at any severity
        return []
    # a ring buffer not read in full, or one that has lost a line or, for a BOOT_ONLY class, leaves that open, an inxi
    # block without a line, or without a drive's health for a finding on that, a journal without an entry or a boot, or
    # not read in full
    lost = bool(m.br.dmesg_unparsed) or (f["key"] in boot_unread(m) if f["key"] in BOOT_ONLY else not holds_all(m.br))
    blind = not m.br.inxi or (f["key"] == "drive-health" and bool(unread_healths(m.br, f)))
    unread = bool(m.br.journal_unparsed) or any(lacks_boot(m.br, boot) for boot in ("current", "previous"))
    lacks = {"dmesg": lost, "inxi": blind, "journal": not m.br.journal or unread}
    had = [log for log, keys in SUMMARY_LOGS.items() if any(type(f.get(k)) is int and f[k] > 0 for k in keys)]
    return had if had and all(lacks[log] for log in had) else []


def cut_short(tool: str, status: tuple[str, str]) -> str:
    """Return why a run's log can lack its last checks or steps, as text: it has no end, or the run stopped early."""
    state, lacks = status
    return f"{tool} log has {lacks}" if state == "unknown" else f"{tool} run stopped early"


RESOLVED_SHOWN = 8  # resolved findings the comparison sentence names; it counts the rest
CONTRADICTED = "ry-install log contradicts its verdict"  # why it compares none of the steps such a log leaves out


def compare_text(m: Model) -> str:
    """Return the sentence under the register: the changes since the --compare run and the findings it resolved."""
    acting = {f.fid for f in m.findings if f.severity != "INFO"}
    counts = Counter(v for k, v in changes(m).items() if k in acting)
    said = ", ".join(f"{counts[k]:,} {k}" for k in ("new", "worse", "better", "same") if counts[k])
    gone, info = resolved(m), {f.key: f.fid for f in m.findings if f.severity == "INFO"}
    names = [  # IDs shift between runs: the earlier one names another finding now
        f"{lit(clip(sanitize(f['title']), 70))} (was {lit(clip(sanitize(f['id']), 16))}"
        + (f", now {info[f['key']]})" if f["key"] in info else ")")
        for f in gone[:RESOLVED_SHOWN]
    ]
    more = f", and {len(gone) - RESOLVED_SHOWN:,} more" if len(gone) > RESOLVED_SHOWN else ""
    since = f"; {len(gone):,} resolved since: {', '.join(names)}{more}" if gone else "; none resolved since"
    old = unjudged(m)  # the earlier run's findings on a log this run cannot judge
    skipped = skipped_checks(m)  # or of a section in which it left a check out
    if left := sum(1 for f in old if f["key"].startswith("verify-") and f["key"] not in skipped):
        why = "ry-verify log lacks records of its run" if unlogged(m.vj) else cut_short("ry-verify", m.vj.status)
        why = "ry-verify log comes from another boot or machine" if m.foreign else why
        since += f"; {plural(left, 'ry-verify finding')} of that run not compared, as this run's {why}"
    if left := sum(1 for f in old if f["key"] in skipped):
        since += f"; {plural(left, 'ry-verify finding')} of that run not compared, as this run skipped checks"
    if left := sum(1 for f in old if f["key"].startswith("install-")):
        why = "this run reads no ry-install log" if m.ij is None else "this run's ry-install log is another system's"
        early = (CONTRADICTED if m.ij.conflicts else cut_short("ry-install", m.ij.status)) if m.ij else ""
        # a one-file run judges no finding of a full install, nor another file's, wherever it stopped
        if (cut := install_cut(m)) and not (install_file(m) or other_file(m)):
            why = f"this run's ry-install log lost {m.ij.rows_cut}" if m.ij and m.ij.rows_cut else f"this run's {early}"
        elif m.ij is not None and not m.install_foreign:  # unjudged(): the steps it did not run, and pairing findings
            pairs = sum(1 for f in old if f["key"] in (INSTALL_PAIR, INSTALL_PAIRING))  # on the logs, not on a step
            steps = "its step" if left - pairs == 1 else "their steps"
            why = f"this run's ry-install run skipped {steps}"  # a SKIP row's
            if any(f["key"] in INSTALL_RECORDS.values() for f in old):
                why = "that run's ry-install log lacks a whole run summary"
            if how := hook_skipped(m):
                why = f"this run's ry-install run {how}"
            if install_file(m):  # a one-file redeploy runs no step of a full install
                why = "this run's ry-install log is of an --install-file run, and that run's of a full install"
            full = "this run's ry-install log is of a full install, and that run's of an --install-file run"
            why = full if full_install(m) else why  # nor does a full install apply every file as its post-hook does
            if file := other_file(m):
                why = f"this run's ry-install log is of an --install-file run, and that run's {file}"
            why = "this run's ry-install log is older than that run's" if older_install(m) else why
            other = "clocks leave the order of ry-install and ry-verify open"
            other = "ry-verify log comes from another boot or machine" if m.foreign else other
            other = early if cut else other
            why = f"this run's {other}" if pairs == left else f"{why}, and as this run's {other}" if pairs else why
        since += f"; {plural(left, 'ry-install finding')} of that run not compared, as {why}"
    if lost := [f for f in old if unseen(m, f)]:
        unsaid = "dmesg states no reset reason that tells how the previous boot ended"
        why = {
            "dmesg": unsaid if holds_all(m.br) else "dmesg does not hold the boot in full",
            "inxi": "inxi states no SMART health for its drive" if m.br.inxi else "inxi lists nothing",
            "journal": "journal lacks a boot" if m.br.journal else "journal holds no entries",
        }
        unread = {"dmesg": m.br.dmesg_unparsed, "journal": m.br.journal_unparsed}  # lines that could not be read
        why |= {k: f"{k} holds {plural(len(v), 'line')} that could not be read" for k, v in unread.items() if v}
        logs = [why[log] for log in SUMMARY_LOGS if any(log in unseen(m, f) for f in lost)]
        since += f"; {plural(len(lost), 'bug-report finding')} of that run not compared, as this run's "
        since += series([logs[0], *(f"its {log}" for log in logs[1:])])
    lost_ = "".join(f"; inxi no longer lists {name}" for name in lost_drives(m))
    return f"Compared with the summary of {compare_day(m)}: {said or 'no finding calls for action now'}{since}{lost_}."


def compare_day(m: Model) -> str:
    """Return the --compare summary's capture day and generator as the report names them, and another machine's name."""
    data = STATE.compare or {}
    day, generator, machine = (sanitize(str(data.get(k, "?")), fact=True) for k in ("day", "generator", "machine"))
    named = f"{lit(clip(day, 20))} ({lit(clip(generator, 40))})"
    ours = m.facts.get("machine", UNKNOWN_MACHINE)
    stated = isinstance(data.get("machine"), str) and bool(machine.strip())  # a blank name names no machine
    if not stated or UNKNOWN_MACHINE in (machine, ours) or machine in (ours, mask(ours)):
        return named  # this machine's, or either run's inxi named none: it may be this one
    return f"{named} from another machine, {lit(clip(machine, 60))}"


def _story_summary(m: Model) -> list[Flowable]:
    """Return Section 1: key facts and the register of findings that call for action; the checklist is on the cover."""
    out: list[Flowable] = [HPara("sec-1"), HPara("sub-1.1"), *bullet_paragraphs(key_facts(m)), HPara("sub-1.2")]
    if acting := [f for f in m.findings if f.severity != "INFO"]:
        journal = any(f.count("journal") for f in acting)  # without journal evidence, Cur. and Prev. are left out
        face, change = (TD_FONT, TD_SIZE, TD_LEADING), changes(m)
        rows = [
            [f.fid, MarkLabel(f.severity, face, INK), *([change[f.fid]] if change else []), lit(f.title),
             f.first_line(), *(jcounts(m, f) if journal else ()), f"{{p:{f.anchor or 'card-' + f.fid}}}"]
            for f in acting
        ]  # fmt: skip
        head = ["ID", "Sev.", *(["Change"] if change else []), "Finding", "First line"]
        head += [*(["Cur.", "Prev."] if journal else []), "Page"]
        widths = [30, 38, *([44] if change else []), 284 - (44 if change else 0) + (0 if journal else 60), 60]
        widths += [*([30, 30] if journal else []), 40]
        first = 4 + bool(change)  # the counts and the page are right-aligned
        out += table(head, rows, widths, title="Findings that call for action", right=tuple(range(first, len(head))))
    else:
        out.append(para("No finding calls for action."))
    if STATE.compare is not None:
        out.append(para(compare_text(m)))
    if info := sum(1 for f in m.findings if f.severity == "INFO"):
        out.append(para(f"{{s:sec-A}} explains {plural(info, 'INFO finding')}."))
    return out


def cover_checklist(m: Model) -> list[Flowable]:
    """Return the cover's action checklist: tick box, action, the findings it answers, completion test, and page."""
    if not m.actions:
        return [para("The findings call for no action.")]
    rows = [
        [tick_box(), a.aid, a.title, id_ranges(a.findings), a.done_when, "", f"{{p:act-{a.aid}}}"] for a in m.actions
    ]
    head = ["", "ID", "Action", "Findings", "Done when", "Date / initials", "Page"]
    widths = [18, 30, 132, 76, 150, 66, 40]
    checklist = table(head, rows, widths, title="Action checklist", right=(6,))
    if isinstance(grid := checklist[0], Table):  # in the title cell, as tab-N is, the anchor goes where the table does
        grid._cellvalues[0][0].insert(0, Anchor("act-list", "Action checklist", 0))
    return checklist


def tick_box() -> Table:
    """Return an empty tick box for the action checklist."""
    return Table([[""]], colWidths=[9], rowHeights=[9], style=[("BOX", (0, 0), (-1, -1), FIRM, NAVY)])


INPUT_NAME_WIDTH = 172  # pt, the File column of the inputs table


def name_markup(name: str, width: float) -> str:
    """Return a file name as monospace markup for a cell: whole, or broken after a hyphen, dot, or underscore."""
    limit = max(8, int((width - CELL_PAD - 0.5) / (TD_MONO * MONO_ADVANCE)))
    lines, line = [], ""
    for piece in filter(None, re.findall(r"[^-._]*[-._]?", name)):  # each piece ends with the separator after it
        if line and len(line) + len(piece) > limit:
            lines.append(line)
            line = ""
        lines += [piece[k : k + limit] for k in range(0, len(piece) - limit, limit)]  # a piece longer than a line
        line += piece[max(0, (len(piece) - 1) // limit * limit) :]
    return "<br/>".join(mono_esc(re.sub(r"\s", NBSP, x), TD_MONO) for x in [*lines, line])  # every space keeps its cell


def run_start(log: JsonlLog) -> str:
    """Return the clause that dates a run's start as its log does, UTC offset included; "" for one without a stamp."""
    return f", started {log.started:%Y-%m-%d %H:%M:%S %z}" if log.started else ""


def inputs_table(m: Model) -> list[Flowable]:
    """Return the inputs table: sizes, line counts, content, and full SHA256 of each file."""
    vj = m.vj
    br_secs = ", ".join(SECTION_LABELS[n] for n in SECTION_TITLES.values() if n in m.br.sections)
    phases = ", ".join(p for p in ("static", "runtime") if any(i.phase == p for i in vj.items))
    captured = f"Captured {lit(capture_text(m))}; sections" if m.br.captured else "Sections"
    texts = [f"{captured} found: {br_secs}; {plural(len(m.br.packages), 'package')} listed"]
    vj_text = f"{plural(len(vj.records), 'record')}; ry-verify {lit(vj.meta('version'))}, profile "
    vj_text += f"{lit(vj.meta('profile'))}, mode {lit(vj.meta('mode'))}{run_start(vj)}; phases: {phases or 'none'}"
    texts.append(vj_text)
    if (ij := m.ij) is not None:
        ij_text = f"{plural(len(ij.records), 'record')}; ry-install {lit(ij.meta('version'))}, profile "
        ij_text += f"{lit(ij.meta('profile'))}, mode {lit(ij.meta('mode'))}{run_start(ij)}; {install_tally(ij)}"
        texts.append(ij_text)
    rows: list[list[object]] = []
    for (path, raw), text in zip(input_data(m), texts, strict=True):
        name = Paragraph(name_markup(file_name(path), INPUT_NAME_WIDTH), sty_td_mono)
        rows += [
            [name, f"{len(raw):,}", f"{len(text_lines(raw)):,}", text],
            [Paragraph("SHA256", sty_label), Paragraph(hashlib.sha256(raw).hexdigest(), sty_td_mono), "", ""],
        ]
    head = ["File", "Bytes", "Lines", "Content"]
    spans = [((1, r), (3, r)) for r in range(2, len(rows) + 1, 2)]  # each SHA256 row spans the columns past File
    widths = [INPUT_NAME_WIDTH, 46, 38, 256]
    return table(head, rows, widths, title="Input files, sizes, and SHA256", right=(1, 2), spans=spans)


# Appendix B.3: how the report reads its inputs; the last note is on the failure keywords, which the README lists.
METHOD = (
    (
        "The bug report splits at its separator lines; quotes outside the message tables keep line numbers; counts "
        "are of messages."
    ),
    (
        "The footer's report ID is a digest of the results, which the JSON summary states as report_id. Builds of the "
        "same inputs share it; the summary's report field gives the size and SHA256 of its own PDF."
    ),
    (
        f"The {len(RULES)} rules recognize message classes, reading a message's first {SCAN_LIMIT:,} characters; the "
        "first matching rule claims a line, and a rule for an event the lines that follow it, such as a GPU "
        "timeout's process and ring-reset lines; a systemd entry that gives a unit the result oom-kill counts as an "
        "out-of-memory kill as well."
    ),
    (
        "A dmesg line belongs to the subsystem its prefix or wording names, an indented line to the message above, but "
        "for a disk's partition line, which the kernel indents; a journal entry belongs to its process."
    ),
    (
        "Boot phases: the kernel until it starts init, the initrd until the root switch (systemd's line, else the stop "
        f"of the initrd's journald), userspace until the dmesg burst ends at its first {BOOT_PAUSE:g} s pause after "
        f"the last milestone, in a window of {BOOT_SPAN:g} s from the kernel start or from the latest start of init, "
        f"root mount, or root switch; a capture {BOOT_PAUSE:g} s or more after dmesg's last line counts as a pause "
        "there, unless a sleep stopped dmesg's clock. Without a pause, the burst is cut at the window's last line, and "
        "userspace lasts at least its span (≥)."
    ),
    (
        "ry-verify FAIL and GEN_FAIL records become MED findings and WARN records LOW ones, one per phase, section, "
        "and status; an ERR record ry-verify counts is a FAIL and a generator failure a GEN_FAIL; the "
        "hardware-mismatch warning is no finding."
    ),
    (
        "A ry-verify log that a pairing check in {s:sub-B.2} shows comes from another machine, installation, or boot "
        "makes one LOW finding in place of its records' own: none of them is a finding, lowers one, or is cited."
    ),
    (
        "A ry-verify run of this boot that was interrupted, or whose log has no footer or exit code, makes one LOW "
        "finding beside its records' own: its log says nothing of the checks past its last record. FAIL, GEN_FAIL, or "
        "WARN records that the run counted and its log lacks, as after a failed write, make one more: MED, or LOW for "
        "WARN alone."
    ),
    (
        f"The previous boot's last {SHUTDOWN_WINDOW} s of journal entries, after its clock last went back by more "
        "than a minute, also meet the shutdown-noise patterns when they hold a line only a stop sequence logs."
    ),
    (
        "A ry-verify OK record showing a mitigation lowers its finding to INFO, unless another record contradicts it "
        "or, for a USB device's finding, it and its sub-heading leave out a device the evidence comes from or an "
        "evidence line names none."
    ),
    (
        "Each kernel message logged once in both dmesg and the current journal before the first suspend or "
        "hibernation, and after the journal's clock last stepped, bounds the kernel start to one second, from above "
        "only when no journald ran as it printed; past a suspend whose start dmesg has lost, one does so where inxi "
        "lists s2idle as the only suspend mode, which leaves dmesg's clock running; the clock stepped where an entry "
        "is stamped more than a minute before the one above it, where a message's bounds lie further from those of the "
        f"messages since the step before than a slew ({SLEW:g} s) and the drift of dmesg's clock ({DRIFT * 1e6:g} ppm) "
        "explain, where an entry is stamped before the kernel start that the messages give, or where the previous "
        "boot's last entry is stamped up to an hour after it and every entry above the first message that bounds it "
        "from below past that hour. Where no message bounds the start from below, inxi's uptime gives it for the last "
        "two of these signs, for the very last only where the date line states no UTC offset. The estimate is the "
        f"middle of the window that the messages within {SLEW_FREE:g} s of the first share, ± half its width and that "
        "drift; there is none where inxi's uptime contradicts it, as after a step no message follows or where dmesg "
        "has lost a sleep that stopped its clock."
    ),
    (
        "A ry-verify or ry-install time is read on each clock that can have given it: the one at the capture, each one "
        "that shows in the journal before that clock's last step, up to its own step, and the previous boot's, where "
        "its last journal entry is stamped after the kernel start, or up to the last one before that clock was set "
        "back. It is read in the UTC offset that the bug report's "
        "date line states, and as logged too where the two lie up to an hour apart, as after a daylight saving change, "
        "unless inxi's uptime bears the kernel start out. The run is placed before or in the boot, and timed, only "
        "where its readings agree, those of its start with those of its end too; one whose end is stamped before its "
        "start gets no time, nor does one that started before the estimate by less than its ±. Neither does one whose "
        f"first stamp follows the capture's, for ry-verify by more than {VERIFY_LATE / 60:g} min, as a later boot can "
        "hold it; that ry-verify run counts as this boot's, and its check in {s:sub-B.2} stays open. Without an "
        "estimate, the capture time less inxi's uptime gives the kernel start to the minute. In either case, the "
        "previous boot's last journal entry and the captured boot's first bound it, save, beside an estimate, for a "
        "run logged in another UTC offset than the date line's. Where that line is not read, the kernel start and "
        "inxi's uptime date the capture, and a run stamped past that is not placed, as a clock set forward during the "
        "boot looks the same."
    ),
    (
        "Every HIGH, MED, and LOW finding is answered by an action on the checklist. A finding's meaning and advice "
        "come from the rule that claims its lines, or from the ry-verify or ry-install record it quotes; its commands "
        "from that rule's task, the evidence, a rerun, or those tools' logged hints. Nothing is looked up online."
    ),
    (
        "Repeated warnings group messages that match but for their numbers and hex values after the first word, which "
        "names the driver, device, or program, and a PID or 0x value in it."
    ),
    "Severity follows the observed impact on this host, not the log level.",
    (
        f"The {len(KEYWORDS)} failure keywords, which the README lists, match case-insensitively as whole words; a "
        "line a NOTE rule claims is not counted."
    ),
)
INSTALL_METHOD = (  # Appendix B.3's notes on a ry-install log, before the keyword note
    (
        "ry-install FAIL rows become MED findings and WARN rows LOW ones, one per row; without a run summary, the FAIL "
        "and WARN records, the hardware-mismatch warning aside, make one per status, as they do where a signal, a "
        "power loss, or a failed write cut the run summary. A DEFER row is LOW until the captured boot follows the "
        "install, INFO then; exit 4, a boot-critical verdict, or a DO NOT REBOOT record is HIGH."
    ),
    (
        "The WARN row of a restart or a regulatory domain that the next boot or login makes up for is rated like a "
        "DEFER row."
    ),
    (
        "A ry-install log of another machine or installation makes one LOW finding in place of all its others; one of "
        "another version or profile than a paired ry-verify log's, or that ended after that run started, makes one "
        "more, as does a run that was interrupted or whose log has no footer or exit code. A verdict that the exit or "
        "the rows contradict makes a LOW one, or a MED one where it hides a failure that no FAIL row shows."
    ),
)


def timeline_rows(m: Model) -> list[list[str]]:
    """Return the boot and capture timeline rows in time order.

    Times are local, a run's in the UTC offset that the date line states, else as logged.
    """
    points = m.captures
    events: list[tuple[tuple[int, float], list[str]]] = []
    if prev := [e for e in m.br.journal if e.boot == "previous"]:
        key = row_key(min(e.when for e in prev), before=True)  # whatever its clock read, it ended before this boot
        events.append((key, ["Previous boot, journal", journal_span(m.br, prev), "—"]))
    if m.kernel_start:
        when, half = m.kernel_start
        shown = f"{when + dt.timedelta(microseconds=5000):{m.br.day} %H:%M:%S.%f}"[:-4]  # rounded to hundredths
        events.append(((1, 0.0), ["Kernel start (estimate)", f"{shown} ±{secs(half)}", secs(0.0)]))
    events += [((1, t), [name, "—", secs(t)]) for name, t in m.milestones.items()]
    if m.vj.started:
        events.append(run_event(m, "ry-verify run", m.verify_at, (m.vj.started, m.vj.finished), timed=not m.foreign))
    if m.br.captured:
        t = points.get("bug report")
        since = f"≈{t:,.1f} s" if t is not None else "—"
        events.append((row_key(m.br.captured, t), ["Bug report captured", f"{m.br.captured:%Y-%m-%d %H:%M:%S}", since]))
    if m.ij and m.ij.started:
        events.append(run_event(m, "ry-install run", m.install_at, (m.ij.started, m.ij.finished)))
    return with_steps([row for _, row in sorted(events, key=lambda e: e[0])])


def row_key(when: dt.datetime, since: float | None = None, *, before: bool = False) -> tuple[int, float]:
    """Return a timeline row's sort key: before the boot by wall clock, in it by time, else past those by wall clock."""
    wall = (when - dt.datetime(1970, 1, 1)).total_seconds()  # counted without a zone, so the build host's plays no part
    return (0, wall) if before else (2, wall) if since is None else (1, since)


def run_event(
    m: Model, name: str, placed: Placed, run: tuple[dt.datetime, dt.datetime | None], *, timed: bool = True
) -> tuple[tuple[int, float], list[str]]:
    """Return a run's timeline row with its sort key: its wall-clock span, and its time in the boot where known."""
    first, last = wall_stamps(m.br, run[0])[-1], wall_stamps(m.br, run[1])[-1] if run[1] else None
    span, since, (group, at) = clock_span(first, last or first), "—", placed.key
    # as logged, and in another UTC offset than ry-verify's, whose offset the rows are sorted by
    if first == run[0].replace(tzinfo=None) and m.vj.started and run[0].utcoffset() != m.vj.started.utcoffset():
        span += f" {run[0]:%z}"
    if placed.start is None and group == 1:  # one that counts as the boot's follows its milestones
        at = max([at, *(t for name, t in m.milestones.items() if name in BOOT_MARKS)])
    elif timed and placed.start is not None and placed.start >= 0:
        since = f"≈{placed.start:,.1f} s"
        if last and placed.end is not None:
            since = f"≈{run_span(placed.start, placed.end)} s"
    return (group, at), [name if last else f"{name} starts", span, since]


def with_steps(rows: list[list[str]]) -> list[list[str]]:
    """Return timeline rows with a step: the time since the row above, where both are timed from the kernel start."""
    out: list[list[str]] = []
    last: list[float] = []
    estimated = False
    for row in rows:
        times = [float(x.replace(",", "")) for x in re.findall(r"[\d,]+\.\d+", row[2])]
        approx = row[2].startswith("≈")
        step = "—"
        if times and (before := [t for t in last if t <= times[0]]):
            gap = times[0] - max(before)
            step = f"≈+{gap:,.1f} s" if approx or estimated else f"+{secs(gap)}"
        last, estimated = times, approx
        out.append([*row, step])
    return out


def phase_lines(lines: Sequence[DmesgEntry], phases: Sequence[tuple[str, float, float]]) -> list[int]:
    """Return each boot phase's line count: from its start up to the next phase's, userspace's last line included."""
    return [sum(1 for e in lines if a <= e.t < b or (p == "Userspace" and e.t == b)) for p, a, b in phases]


def phase_head(name: str, a: float, b: float, width: float) -> tuple[str, float]:
    """Return a phase column's head and its width: width, or more where a time is too long for it, as 1,234,567.86 s."""
    start, end = f"{a:,.2f}–", prose(secs(b))
    need = max(stringWidth(x, TH_FONT, TH_SIZE) for x in (start, end)) + CELL_PAD + 1
    return (f"{name} {start}{end}", width) if need <= width else (f"{name} {start} {end}", need)  # a line for each time


def subsystem_table(m: Model) -> tuple[list[str], list[list[object]], list[float]]:
    """Return the dmesg subsystem table's head, rows, and column widths; a last row totals the counts."""
    phases, burst = boot_phases(m), boot_burst(m)
    owners, notes = evidence_owners(m, "dmesg"), note_lines(m.others)
    counted: list[tuple[str, list[int], tuple[float, float], str]] = []
    for name, lines in subsystem_lines(m.br).items():
        counts = [len(lines)]
        if burst is not None:
            during = sum(1 for e in lines if e.t <= burst)
            counts += [*phase_lines(lines, phases), during, len(lines) - during]
        keyword = sum(1 for e in lines if e.no not in notes and has_keyword(e.text))
        span = (min(e.t for e in lines), max(e.t for e in lines))
        counted.append((name, [*counts, keyword], span, matched_by(owners, lines)))
    n = len(phases)
    during_col = burst is not None and (not n or any(sum(c[1 : n + 1]) != c[n + 1] for _, c, _, _ in counted))
    if burst is not None and not during_col:  # every line of the burst falls into a phase
        for _, c, _, _ in counted:
            del c[n + 1]
    head, widths = ["Subsystem", "Lines"], [96.0, 36.0]
    if burst is not None:
        for phase in phases:
            title, width = phase_head(*phase, 54.0 if during_col else 58.0)
            head.append(title)
            widths.append(width)
        head += [*(["During boot"] if during_col else []), "After boot"]
        widths += [*([46.0] if during_col else []), 44.0]
    else:
        head += ["First", "Last"]
        widths += [56.0, 56.0]
    head += ["Keyword lines", "Matched by"]
    widths += [48.0, FW - sum(widths) - 48.0]

    def row(label: str, c: Sequence[int], span: tuple[float, float], ids: str) -> list[object]:
        """Return a row: the counts, then the first and last line when no chart shows them, the keyword lines, rules."""
        times = [secs(t) for t in span] if burst is None else []
        return [label, *(f"{v:,}" for v in c[:-1]), *times, f"{c[-1]:,}", ids]

    rows = [row(name, c, span, ids) for name, c, span, ids in counted]
    if counted:
        totals = [sum(c[i] for _, c, _, _ in counted) for i in range(len(counted[0][1]))]
        whole = (min(s[0] for _, _, s, _ in counted), max(s[1] for _, _, s, _ in counted))
        rows.append(row("**All subsystems**", totals, whole, ""))
    return head, rows, widths


def pause_rows(m: Model) -> list[list[object]]:
    """Return the longest pauses in dmesg during the boot's burst, in time order, with the lines around each."""
    if (burst := boot_burst(m)) is None:
        return []
    gaps = [(b.t - a.t, a, b) for a, b in neighbors(m.br, burst) if b.t - a.t >= PAUSE_MIN]
    longest = sorted(gaps, key=lambda g: (-g[0], g[1].t))[:PAUSES]
    return [
        [secs(gap_seconds(a.t, b.t)), secs_span(a.t, b.t), f"BR {a.no}: {clip(quote(a.text), PAUSE_QUOTE)}",
         f"BR {b.no}: {clip(quote(b.text), PAUSE_QUOTE)}"] for _, a, b in sorted(longest, key=lambda g: g[1].t)
    ]  # fmt: skip


def tick_note(counts: Sequence[int], what: str = "lines", across: str = "the axis") -> str:
    """Return a chart caption's sentence on its rows past tick_limit(), given what each row counts; "" for none."""
    if not counts or max(counts) <= (limit := tick_limit(counts)):
        return ""
    return f" In a row of more than {limit:,} {what}, the ticks fall on {limit:,} places across {across}."


def subsystems_caption(m: Model) -> str:
    """Return the subsystem chart's caption: what a row, its bar, and a tick are, and the dmesg lines left out."""
    axis = boot_axis(m)
    counts = {k: sum(1 for e in lines if axis and e.t < axis[0]) for k, lines in subsystem_lines(m.br).items()}
    drawn = [k for k, n in counts.items() if n]  # the rows draw_subsystems() draws
    text = "One tick per dmesg line; a bar spans each subsystem's first to last line; the number of lines drawn stands "
    text += f"beside its name; rows follow the first line{', Other last' if OTHER in drawn else ''}."
    text += tick_note([counts[k] for k in drawn])
    if outside := sum(1 for e in m.br.dmesg if axis and e.t >= axis[0]):
        text += f" The chart leaves out {plural(outside, 'later line')}; {section_ref('sub-6.1')} counts all."
    return text


def boot_caption(m: Model) -> str:
    """Return the boot chart's caption, naming what the chart shows and what it leaves to the timeline table."""
    if (axis := boot_axis(m)) is None:
        return ""
    xmax, drawn = axis
    parts = ["the boot phases"] if any(a < xmax for _, a, _ in boot_phases(m)) else []
    if any(v <= xmax for v in m.milestones.values()):
        parts.append("the milestones in dmesg")
    marks = f", with {' and '.join(parts)}" if parts else ""
    text = f"dmesg lines per {boot_bin(xmax):g} s, log scale{marks}." + burst_text(m, xmax)
    if drawn and m.kernel_start:
        text += f" Capture points use the kernel-start estimate (±{secs(m.kernel_start[1])})."
    text += captures_left(m, drawn)
    if outside := sum(1 for e in m.br.dmesg if e.t >= xmax):
        text += f" The chart leaves out {plural(outside, 'later dmesg line')}."
    return text


def burst_text(m: Model, xmax: float) -> str:
    """Return the boot caption's sentences on the burst and what lies past the chart."""
    end, cut = burst_end(m) or (0.0, False)
    text = ""
    if cut:  # no line follows a burst that dmesg's end cut, rather than its window
        where = f"in its {BOOT_SPAN:g} s window" if after_lines(m) else "before dmesg ends"
        text += f" No {BOOT_PAUSE:g} s pause ends the boot's burst {where}, so it is cut at {secs(end)}."
    if end > xmax:
        text += f" The chart shows the first {xmax:g} s of the burst"
        text += "." if cut else f", which ends at {secs(end)}."
    if m.quiet_gap:
        a, b = m.quiet_gap
        limit = "the root mount" if "Root mounted" in m.milestones else "the root switch"
        gap = f"{secs(gap_seconds(a, b))} ({secs_span(a, b)})"
        if quiet_span(m.quiet_gap, xmax):
            text += f" Shading: the longest pause before {limit}, {gap}{unread_dmesg(m)}."
        else:
            text += f" The longest pause before {limit} lasts {gap}{unread_dmesg(m)}."
    if late := [k for k, v in sorted(m.milestones.items(), key=lambda kv: kv[1]) if v > xmax]:
        one = len(late) == 1
        text += f" {'A later milestone' if one else 'Later milestones'}, {series(late)}, appear{'s' if one else ''} in "
        text += f"{section_ref('sub-5.2')}."
    return text


def captures_left(m: Model, drawn: dict[str, float]) -> str:
    """Return the boot caption's sentence on the captures it leaves to the timeline table, or "" when none."""
    known = [k for k, when in (("ry-verify starts", m.vj.started), ("bug report", m.br.captured)) if when]
    if not (left := [k for k in known if k not in drawn]):
        return ""
    timed = m.captures  # without a capture timed before the kernel start, and without a run untimed_run() names
    aside = untimed_run(m) if "ry-verify starts" in left else ""
    rest = [k for k in left if not (aside and k == "ry-verify starts")]
    early = m.kernel_start is not None and any(k not in timed for k in rest)
    late = any(k in timed for k in rest)
    if early and late:
        which = "captures the clock dates before this boot and later ones"
    elif early:
        which = f"{'a capture' if len(rest) == 1 else 'captures'} the clock dates before this boot"
    elif late and (drawn or aside):
        which = "a later capture" if len(rest) == 1 else "later captures"
    else:
        which = ("the capture" if len(rest) == 1 else "the captures") if rest else ""
    if aside:
        which = f"the ry-verify run, {aside}," + (f" and {which}" if which else "")
    verb = "appears" if len(left) == 1 else "appear"
    return f" {which[0].upper()}{which[1:]} {verb} in {section_ref('sub-5.2')}."


def untimed_run(m: Model) -> str:
    """Return why a ry-verify run gets no time beside a known kernel start, as the boot caption says it; or ""."""
    if not (m.kernel_start and m.vj.started):
        return ""
    if m.foreign:
        return "from another boot or machine"
    return f"which {m.verify_at.why} leaves untimed" if m.verify_at.start is None else ""


def _story_health(m: Model) -> list[Flowable]:
    """Return Section 4: the system health checks, then the lines each error class matched in each log."""
    rows = [[lit(check_), lit(result), lit(detail), lit(source)] for check_, result, detail, source in m.health]
    logs = (("dmesg", m.br.dmesg_unparsed), ("journal", m.br.journal_unparsed))
    unread = "".join(f"; {not_read(lines, log)}, so a {log} count can fall short" for log, lines in logs if lines)
    if m.br.dmesg and boot_unread(m):  # the dash in the dmesg column of a class only the boot's dmesg shows
        why = "dmesg states no reset reason that tells how the previous boot ended"
        if not holds_all(m.br):
            why = "dmesg no longer holds the boot in full, the one log of the previous reset and of machine checks the "
            why += "firmware does not report"
        unread = f"; {why}{unread}"
    lead = "Lines per error class and log; 0 means checked and clean, and a dash means not read, empty, or a log that "
    lead += f"can lack the class{unread}."
    return [
        CondPageBreak(SECTION_ROOM), HPara("sec-4"), HPara("sub-4.1"),
        *table(["Check", "Result", "Detail", "Source"], rows, [118, 160, 176, 58], title="System health checks"),
        HPara("sub-4.2"), para(lead, sty_lead),
        *table(["Error class", "dmesg", "Current boot", "Previous boot", "Finding"], error_class_rows(m),
               [212, 70, 80, 80, 70], title="Error classes by log", right=(1, 2, 3)),
    ]  # fmt: skip


def error_class_rows(m: Model) -> list[list[object]]:
    """Return one row per error class: the lines it matched in dmesg and in each journal boot, and its finding."""
    found, boots, lost = {f.key: f for f in m.findings}, journal_boots(m), boot_unread(m)
    rows: list[list[object]] = []
    for rule in (r for r in RULES if r.key in ERROR_RULES):
        f = found.get(rule.key)
        read = "dmesg" in rule.streams and m.br.dmesg and rule.key not in lost
        dmesg = f"{f.count('dmesg') if f else 0:,}" if read else "—"
        counts = {b: f.count("journal", b) if f else 0 for b in ("current", "previous")}
        journal = [  # a BOOT_ONLY class shows there only where the firmware reports a hardware error, at error level
            f"{n:,}" if b in boots and (n or rule.key not in BOOT_ONLY) else "—" for b, n in counts.items()
        ]
        rows.append([rule.title, dmesg, *journal, f.fid if f else "—"])
    return rows


INFO_WIDTHS = (34, 290, 116, 36, 36)  # pt, Appendix A's columns: ID, meaning, lines, two journal counts


def info_rows(m: Model) -> list[list[object]]:
    """Return one row per INFO finding: ID, message class with its meaning and notes, lines, journal counts."""
    rows: list[list[object]] = []
    room = INFO_WIDTHS[1] - CELL_PAD
    for f in m.findings:
        if f.severity != "INFO":
            continue
        notes = "".join(  # PlexC has no italic
            f'<br/><font name="Plex-It">{fit_markup(n, room, "Plex-It", INFO_SIZE)}</font>' for n in f.notes
        )
        text = [
            Paragraph(f"<b>{esc(f.title)}</b>", sty_td),
            Paragraph(fmt(f.explanation, sty_info_meaning) + notes, sty_info_meaning),
        ]
        rows.append([f.fid, text, f.lines(), *jcounts(m, f)])
    return rows


def lost_sleep(m: Model) -> bool:
    """Return whether dmesg can have lost a sleep that stopped its clock ahead of its first line."""
    first = m.br.dmesg[0]
    entry = SLEEP_LINE.match(with_login(first.text))
    opened = entry is None and any(s.stops and s.no == first.no for s in sleeps(m.br))
    return opened or m.clocks.lags  # by an exit without its entry, or by inxi's uptime


def no_boot(m: Model) -> str:
    """Return why the report shows no boot: no dmesg line, none the parser read, or a ring buffer that lost the boot."""
    if not m.br.dmesg:
        unread = m.br.dmesg_unparsed
        return not_read(unread, "dmesg", lead=True) if unread else "The bug report holds no dmesg line"
    after = "after the kernel start" + (", a sleep before it possibly not counted" if lost_sleep(m) else "")
    return f"dmesg no longer holds the boot: its first line comes {secs(m.br.dmesg[0].t)} {after}"


def _story_boot(m: Model) -> list[Flowable]:
    """Return Section 5: the boot chart and the boot's activity by subsystem, milestones and captures, pauses."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-5"), HPara("sub-5.1")]
    boot = svgfig(STATE.charts.get("boot"), "Boot chart", boot_caption(m))
    out += boot or [para(f"{no_boot(m)}; no chart is drawn.")]
    out += svgfig(STATE.charts.get("subsystems"), "Boot activity by subsystem", subsystems_caption(m))
    out.append(HPara("sub-5.2"))
    if boot_axis(m) is not None and not boot_phases(m):
        out.append(para("dmesg holds no milestone that bounds a boot phase."))
    head = ["Event", "Wall clock (local)", "Since kernel start", "Step"]
    out += table(head, timeline_rows(m), [160, 196, 82, 74], title="Boot and capture timeline", right=(2, 3))
    out.append(HPara("sub-5.3"))
    if pauses := pause_rows(m):
        head = ["Pause", "From – to", "Last line before", "First line after"]
        title = "Longest dmesg pauses during boot, in time order"
        out += table(head, pauses, [46, 76, 195, 195], title=title, mono=(2, 3), right=(0,))
    elif boot_axis(m):
        out.append(para(f"No pause in dmesg during the boot reaches {PAUSE_MIN:.2f} s{unread_dmesg(m)}."))
    else:
        out.append(para("Without the boot in dmesg, no pause is measured."))
    return out


def _story_findings(m: Model) -> list[Flowable]:
    """Return Section 2: cards for the bug-report findings that call for action, then the watch items and settings."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-2"), HPara("sub-2.1")]
    logged = [f for f in m.findings if f.severity != "INFO" and not f.key.startswith(("verify-", "install-"))]
    where = ""
    if m.foreign:
        where = f"; the finding on the ry-verify log is in {section_ref('sec-8')}"
    elif verify := [f for f in m.findings if f.key.startswith("verify-")]:  # one on the log opens Section 8
        ref = LOG_ANCHOR if any(f.anchor == LOG_ANCHOR for f in verify) else "sub-8.2"
        where = f"; the ry-verify {'finding is' if len(verify) == 1 else 'findings are'} in {section_ref(ref)}"
    if installs := [f for f in m.findings if f.key.startswith("install-") and f.severity != "INFO"]:
        where += f"; the ry-install {'finding is' if len(installs) == 1 else 'findings are'} in {section_ref('sec-9')}"
    if logged:
        out += [para(f"Bug-report findings, by severity and first line{where}.", sty_lead), *map(card, logged)]
    else:
        out.append(para(f"No bug-report finding calls for action{where}."))
    out.append(HPara("sub-2.2"))
    if not (shown := [f for f in m.others if f.severity in ("WATCH", "SETTING")]):
        return [*out, para("No watch item or setting appears in the logs.")]
    rows = [
        [f.severity, f.title, f.matches[0].text if f.matches else "", f.lines(),
         " ".join(x for x in (f.explanation, f.action if f.action != "None" else "", *map(lit, f.notes)) if x)]
        for f in shown
    ]  # fmt: skip
    head = ["Kind", "Item", "Evidence", "Lines", "Meaning"]
    return out + table(head, rows, [52, 100, 150, 70, 140], title="Watch items and settings in the logs", mono=(2,))


def _story_explained(m: Model) -> list[Flowable]:
    """Return Appendix A: the INFO findings, each with what it means."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-A")]
    if not (rows := info_rows(m)):
        return [*out, para("No finding is INFO.")]
    head = ["ID", "Message class and meaning", "Lines", "Cur.", "Prev."]
    return out + table(head, rows, INFO_WIDTHS, title="INFO findings and what they mean", right=(3, 4))


def failure_rows(m: Model) -> tuple[list[list[object]], dict[int, str], set[int]]:
    """Return the records counted as FAIL, GEN_FAIL, or WARN under a heading row per phase and section, in log order.

    With the rows come their headings, by row index, and the lines of the INFO records they show as hints.
    """
    groups: dict[tuple[str, str], list[VerifyItem]] = {}
    for i in m.vj.items:
        if i.counted in ("FAIL", "GEN_FAIL", "WARN"):
            groups.setdefault((i.phase, i.section), []).append(i)
    records = m.vj.hint_records
    under: dict[int, list[VerifyItem]] = {}  # the hints logged under each record, by the record's line
    for i in m.vj.items:
        if i.no in records:
            under.setdefault(records[i.no].no, []).append(i)
    rows: list[list[object]] = []
    heads: dict[int, str] = {}
    joined: set[int] = set()
    kinds = (("FAIL", "FAIL"), ("FAIL", "GEN_FAIL"), ("ERR", "FAIL"), ("WARN", "WARN"))  # (as logged, as counted)
    listed = list(groups.items())
    for (phase, section), items in listed[:VERIFY_SECTIONS]:
        logged = Counter((i.status, i.counted) for i in items)
        counts = ", ".join(
            f"{logged[k]:,} {k[0]}" + (f" counted as {k[1]}" if k[0] != k[1] else "") for k in kinds if logged[k]
        )
        heading = f"<b>{escape(section_title(section))}</b> · {phase} · {counts}"
        heads[len(rows)] = heading
        rows.append([[Anchor(verify_anchor(phase, section)), Paragraph(heading, sty_td)], "", ""])
        shown = record_rows(items)
        for g, t in shown[:VERIFY_RECORDS]:
            hints = under.get(g[0].no, [])[:ROW_HINTS] if len(g) == 1 else []  # template rows' hints stay in the notes
            joined |= {h.no for h in hints}
            text = " ".join([t, *(quote(h.text) for h in hints)])  # each hint opens with its arrow
            rows.append([f"VJ {cell_ranges([i.no for i in (*g, *hints)], RECORD_RUNS, 4)}", g[0].status, text])
        if rest := [i for g, _ in shown[VERIFY_RECORDS:] for i in g]:
            rows.append(["…", "", f"{plural(len(rest), 'more record')}: VJ {ranges([i.no for i in rest], LINE_RUNS)}"])
    if cut := listed[VERIFY_SECTIONS:]:  # their findings link to their sections' anchors: the row carries them
        marks = [Anchor(verify_anchor(phase, section)) for (phase, section), _ in cut]
        nos = [i.no for _, items in cut for i in items]
        more = f"{plural(len(cut), 'more section')}: VJ {ranges(nos, LINE_RUNS)}"
        rows.append([[*marks, Paragraph("…", sty_td)], "", more])
    return rows, heads, joined


def note_rows(infos: Sequence[VerifyItem]) -> list[tuple[list[VerifyItem], str]]:
    """Return INFO records as the notes table's rows, (records, text), section by section in log order."""
    sections: dict[tuple[str, str], list[VerifyItem]] = {}
    for i in infos:
        sections.setdefault((i.phase, i.section), []).append(i)
    return [row for items in sections.values() for row in record_rows(items)]


TEMPLATE_MIN = 3  # records of one section that share a status and one side of "subject: state" make one row
TEMPLATE_CLIP = 1200  # characters of a template row's differing parts: about 13 lines, so the row fits a page


def record_rows(items: Sequence[VerifyItem]) -> list[tuple[list[VerifyItem], str]]:
    """Return a section's records as rows: (records, text), one row per template, in order of each first record."""
    parts: list[tuple[VerifyItem, str, str]] = []  # each record, its subject, and its state ("" without ": ")
    for i in items:
        subject, _, state = quote(i.text).partition(": ")
        parts.append((i, subject, state))
    rows: dict[int, tuple[list[VerifyItem], str]] = {}
    taken: set[int] = set()
    for side in (2, 1):  # the shared state first, then the shared subject
        groups: dict[tuple[str, str], list[tuple[VerifyItem, str, str]]] = {}
        for p in parts:
            if p[0].no not in taken and p[2]:
                groups.setdefault((p[0].status, p[2] if side == 2 else p[1]), []).append(p)
        for (_, shared), group in groups.items():
            if len(group) >= TEMPLATE_MIN:
                # the side that varies: the subjects, or the states
                varied = clip(", ".join(g[1] if side == 2 else g[2] for g in group), TEMPLATE_CLIP)
                rows[group[0][0].no] = ([g[0] for g in group], f"{shared} ({len(group):,}): {varied}")
                taken |= {g[0].no for g in group}
    for p in parts:
        if p[0].no not in taken:
            rows[p[0].no] = ([p[0]], quote(p[0].text))
    return [rows[no] for no in sorted(rows)]


def verify_caption(m: Model) -> str:
    """Return the ry-verify chart's caption, naming the phases drawn and the preamble records and sections left out."""
    if not (phases := verify_phases(m)):
        return ""  # no figure to caption
    where = "static phase above, runtime below, on one scale" if len(phases) > 1 else f"{phases[0]} phase only"
    preamble = [i for i in m.vj.items if i.phase == "preamble"]
    before = Counter(i.counted for i in preamble)
    joined = failure_rows(m)[2]  # the INFO records Section 8.2 shows with their record, read once
    hints = sum(1 for i in preamble if i.no in joined)
    notes = "sub-8.2" if hints and hints == before["INFO"] else "sub-8.3"
    listed = {"FAIL": "sub-8.2", "GEN_FAIL": "sub-8.2", "WARN": "sub-8.2", "INFO": notes}  # OK records: no list
    refs = {s: f" ({section_ref(listed[s])})" if s in listed else "" for s in before}
    parts = [f"{before[s]:,} {s}{refs[s]}" for s in STATUS_ORDER if before[s]]
    left = [f"{series(parts)} from the preamble"] if parts else []
    if cut := len(m.verify_sections) - len(chart_sections(m)):  # the sections past VERIFY_SECTIONS
        left.append(f"{plural(cut, 'section')} with the fewest FAIL, GEN_FAIL, and WARN records")
    left_out = f" Not drawn: {'; '.join(left)}." if left else ""
    return f"Records per section and status, {where}.{left_out}"


def pairing_lead(m: Model) -> list[Flowable]:
    """Return the sentence that opens Section 8 for a foreign ry-verify log, under the heading the register links."""
    if not m.foreign:
        return []
    fid = next(f.fid for f in m.findings if f.key == PAIRING)
    text = (
        f"{fid}: this log comes from {series([reason.words for reason in m.foreign])}. Its records describe that boot "
        "or machine, so none makes or lowers a finding of the captured boot; {s:sub-B.2} lists the pairing checks."
    )
    return [para(text, sty_lead)]


def unfinished_lead(m: Model) -> list[Flowable]:
    """Return the sentences that open Section 8 for a run not finished or records lost, which the register links."""
    how = {
        UNFINISHED: f"{unfinished(m.vj)}; the log says nothing of the checks past its last record",
        UNLOGGED: f"the log lacks {unlogged(m.vj)}: those checks can have run, but ry-verify logs nothing after a "
        "failed write, as on a full disk",
    }
    return [para(f"{f.fid}: {how[f.key]}.", sty_lead) for f in m.findings if f.key in how]


def _story_verify(m: Model) -> list[Flowable]:
    """Return Section 8: ry-verify results by section, its failures and warnings with their hints, and its notes."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-8"), *pairing_lead(m), *unfinished_lead(m)]
    out.append(HPara("sub-8.1"))
    out += svgfig(STATE.charts.get("verify"), "ry-verify results by section", verify_caption(m)) or [
        para("The log holds no result records from a verification phase.")
    ]
    out.append(HPara("sub-8.2"))
    rows, heads, joined = failure_rows(m)
    if rows:
        if any(row[0] == "…" for row in rows):  # a section cut after VERIFY_RECORDS rows
            lead = f"A section lists its first {VERIFY_RECORDS} rows; a last row counts the records past them by line."
            out.append(para(lead, sty_lead))
        title = "ry-verify failures and warnings, by section"
        out += table(["Record", "Status", "Text"], rows, [50, 44, 418], title=title, mono=(2,), groups=heads)
    elif lost := unlogged(m.vj):
        out.append(para(f"The log holds no FAIL or WARN record, but it lacks {lost}."))
    else:
        out.append(para("No ry-verify check reported FAIL or WARN."))
    out.append(HPara("sub-8.3"))
    if not (infos := [i for i in m.vj.items if i.status == "INFO" and i.no not in joined]):
        hints = "Every INFO record is a hint, shown with its record in {s:sub-8.2}."
        return [*out, para(hints if joined else "ry-verify logged no INFO record.")]
    found = note_rows(infos)
    notes: list[list[object]] = [
        [f"VJ {cell_ranges([i.no for i in g], RECORD_RUNS, 4)}", lit(section_title(g[0].section)), t]
        for g, t in found[:NOTE_ROWS]
    ]
    if rest := [i for g, _ in found[NOTE_ROWS:] for i in g]:
        notes += [["…", "", f"{plural(len(rest), 'more INFO record')}: VJ {ranges([i.no for i in rest], LINE_RUNS)}"]]
        beside = " beside the hints above" if joined else ""
        lead = f"ry-verify logged {plural(len(infos), 'INFO record')}{beside}; the table lists the first "
        out.append(para(f"{lead}{NOTE_ROWS} rows.", sty_lead))
    return out + table(["Record", "Section", "Text"], notes, [50, 110, 352], title="ry-verify notes", mono=(2,))


def install_lead(m: Model, ij: InstallLog) -> list[Flowable]:
    """Return the sentences that open Section 9: the run, its result, and why rows or records make no finding, if so."""
    verdict_, exit_ = ij.status
    text = f"ry-install {lit(ij.meta('version'))}, profile {lit(ij.meta('profile'))}, mode {lit(ij.meta('mode'))}: "
    text += f"{lit(verdict_)} ({exit_}); {install_tally(ij)}; {install_when(m)}."
    if m.install_foreign:
        fid = next(f.fid for f in m.findings if f.key == INSTALL_PAIRING)
        text += f" {fid}: the log comes from {series([reason.words for reason in m.install_foreign])}, so none of its "
        text += "rows or records makes a finding; {s:sub-B.2} lists the checks."
    elif pair := next((f for f in m.findings if f.key == INSTALL_PAIR), None):
        reason = install_pair(m.vj, ij, first=m.install_first)[0][0]
        what = next((k for k in ("version", "profile") if reason.startswith(f"ry-install {k} ")), "")
        own = f"; ry-verify checks what its own {what} deploys" if what else ""  # the timing reason explains itself
        text += f" {pair.fid}: {lit(reason)}{own}."
    if odd := next((f for f in m.findings if f.key == INSTALL_CONFLICT), None):
        text += f" {odd.fid}: its run summary reads {lit(ij.matrix)}, which contradicts its {series(ij.conflicts)}."
    began, ended = (any(r.get("data") == mark for r in ij.records) for mark in (FILE_BEGAN, HOOK_ENDED))
    # an --install-file run logs its end unless a signal or power loss ended it, or a gate or the lock before its start
    stopped = ij.status[0] in ("interrupted", "unknown") or (install_cut(m) and not began)
    if ij.rows_cut and not m.install_foreign:
        text += f" The log lost {ij.rows_cut} to a failed write, as on a full disk: its FAIL and WARN records and the "
        text += "counts its footer states make the findings."
    elif ij.rows and any(f.anchor == "sub-9.2" for f in m.findings):  # a signal or a power loss cut its run summary
        text += " The log lacks a whole run summary: its FAIL and WARN records make the findings, not its rows."
    elif ij.header.get("mode") == "install-file" and not (ended or m.install_foreign or stopped):
        text += " The log lacks its INSTALL-FILE END marker, as after a failed write on a full disk: other records can "
        text += "be missing too."
    return [para(text, sty_lead)]


def install_rows(m: Model, ij: InstallLog) -> list[list[object]]:
    """Return the run summary's rows: line, result, check, evidence, and the finding a row makes, which it anchors."""
    owners = {f.matches[0].no: f.fid for f in m.findings if f.anchor.startswith("ryi-")}  # a row's own finding only
    rows: list[list[object]] = []
    for r in ij.rows:
        line: object = f"IJ {r.no}"
        if r.no in owners:
            line = [Anchor(f"ryi-{r.no}"), Paragraph(f"IJ {r.no}", sty_td)]
        rows.append([line, r.result, lit(quote(r.check)), quote(r.evidence), owners.get(r.no, "—")])
    return rows


def install_failure_rows(ij: InstallLog) -> tuple[list[list[object]], dict[int, str]]:
    """Return ry-install's FAIL, ERR, and WARN records under a heading row per section, as 8.2 lists ry-verify's.

    With the rows come their headings, by row index.
    """
    groups: dict[str, list[VerifyItem]] = {}
    for i in ij.items:
        if i.counted in ("FAIL", "GEN_FAIL", "WARN"):
            groups.setdefault(i.section, []).append(i)
    rows: list[list[object]] = []
    heads: dict[int, str] = {}
    listed = list(groups.items())
    for section, items in listed[:VERIFY_SECTIONS]:
        logged = Counter(i.status for i in items)
        counts = ", ".join(f"{logged[k]:,} {k}" for k in ("FAIL", "ERR", "WARN") if logged[k])
        heading = f"<b>{esc(section_title(section))}</b> · {counts}"  # esc(): a ry-install name may hold any character
        heads[len(rows)] = heading
        rows.append([Paragraph(heading, sty_td), "", ""])
        shown = record_rows(items)
        for g, t in shown[:VERIFY_RECORDS]:
            rows.append([f"IJ {cell_ranges([i.no for i in g], RECORD_RUNS, 4)}", g[0].status, t])
        if rest := [i for g, _ in shown[VERIFY_RECORDS:] for i in g]:
            rows.append(["…", "", f"{plural(len(rest), 'more record')}: IJ {ranges([i.no for i in rest], LINE_RUNS)}"])
    if cut := listed[VERIFY_SECTIONS:]:  # a Paragraph, not "…": whole sections were left out, no section's rows
        nos = [i.no for _, items in cut for i in items]
        rows.append([Paragraph("…", sty_td), "", f"{plural(len(cut), 'more section')}: IJ {ranges(nos, LINE_RUNS)}"])
    return rows, heads


def _story_install(m: Model) -> list[Flowable]:
    """Return Section 9: ry-install's run summary, failures and warnings, and manual steps; nothing without its log."""
    if (ij := m.ij) is None:
        return []
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-9"), *install_lead(m, ij), HPara("sub-9.1")]
    if rows := install_rows(m, ij):
        head = ["Line", "Result", "Check", "Evidence", "Finding"]
        out += table(head, rows, [50, 46, 150, 216, 50], title="ry-install run summary", mono=(3,))
    else:
        state, lacks = ij.status
        why = f"it has {lacks}" if state == "unknown" else "the run stopped early"
        why = "a failed write cut the log" if ij.rows_cut else why
        why = "an --install-file run prints none" if ij.header.get("mode") == "install-file" else why
        out.append(para(f"The log holds no run summary; {why}."))
    out.append(HPara("sub-9.2"))
    rows, heads = install_failure_rows(ij)
    if rows:
        for f in m.findings:  # one that cites the footer names the records the log lacks, which the table cannot show
            if f.anchor == "sub-9.2" and f.matches[-1].no == ij.footer_no:
                out.append(para(f"{f.fid}: {f.matches[-1].text}.", sty_lead))
        if any(row[0] == "…" for row in rows):  # a section cut after VERIFY_RECORDS rows, as in Section 8.2
            lead = f"A section lists its first {VERIFY_RECORDS} rows; a last row counts the records past them by line."
            out.append(para(lead, sty_lead))
        title = "ry-install failures and warnings, by section"
        out += table(["Record", "Status", "Text"], rows, [50, 44, 418], title=title, mono=(2,), groups=heads)
    elif lost := series([f"{n:,} {k}" for k, n in ij.counts.items() if n]):
        out.append(para(f"The log holds no FAIL, ERR, or WARN record, though the run counted {lost}."))
    else:
        out.append(para("ry-install logged no FAIL, ERR, or WARN record."))
    out.append(HPara("sub-9.3"))
    if steps := [[f"IJ {i.no}", quote(i.text.removeprefix(MANUAL_STEP))] for i in ij.manual_steps]:
        if m.install_order == "before":  # which can be the reboot that a step asks for
            out.append(para("ry-install logged these steps before the captured boot started.", sty_lead))
        return out + table(["Record", "Step"], steps, [50, 462], title="ry-install manual steps", mono=(1,))
    return [*out, para("The log lists no manual or recovery step.")]


def journal_caption(m: Model) -> str:
    """Return the journal timeline's caption: each panel's bar width and clock, and the tick rows a rule matches."""
    if not (boots := journal_boots(m)):
        return ""  # no figure to caption
    panels = {boot: journal_bars(*journal_times(m, boot)) for boot in boots}
    unit = journal_unit(m, "current")
    wall = "wall clock, which stepped during this boot" if kernel_step(m.br) and not m.clocks.lags else "wall clock"
    clock = {"current": f"{unit[1].lower()} since the kernel start" if unit else wall, "previous": "wall clock"}
    widths = " and per ".join(f"{width_text(w)} in the {boot} boot ({clock[boot]})" for boot, (_, w) in panels.items())
    peak = max(n for bars, _width in panels.values() for _x, n in bars)
    text = f"Journal entries per {widths}{', log scale' if peak >= JOURNAL_LOG else ''}"
    if not (rows := journal_timeline_rows(m)):
        return text + "."
    groups = (("finding", m.findings), ("message class", m.others))
    kinds = [k for k, found in groups if any(f.count("journal") for f in found)]
    counts = [len(marks) for row in rows for marks in row[1:]]  # the rows fig_journal() draws
    text += f"; below, a tick per second with a rule-matched entry, one row per {' or '.join(kinds)}."
    return text + tick_note(counts, "such seconds", "its span")  # tick_times() spreads a row on its own span


def after_caption(m: Model) -> str:
    """Return the after-boot chart's caption: what a tick and a row are, from when, in which unit, and the sleeps."""
    span, burst = after_span(m), burst_end(m)
    if span is None or burst is None:
        return ""  # no figure to caption
    end, cut = burst
    unit = time_unit(span[1] - span[0])[1].lower()
    if cut:
        since = f"after {secs(end)}, where the {BOOT_SPAN:g} s window cut the boot's burst"
    else:
        since = f"after the boot's burst ended at {secs(end)}"
    text = f"One tick per dmesg line {since}, one row per subsystem; {unit} since the kernel start"
    if slept := after_sleeps(m):
        kinds = Counter(s.kind for s in slept)
        named = series([f"a {kind}" if n == 1 else plural(n, kind) for kind, n in kinds.items()])
        text += f"; {'a dashed line marks' if len(slept) == 1 else 'dashed lines mark'} {named}"
        if stops := sum(s.stops for s in slept):  # s2idle leaves dmesg's clock running
            text += f", during {'' if stops == len(slept) else f'{stops:,} of '}which dmesg time stops"
    after = {e.no for e in after_lines(m)}
    counts = [sum(1 for e in group if e.no in after) for group in subsystem_lines(m.br).values()]
    return text + "." + tick_note([n for n in (len(slept), *counts) if n])  # the sleeps and rows fig_after() draws


def after_absent(m: Model) -> str:
    """Return why the after-boot chart is not drawn: dmesg has lost the boot, or no line follows its burst."""
    if boot_burst(m) is None:
        return "dmesg no longer holds the boot, so no line can be placed after it."
    return "No dmesg line follows the boot's burst."


def _story_dmesg(m: Model) -> list[Flowable]:
    """Return Section 6: the lines by subsystem and after the boot, the sources with failure keywords, and repeats."""
    if not m.br.dmesg:
        return [CondPageBreak(SECTION_ROOM), HPara("sec-6"), para(f"{no_boot(m)}.")]  # no dmesg line was read
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-6"), HPara("sub-6.1"), para(dmesg_lead(m), sty_lead)]
    head, rows, widths = subsystem_table(m)
    out += table(head, rows, widths, title="dmesg lines by subsystem", right=tuple(range(1, len(head) - 1)))
    out += svgfig(STATE.charts.get("after"), "dmesg after the boot", after_caption(m)) or [para(after_absent(m))]
    rows, lines, total = after_messages(m)
    if rows:
        if total < lines or total > REPEATS:  # else the subsystem table's After boot total says it all
            out.append(para(after_lead(lines, total), sty_lead))
        head = ["Message", "Lines", "First", "Last", "Matched by"]
        out += table(head, rows, [272, 40, 56, 56, 88], title="dmesg messages after the boot", mono=(0,),
                     right=(1, 2, 3))  # fmt: skip
    out.append(HPara("sub-6.2"))
    rows, total = source_rows(m)
    if rows:
        if total > SOURCES:
            lead = f"Failure keywords appear in dmesg lines from {total:,} sources; the table lists {SOURCES}, those "
            out.append(para(f"{lead}of findings that call for action first and explained ones last.", sty_lead))
        head = ["Source", "Subsystem", "Keyword lines", "Lines", "First", "Last", "Matched by"]
        out += table(head, rows, [138, 88, 60, 36, 58, 58, 74], title="dmesg sources with failure keywords",
                     mono=(0,), right=(2, 3, 4, 5))  # fmt: skip
    else:
        out.append(para(f"No dmesg source logs a failure keyword, boilerplate aside{unread_dmesg(m)}."))
    return [*out, HPara("sub-6.3"), *dmesg_repeat_story(m)]


def dmesg_repeat_story(m: Model) -> list[Flowable]:
    """Return Section 6.3's body: the repeats table, or a sentence when none repeats or 6.1's table lists them all."""
    rows, total = dmesg_repeats(m)
    if not rows:
        return [para(f"No dmesg line with a failure keyword repeats, boilerplate aside{unread_dmesg(m)}.")]
    noun = "dmesg message with a failure keyword"
    lead = repeats_lead(total, noun, noun.replace("message", "messages"))
    if repeats_after_boot(m):
        them = "it" if total == 1 else "them"
        lead = f"{lead[:-1]}; every line comes after the boot, so the after-boot table in {{s:sub-6.1}} lists {them}."
        return [para(lead)]
    head = ["Message", "Lines", "First", "Last", "Matched by"]
    return [para(lead, sty_lead), *table(head, rows, [272, 40, 56, 56, 88], title="Repeated dmesg warnings",
                                         mono=(0,), right=(1, 2, 3))]  # fmt: skip


def _story_journal(m: Model) -> list[Flowable]:
    """Return Section 7: the overview, timeline, processes, repeated messages, boot comparison, unit failures."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-7")]
    if rows := journal_overview_rows(m):
        head = ["Boot", "Span (local)", "Entries", "Processes", "Rule matches", "Keyword entries", "Unit failures"]
        overview = table(head, rows, [52, 154, 82, 52, 56, 60, 56], title="Journal overview", right=(2, 3, 4, 5, 6))
    else:
        overview = []
    if not m.br.journal:
        return [*out, para(f"{no_journal(m, lead=True)}."), *overview]
    out += [HPara("sub-7.1"), *overview, HPara("sub-7.2")]
    out += [*svgfig(STATE.charts.get("journal"), "Journal timeline", journal_caption(m)), HPara("sub-7.3")]
    head = ["Process", "Current", "Previous", "Keyword entries", "Matched by"]
    out += table(head, process_rows(m), [150, 50, 50, 62, 200], title="Journal entries by process", right=(1, 2, 3),
                 mono=(0,))  # fmt: skip
    out.append(HPara("sub-7.4"))
    boots = journal_boots(m)
    where, lost = "in either boot" if len(boots) > 1 else f"in the {boots[0]} boot", unread_clause(m, boots)
    rows, total = journal_repeats(m)
    if rows:
        out.append(para(f"{repeats_lead(total, 'journal message', 'journal messages')[:-1]}{lost}.", sty_lead))
        head = ["Message", "Current", "Previous", "Matched by"]
        out += table(head, rows, [318, 50, 50, 94], title="Repeated journal warnings", mono=(0,), right=(1, 2))
    else:
        out.append(para(f"No journal entry repeats {where}{lost}."))
    out += [HPara("sub-7.5"), *journal_comparison(m), HPara("sub-7.6")]
    if not (rows := unit_failure_rows(m)):
        return [*out, para(f"systemd logged no unit failure {where}{lost}.")]
    if (total := len(unit_failures(m) or [])) > UNIT_ROWS:
        out.append(
            para(f"systemd logged {plural(total, 'unit failure')}; the table lists the first {UNIT_ROWS}.", sty_lead)
        )
    head = ["Unit", "Manager", "Boot", "Result", "Line", "Finding"]
    return out + table(head, rows, [196, 52, 54, 86, 58, 66], title="Unit failures systemd logged", mono=(0,))


def journal_comparison(m: Model) -> list[Flowable]:
    """Return the boot comparison: the messages new in the current boot, or why there is nothing to compare."""
    if (new := new_messages(m)) is None:
        lost = unread_clause(m, unread_boots(m))  # of the other boot, when it holds lines but none the parser read
        only = f"Only the {journal_boots(m)[0]} boot has journal entries{' the parser could read' if lost else ''}"
        return [para(f"{only}, so there is no other boot to compare it with{lost}.")]
    rows, total = new
    if not rows:
        lead = "Numbers and hex values aside, every message of the current boot also appears in the previous one"
        return [para(f"{lead}{unread_clause(m, ['current'])}.")]
    most = f"; the table lists the {REPEATS} most frequent" if total > REPEATS else ""
    verb = "does" if total == 1 else "do"
    lead = f"Numbers and hex values aside, {plural(total, 'message')} of the current boot {verb} not appear in the "
    lead += f"previous one{most}{unread_clause(m, journal_boots(m))}."
    return [
        para(lead, sty_lead), *table(["Message", "Entries", "First", "Matched by"], rows, [318, 50, 50, 94],
                                     title="Journal messages new in the current boot", mono=(0,), right=(1,)),
    ]  # fmt: skip


def dmesg_lead(m: Model) -> str:
    """Return the sentence above the dmesg subsystem table: lines, span, and how many a rule (a NOTE rule) matches."""
    d = m.br.dmesg
    first, last = min(e.t for e in d), max(e.t for e in d)
    span = secs(first) if secs(first) == secs(last) else secs_span(first, last)
    held = {e.no for e in d}  # not the unread lines, whose text a rule can match too
    found = [f for f in [*m.findings, *m.others] for mt in f.matches if mt.stream == "dmesg" and mt.no in held]
    matched = len(found)
    rules = f"{matched:,} {'matches' if matched == 1 else 'match'} a rule" if matched else "none matches a rule"
    if notes := sum(1 for f in found if f.severity == "NOTE"):  # no table totals NOTE lines
        share = ("both" if matched == 2 else "all") if notes == matched else f"{notes:,}"
        rules += ", a NOTE rule" if matched == 1 else f", {share} of them a NOTE rule"
    span += " since the kernel start"
    stopped = {"deep sleep" if s.kind == "suspend" else s.kind for s in sleeps(m.br) if s.stops}
    if known := sorted(filter(None, stopped)):
        span += f", {series(known)} not counted"  # as they stop dmesg's clock
    elif lost_sleep(m):
        span += ", a sleep before them possibly not counted"
    return f"The bug report holds {plural(len(d), 'dmesg line')}, {span}; {rules}{unread_dmesg(m)}."


def journal_overview_rows(m: Model) -> list[list[object]]:
    """Return one row per boot with journal content, none when neither boot has any."""
    owners = evidence_owners(m, "journal")
    rows: list[list[object]] = []
    for boot in ("current", "previous"):
        entries = [e for e in m.br.journal if e.boot == boot]
        unread = unread_lines(m, boot)
        if not entries and not unread:
            continue
        size = f"{len(entries):,}" if entries else ""  # never 0 for a boot of which no line could be read
        if unread:
            size += f"{'; ' if size else ''}{plural(unread, 'line')} unread"
        counts = (
            len({e.ident for e in entries}),
            sum(1 for e in entries if e.no in owners),  # an OOM_RESULT entry is evidence for two rules
            m.keyword_entries.get(boot, 0),
            sum(1 for e in entries if e.process == "systemd" and UNIT_RESULT.match(e.text)),
        )
        span = journal_span(m.br, entries) if entries else "—"
        rows.append([boot.capitalize(), span, size, *(f"{n:,}" if entries else "—" for n in counts)])
    return rows


TEMPLATE_VALUE = re.compile(r"\b(?:0x[0-9a-fA-F]+|[0-9a-fA-F]*\d[0-9a-fA-F]*|[0-9a-fA-F]{8,})\b|\d+")  # numbers
TEMPLATE_TOKEN = re.compile(f"({PLACEHOLDER.pattern})|{TEMPLATE_VALUE.pattern}")  # a placeholder stays, a number not
# The values in a message's first word, which names a driver, device, or program: an address and a closing PID, as in
# "QQuickView(0x55ef61d58bd0)" and "GameThread[4000]:".
TEMPLATE_HEAD = re.compile(r"\b0x[0-9a-fA-F]+|(?<=\[)\d+(?=\]:$)")
REPEATS = 10  # rows of a repeats or new-message table (most frequent first) and the after-boot table (earliest first)


def message_template(text: str) -> str:
    """Return a message as quoted with numbers and hex values as #, in a first word with a letter TEMPLATE_HEAD's."""
    if (known := STATE.templates.get(text)) is not None:
        return known
    quoted = quote(text)
    head, sep, rest = quoted.partition(" ")
    if not (sep and re.search(r"[A-Za-z]", head)):
        head, sep, rest = "", "", quoted
    rest = TEMPLATE_TOKEN.sub(lambda t: t[1] or "#", rest)
    STATE.templates[text] = TEMPLATE_HEAD.sub("#", head) + sep + re.sub(r"#{2,}", "#", rest)  # CPU#3 reads CPU#
    return STATE.templates[text]


def shown_message(text: str, count: int) -> str:
    """Return how a messages table shows a group: one message quoted as logged, repeats as their template."""
    return message_template(text) if count > 1 else quote(text)


def repeated_groups(m: Model) -> list[list[DmesgEntry]]:
    """Return the dmesg messages with a failure keyword logged more than once, the most frequent first."""
    notes = note_lines(m.others)
    groups: dict[str, list[DmesgEntry]] = {}
    for e in m.br.dmesg:
        if e.no not in notes and has_keyword(e.text):
            groups.setdefault(message_template(e.text), []).append(e)
    return sorted((g for g in groups.values() if len(g) > 1), key=lambda g: (-len(g), g[0].no))


def repeats_after_boot(m: Model) -> bool:
    """Return whether every repeated dmesg message falls wholly after the boot and the after-boot table lists it."""
    after = {e.no for e in after_lines(m)}
    templates = {message_template(g[0].text) for g in after_groups(m)[:REPEATS]}
    repeated = repeated_groups(m)
    return bool(repeated) and all(
        all(e.no in after for e in g) and message_template(g[0].text) in templates for g in repeated
    )


def dmesg_repeats(m: Model) -> tuple[list[list[object]], int]:
    """Return the most frequent dmesg messages with a failure keyword logged more than once, and how many repeat."""
    owners = evidence_owners(m, "dmesg")
    repeated = repeated_groups(m)
    rows: list[list[object]] = []
    for lines in repeated[:REPEATS]:
        span = [secs(min(e.t for e in lines)), secs(max(e.t for e in lines))]
        rows.append([message_template(lines[0].text), f"{len(lines):,}", *span, matched_by(owners, lines)])
    return rows, len(repeated)


def after_messages(m: Model) -> tuple[list[list[object]], int, int]:
    """Return the first messages after the boot's burst, the lines after it, and how many messages they hold."""
    owners = evidence_owners(m, "dmesg")
    groups = after_groups(m)
    rows: list[list[object]] = []
    for group in groups[:REPEATS]:
        span = [secs(group[0].t), secs(group[-1].t)]
        rows.append([shown_message(group[0].text, len(group)), f"{len(group):,}", *span, matched_by(owners, group)])
    return rows, sum(len(g) for g in groups), len(groups)


def after_groups(m: Model) -> list[list[DmesgEntry]]:
    """Return the dmesg lines after the boot's burst grouped as messages, in order of each message's first line."""
    groups: dict[str, list[DmesgEntry]] = {}
    for e in sorted(after_lines(m), key=lambda e: (e.t, e.no)):
        groups.setdefault(message_template(e.text), []).append(e)
    return list(groups.values())


def after_lead(lines: int, total: int) -> str:
    """Return the sentence above the after-boot messages: the lines, their messages, and what the table lists."""
    held = f": {plural(total, 'message')}, numbers and hex values aside" if total < lines else ""
    most = f"; the table lists the {REPEATS} that come first" if total > REPEATS else ""
    return f"The boot's burst is followed by {plural(lines, 'dmesg line')}{held}{most}."


SOURCE_MAX = 40  # characters of a dmesg prefix that can name its source; a longer one is message text
SOURCES = 10  # sources the source table lists: by tier (source_rows()), then the most keyword lines first
SOURCE_WORDING = (
    (re.compile(f"^(?:{OOM_KILL})"), "OOM killer"),
    (re.compile(f"^{MACHINE_CHECK}"), "machine check"),
    (re.compile(rf"(?:I/O|{BLOCK_ERRORS}) error,? (?:on )?{DEV} ([\w-]+)"), "block {}"),  # by the device it names
    (re.compile(rf"^[\w ]+ error, {DEV} ([\w-]+), sector "), "block {}"),  # other blk_errors[] names, as DMESG_WORDING
    (re.compile(r"^([\w-]+):? (?:error|warning|info|notice|critical) \(device ([\w-]+)(?::? state [A-Z]+)?\)"),
     "{} ({})"),  # BTRFS, also with its state letters (": state" before 6.9) and as "BTRFS: error … in"; ext4
    (re.compile(r"^\[drm:\S+ \[(\w+)\]\]"), "{} [drm]"),  # [drm:amdgpu_job_timedout [amdgpu]]
)  # fmt: skip


def dmesg_source(text: str) -> str:
    """Return what a dmesg line names as its source."""
    said = with_login(text)
    if SPLAT_LINE.match(said):
        return "kernel splat"
    for pattern, name in SOURCE_WORDING:
        if hit := pattern.search(said):
            return as_logged(name.format(*hit.groups()))
    head, sep, _ = text.partition(": ")
    head = re.sub(r"\[\d+\]$", "", head.strip()).removesuffix(" (bug)")  # the program, not its PID
    if sep and 0 < len(head) <= SOURCE_MAX and head.count(" ") <= 2:
        return head
    return clip(sanitize(text.split(" ", 1)[0]), SOURCE_MAX)  # masked before the cut, which could split an identifier


def source_rows(m: Model) -> tuple[list[list[object]], int]:
    """Return the dmesg sources with failure-keyword lines, in table order, and how many there are."""
    notes = note_lines(m.others)
    owners = evidence_owners(m, "dmesg")
    subsystems = {e.no: name for name, lines in subsystem_lines(m.br).items() for e in lines}
    groups: dict[str, list[DmesgEntry]] = {}
    source = ""
    for e in m.br.dmesg:
        if not (continues(e.text) and source):
            source = dmesg_source(e.text.strip())
        groups.setdefault(source, []).append(e)
    keyword = {s: [e for e in lines if e.no not in notes and has_keyword(e.text)] for s, lines in groups.items()}

    def rank(s: str) -> tuple[int, int, int]:
        """Return a source's sort key: its tier, then the most keyword lines, then its first line."""
        ids = [i for e in keyword[s] for i in owners.get(e.no, [])]
        if any(i[:2] in ("H-", "M-", "L-") for i in ids):
            tier = 0  # a finding that calls for action
        elif any(not owners.get(e.no) for e in keyword[s]):
            tier = 1  # a keyword line no rule explains
        else:
            tier = 2  # explained, watched, or set
        return tier, -len(keyword[s]), groups[s][0].no

    flagged = sorted((s for s in groups if keyword[s]), key=rank)
    rows: list[list[object]] = []
    for s in flagged[:SOURCES]:
        lines = groups[s]
        span = [secs(min(e.t for e in lines)), secs(max(e.t for e in lines))]
        subsystem_ = subsystems.get(lines[0].no, OTHER)
        rows.append([quote(s), subsystem_, f"{len(keyword[s]):,}", f"{len(lines):,}", *span, matched_by(owners, lines)])
    return rows, len(flagged)


def new_messages(m: Model) -> tuple[list[list[object]], int] | None:
    """Return the current boot's journal messages the previous boot never logged, and how many there are."""
    previous = {(e.ident, message_template(e.text)) for e in m.br.journal if e.boot == "previous"}
    current = [e for e in m.br.journal if e.boot == "current"]
    if not previous or not current:
        return None
    owners = evidence_owners(m, "journal")
    groups: dict[tuple[str, str], list[JournalEntry]] = {}
    for e in current:
        if (key := (e.ident, message_template(e.text))) not in previous:
            groups.setdefault(key, []).append(e)
    ranked = sorted(groups.values(), key=lambda g: (-len(g), g[0].no))
    rows: list[list[object]] = []
    for entries in ranked[:REPEATS]:
        message = f"{quote(entries[0].ident)}: {shown_message(entries[0].text, len(entries))}"
        rows.append([message, f"{len(entries):,}", entries[0].stamp, matched_by(owners, entries)])
    return rows, len(ranked)


def journal_repeats(m: Model) -> tuple[list[list[object]], int]:
    """Return the most frequent journal messages logged more than once over both boots, and how many repeat."""
    owners = evidence_owners(m, "journal")
    groups: dict[tuple[str, str], list[JournalEntry]] = {}
    for e in m.br.journal:
        groups.setdefault((e.ident, message_template(e.text)), []).append(e)
    repeated = sorted((g for g in groups.values() if len(g) > 1), key=lambda g: (-len(g), g[0].no))
    rows: list[list[object]] = []
    for entries in repeated[:REPEATS]:
        cur = sum(1 for e in entries if e.boot == "current")
        message = f"{quote(entries[0].ident)}: {message_template(entries[0].text)}"
        rows.append([message, *boot_counts(m, cur, len(entries) - cur), matched_by(owners, entries)])
    return rows, len(repeated)


def repeats_lead(total: int, noun: str, nouns: str) -> str:
    """Return the sentence above a repeats table: how many messages repeat, and whether the table lists them all."""
    most = f"; the table lists the {REPEATS} most frequent" if total > REPEATS else ""
    return f"Numbers and hex values aside, {plural(total, noun, nouns)} {'repeats' if total == 1 else 'repeat'}{most}."


def evidence_owners(m: Model, stream: str) -> dict[int, list[str]]:
    """Return, per line of a stream, the IDs of the findings it is evidence for, then the kinds of the other rules."""
    owners: dict[int, list[str]] = {}
    for f in [*m.findings, *m.others]:
        for mt in f.matches:
            if mt.stream == stream:
                owners.setdefault(mt.no, []).append(f.fid or f.severity)
    return owners


def id_list(ids: Iterable[str]) -> str:
    """Return finding IDs and rule kinds once each, in ID order, as a Matched by cell; a dash for none."""
    return ", ".join(sorted(dict.fromkeys(ids), key=id_order)) or "—"


def matched_by(owners: Mapping[int, list[str]], lines: Iterable[DmesgEntry | JournalEntry]) -> str:
    """Return the Matched by cell of a group of lines: the IDs and kinds evidence_owners() gives their lines."""
    return id_list(i for e in lines for i in owners.get(e.no, []))


def process_rows(m: Model) -> list[list[object]]:
    """Return the journal processes with their entries per boot, entries with failure keywords, and matching rules."""
    owners = evidence_owners(m, "journal")
    notes = note_lines(m.others)
    by_process: dict[str, list[str]] = {}
    keyword: Counter[str] = Counter()
    for e in m.br.journal:
        by_process.setdefault(e.ident, []).extend(owners.get(e.no, []))
        keyword[e.ident] += e.no not in notes and has_keyword(e.text)
    procs = journal_processes(m.br)
    rows: list[list[object]] = []
    for name, cur, prev in procs[:PROCESS_ROWS]:
        ids = id_list(by_process.get(name, []))
        rows.append([quote(name) or "—", *boot_counts(m, cur, prev), f"{keyword[name]:,}", ids])  # a dash for no name
    if rest := procs[PROCESS_ROWS:]:
        cur, prev = sum(r[1] for r in rest), sum(r[2] for r in rest)
        label = Paragraph(escape(plural(len(rest), "more process", "more processes")), sty_td)
        hits = sum(keyword[name] for name, _, _ in rest)
        ids = id_list(i for name, _, _ in rest for i in by_process.get(name, []))
        rows.append([label, *boot_counts(m, cur, prev), f"{hits:,}", ids])
    return rows


def unit_failure_rows(m: Model) -> list[list[object]]:
    """Return a row per unit failure systemd logged, the first UNIT_ROWS, then one that counts the rest by line."""
    owners = evidence_owners(m, "journal")
    hits = [(e, hit) for e in m.br.journal if e.process == "systemd" and (hit := UNIT_RESULT.match(e.text))]
    rows: list[list[object]] = []
    for e, hit in hits[:UNIT_ROWS]:
        owner = id_list(owners.get(e.no, []))
        manager = "user" if e.pid and e.pid != "1" else "system"  # as failed_units() reads a missing PID
        rows.append([quote(hit.group(1)), manager, e.boot, lit(quote(hit.group(2))), f"BR {e.no}", owner])
    if rest := hits[UNIT_ROWS:]:
        nos = [e.no for e, _ in rest]
        rows.append([f"{plural(len(rest), 'more unit failure')}: BR {ranges(nos, LINE_RUNS)}", "", "", "", "", ""])
    return rows


RANGES_CLIP = 36  # characters of the BR or VJ line ranges a cross-check cites: two lines of its Result column


def exit_check(vj: VerifyLog) -> list[list[str]]:
    """Return the check of a finished run's exit code against its counts: 1 with a FAIL or GEN_FAIL, else 0."""
    code = vj.footer.get("exit_code")
    if code is None or code == VERIFY_PREFLIGHT or vj.interrupted:
        return []
    totals = vj.totals
    failed = totals["fail"] + totals["gen_fail"]
    odd = f"differs: exit {code} with {failed:,} counted" if failed else f"differs: exit {code} without one"
    result = "match" if code == (1 if failed else 0) else odd
    return [["ry-verify's exit code fits its counts (1 with a FAIL or GEN_FAIL, else 0)", result]]


def read_check(name: str, unparsed: Sequence[int]) -> list[str]:
    """Return the check that the parser read every line of a log section: match, or its unread lines by number."""
    read = f"differs: {len(unparsed):,}{NBSP}unread (BR {clip(ranges(unparsed), RANGES_CLIP)})" if unparsed else "match"
    return [name, read]


def cross_checks(m: Model) -> list[list[str]]:
    """Return checks of the parse against the inputs: their totals, the logs' pairing, log lines read, kernel times."""
    out = []
    for phase in ("static", "runtime"):
        if (res := m.vj.phase_results.get(phase)) is None:
            continue
        sections = [s[2] for s in m.verify_sections if s[0] == phase]
        found = {k: sum(s[k] for s in sections) for k in ("OK", "FAIL", "WARN", "GEN_FAIL")}
        stated = {k: res.get(k.lower(), 0) for k in found}
        keys = [k for k in found if k != "GEN_FAIL" or found[k] or stated[k]]  # GEN_FAIL where either side has one
        said, gave = (", ".join(f"{d[k]:,}{NBSP}{k}" for k in keys) for d in (stated, found))
        result = "match" if found == stated else f"differs: records give {gave}"
        out.append([f"ry-verify {phase} records match its VERIFY_RESULT ({said})", result])
    if m.vj.combined and m.vj.footer:
        same = all(m.vj.combined.get(k.lower(), 0) == m.vj.footer.get(f, 0) for k, f in FOOTER_FIELDS.items())
        out.append(
            ["ry-verify combined totals match the footer (OK, FAIL, WARN, GEN_FAIL)", "match" if same else "differs"]
        )
    if m.vj.footer_counts_all:  # every record, the preamble's too, against the counts the footer states
        found = Counter(i.counted for i in m.vj.items)
        stated = {k: m.vj.footer.get(f, 0) for k, f in FOOTER_FIELDS.items()}
        keys = [k for k in stated if k != "GEN_FAIL" or found[k] or stated[k]]
        said, gave = (", ".join(f"{d[k]:,}{NBSP}{k}" for k in keys) for d in (stated, found))
        result = "match" if all(found[k] == stated[k] for k in stated) else f"differs: records give {gave}"
        out.append([f"ry-verify records match its footer ({said})", result])
    out += exit_check(m.vj) + tested_check(m.vj, "ry-verify", "VJ") + pairing_checks(m) + install_checks(m)
    out.append(read_check("dmesg lines read as messages or continuations", m.br.dmesg_unparsed))
    out.append(read_check("Journal lines read as entries, continuations, or markers", m.br.journal_unparsed))
    if pairs := pairable(m.br):
        stepped = kernel_step(m.br)
        left = sum(no < stepped for no, _ in pairs)  # stamped before the clock's last step
        kept = len(pairs) - left
        label = f"dmesg and journal times of {plural(kept or left, 'kernel message')} agree on the kernel start"
        if kept and left:
            label += f", {plural(left, 'earlier one')} left out for a clock step"
        agree = "match" if m.kernel_start else "open: no pair bounds it from below"  # kernel_step() keeps what agrees
        why = "a clock step or a sleep that dmesg has lost" if m.clocks.lags else "a clock step"
        out.append([label, agree if kept else f"open: all left out for {why}"])
    missing = [SECTION_LABELS[name] for name in SECTION_TITLES.values() if name not in m.br.sections]
    wrong = [f"no {', '.join(missing)}"] if missing else []
    for name in dict.fromkeys(kind for kind, _ in m.br.repeats):  # one clause a section, its lines clipped
        nos, label = [n for again, n in m.br.repeats if again == name], SECTION_LABELS[name]
        what = f"another {label} section" if len(nos) == 1 else f"{len(nos):,} more {label} sections"
        wrong.append(f"{what} at BR {clip(ranges(nos), RANGES_CLIP)}, not read")
    held = f"differs: {'; '.join(wrong)}" if wrong else "match"
    return [*out, [f"The bug report holds the {len(SECTION_TITLES)} sections cachyos-bugreport.sh writes", held]]


def pairing_checks(m: Model) -> list[list[str]]:
    """Return the checks that both logs describe one system in one boot, each where the inputs allow it."""
    out = vendor_check(m.vj, "ry-verify", "VJ", m.facts.get("cpu", ""))
    if root_uuid(m.br) and m.vj.root_uuid:
        line = other_root(m.br, m.vj)
        result = "match" if line is None else f"differs: VJ {line}"
        out.append(["ry-verify's root filesystem is the bug report's (root UUID)", result])
    out += kernel_check(m.br, m.vj)
    checked, differing = m.cmdline
    if checked:
        result = f"differs: VJ {clip(ranges([i.no for i in differing]), RANGES_CLIP)}" if differing else "match"
        out.append([f"ry-verify's kernel command line is the bug report's ({plural(checked, 'token')})", result])
    began = "the kernel start of the boot the bug report captures"
    if m.verify_at.side == "before":
        out.append([f"ry-verify started after {began}", f"differs: {m.verify_at.lead} it"])
    elif m.verify_at.late > VERIFY_LATE:  # it counts as the boot's all the same: no record of its log names the boot
        late = f"{duration_text(m.verify_at.late)} after the capture" if m.br.captured else "past inxi's uptime"
        out.append([f"ry-verify started after {began}", f"open: stamped {late}, possibly in a later boot"])
    elif m.vj.started:
        read = read_stamp(m.br, m.clocks, m.vj.started)
        if m.clocks.timed:  # a run left open counts as the boot's: name the reading that puts it there
            how = "by its end" if read.side == "before" else read.how
            out.append([f"ry-verify started{f', read {how},' if how else ''} after {began}", "match"])
        elif m.clocks.prior > -math.inf and read.past is not None:
            result = "match" if read.past else "open: that boot's clock ran ahead"
            out.append(["ry-verify started after the previous boot's last journal entry", result])
    return out


def vendor_check(log: JsonlLog, tool: str, tag: str, cpu: str) -> list[list[str]]:
    """Return the check of the CPU vendor a run's hardware gate detected against inxi's, where both name one."""
    found, ours = detected_cpu(log), cpu_vendor(cpu)
    if not (found and ours and (theirs := cpu_vendor(found[1]))):
        return []
    result = "match" if theirs == ours else f"differs: {tag} {found[0]}, {theirs}"
    return [[f"{tool}'s CPU vendor is the bug report's ({ours})", result]]


def tested_check(log: JsonlLog, tool: str, tag: str) -> list[list[str]]:
    """Return the check of a run's version against those TESTED names for its tool; any other version differs."""
    low, high = TESTED[tool]
    span = " to ".join(".".join(map(str, v)) for v in (low, high))
    version = log.version
    tested = version is not None and low <= version <= high
    result = "match" if tested else f"differs: {tag} {log.header_no}, {lit(log.meta('version'))}"
    return [[f"{tool}'s version is one build_report.py was tested with ({span})", result]]


def install_checks(m: Model) -> list[list[str]]:
    """Return the checks of a ry-install log: its run summary's rows against its counts, its version, how it pairs."""
    if (ij := m.ij) is None:
        return []
    out = []
    if stated := {k.upper(): int(v) for k, v in MATRIX_COUNTS.findall(ij.events.get("MATRIX_RENDERED", (0, ""))[1])}:
        tally = {("N/A" if k == "NA" else k): n for k, n in stated.items()}
        found = {k: ij.tally[k] for k in tally}
        gave = ", ".join(f"{found[k]:,}{NBSP}{k}" for k in found)
        said = ", ".join(f"{tally[k]:,}{NBSP}{k}" for k in tally)
        result = "match" if found == tally else f"differs: rows give {gave}"
        out.append([f"ry-install run-summary rows match its MATRIX_RENDERED counts ({said})", result])
    elif ij.rows_cut:
        lost = f"differs: none before the footer (IJ {ij.footer_no})"
        out.append(["ry-install's log holds the record that closes its run summary (MATRIX_RENDERED)", lost])
    if ij.matrix and not ij.interrupted and (code := ij.footer.get("exit_code")) is not None:
        due = VERDICT_EXITS.get(ij.matrix, code)  # a later version's verdict: no exit to hold it against
        result = "match" if code == due else f"differs: exit {code}"
        out.append([f"ry-install's exit code fits its run summary's verdict ({lit(ij.matrix)}, exit {due})", result])
    out += tested_check(ij, "ry-install", "IJ") + vendor_check(ij, "ry-install", "IJ", m.facts.get("cpu", ""))
    root, whose = install_root(m.br, m.vj, foreign_verify=bool(m.foreign))
    if root and ij.root_uuid:
        result = "match" if ij.root_uuid == root else f"differs: IJ {ij.events['ROOT_UUID_OK'][0]}"
        out.append([f"ry-install's root filesystem is {whose} (root UUID)", result])
    pairs = [k for k in ("version", "profile") if ij.header.get(k) is not None and m.vj.header.get(k) is not None]
    if pairs and not (m.foreign or m.install_foreign):  # a foreign log pairs with nothing: analyze()
        stated_pair = ", ".join(lit(m.vj.meta(k)) for k in pairs)
        other = [f"{k} {lit(ij.meta(k))}" for k in pairs if str(ij.header[k]) != str(m.vj.header[k])]
        result = "match" if not other else f"differs: IJ {ij.header_no}, {', '.join(other)}"
        are = "are" if len(pairs) > 1 else "is"
        out.append([f"ry-install's {' and '.join(pairs)} {are} ry-verify's ({stated_pair})", result])
    if ij.ended and m.install_order:
        why = "stamped after the capture" if m.install_order == "after" else "it ran during the boot"
        result = "match" if m.install_order == "before" else f"differs: {why}"
        out.append(["ry-install ended before the kernel start of the boot the bug report captures", result])
    boots = [log.identity.get("boot_id") for log in (ij, m.vj)]
    if all(boots) and not (m.foreign or m.install_foreign):  # what waits for a reboot is not live without one
        result = "match" if boots[0] != boots[1] else f"differs: IJ {ij.events['RUN_IDENTITY'][0]}, one boot ID in both"
        out.append(["A reboot came between ry-install and ry-verify (boot ID)", result])
    if m.install_first is not None:
        result = "match" if m.install_first else f"differs: IJ {ij.footer_no or ij.last_no}"
        out.append(["ry-install ended before ry-verify started", result])
    return out


def kernel_check(br: BugReport, vj: VerifyLog) -> list[list[str]]:
    """Return the check of ry-verify's kernel release (logged from 7.265.0) against the bug report's, as a row."""
    ours, theirs = kernel_release(br), vj.kernel
    if not (ours and theirs):
        return []
    shown, other = (lit(clip(sanitize(release, fact=True), RELEASE_LIMIT)) for release in (ours, theirs))
    differing = other_kernel(br, vj)
    result = "match" if differing is None else f"differs: VJ {differing[0]}, {other}"
    return [[f"ry-verify's kernel release is the bug report's ({shown})", result]]


def _story_actions(m: Model) -> list[Flowable]:
    """Return Section 3: the commands for each action; the checklist with each completion test is on the cover."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-3")]
    if not m.actions:
        return [*out, para("The findings call for no action.")]
    lead = "Each action with its fish commands, if any, one per line; tick it in the checklist ({p:act-list}) once its "
    lead += "test passes."
    out.append(para(lead, sty_lead))
    for a in m.actions:
        block = code_block(f"{a.aid} COMMANDS", a.commands) if a.commands else []
        card = "" if a.commands else f" ({{p:card-{a.findings[0]}}})" if a.findings else ""
        title = para(f"**{a.aid}** — {a.title}: {a.why}{card}.", sty_action if block else sty_body)
        out.append(KeepTogether([Anchor(f"act-{a.aid}"), title, *block]))
    return out


def _story_appendix(m: Model) -> list[Flowable]:
    """Return Appendix B: the inputs, the parser cross-checks, and the method."""
    out: list[Flowable] = [CondPageBreak(SECTION_ROOM), HPara("sec-B"), HPara("sub-B.1"), *inputs_table(m)]
    title = "Parse results checked against the inputs"
    checks = table(["Cross-check", "Result"], cross_checks(m), [372, 140], title=title)
    notes = [*METHOD[:-1], *(INSTALL_METHOD if m.ij else ()), METHOD[-1]]
    return [*out, HPara("sub-B.2"), *checks, HPara("sub-B.3"), *bullet_paragraphs(notes, keep=True)]


def story(m: Model) -> list[Flowable]:
    """Return all flowables in reading order; figure and table numbers restart each pass."""
    STATE.figures.clear()
    STATE.tables = 0
    parts: tuple[Callable[[Model], list[Flowable]], ...]
    parts = (_story_cover, _story_summary, _story_findings, _story_actions)
    if not STATE.brief:
        parts += (_story_health, _story_boot, _story_dmesg, _story_journal, _story_verify, _story_install)
        parts += (_story_explained, _story_appendix)
    return [flowable for part in parts for flowable in part(m)]


def report_name() -> str:
    """Return the report's name as the PDF's title and the running header give it; a --brief build says so."""
    return "Post-Boot Log Analysis (brief)" if STATE.brief else "Post-Boot Log Analysis"


class Doc(BaseDocTemplate):
    """US Letter document with cover and body page templates and the report metadata."""

    def __init__(self, output: BinaryIO, m: Model) -> None:
        """Set the metadata, frames, and page templates; the PDF goes to output, a binary stream."""
        super().__init__(
            output, pagesize=letter, leftMargin=LM, rightMargin=RM, topMargin=TOPM, bottomMargin=BOTM,
            title=f"{report_name()} · {m.facts.get('machine', UNKNOWN_MACHINE)} ({capture_day(m)})",
            lang="en-US", displayDocTitle=True, author="gtr9-postboot-log-analysis",
            subject=f"Findings from {series([file_name(p) for p, _ in input_data(m)])}",
            keywords="CachyOS, cachyos-bugreport, ry-verify, ry-install, dmesg, journal, log analysis, "
            f"report {STATE.report_id}",
            creator=f"build_report.py {__version__} (ReportLab)",
            keepTogetherClass=HeadingGroup,  # keepWithNext groups that let a table split under its heading
        )  # fmt: skip
        pad = {"leftPadding": 0, "rightPadding": 0, "topPadding": 0, "bottomPadding": 0}
        body = Frame(LM, BOTM, FW, PH - TOPM - BOTM, id="f", **pad)
        cover = Frame(LM, SHEET_FOOT + SHEET_PAD, FW, PH - COVER_TOP - SHEET_FOOT - SHEET_PAD, id="fc", **pad)
        self.addPageTemplates([  # a checklist too long for the cover runs onto a body page
            PageTemplate("cover", [cover], onPage=on_cover, autoNextPageTemplate="body"),
            PageTemplate("body", [body], onPage=on_body),
        ])  # fmt: skip

    # ReportLab calls these hooks by name: the first before placing a flowable, the second after.
    def handle_keepWithNext(self, flowables: list[Flowable]) -> None:  # noqa: N802
        """Group keepWithNext flowables with the next one; a KeepTogether next joins the group by its content."""
        i = 0
        while i < len(flowables) and flowables[i].getKeepWithNext():
            i += 1
        nxt = flowables[i] if 0 < i < len(flowables) else None
        if isinstance(nxt, KeepTogether) and not isinstance(nxt, HeadingGroup):
            for f in flowables[:i]:
                f.__dict__["keepWithNext"] = 0  # as ReportLab's grouping does, so a split group never regroups
            flowables[: i + 1] = [HeadingGroup([*flowables[:i], *nxt._content])]
            return
        super().handle_keepWithNext(flowables)

    def afterFlowable(self, flowable: Flowable) -> None:  # noqa: N802
        """Note the page of each level-0 heading and page title, and whether it opens the page."""
        frame = self.frame
        if isinstance(flowable, HPara) and flowable.level == 0:
            heading = f"{SD[flowable.key][1]}{EN_SPACE}{SD[flowable.key][2]}"  # as a subsection's heading is set
        elif isinstance(flowable, PageTitle):
            heading = flowable.label
        else:
            return
        if frame is not None:
            top = frame._y1 + frame._height  # frame position is only exposed as attributes
            own = flowable.height + flowable.getSpaceAfter()  # below any text it ends lower, by its space before too
            STATE.h1pos.setdefault(self.page, []).append((heading, top - frame._y < own + 1))


def input_data(m: Model) -> list[tuple[Path, bytes]]:
    """Return each input's path and contents in command-line order: bug report, ry-verify log, any ry-install log."""
    return [(m.br.path, m.br.raw), (m.vj.path, m.vj.raw), *([(m.ij.path, m.ij.raw)] if m.ij else [])]


def capture_day(m: Model) -> str:
    """Return the capture date (bug report first, then ry-verify) as YYYY-MM-DD, for the file name and title."""
    when = m.br.captured or m.vj.started
    return f"{when:%Y-%m-%d}" if when else "undated"


def capture_label(m: Model) -> str:
    """Return the date the page furniture shows, with what it dates: captured, or the ry-verify run, or neither."""
    if m.br.captured:
        return f"captured {m.br.captured:%Y-%m-%d}"
    if m.vj.started:
        return f"ry-verify run {m.vj.started:%Y-%m-%d}"
    return "capture date not read" if m.br.date_text else "capture date not stated"


def capture_text(m: Model) -> str:
    """Return the capture time as YYYY-MM-DD HH:MM:SS plus the zone the date line names, else the line as written."""
    if not m.br.captured:
        return m.br.date_text
    zone = next((w for w in m.br.date_text.replace(",", " ").split() if ZONE_WORD.fullmatch(w)), "")
    offset = ZONE_OFFSET.search(m.br.date_text)
    zone = zone or (offset.group(0) if offset else "")
    return f"{m.br.captured:%Y-%m-%d %H:%M:%S}" + (f" {zone}" if zone else "")


def draw_runs(
    canvas: Canvas, x: float, y: float, runs: Sequence[tuple[str, str, Color]], *, right: bool = False
) -> float:
    """Draw 7 pt text runs, each as (text, font, color), from x or ending at x; return where the last one ends."""
    if right:
        x -= sum(stringWidth(text, font, 7) for text, font, _ in runs)
    for text, font, color in runs:
        canvas.setFont(font, 7)
        canvas.setFillColor(color)
        canvas.drawString(x, y, text)
        x += stringWidth(text, font, 7)
    return x


def footer(canvas: Canvas, doc: BaseDocTemplate, *, ground: bool = False) -> None:
    """Draw the footer: generator, capture or ry-verify date, the inputs' SHA256 prefixes, report ID, and page X of Y.

    A body page's footer sits under a rule; the cover's, on the ground below the sheet, in the ground's light tones.
    """
    m = model()
    face, text, number = ("Plex-Md", STEEL, WHITE) if ground else ("Plex", MUTE, NAVY)
    y = 25 if ground else 29
    if not ground:
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(HAIR)
        canvas.line(LM, 40, PW - RM, 40)
    brief = " · brief" if STATE.brief else ""
    tags = f"{STATE.input_tags} · report {STATE.report_id}"
    draw_runs(canvas, LM, y, [(f"build_report.py {__version__}{brief} · {capture_label(m)} · {tags}", face, text)])
    page = [("Page ", face, text), (str(doc.page), "Plex-SB", number), (f" of {STATE.total or '?'}", face, text)]
    draw_runs(canvas, PW - RM, y, page, right=True)


def on_cover(canvas: Canvas, doc: BaseDocTemplate) -> None:
    """Paint the cover: the navy ground, its label row with the edition, the gold accent, and the footer.

    It also has the file open with the bookmarks pane, and attaches the inputs unless --no-attach is given.
    """
    canvas.showOutline()  # the bookmarks pane opens with the file
    if STATE.attach:
        attach_inputs(canvas, model())
    canvas.saveState()
    canvas.setFillColor(GROUND)
    canvas.rect(0, 0, PW, PH, stroke=0, fill=1)
    canvas.setFont("Plex-SB", 7.4)
    canvas.setFillColor(STEEL)
    canvas.drawString(LM, PH - 34, "POST-BOOT LOG ANALYSIS", charSpace=1.2)
    canvas.setFillColor(GOLD)
    canvas.drawRightString(PW - RM, PH - 34, "BRIEF REPORT" if STATE.brief else "FULL REPORT", charSpace=1.2)
    canvas.setStrokeColor(EDGE)
    canvas.setLineWidth(HAIR)
    canvas.line(LM, PH - 44, PW - RM, PH - 44)
    canvas.rect(LM, PH - COVER_TOP - 6 - ACCENT_H, ACCENT_W, ACCENT_H, stroke=0, fill=1)  # gold, above the title
    footer(canvas, doc, ground=True)
    canvas.restoreState()


TALLY_GAP = 9.0  # pt between the tally's levels; the tally keeps twice that from the header's texts


def tally_items(m: Model) -> list[tuple[str, str, float]]:
    """Return the running header's tally: each level, its text, and its width with the mark."""
    counts = severity_counts(m)
    texts = [(s, f"{counts[s]:,} {s}") for s in MARKED]
    return [(s, t, MARK_SIZE + MARK_GAP + stringWidth(t, "Plex", 7)) for s, t in texts]


def tally_width(m: Model) -> float:
    """Return the running header's tally width, its levels TALLY_GAP apart."""
    items = tally_items(m)
    return sum(w for *_, w in items) + TALLY_GAP * (len(items) - 1)


def fit_width(text: str, font: str, size: float, width: float) -> str:
    """Return text as it fits width in the font: whole, or cut with an ellipsis."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def draw_tally(canvas: Canvas, m: Model, span: tuple[float, float]) -> None:
    """Draw the running header's tally of HIGH, MED, and LOW findings, each with its mark, between its texts."""
    total = tally_width(m)
    x = max((PW - total) / 2, span[0] + 2 * TALLY_GAP)
    if x + total > span[1] - 2 * TALLY_GAP:
        return
    for severity, text, width in tally_items(m):
        draw_mark(canvas, x, PH - 34 + (CAP_HEIGHT * 7 - MARK_SIZE) / 2, severity)
        canvas.drawString(x + MARK_SIZE + MARK_GAP, PH - 34, text)
        x += width + TALLY_GAP


USUAL_NAMES = ("cachyos-bugreport.log", "ry-verify.jsonl", "ry-install.jsonl")  # input_data() order


def attach_inputs(canvas: Canvas, m: Model) -> None:
    """Embed the inputs as compressed file attachments, so the PDF alone can be audited or rebuilt from."""
    from reportlab.pdfbase.pdfdoc import PDFArray, PDFDictionary, PDFName, PDFStream, PDFString, PDFZCompress

    doc = canvas._doc  # the canvas's PDF document, which the catalog belongs to
    files: dict[str, bytes] = {}
    for k, ((path, raw), usual) in enumerate(zip(input_data(m), USUAL_NAMES, strict=False), 1):
        name = file_name(path)
        name = name if name.isascii() and name.isprintable() and name not in files else usual
        key, j = name, k
        while key in files:  # an earlier input's own name can be the prefixed one too
            key, j = f"{j}-{name}", j + 1
        files[key] = raw
    names: list[object] = []
    for name in sorted(files):  # a name tree lists its keys in order
        head = PDFDictionary({"Type": PDFName("EmbeddedFile"), "Params": PDFDictionary({"Size": len(files[name])})})
        stream = doc.Reference(PDFStream(head, files[name], [PDFZCompress]))
        spec = {"Type": PDFName("Filespec"), "F": PDFString(name), "UF": PDFString(name)}
        spec["EF"] = PDFDictionary({"F": stream})
        names += [PDFString(name), doc.Reference(PDFDictionary(spec))]
    vars(doc.Catalog)["Names"] = PDFDictionary({"EmbeddedFiles": PDFDictionary({"Names": PDFArray(names)})})


def on_body(canvas: Canvas, doc: BaseDocTemplate) -> None:
    """Decorate a body page: the running header (report, machine, tally, section) over its rule, and the footer."""
    m = model()
    canvas.saveState()
    lead = f"{report_name()} · "
    room = (PW - tally_width(m)) / 2 - 2 * TALLY_GAP - LM - stringWidth(lead, "Plex-SB", 7)  # the machine yields first
    name = m.facts.get("machine", UNKNOWN_MACHINE)
    name = name.translate({k: c for k, (c, _) in stand_ins(name, "Plex").items()})  # drawn, not set by esc()
    machine = fit_width(name, "Plex", 7, room)
    end = draw_runs(canvas, LM, PH - 34, [(lead, "Plex-SB", NAVY), (machine, "Plex", MUTE)])
    section = STATE.page_section.get(doc.page, "Contents")
    canvas.setFont("Plex", 7)
    canvas.setFillColor(MUTE)
    draw_tally(canvas, m, (end, PW - RM - stringWidth(section, "Plex-SB", 7)))
    draw_runs(canvas, PW - RM, PH - 34, [(section, "Plex-SB", NAVY)], right=True)
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(HAIR)
    canvas.line(LM, PH - 41, PW - RM, PH - 41)
    canvas.setStrokeColor(NAVY)
    canvas.setLineWidth(BAND)
    canvas.line(LM, PH - 41, LM + H1_BOX, PH - 41)
    footer(canvas, doc)
    canvas.restoreState()


# ── BUILD ─────────────────────────────────────────────────────────────
# Fonts, figure rendering, layout passes, PDF date, atomic write, JSON summary, interrupts, and the command line.
def register_fonts(font_dir: Path) -> None:
    """Register the IBM Plex faces; make them the defaults for the page, plain table cells, and drawings.

    It also turns on ReportLab's repeatable output, which rl_config calls invariant.
    """
    for name, stem in FONT_FILES.items():
        pdfmetrics.registerFont(TTFont(name, str(font_dir / f"{stem}.ttf")))
    registerFontFamily("Plex", normal="Plex", bold="Plex-SB", italic="Plex-It", boldItalic="Plex-SBIt")
    registerFontFamily("Plex-Md", normal="Plex-Md", bold="Plex-SB", italic="Plex-It", boldItalic="Plex-SBIt")
    registerFontFamily("PlexC", normal="PlexC", bold="PlexC-SB", italic="PlexC", boldItalic="PlexC-SB")
    registerFontFamily("PlexM", normal="PlexM", bold="PlexM-SB", italic="PlexM", boldItalic="PlexM-SB")
    vars(rl_config).update(canvas_basefontname="Plex", invariant=1)
    rl_tables.CellStyle.fontname = "PlexC"
    rl_shapes.STATE_DEFAULTS["fontName"] = "Plex"


def page_sections(total: int) -> dict[int, str]:
    """Return the running-header text per page: the section in force at the top of each page."""
    sections, current = {}, CHECKLIST_PAGES  # before the contents title, a page holds the cover's checklist
    for page in range(1, total + 1):
        heads = STATE.h1pos.get(page, [])
        if heads and heads[0][1]:
            current = heads[0][0]
        sections[page] = current
        if heads:
            current = heads[-1][0]
    return sections


def render_figures(m: Model) -> int:
    """Render every figure the model supports, in a brief the uptime strip alone; return how many were drawn."""
    STATE.charts = {"uptime": fig_uptime(m)}
    if not STATE.brief:  # Sections 5 to 8 place the others
        STATE.charts |= boot_figures(m)
        for key, draw in (("after", fig_after), ("journal", fig_journal), ("verify", fig_verify)):
            STATE.charts[key] = draw(m)
    return sum(1 for v in STATE.charts.values() if v)


def layout(m: Model, log: Callable[[str], None]) -> bytes:
    """Lay the story out in memory until anchors, page count, headers, and figures repeat; return that pass's PDF."""
    for n in range(1, MAX_PASSES + 1):
        STATE.anchors.clear()
        STATE.h1pos.clear()
        STATE.unresolved.clear()
        pdf = io.BytesIO()
        doc = Doc(pdf, m)
        doc.build(story(m))
        total = doc.page
        now = (dict(STATE.anchors), total, page_sections(total), list(STATE.figures))
        stable = now == (STATE.ref, STATE.total, STATE.page_section, STATE.fig_ref)
        STATE.ref, STATE.total, STATE.page_section, STATE.fig_ref = now
        settled = "settled" if stable else "not settled"
        log(f"layout pass {n}: {plural(total, 'page')}, {plural(len(STATE.anchors), 'anchor')}, {settled}")
        if stable and n > 1:
            break
    else:
        msg = f"layout did not settle after {MAX_PASSES} passes"
        raise RuntimeError(msg)
    for note in sorted(STATE.figure_notes):
        log(f"figure warning: {note}")
    if STATE.unresolved:
        msg = "unresolved page references: " + ", ".join(sorted(STATE.unresolved))
        raise RuntimeError(msg)
    return pdf.getvalue()


def source_epoch(m: Model) -> int:
    """Return the embedded PDF date: the capture time, else the ry-verify start, else 0; never below 0."""
    if m.br.captured:
        # an abbreviated zone takes the ry-verify start's UTC offset, an hour off across a daylight saving change
        zone = stated_zone(m.br.date_text) or (m.vj.started.tzinfo if m.vj.started else dt.UTC)
        when = m.br.captured.replace(tzinfo=zone)
    elif m.vj.started:
        when = m.vj.started
    else:
        return 0
    return max(int(when.timestamp()), 0)  # a zone can carry a time to just before 1970, none past EPOCH_MAX


def say(message: str) -> bool:
    """Print a line on stderr; return False when stderr cannot be written, after pointing it at /dev/null."""
    if sys.stderr is None:  # started with stderr closed, where print would fall back to stdout
        return False
    try:
        print(f"build_report.py: {message}", file=sys.stderr)
    except OSError:
        silence(sys.stderr)
        return False
    return True


def plain(text: str) -> str:
    """Return house-markup words as stderr prints them: input data as written, a no-break space as a space."""
    return text.translate(UNLITERAL).replace(NBSP, " ")


def parse_inputs(args: argparse.Namespace) -> tuple[BugReport, VerifyLog, InstallLog | None]:
    """Parse the ry-verify log, then the bug report, whose journal times read against it, then any ry-install log."""
    vj = parse_verify(args.verify)
    br = parse_bugreport(args.bugreport, vj.started.replace(tzinfo=None) if vj.started else None)
    return br, vj, (parse_install(args.install) if args.install else None)


def input_paths(args: argparse.Namespace) -> tuple[Path, ...]:
    """Return the input paths the command line names: the bug report, the ry-verify log, and any ry-install log."""
    return (args.bugreport, args.verify, *([args.install] if args.install else []))


def load_model(args: argparse.Namespace, log: Callable[[str], None]) -> Model:
    """Parse and analyze the inputs, read the --compare summary, and set the build state the report starts from."""
    STATE.reset()
    STATE.brief, STATE.attach = args.brief, not args.no_attach
    br, vj, ij = parse_inputs(args)
    unread = f"{plural(len(br.dmesg_unparsed), 'dmesg line')} and {plural(len(br.journal_unparsed), 'journal line')}"
    install = f"; ry-install: {plural(len(ij.records), 'record')}, {plural(len(ij.rows), 'row')}" if ij else ""
    log(
        f"bug report: {plural(len(br.lines), 'line')}, {len(br.dmesg):,} dmesg, {len(br.journal):,} journal, "
        f"{unread} unread; ry-verify: {plural(len(vj.records), 'record')}{install}"
    )
    m = analyze(br, vj, ij)
    STATE.model = m
    STATE.input_tags = "inputs " + " · ".join(hashlib.sha256(raw).hexdigest()[:8] for _, raw in input_data(m))
    STATE.report_id = summary(m)["report_id"]
    if args.compare is not None:
        STATE.compare = read_summary(args.compare)
        log(f"compare: {args.compare}, {plural(len(STATE.compare['findings']), 'finding')}")
    others = plural(len(m.others), "other message class", "other message classes")
    log(f"analysis: {plural(len(m.findings), 'finding')}, {others}, {plural(len(m.actions), 'action')}")
    if m.foreign:
        log(f"pairing: the ry-verify log comes from {plain(series([reason.words for reason in m.foreign]))}")
    if m.install_foreign:
        log(f"pairing: the ry-install log comes from {plain(series([r.words for r in m.install_foreign]))}")
    return m


def build(args: argparse.Namespace, font_dir: Path) -> Path:
    """Parse and analyze the inputs, render the figures, lay out the report, and write the PDF atomically."""
    verbose = args.verbose

    def log(message: str) -> None:
        """Report a build step on stderr when verbose; stop logging if stderr's reader goes away."""
        nonlocal verbose
        if verbose:
            verbose = say(message)

    m = load_model(args, log)
    STATE.font_dir = font_dir
    out = output_path(args, m)
    target = summary_path(args, out)
    write_outputs(m, out, target, log)
    if args.brief:  # it leaves out the table that shows them
        for name, result in cross_checks(m):
            if result.startswith("differs"):
                say(plain(f"cross-check: {name}: {result}"))
    return out


def write_outputs(m: Model, out: Path, target: Path | None, log: Callable[[str], None]) -> None:
    """Lay the report out, write it and the summary to scratch files beside their targets, then replace both or none."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")  # ReportLab dates the PDF from it; set for this build only
    try:
        if epoch is None:
            with interrupts_deferred():  # set for this process and its children, or for neither
                os.environ["SOURCE_DATE_EPOCH"] = str(source_epoch(m))
        pdf, text = render_report(m, log), b""
        tmp = write_scratch(out, ".tmp", pdf)
        sidecar = None
        if target:
            # the PDF's digest, so that a summary beside another build's PDF shows as such
            report = {"bytes": len(pdf), "sha256": hashlib.sha256(pdf).hexdigest()}
            text = (json.dumps(summary(m) | {"report": report}, indent=1) + "\n").encode()
            sidecar = write_scratch(target, ".json.tmp", text)
        with interrupts_deferred():  # an output replaces its target and is recorded as written, or neither happens
            if INTERRUPTED:  # an interrupt raised inside a callback that Python swallowed
                raise KeyboardInterrupt
            fresh = not os.path.lexists(out)
            kept = second_name(out) if sidecar else None  # the PDF it replaces, until the summary is in place too
            tmp.replace(out)
            SCRATCH.remove(tmp)
            WRITTEN.append(out)
            if target and sidecar:
                try:
                    sidecar.replace(target)
                except OSError:  # an immutable or a mounted file, say: no new PDF beside an old summary
                    take_back(out, kept, fresh=fresh)
                    raise
                SCRATCH.remove(sidecar)
                WRITTEN.append(target)
        log(f"wrote {out} ({STATE.total} pages, {len(pdf):,} bytes)")  # as written: another program can have moved it
        if target:
            log(f"wrote {target} ({len(text):,} bytes)")
    finally:
        DEFERRING.append(True)  # a signal waits, and a failed unlink stops nothing: the epoch is restored
        with interrupts_deferred(begun=True):
            remove_scratch()
            if epoch is None:
                os.environ.pop("SOURCE_DATE_EPOCH", None)


def second_name(path: Path) -> Path | None:
    """Return a scratch hard link to the file at path, which keeps it as path is replaced; None where none is made."""
    kept = path.with_name(f".build_report-{os.urandom(8).hex()}.old")
    try:
        os.link(path, kept, follow_symlinks=False)
    except OSError:  # no file there, a file system without hard links, or another user's file
        return None
    SCRATCH.append(kept)
    return kept


def take_back(out: Path, kept: Path | None, *, fresh: bool) -> None:
    """Undo the PDF's step once the summary's has failed: bring the file it replaced back, or remove a fresh one.

    A replaced file that second_name() could not keep is gone: the new PDF then stays, and WRITTEN still names it.
    """
    with contextlib.suppress(OSError):
        if kept:
            kept.replace(out)
            SCRATCH.remove(kept)
        elif fresh:
            out.unlink()
        else:
            return
        WRITTEN.remove(out)


def write_scratch(beside: Path, suffix: str, data: bytes) -> Path:
    """Write data to a new scratch file beside a target, record it in SCRATCH, and return its path."""
    mode: int | None = None
    gid, acl = -1, b""
    with contextlib.suppress(OSError):  # a file it replaces keeps its mode, group, and ACL: 0600 for a private report
        if stat.S_ISREG((old := beside.lstat()).st_mode):
            mode, gid = stat.S_IMODE(old.st_mode) & 0o777, old.st_gid
            acl = os.getxattr(beside, "system.posix_acl_access", follow_symlinks=False)  # ENODATA: it has none
    made = 0o666 if mode is None else mode & ~0o070  # no group bits until the file has that group and ACL
    for _ in range(SCRATCH_TRIES):
        path = beside.with_name(f".build_report-{os.urandom(8).hex()}{suffix}")
        with interrupts_deferred():  # the file is made, opened, and recorded for cleanup, or none of these
            try:  # 0o666 as open(path, "xb") would, or that mode: a wider one lets another user open it before fchmod()
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, made)
            except FileExistsError:  # the name is taken: draw another
                continue
            SCRATCH.append(path)
            f = os.fdopen(fd, "wb")  # an interrupt raised as the block ends leaves the file object to close the fd
        with errors_named(beside), f:  # a write can fail as f closes, too
            if mode is not None:
                with contextlib.suppress(OSError):  # EPERM unless the user is in that group
                    os.fchown(f.fileno(), -1, gid)
            with contextlib.suppress(OSError):  # one that fails leaves the narrower mode the file was made with
                if mode is not None and os.fstat(f.fileno()).st_gid != gid:  # its group bits and ACL: another group's
                    mode, acl = mode & ~0o070 | (mode & 0o007) << 3, b""  # the file's group gets what others get
                if acl:
                    os.setxattr(f.fileno(), "system.posix_acl_access", acl)
                elif mode is not None:  # none to keep, or another group's: drop what the directory's default ACL gave
                    with contextlib.suppress(OSError):  # ENODATA: none was given
                        os.removexattr(f.fileno(), "system.posix_acl_access")
                if mode is not None:  # the umask can have narrowed it; with an ACL, its group bits set the mask
                    os.fchmod(f.fileno(), mode)
            f.write(data)
        return path
    msg = f"{beside.parent}: no unused scratch name in {SCRATCH_TRIES} tries"
    raise FileExistsError(msg)


def remove_scratch() -> None:
    """Unlink the scratch files not yet renamed over their targets; one that cannot be unlinked is let be."""
    while SCRATCH:
        with contextlib.suppress(OSError):
            SCRATCH[-1].unlink(missing_ok=True)
        SCRATCH.pop()


def library_versions() -> str:
    """Return the versions of Python and the libraries that shape the PDF, as the verbose setup line names them."""
    from importlib import metadata

    names = {"reportlab": "ReportLab", "matplotlib": "matplotlib", "svglib": "svglib", "pillow": "Pillow"}
    found = []
    for dist, name in names.items():
        try:
            found.append(f"{name} {metadata.version(dist)}")
        except metadata.PackageNotFoundError:
            found.append(f"{name} unknown")
    return ", ".join([f"Python {sys.version.split()[0]}", *found])


def render_report(m: Model, log: Callable[[str], None]) -> bytes:
    """Render the figures into a scratch directory and return the laid-out PDF."""
    charts = None
    # unset for this build only: the first hides the fonts _mpl() adds from matplotlib, the second can stop its kerning
    kept = {k: v for k in ("MPL_IGNORE_SYSTEM_FONTS", "HB_SHAPER_LIST") if (v := os.environ.get(k)) is not None}
    try:
        with interrupts_deferred():  # the directory is made and set to be removed, or neither
            charts = tempfile.TemporaryDirectory(prefix="postboot-report-")
        STATE.chart_dir = Path(charts.name)
        for key in kept:
            del os.environ[key]
        with warnings.catch_warnings(record=True) as caught:  # matplotlib warns about tick choices, say
            warnings.simplefilter("always")
            drawn = render_figures(m)
        for warning in caught:
            log(f"figure warning: {warning.message}")
        log(f"{plural(drawn, 'chart')} rendered")
        return layout(m, log)
    finally:
        DEFERRING.append(True)  # a signal as the directory goes, a second one too, waits until it is gone
        with interrupts_deferred(begun=True):
            os.environ.update(kept)
            if charts is not None:
                charts.cleanup()


def plain_path(path: Path) -> Path:
    """Return path made absolute, its . and .. dropped where that names the same directory; no link is resolved."""
    path = path.absolute()
    tidy = Path(os.path.normpath(path))
    with contextlib.suppress(OSError):
        if tidy != path and tidy.parent.samefile(path.parent):
            return tidy
    return path


def summary_path(args: argparse.Namespace, out: Path) -> Path | None:
    """Return the --json summary's absolute path, or None; its last component is never resolved, as for the PDF."""
    if args.json is None:
        return None
    path = plain_path(args.json)
    if path.resolve() == out.resolve() or any(same_file(path, p) for p in input_paths(args)):
        msg = f"the summary {path} is the PDF or an input"
        raise OSError(msg)
    writable_dir(path)
    return path


def writable_dir(path: Path) -> None:
    """Raise OSError unless the directory that holds path exists, takes a new file, and lets it replace path's file."""
    if not path.parent.is_dir() or not os.access(path.parent, os.W_OK | os.X_OK):  # a new name needs write and search
        msg = f"cannot write to {path.parent}"
        raise OSError(msg)
    try:  # a sticky directory, as /tmp, lets only root or the file's or the directory's owner rename over a file
        held, old = path.parent.stat(), path.lstat()
    except OSError:  # no file there to replace
        return
    if held.st_mode & stat.S_ISVTX and os.geteuid() not in (0, held.st_uid, old.st_uid):
        msg = f"cannot replace {path}: another user's file in a sticky directory"
        raise OSError(msg)


SUMMARY_SCHEMA = 1  # the JSON summary's layout; --compare reads this one
REPORT_ID_DIGITS = 12  # hex digits of the SHA256 that names a report


def summary(m: Model) -> dict[str, Any]:
    """Return the run as a JSON summary: the capture, the inputs, the ry-verify and ry-install results, and more.

    Its report_id, a digest of all the rest, also stands in the PDF: a summary left from another build has another one.
    """
    vj = m.vj
    inputs = [
        {"file": file_name(p), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()} for p, raw in input_data(m)
    ]
    result, exit_text = vj.status
    code = vj.footer.get("exit_code")
    head = {"schema": SUMMARY_SCHEMA, "generator": f"build_report.py {__version__}"}
    body = {
        "day": capture_day(m), "captured": capture_text(m), "machine": m.facts.get("machine", UNKNOWN_MACHINE),
        "kernel": m.facts.get("kernel", ""), "inputs": inputs,
        "ry_verify": {"version": vj.meta("version"), "profile": vj.meta("profile"), "mode": vj.meta("mode"),
                      "result": result, "exit": exit_text, "exit_code": code if type(code) is int else None,
                      "totals": vj.totals, "run": run_summary(vj)},
        "ry_install": install_summary(m.ij), "findings": [finding_summary(f) for f in m.findings],
        "drives": [{"device": d.device, "model": d.model, "health": d.health or None} for d in drives(m.br)],
        "watch": [{"key": f.key, "kind": f.severity, "title": f.title, "lines": len(f.matches)}
                  for f in m.others if f.severity in ("WATCH", "SETTING")],
        "actions": [{"id": a.aid, "title": a.title, "findings": a.findings, "done_when": a.done_when}
                    for a in m.actions],
    }  # fmt: skip
    digest = hashlib.sha256(json.dumps({**head, **body}).encode()).hexdigest()
    return {**head, "report_id": digest[:REPORT_ID_DIGITS], **body}


def finding_summary(f: Finding) -> dict[str, Any]:
    """Return one finding as the summary lists it: ID, rule key, severity, title, first line, counts, and checks."""
    return {
        "id": f.fid, "key": f.key, "severity": f.severity, "title": f.title, "first_line": f.first_line(),
        "dmesg": f.count("dmesg"), "inxi": f.count("inxi"), "journal_current": f.count("journal", "current"),
        "journal_previous": f.count("journal", "previous"), "ry_verify": f.count("verify"),
        "ry_install": f.count("install"), "checks": f.checks,
    }  # fmt: skip


def install_summary(ij: InstallLog | None) -> dict[str, Any] | None:
    """Return the summary's ry-install part: version, profile, mode, file, start, verdict, exit, and rows; or None."""
    if ij is None:
        return None
    verdict_, exit_text = ij.status
    code = ij.footer.get("exit_code")
    return {
        "version": ij.meta("version"), "profile": ij.meta("profile"), "mode": ij.meta("mode"),
        "file": ij.target or None, "started": ij.started.isoformat(timespec="milliseconds") if ij.started else None,
        "result": verdict_, "exit": exit_text, "exit_code": code if type(code) is int else None, "rows": ij.tally,
        "run": run_summary(ij),
    }  # fmt: skip


def read_summary(path: Path) -> dict[str, Any]:
    """Read an earlier run's JSON summary for --compare; raise InputError for anything else."""
    if why := unreadable(path):  # a pipe or a device would be read without end
        msg = f"--compare {path}: no JSON summary ({why})"
        raise InputError(msg)
    try:
        data = json.loads(path.read_bytes(), object_pairs_hook=unique)
    except (OSError, ValueError, RecursionError) as exc:  # bad JSON or UTF-8, a key twice: ValueError; or deep nesting
        msg = f"--compare {path}: no JSON summary ({clip(str(exc), 120)})"
        raise InputError(msg) from exc
    findings = data.get("findings") if isinstance(data, dict) else None
    ok = isinstance(findings, list) and data.get("schema") == SUMMARY_SCHEMA and all(
        isinstance(f, dict) and all(isinstance(f.get(k), str) for k in ("id", "key", "title"))
        and f.get("severity") in FINDING_LEVELS and isinstance(f.get("checks", []), list) for f in findings
    ) and isinstance(data.get("ry_install") or {}, dict) and isinstance(  # install_file() and other_file() read it
        data.get("drives") or [], list)  # fmt: skip  # lost_drives() reads it; none before 7.44.0
    if not ok:
        msg = f"--compare {path}: not a build_report.py summary of schema {SUMMARY_SCHEMA}"
        raise InputError(msg)
    return dict(data)


def output_path(args: argparse.Namespace, m: Model) -> Path:
    """Return the PDF's absolute path, unresolved: a link there is refused, never written through."""
    out = plain_path(args.out or Path(f"post-boot-log-analysis-{capture_day(m)}{'-brief' if STATE.brief else ''}.pdf"))
    if args.out is None and (kind := out_kind(out)):  # check_args() has checked an --out the user gave
        msg = f"the output {out} names {kind}"
        raise OSError(msg)
    if any(same_file(out, p) for p in input_paths(args)):  # the default name can match an input too
        msg = f"the output {out} is an input"
        raise OSError(msg)
    if args.compare and same_file(out, args.compare):  # or the summary it is compared with
        msg = f"the output {out} is the --compare summary"
        raise OSError(msg)
    writable_dir(out)
    return out


def silence(stream: TextIO) -> None:
    """Point a closed pipe's file descriptor at /dev/null so later writes and the final flush succeed."""
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, stream.fileno())
    os.close(devnull)


INTERRUPTED: list[int] = []  # the signals received; write_outputs() checks before the PDF replaces its target
# Set while a scratch file or the chart directory is made, SOURCE_DATE_EPOCH is set, no_matplotlibrc() changes or
# restores what matplotlib reads, outputs replace their targets, cleanup runs, or the run is over: an interrupt waits.
DEFERRING: list[bool] = []
WRITTEN: list[Path] = []  # the PDF, then the summary, once each has replaced its target; an interrupt leaves them
SCRATCH: list[Path] = []  # the scratch files not yet renamed over their targets, which cleanup and interrupts unlink
# The signals that end a run with exit 130, the three the early handler at the top of the file names too.
SIGNALS = tuple(getattr(signal, n) for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n))


@contextlib.contextmanager
def interrupts_deferred(*, begun: bool = False) -> Generator[None]:
    """Run the block with interrupts deferred: one that arrives meanwhile raises KeyboardInterrupt when it ends.

    A finally block begins the deferral itself, with DEFERRING.append(True) as its first call: an interrupt in the calls
    it takes to enter this one would raise at once and skip the cleanup.
    """
    if not begun:
        DEFERRING.append(True)
    try:
        yield
    finally:
        DEFERRING.pop()
    if INTERRUPTED:
        raise KeyboardInterrupt


def interrupt(signum: int, _frame: object) -> None:
    """Record the signal, unlink the scratch files, and raise KeyboardInterrupt, so the build exits 130."""
    INTERRUPTED.append(signum)
    if DEFERRING:
        return
    remove_scratch()  # here too, as a signal can land after a failure, before the cleanup that it skips
    if WRITTEN and __name__ == "__main__":  # a program that imported the script gets main()'s 130, not os._exit()
        with contextlib.suppress(OSError):  # stderr may be closed
            os.write(2, f"build_report.py: interrupted after writing {written()}\n".encode(errors="surrogateescape"))
        atexit._run_exitfuncs()  # as leave() does; its flush could wait on a full stdout pipe
        os._exit(EXIT_INTERRUPT)
    raise KeyboardInterrupt


def written() -> str:
    """Return the outputs that have replaced their targets, as an interrupt or a failure names them."""
    return " and ".join(map(str, WRITTEN))


def unraisable(info: Any) -> None:  # noqa: ANN401  # sys.UnraisableHookArgs is not importable
    """Report an error Python could not raise, unless it came after an interrupt, which interrupt() recorded."""
    if not INTERRUPTED:
        sys.__unraisablehook__(info)


def main(argv: list[str] | None = None) -> int:
    """Validate the arguments and the environment, then run; Ctrl-C, SIGTERM, or SIGHUP from here on exits 130."""
    for record in (INTERRUPTED, DEFERRING, WRITTEN, SCRATCH):
        record.clear()
    parser = build_parser()
    args = _ARGS if argv is None and _ARGS is not None else parser.parse_args(argv)
    check_args(parser, args)
    handlers, hook = [(signum, signal.getsignal(signum)) for signum in SIGNALS], sys.unraisablehook
    # what register_fonts() sets, as held: from ReportLab 5.1 on, the drawings' font is an object that indexing calls
    page, cell, drawing = dict(vars(rl_config)), rl_tables.CellStyle.fontname, dict(rl_shapes.STATE_DEFAULTS)
    # a signal ignored at startup, by nohup or for a shell's & job, stays so
    taken = [signum for signum, handler in handlers if handler is not signal.SIG_IGN]
    try:
        try:  # a signal that interrupt() takes as the handlers go in exits 130 too
            for signum in taken:  # an if in here would let one escape this try: from Python 3.13, at its jump back
                signal.signal(signum, interrupt)
            sys.unraisablehook = unraisable
            code = run(args)
        except KeyboardInterrupt:
            code = EXIT_INTERRUPT
        except Exception:
            if not INTERRUPTED:
                raise
            code = EXIT_INTERRUPT  # an interrupt that surfaced as another error
        DEFERRING.append(True)  # the run is over: a later signal is recorded, never raised
        if INTERRUPTED or code == EXIT_INTERRUPT:
            say(f"interrupted after writing {written()}" if WRITTEN else "interrupted; nothing written")
            return EXIT_INTERRUPT
        return code
    finally:
        if __name__ != "__main__":  # a program that imported the script gets these and its own handlers and hook back
            vars(rl_config).update(page)
            rl_tables.CellStyle.fontname = cell
            rl_shapes.STATE_DEFAULTS.update(drawing)
            for signum, handler in handlers:
                if handler is not None:  # None: set outside Python, so not restorable from it
                    signal.signal(signum, handler)
            sys.unraisablehook = hook


def check_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Exit with a usage error: --check with a build option, an output naming what it must not, or a bad epoch."""
    if args.check and (args.out or args.brief or args.json or args.compare or args.no_attach):
        parser.error("--check builds nothing; --out, --brief, --json, --compare, and --no-attach need a build")
    for flag, path in (("--out", args.out), ("--json", args.json)):
        if path is not None and (kind := out_kind(path, input_paths(args))):
            parser.error(f"{flag} names {kind}: {path}")
    # realpath, not Path.resolve(): on Python 3.12 resolve() raises on a symlink loop, outside run()'s handler
    if args.out and args.json and os.path.realpath(args.out) == os.path.realpath(args.json):
        parser.error(f"--json names the --out PDF: {args.json}")
    for flag, path in (("--out", args.out), ("--json", args.json)):  # the earlier summary stays for the next comparison
        if path and args.compare and same_file(path, args.compare):
            parser.error(f"{flag} names the --compare summary: {path}")
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch is not None and not (re.fullmatch(r"\d{1,20}", epoch, re.ASCII) and int(epoch) <= EPOCH_MAX):
        msg = f"SOURCE_DATE_EPOCH must be a whole number of seconds up to {EPOCH_MAX} in at most 20 digits"
        parser.error(f"{msg}, not {clip(epoch, 40)!r}")


def out_kind(path: Path, inputs: Sequence[Path] = ()) -> str:
    """Return what an output path names that it must not replace: a link, a directory, no regular file, or an input."""
    try:
        if path.is_symlink():  # a link another user planted in a shared directory aims the output at a file of theirs
            return "a symbolic link"
        if path.is_dir():
            return "a directory"
        if path.exists() and not path.is_file():
            return "no regular file"
    except OSError:
        return ""
    return "an input" if any(same_file(path, p) for p in inputs) else ""


def same_file(a: Path, b: Path) -> bool:
    """Return whether two paths name one existing file, through links; False when either is missing or unreachable."""
    try:
        return a.exists() and b.exists() and a.samefile(b)
    except OSError:
        return False


def check(args: argparse.Namespace) -> int:
    """Parse the inputs and run the parser cross-checks; report on stderr and return EXIT_OK."""
    br, vj, ij = parse_inputs(args)
    rows = cross_checks(analyze(br, vj, ij))
    said = [row for row in rows if row[1] != "match"]  # one that neither matches nor differs is not counted
    differing = [row for row in said if row[1].startswith("differs")]
    matching = len(rows) - len(said)
    logs = (
        (plural(len(br.dmesg), "dmesg line"), br.dmesg_unparsed, "dmesg line"),
        (plural(len(br.journal), "journal entry", "journal entries"), br.journal_unparsed, "journal line"),
    )
    read = ", ".join(f"{count}, {plural(len(lost), noun)} unread" if lost else count for count, lost, noun in logs)
    install = f"; ry-install {ij.meta('version')} with {plural(len(ij.rows), 'run-summary row')}" if ij else ""
    say(
        f"inputs ok ({len(br.sections)} bug-report sections, {read}; ry-verify {vj.meta('version')} with "
        f"{plural(len(vj.items), 'result')}{install}; cross-checks: {matching} of "
        f"{matching + len(differing)} match)"
    )
    for name, result in said:
        say(plain(f"cross-check: {name}: {result}"))
    return EXIT_OK


def run(args: argparse.Namespace) -> int:
    """Run the preflight, then the check or the build; the written path goes to stdout."""
    try:
        font_dir = preflight(args.fonts, input_paths(args))
    except PreflightError as exc:
        if not INTERRUPTED:  # else an error the interrupt caused, as while a font is read; main() reports the interrupt
            say(str(exc))
        return EXIT_PREFLIGHT
    if args.verbose:
        say(f"setup: fonts in {font_dir}; {library_versions()}")
    try:
        register_fonts(font_dir)  # ahead of the analysis: pasteable() looks up what they can print
        if args.check:
            return check(args)
        out = build(args, font_dir)
    except (OSError, ValueError, RuntimeError, LayoutError, InputError, ImportError) as exc:
        if INTERRUPTED:  # an error the interrupt caused; main() reports the interrupt
            return EXIT_INTERRUPT
        if isinstance(exc, ImportError):  # a module the preflight found whose own import fails, as svglib without lxml
            root = (exc.name or "").partition(".")[0]
            package = MODULES.get(root, f"python-{root.lower()}")
            why = f"cannot import {exc.name} (pacman: {package})" if root else f"cannot import: {exc}"
            if (exc.path or "").endswith(".so"):  # it is there but does not load, as without a library it links to
                why = f"cannot import {exc.path}: {str(exc).removeprefix(f'{exc.path}: ')}"  # the reason may name it
            say(why)
            return EXIT_PREFLIGHT
        done = f" (after writing {written()})" if WRITTEN else ""  # the summary's step can fail once the PDF is in
        say(f"{'check' if args.check else 'build'} failed: {exc}{done}")
        return EXIT_FAIL
    print_path(out)
    return EXIT_OK


def print_path(path: Path) -> None:
    """Print a path on stdout as its bytes, so a name that is not UTF-8 prints as written; a closed stdout loses it."""
    if (stream := sys.stdout) is None:
        return
    try:
        if (raw := getattr(stream, "buffer", None)) is None:  # a text stream without bytes below it
            print(os.fsencode(path).decode("utf-8", "replace"), file=stream, flush=True)
        else:
            stream.flush()
            raw.write(os.fsencode(path) + b"\n")
            raw.flush()
    except OSError:  # the PDF is written; a closed pipe or descriptor only loses the path line
        silence(stream)


if __name__ == "__main__":
    try:
        _status = main()
    except SystemExit as _stop:  # a usage error check_args() found
        _status = _stop.code if isinstance(_stop.code, int) else EXIT_USAGE
    # Its files are gone: skip teardown, which restores default signal handlers and can crash a half-loaded extension.
    leave(_status)
