# gtr9-postboot-log-analysis

**Version 7.42.0** · [Changelog](CHANGELOG.md) · [Post-boot log analysis guide (PDF)](README.pdf)

Build a post-boot report for a GTR9 Pro running CachyOS. `build_report.py` reads `cachyos-bugreport.log`, a [ry-verify](https://github.com/ryanmusante/ry-verify) JSONL log and an optional [ry-install](https://github.com/ryanmusante/ry-install) JSONL log. It contains analysis rules and computes results from the inputs. No results are embedded in the script.

The report opens with findings, evidence and actions, followed by system health, boot timing, dmesg, the journal, verification and, if supplied, installation results.

**Inside the PDF.** The guide explains which logs belong together, how to read incomplete comparisons and how the boot timeline handles clock changes. Sections 8 and 9 cover evidence and privacy limits.

## Quick Start

> [!WARNING]
> The **generated report** embeds the original logs, including unmasked identifiers, unless you pass `--no-attach`. Review the visible text before sharing. The [documentation PDF](README.pdf) is a separate guide.
> Run `cachyos-bugreport.sh` as root and answer **no** when it offers to upload the log.

```fish
sudo pacman -Syu --needed python-reportlab python-matplotlib python-svglib python-pillow ttf-ibm-plex
chmod +x build_report.py
sudo cachyos-bugreport.sh
~/src/ry-verify/ry-verify.fish --verify
./build_report.py --bugreport cachyos-bugreport.log \
    --verify (path sort ~/ry-install/logs/*/verify-*.jsonl)[-1] \
    --install (path sort ~/ry-install/logs/*/install-2*.jsonl)[-1]
```

Run these commands from the directory containing `build_report.py`. The builder writes `post-boot-log-analysis-<capture date>.pdf` there. A later report for the same capture date overwrites the first. Use `--out` to keep both. If the builder produces no PDF, check the error message and [exit code](#exit-codes).

- `cachyos-bugreport.sh` writes `cachyos-bugreport.log` to the current directory.
- `~/src/ry-verify/ry-verify.fish` is where ry-verify's README clones the script, and ry-verify logs to `~/ry-install/logs/<date>/`.
- `install-2*.jsonl` matches the full installs' logs, which ry-install writes to the same tree, and leaves out the `install-file-*.jsonl` logs of one-file redeploys, which `--install` also takes. To omit report section 9, remove the `--install` line and the trailing backslash on the preceding line.
- `uv run build_report.py …` (pacman: `uv`) installs the Python dependencies in place of the pacman packages and needs no executable bit. The fonts still come from `ttf-ibm-plex`.

## Requirements

| Requirement | Detail |
|---|---|
| OS | CachyOS or Arch Linux with its own packages (Python 3.14, fish 4.9); CachyOS runs Quick Start and [Verify](#verify) as written, and Arch, which lacks `cachyos-bugreport.sh` (only CachyOS's `cachyos-settings` ships it), builds the report and runs Verify on a bug report and logs copied from a CachyOS system |
| Python | 3.12 or newer; 3.12, 3.13, and 3.14 as tested, which build the same PDF — byte for byte where they link the same zlib build |
| Libraries | at least ReportLab 5.0, matplotlib 3.11, svglib 2.2, and Pillow 12; ReportLab 5.0.0, 5.0.1, 5.1.0, 5.1.2, and 5.1.3, matplotlib 3.11.0 and 3.11.2, svglib 2.2.0, 2.3.2, 2.4.0, 2.5.0, and 2.6.0, and Pillow 12.0.0 and 13.0.0 as tested |
| Fonts | the 9 IBM Plex TTF files named at the top of the script — `ttf-ibm-plex` on CachyOS and Arch, `fonts-ibm-plex` on Debian |
| Inputs | `cachyos-bugreport.sh` from cachyos-settings 1:1.4.1-1 and 1:1.4.9-1 as tested, and the layout and redactions it writes in 1.4.2 to 1.4.8; ry-verify 7.265.0 to 7.312.0 as tested; ry-install 7.304.0 to 7.312.0 as tested (7.304.0 and 7.305.0 logs as their source writes them); [Cross-Checks](#cross-checks) flags a ry-verify or ry-install log outside its range; a bug report states no cachyos-settings version, so only its 7 sections are checked |
| The report's Section 3 commands | fish, `sudo`, and systemd's `systemctl`, `journalctl`, and `coredumpctl`; the Wi-Fi P2P task also runs NetworkManager's `nmcli`, the JACK server task `pacman`, and the failing-drive task `smartctl`, which inxi reads a drive's health with |
| Lint | ruff 0.17.5 to 0.17.6 and 0.17.8, ty 0.0.101 to 0.0.115, and ty 1.0.0, 1.1.0, 1.3.0, and 1.5.0 as tested |

## Usage

The PDF's path, `--help` (`-h`), and `--version` are the only output on stdout; messages, the `--check` report, and `--verbose` go to stderr.

- `--bugreport PATH` — required; the log `cachyos-bugreport.sh` writes
- `--verify PATH` — required; the JSONL log of a ry-verify `--verify` run (`verify-*.jsonl`); a `--check` log is refused
- `--install PATH` — optional; the JSONL log of a ry-install run (`install-2*.jsonl` of a full install, or `install-file-*.jsonl` of a one-file redeploy), which adds the report's Section 9 and its findings
- `--out PATH` — the output PDF; default `./post-boot-log-analysis-<capture date>.pdf`, dated by the ry-verify start when no capture date can be read, else `undated`; under `--brief`, `-brief` comes before `.pdf`
- `--brief` — the report's cover, contents page, and Sections 1 to 3 only, about 6 pages, for paper
- `--json PATH` — also write the findings as a [JSON Summary](#json-summary)
- `--compare PATH` — compare with an earlier run's [JSON Summary](#json-summary)
- `--no-attach` — leave the inputs out of the PDF
- `--fonts DIR` — the directory with the 9 IBM Plex TTF files; the default search covers `/usr/share/fonts/TTF`, `/usr/share/fonts/truetype/ibm-plex`, and `$XDG_DATA_HOME/fonts`
- `--check` — run the preflight, parse the inputs, run the parser cross-checks, and stop
- `--verbose` — report the setup (the font directory and the Python and library versions), the parse, the analysis, the charts and their warnings, each layout pass, and each file written
- `--version`, `--help` — print the version or the usage; both work without the Python dependencies

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | built, or the inputs parsed under `--check` — a differing cross-check is reported, not an error |
| `1` | build or check failed — an input in the wrong format (a ry-verify log of another mode, or a ry-install log of neither install mode, among them), a `--compare` file that is no summary, logs that name more than 32 home directories, a current directory that no longer exists, an unsettled layout, an unresolved page reference, a figure svglib cannot convert whole, or an output that cannot be written (the default PDF name when it names a directory, a symbolic link, anything else that is not a regular file, one of the inputs, or the `--compare` summary, or when `--json` names it, among them); or `--help` or `--version` text that a closed, full, or broken stdout cannot take |
| `2` | usage error — a missing `--bugreport` or `--verify`; an unknown option; `--out` or `--json` naming a directory, a symbolic link, anything else that is not a regular file, or one of the inputs; `--json` naming the `--out` PDF, or `--out` the `--compare` summary; `--check` with `--out`, `--brief`, `--json`, `--compare`, or `--no-attach`; an invalid `SOURCE_DATE_EPOCH` (see [Environment Overrides](#environment-overrides)) |
| `3` | preflight failed — a Python module, a font file, or an input file is missing or unreadable, an input is no regular file, or a font file is no TrueType font; in a build, not under `--check`, also a module that matplotlib or svglib needs, as `numpy` or `lxml`, that cannot be imported |
| `130` | interrupted by Ctrl-C, `SIGTERM`, or `SIGHUP` — nothing is written, unless the PDF, and after it the summary, had already replaced its target, which the message names; a signal ignored at the start, as `nohup` ignores `SIGHUP` and a script's `&` job `SIGINT`, stays ignored |

When the JSON summary fails after the PDF has replaced its target, the exit `1` message names the PDF. A signal that arrives while Python itself starts, before the script runs, or while the script imports `__future__` and `signal`, is Python's to handle.

## Environment Overrides

Two variables change a build; no `matplotlibrc` applies, nor ReportLab's `RL_*` variables, though a value ReportLab rejects there still exits `1` as it loads, with ReportLab's reason; no `~/.reportlab_settings` or `~/.reportlab_mods` file and no `reportlab_settings` or `reportlab_mods` module runs.

- `SOURCE_DATE_EPOCH` — dates the PDF in place of the capture time (else the ry-verify start); a whole number of seconds up to 253402300799 (9999-12-31) in at most 20 digits, and any other value exits `2`
- `XDG_DATA_HOME` — its `fonts` directory joins the default font search; `~/.local/share/fonts` when unset or relative

## The Report

The report has a cover, a contents page, 8 sections (9 with a ry-install log), and 2 appendices.

| Part | Content |
|---|---|
| Cover | the verdict; counts of findings by severity, watch items, dmesg lines and journal entries (a dash for a log of which no line could be read), ry-verify `FAIL`, `WARN`, and `GEN_FAIL`, and the ry-install run's `FAIL`, `WARN`, and `DEFER` rows (without a whole run summary, the `FAIL` and `WARN` counts its footer states, else its records' but the `DO NOT REBOOT` banner); tiles for the error classes, boot to root mount, unit failures, GPU memory, and temperatures; the uptime strip; the action checklist |
| Contents | sections and figures with their pages, a reading guide, and the severity levels |
| 1 Summary | key facts and the register of findings that call for action |
| 2 Findings | a card for each bug-report finding that calls for action, then the watch items and settings |
| 3 Actions | each action with its fish commands, if any, one line each |
| 4 System health | the ry-verify and ry-install results, the hardware checks, and the CPU scheduler, each with its result, detail, and source; the lines each error class matched in dmesg and in each journal boot |
| 5 Boot | the boot chart and boot activity by subsystem, the milestones and captures with the step between them, and the longest pauses in dmesg during the boot's burst |
| 6 dmesg | each subsystem's lines per boot phase and after the boot, its lines with failure keywords, and the rules they match; the chart and the messages after the boot; the sources with failure keywords; repeated warnings |
| 7 Journal | an overview per boot, the timeline, entries by process, repeated warnings, the messages new in the current boot, and the unit failures systemd logged |
| 8 ry-verify | results by section, failures and warnings grouped by section with ry-verify's hints, and notes |
| 9 ry-install | with a ry-install log: the run and its result, the run summary with the finding each row makes, the `FAIL`, `ERR`, and `WARN` records by step and section, and the manual steps the run leaves |
| Appendix A | the `INFO` findings, each with what it means |
| Appendix B | the inputs with their full SHA256, the parser cross-checks, and the method, including where each finding's advice comes from |

**The cover** — the title, verdict, and counts stand on a navy ground, the rest on a white sheet below. The verdict reads Healthy only where dmesg and the journal were read in full: dmesg holds a line, both journal sections and the package list behind them are there, which a file cut short lacks, no section comes twice, and the parser could read every line; else, beside a `HIGH` or `MED` finding too, its summary says what is missing and counts what was not read. The uptime strip marks the boot phases, the first line of each bug-report finding that calls for action, the ry-verify run, and the bug-report capture; its caption names the findings it leaves out, those whose first line can be one without a time since kernel start. The action checklist gives each action the findings it answers and its completion test; one too long for the cover runs onto the next page.

**Every page** — the footer names the generator, the capture date (else the ry-verify run's date, labeled so), and the first 8 hex digits of each input's SHA256. Past the cover, the running header names the machine, the `HIGH`, `MED`, and `LOW` counts, and the section.

**Print** — navy and its tints carry the headings, the table heads, the cards, and the charts, and each prints as a gray of its own. A severity reads from its mark — filled, half-filled, or open — or from its chip's word, never from a color alone.

**The file** — the PDF opens with its bookmarks shown, names the machine and the capture date in its title (the ry-verify start's date when none can be read, else `undated`, as in the default file name) and the project as its author, and states its language.

## JSON Summary

`--json PATH` writes the run as JSON in ASCII, schema 1:

- `schema`, `generator`, `day`, and `captured`
- `machine` and `kernel`
- `inputs` — each input's file name, bytes, and SHA256
- `ry_verify` — version, profile, mode, the result in the report's words, the exit as text, `exit_code` as a number or null, and the totals
- `ry_install` — null without a ry-install log, else version, profile, mode, `file` (the one an `--install-file` run redeploys, a home directory as `~`, else null), the result, the exit as text, `exit_code` as a number or null, and the run summary's rows per result
- `findings` — ID, rule key, severity, title, first line, and the evidence lines counted per log, inxi section, and journal boot; a ry-verify log from another machine, installation, or boot is the one finding under the key `verify-pairing`, a paired run that did not finish adds one under `verify-unfinished`, and a paired log that lacks records its run counted one under `verify-unlogged`; a ry-install finding's key starts `install-`: a row's result and check (`install-FAIL-services-enable-units`), a status's records (`install-WARN-records`), `install-pairing`, `install-pair`, `install-unfinished`, or `install-boot-critical`
- `watch` — the watch items and settings
- `actions` — IDs, titles, the findings each answers, and the completion tests

`--compare PATH` reads an earlier summary's `schema`, `day`, `generator`, `machine`, and the `mode` and `file` in its `ry_install`, and each finding's `id`, `key`, `severity`, and `title`, with its `dmesg`, `inxi`, `journal_current`, and `journal_previous` counts. Findings match by `key`; ry-verify findings match by status, phase, and section; ry-install findings by result and check.

- The register gains a Change column: new, worse, better, or same. A finding that was `INFO` is new.
- A line under the register names the findings resolved since: gone, or lowered to `INFO`; it names the first 8, each title cut to 70 characters, and counts the rest.
- The verdict counts the new and the resolved findings.
- A summary from another machine is named as such, when inxi names the machine in both runs.
- When this run's ry-verify log comes from another boot or machine, the earlier run's ry-verify findings are counted as not compared, as are its `install-pair` finding and, if the bug report names no root file system, its `install-pairing` finding, each unless this run makes it too; so are its ry-install findings when this run reads no ry-install log or one of another system, and its bug-report findings whose lines were all in logs this run lacks: a dmesg that does not hold the boot or of which no line could be read, an inxi section that lists nothing or, for a drive that failed its SMART health test, states no health for a drive, or a journal with no entries, without a boot's section, or with a line that could not be read.
- When this run's clocks leave open whether its ry-install run ended before its ry-verify run started (see [Boot Timeline](#boot-timeline)), the earlier run's `install-pair` finding is counted as not compared, unless this run makes it too.
- When this run's ry-verify run stopped before a phase's checks or did not finish one, or its log lacks records of one, the earlier run's ry-verify findings of that phase are counted as not compared, as are its ry-install findings when this run's ry-install result is `PREFLIGHT`, interrupted, or unknown, its exit is `5`, as another run held the lock, or its log lost the run summary or the end of it, each unless this run makes it too.
- When a `FAIL` or `WARN` record of this run's ry-verify run says that it skipped a check or could not make one, as once its sudo cache lapsed, or an `OK` or `INFO` record reads `unverified`, `undetermined`, or `cannot query`, the earlier run's ry-verify findings of that section are counted as not compared, each unless this run makes it too; so are those of the static boot configuration when ry-verify detected no root UUID to match there. An `INFO` record of a check that did not apply, as the mode of a file on a vfat ESP, holds nothing back.
- When this run's ry-install log is of an `--install-file` run and the earlier run's of a full install, the earlier run's ry-install findings other than `install-pair` and `install-pairing`, which concern the logs' pairing rather than the install's outcome, are counted as not compared, each unless this run makes it too. So are they when the earlier run's log is of another file's redeploy, or of one its summary does not name, even if this run makes a finding under the same key, which is new then. So are they, each unless this run makes it too, when this run found its file unchanged and skipped the post-hook.
- When this run's ry-install run summary marks a step `SKIP`, which did not run (as the steps after a boot-critical failure), the earlier run's ry-install findings of that step are counted as not compared, each unless this run makes it too. So is the finding a status's records made without a whole run summary, which names no step, when this run's run summary shows a row of that status, or a `DEFER` row for `WARN`, as the row can report the same failure.

## How It Works

### Parsing

**Bug report** — the log is split at the separator lines `cachyos-bugreport.sh` writes, and its lines are numbered as `rg -n` numbers them. The capture time comes from the `date` line in the C locale or any English locale glibc ships; in another language it is not read, and the cover and the JSON summary give the line as written.

**dmesg lines** — a line without a timestamp continues the message above it. One before the first timestamp continues none: it is counted in the cross-checks and named wherever the report totals the log's dmesg lines, the cover's count strip aside, or says that none logs or repeats a failure keyword.

**Journal entries** — an entry carries no year, so each takes the latest year that puts it at most a day after the capture time and, as a boot can last over a year, at most half a year after the entry below it; a stamp more than half a year before the entry below it, as of a clock that was reset, dates none above it. Without a capture time the parser can read, the newest entry stands in for it, in the year that puts it within half a year of the ry-verify start: its header's timestamp, else the first one of a record that can be read. Without either, the report prints the journal's dates without a year and compares no ry-install run with them: that run can lie years back, so its log's timestamps do not date the journal. Journal lines the parser cannot read (another locale's month names, say) are counted in the cross-checks and named wherever the report totals the log's or a boot's journal entries, the cover's count strip aside, or says what a boot did not log.

**ry-verify log** — the parser reads the header, footer, phases, sections, and every `OK`, `INFO`, `WARN`, `FAIL`, and `ERR` record. As ry-verify counts them, `ERR` is a `FAIL`, and a generator failure is a `GEN_FAIL`. Phase banners, the summary lines that close each phase and the run (`Results: …`, `Combined (…)`), the notice a signal logs, and the `ERR` lines ry-verify does not count are no results, and the hardware-mismatch warning is no finding. In either JSONL log, a last line that no newline ends and that does not parse, as a full disk or a kill leaves it, is left out, as is a record a full disk cut short when the run's footer then lands on its line; that footer is read.

**Totals** — the run's totals come from a footer that counts every record (a finished run's, or an interrupted one's from ry-verify 7.257.0), else from the combined record, else from the phase records plus the records of a phase without one.

**Result** — the ry-verify result reads in the words of ry-install's verdict: `PREFLIGHT` for exit `3`; `FAIL` for a counted `FAIL` or `GEN_FAIL`, and for a failing exit the counts do not explain; else `PASS-WITH-WARNINGS` or `PASS`. An interrupted run reads interrupted, and a log without a footer or an exit code reads unknown; in a paired log either is a `LOW` finding, as the log says nothing of the checks past its last record, and the rerun answers it. The rerun also answers the finding of a paired log that lacks `FAIL`, `GEN_FAIL`, or `WARN` records the totals count, as ry-verify logs nothing after a failed write (a full disk, say) but counts on: `MED`, or `LOW` for `WARN` alone.

**ry-install log** — the log of an `install` or `install-file` run, with the ry-verify log's header and footer: the parser reads the section markers (`=== … ===`) and progress steps (`PROG_STEP_START`), the run summary's `PHASE_RESULT` rows, its `MATRIX_RENDERED` counts and verdict, and every `OK`, `INFO`, `WARN`, `FAIL`, and `ERR` record but a signal's notice; the report's Section 9.3 lists the `INFO` records that open `Manual step:`. Without a whole run summary (without rows, or without the `MATRIX_RENDERED` record that closes them, which a run logs unless a signal ends it or a write fails), the `FAIL` and `WARN` counts the report gives are the footer's, as ry-install keeps them: a message's continuation lines and the `DO NOT REBOOT` banner count nothing (a log without a footer counts its records but the banner). The result is the run summary's verdict; without one (an `--install-file` run prints none), it reads as ry-verify's does, from the exit and the rows (or, without rows or their end, the `WARN` count), with `FAIL-BOOT-CRITICAL` for exit `4`. An interrupted run reads interrupted, and a log without a footer or an exit code reads unknown. Without a footer, the log does not hold the run's end: the report gives the time of its last record, by that name, and the timeline the run's start alone.

### Pairing

The pairing checks (see [Cross-Checks](#cross-checks)) tell whether the ry-verify log describes the captured boot. When one differs, the log comes from another machine, installation, or boot: its `FAIL`, `GEN_FAIL`, and `WARN` records make no findings, its `OK` records lower none, and none is cited. One `LOW` finding takes their place, titled by the first difference. The finding's action, first on the checklist, is the ry-verify rerun alone, with a note to capture the bug report again after a reboot.

A ry-install log describes the captured system when the CPU vendor it detected matches inxi's and its root file system matches the bug report's, or a paired ry-verify log's when the bug report names none. When one differs, one `LOW` finding takes the place of every other the log would make — its rows', its records', its result's, and its pairing's with ry-verify — and its action lists this system's ry-install logs. A log of another version or profile than ry-verify's, or one that ended after ry-verify started, adds one `LOW` finding, which a rerun of the pair answers; when only its end differs, the ry-verify rerun alone answers it, after a reboot and a new capture of the bug report.

### ry-install Findings

- A run summary's `FAIL` row is a `MED` finding and a `WARN` row a `LOW` one, quoting its check and evidence; a later row of the same result and check gets a numbered key.
- A `DEFER` row is `LOW` until the captured boot starts after the install ends, by every reading of its end, or by every one of its start and one of its end, as no run outlives its boot: in each UTC offset the journal can print it in, and on each clock that can have stamped it (see [Boot Timeline](#boot-timeline)); its step has applied then, and the row is `INFO`.
- Without a run summary, or with one a failed write cut, the `FAIL` and `WARN` records, the hardware-mismatch warning aside, make one finding per status ry-install counted, `MED` and `LOW`, which cites the footer too for the records the log lacks; a failing exit makes the `FAIL` one even uncounted.
- A `FAIL-BOOT-CRITICAL` result (exit `4`) or a `DO NOT REBOOT` record, which an interrupted run can log too, is a `HIGH` finding; an interrupted run, or a log without a footer or an exit code, is a `LOW` one.
- The findings get no cards: the register links a row's finding to its row in the report's Section 9, the record counts of a log without one to Section 9.2, and the others to Section 9.

### Rules

Each rule names a message class: where it appears, the patterns that recognize it, its severity, what it means, and what to do.

- The first matching rule claims a line. A systemd entry that gives a unit the result `oom-kill` counts as an out-of-memory kill as well, as it is all the capture holds of a kill by systemd-oomd.
- `cachyos-bugreport.sh` redacts the login, the host name, and Wi-Fi network names wherever they stand as words, so a login such as `dev` hides a word of a kernel message. The rules, the counts, the facts, and the actions read a line with the login put back, the one the home directories in the ry-verify and ry-install logs name most; quotes keep the placeholder. No log gives the other names: any placeholder passes for `dev` before a block device's name or in a `p2p-dev-` one, and for `Link` in `Link is Down`, but a name that is another word of a pattern still hides its line.
- A kernel call trace is a `NOTE` within 50 lines below the line that heads it: a splat, an OOM report, a hung task, a failed allocation or register access, a task that holds up a suspend, RCU, or an io_uring exit, a SysRq request, or, where one event prints several traces, the `task:` or `NMI backtrace` line above each. Any other trace makes a `LOW` finding, as a hard lockup's does in the previous boot's journal, which lacks its first line, logged at emergency level. A trace that dmesg and the current boot's journal both hold is judged by dmesg, save one among the first 50 lines of a dmesg that has lost the boot: where no line there heads it, that line can be lost too, so it is a `NOTE` in dmesg, and the journal judges its own copy. A boot's journal section can start inside an event too, as journald drops its oldest files: its first trace is a `NOTE` where that event's lines (modules, process, registers) reach up to the section's start, at most 5 s earlier.
- A rule with context patterns also claims the other lines of the same event, within 3 lines after a line it claims and from the same source.
- A systemd `Failed to start` line goes with the unit whose result the same manager logged right before it, as it can name the unit by its description alone.
- A rule that cites ry-verify quotes its last record about the same setting, whatever its status.
- A ry-verify `OK` record that shows a finding's mitigation lowers it to `INFO` and is cited — unless a `FAIL`, `GEN_FAIL`, or `WARN` record about the mitigation contradicts it, or, for a rule with `covers="ids"`, the record and the sub-heading above it leave out a device the evidence comes from or an evidence line names none.
- A rule limited to the shutdown window matches the previous boot's entries within 15 s of its last one, after its clock last went back by more than a minute, when those hold a line only a stop sequence logs.

### Counting

**Subsystems** — a dmesg line belongs to the subsystem its wording names (a DRM function tag, an I/O error, an OOM kill, a kernel splat), else to the one its prefix names, else to Other; an indented line belongs to the message above it, but for a disk's partition line (`nvme0n1: p1 p2`), which the kernel indents though it is a message of its own. A journal entry belongs to the process that logged it.

**Sources** — kernel splats, OOM kills, machine checks, block-layer errors, file-system messages that name their device, and lines with a DRM function tag (`[drm:…]`) have sources of their own. Any other line's source is the text before its first colon and space, less a closing `(bug)` or PID (`GameThread[4000]` reads `GameThread`), when that is at most 40 characters and 3 words (such as `usb 1-4`), else its first word, cut at 40 characters. The source table lists 10 sources: those of findings that call for action first, then those no rule explains, then explained ones.

**Failure keywords** — 53, matched case-insensitively as whole words:

```text
fail · failed · failure · failures · error · warn · warning · unable
cannot · can't · could not · couldn't · not supported · unsupported
not found · no such · denied · invalid · timeout · timed out · abort
aborted · aborting · crash · crashed · panic · oops · bug · taint · taints
tainting · call trace · segfault · fault · faults · io_page_fault · killed
refused · reset · hang · lockup · stall · stalls · corrupt · corrupted
corruption · mismatch · deprecated · unknown · lacking · kaput
critical temperature · hardware protection
```

**Counts** — counts are of messages: a continuation belongs to its entry. Lines and entries with a failure keyword are counted per log, boot, subsystem, source, and process, those a `NOTE` rule claims aside.

**Repeats** — repeated warnings group messages whose text differs only in numbers and hex values after the first word, or in a PID or `0x` value in it; each table lists the 10 most frequent. The messages after the boot group the same way and list the first 10 in order of their first line. The boot comparison lists the 10 most frequent messages of the current boot that the previous boot did not log, as far as its lines could be read.

### Boot Timeline

**Boot phases** — the kernel runs until it starts init, the initrd until the switch to the root file system, and userspace until the boot's burst of dmesg lines ends; a phase dmesg does not bound is left out.

**Burst** — the burst ends at the first 30 s pause after the last milestone, in a window of 600 s from the kernel start or from the latest start of init, root mount, or root switch; a capture 30 s or more after dmesg's last line, by the kernel-start estimate or else by inxi's uptime, shows a pause there. Without a pause, the burst is cut at the window's last line, and userspace lasts at least its span (≥).

**Lost boot** — a ring buffer whose first line comes more than a second after the kernel start has lost the boot: the boot charts, phases, milestones, pauses, and the lines after the boot are left out, the abnormal-reset and the hardware-error class, whose lines the journal sections leave out save for a hardware error the firmware reports, each count as not checked in dmesg unless it still shows one, and the report's Section 5 says where dmesg starts.

**Kernel start.** A kernel message logged exactly once in both dmesg and the current journal constrains kernel start to the journal’s one-second interval. A message emitted while journald is inactive gives only an upper bound. The parser intersects the intervals from messages within five seconds of the first two-sided bound. It takes the midpoint as the estimate and half the width as the initial uncertainty.

Later messages cannot safely narrow the interval. The CPU clock used by dmesg receives no time-server corrections. Its drift relative to the journal can reach 100 ppm (8.6 seconds per day), which the uncertainty includes. systemd-timesyncd gradually corrects offsets below 0.4 seconds.

Exclude messages after the first suspend or hibernation entry. Independently, exclude timestamps before the last clock step in the current journal. The parser infers a step under any of these conditions.

- An entry precedes the previous entry by more than a minute, as with an NTP correction or the end of daylight saving time.
- A message’s bounds differ from earlier bounds since the prior step by more than drift and gradual correction can explain. This includes forward steps, smaller backward steps and changes between sparse entries.
- An entry predates the inferred kernel start.
- The previous boot’s final entry falls up to one hour after that start, and every entry above the matched messages falls beyond that hour. This can happen when daylight saving time ends during a logging gap.

Entries before the first confirmed post-step entry have no elapsed time. The uptime strip omits findings whose first line may fall there. If capture time minus estimated kernel start differs from inxi’s minute-resolution uptime by more than a minute plus the uncertainty, the parser discards the estimate. A clock step after the last message or a missing sleep interval may explain the discrepancy.

**Runs** — where a ry-verify or ry-install run lies against the captured boot is decided once, for the timeline, the uptime strip, the boot chart, the pairing checks, and the `DEFER` rows alike. The run is placed before or in the boot, and timed, only where every clock that can have given its stamps agrees. One stamp can place both, as no run outlives its boot, but where the start reads before the boot and the end in it, two clocks gave them, and the run is placed by neither. Two gave them also where the end is stamped before the start: that run gets no time, and its end alone does not place it before the boot. A run also gets no time where it started before the estimate by less than its ±, or where the logs place it on the other side of the kernel start than the estimate does. A ry-verify run left without a time is in the timeline table only. These clocks, less than a day apart, are:

- the one at the capture, whose kernel start is the estimate, else the capture time less inxi's uptime, to the minute (to the hour where neither a kernel message in both logs nor a UTC offset on the `date` line rules out a daylight saving change since), and in either case lies between the previous boot's last journal entry and the captured boot's first stamp, save, beside an estimate, for a run logged in another UTC offset than the `date` line's, as a daylight saving change since those entries can hide in the ±; a capture stamped before the estimate shows that this clock was set back since, so the estimate times neither it nor a run
- each one that shows in the journal before that clock's last step, up to the first entry known to follow its own step
- the previous boot's, where its last journal entry is stamped after the captured boot's kernel start: one of those before a step, or, stamped after the start on all of them, another one, which can have given any later stamp up to a day on

journalctl prints the journal in the time zone of the capture, so a run logged in another UTC offset is read in the one the bug report's `date` line states (`-03` or `UTC`, say; an abbreviation such as `EST` states none), and the timeline shows it so. Where the two lie up to an hour apart, a daylight saving change can have left the offset of earlier entries as logged: the run is read both ways, unless inxi's uptime bears the kernel start out. Where the `date` line states none, a ry-install run is read in ry-verify's offset too.

**Sleep** — dmesg's clock stops in deep sleep (S3) and in hibernation, and runs on in suspend-to-idle (`s2idle`). The chart of dmesg after the boot marks each sleep the kernel did not give up. Past one that stopped the clock, the uptime strip times a finding by the journal alone: by the stamp of its first line, or, where dmesg alone holds that line, by the stamp of the next kernel message in both logs, less dmesg's time between the two, unless a sleep lies between them. A ring buffer that has lost the boot can have lost such a sleep with it. It counts as having lost one where the kernel start its messages give comes later than the one inxi's uptime gives, by more than the ± of both (a clock set back since the last message looks the same), and where it holds a sleep's exit line without the entry line, which names a suspend's mode. Then there is no kernel-start estimate, the strip leaves the findings out, and the report's Sections 5 and 6.1 say that a sleep is possibly not counted. Where inxi lists `s2idle` as the only suspend mode, though, the messages past a suspend's lone exit line do bound the kernel start.

### Cross-Checks

Appendix B.2 and `--check` report:

- Compare each ry-verify phase total with its records, combined totals with the footer and individual records with a complete footer. For a finished run, also compare the exit code with the counts.
- ry-verify's version against the range [Requirements](#requirements) names as tested
- every dmesg line as a message, a continuation, or an unread line, and every journal line as an entry, a continuation, a marker, or an unread line
- the kernel messages paired between dmesg and the journal, which must agree on the kernel start, slew and drift aside, and how many earlier ones a clock step left out
- the 7 sections `cachyos-bugreport.sh` writes, each once; a later block of a section, as two joined reports hold, is named and not read

The pairing checks apply where both logs state the fact:

- the CPU vendor ry-verify detected (the mismatch warning, else `HARDWARE_MATCH`, logged from 7.251.0) against inxi's
- its root file system against the bug report's
- its kernel release (`KERNEL_RELEASE`, logged from 7.265.0) against the bug report's
- the kernel command line tokens it checked, and any it names as following one, against the bug report's `cmdline:` line, where a token `cachyos-bugreport.sh` redacted, as `resume=UUID=<uuid-redacted>`, stands only for a token it could hide
- its start against the kernel start, in each UTC offset and on each clock it can be read in (see [Boot Timeline](#boot-timeline)); where one reading of it, or of the run's end, puts it in the boot and another before it, the run counts as the boot's, and the check names that reading
- without a kernel-start estimate, its start against the previous boot's last journal entry, which leaves the check open where that boot's clock ran ahead of the captured one's, and out where the run's two UTC offsets disagree on it

With a ry-install log, they also report:

- its version against the range [Requirements](#requirements) names as tested (7.304.0 to 7.312.0)
- its run summary's rows against the counts its `MATRIX_RENDERED` record states, or that a failed write cost the log that record
- the CPU vendor it detected against inxi's, and its root file system against the bug report's, else a paired ry-verify log's
- its version and profile against ry-verify's
- its end against the kernel start and against ry-verify's start, each where the clocks settle it; without a footer, the log's last record settles the second only when it comes from an earlier boot or follows that start

### Quotes and Actions

**Quotes** — a line reference names its log: BR is a line of the bug report, VJ a line of the ry-verify log, IJ a line of the ry-install log, blank lines counted. A card quotes each evidence line as logged, a journal entry without its host name, and with its date only where the entries of its boot fall on several days, and its Lines row gives their line numbers; the message tables of the report's Sections 6 and 7 quote a message logged once as logged and repeats as their template, and give counts, not line numbers.

**Sources** — a finding's meaning and advice come from its rule in `RULES`, written for this host, or from the ry-verify or ry-install record it quotes; its commands come from that rule's task, the evidence, a rerun, or the hints those tools logged. Nothing is looked up online.

#### Investigating failures

Every `HIGH`, `MED` and `LOW` finding has an action. Complete journal lookups while still in the captured boot. With `journalctl`, `-b` selects the running boot and `-b -1` selects the previous boot. Rebooting changes both references, so the checklist places an action that calls for a reboot last.

|Evidence|Journal lookup|
|---|---|
|Failed system unit|Use the unit’s logged name with `-u` and select the boot in which it failed. `journalctl -b` selects the current boot and `journalctl -b -1` the previous one. A masked identifier can match any text.|
|Failed user unit|Search `USER_UNIT` and `_SYSTEMD_USER_UNIT` for the complete name, regardless of whose manager logged it. For a masked name or one too long for a line, `journalctl -F USER_UNIT` lists candidate names.|
|Kernel error|Search the kernel journal with `journalctl -k` for the affected boot, starting at warning priority and including more severe entries. Extend the search to notice for a taint, recorded ext4 errors or ntfs3 damage markers. Include info for btrfs error counts or firmware records of previous-boot errors.|
|Unit OOM result|Look up the affected boot with `-u systemd-oomd`. Its notices identify what it killed and why.|

#### Rerunning ry-verify

The checklist runs the script with `--verify`. It uses the absolute path in the log header, shortening a home directory to `~`. The command must fit one line. The path must need no masking, contain no whitespace except single spaces and have no character that displays as `U+FFFD`. Otherwise the command uses `~/src/ry-verify/ry-verify.fish`.

The checklist puts `sudo -v` before verification if sudo stopped the run or its cache expired. If the stopping record says `sudo -v` cached nothing, the checklist uses `sudo true` instead.

For a paired log, comments above the rerun show the stopping record, a reminder to free space if records are missing, checks skipped after cache expiry, and up to six suggestions or notes in log order. The report counts the rest. Each hint cites the record under which ry-verify logged it.

A `FAIL` or `WARN` record qualifies as a suggestion when a dash, parenthesis or semicolon introduces a restart, a ry-install rerun or a command using `systemctl`, `journalctl`, `coredumpctl`, `findmnt`, `chown`, `chmod`, `mount` or `iw reg`. Report section 8.2 quotes fixes expressed in other words. Hints giving a command after `Run:` or `Install missing:`, or a `sudo` command after a dash, also qualify. Other hints are notes.

#### Rerunning ry-install

After `sudo -v`, the checklist uses the same script-path rules, falling back to `~/src/ry-install/ry-install.fish`. Full installs take no arguments. For a single file, the header’s `--install-file` arguments must also satisfy the display rules and fit on one line with the command. Otherwise a comment points to the header line containing the arguments.

Above the action, the checklist shows up to six `FAIL` and `WARN` rows, or up to six records without a run summary, and counts the rest. This evidence also appears when a reboot or verification replaces the rerun. A file whose bytes are unchanged can pass a redeployment without running its post-hook. Use the action and completion test together.

|Condition|Action|
|---|---|
|Only a full install can enable a unit or add its package|If a single-file log identifies this dependency, run the full install without arguments. Confirm that the summary has no `FAIL` or `WARN` rows. Redeploying an unchanged file can pass while leaving the dependency unresolved.|
|Deferred step|Reboot to apply it, capture a new bug report and run ry-verify again. In a report from the later boot the step should no longer appear as `LOW`.|
|Single-file hook awaiting boot or login|Reboot and test with ry-verify. If the captured boot already followed the run, it applied the change. In that case retain the rerun.|
|Other single-file post-hook messages|Act on the cited records manually, then run ry-verify in place of a redeployment. Check the same-boot retry rules below before deciding whether a hook still needs manual work.|
|Boot-critical failure|Reboot only after a successful rerun. For a full install, look for `PASS` or `PASS-WITH-WARNINGS`. For a single-file run, require exit `0`.|
|Full install missed a restart|A rerun can skip a failed or unconfirmed restart of systemd-resolved, NetworkManager, WirePlumber or PowerDevil. Reboot if the change is still pending, then verify. For PowerDevil this includes a failed, unfinished or skipped user `daemon-reload`. Omit the rerun unless other work requires it.|
|Unit disabled or drop-in missing|A boot cannot start a disabled unit automatically. Act on the row manually and run ry-verify. A missing drop-in needs a rerun to restore the file.|
|Restart still owed|Keep the rerun for a restart deferred while its unit was disabled or for restarts left by a run interrupted in the captured boot before its summary.|
|Interrupted single-file hook|If the file landed but its hook did not finish, rerun and then reboot. The same-boot retry rules below can let a rerun complete the change directly.|
|`nft -c` failed after an upgrade removed running-kernel modules|The checklist advises rebooting before a rerun. It omits that advice after a boot-critical failure, after an unfinished run that may have stopped during a boot rebuild, or if the captured boot already followed the run.|

#### Pending changes in the same boot

A rerun in the same boot can retry changes recorded in `~/ry-install/pending-apply`. A new boot discards that list. For the files below, the checklist keeps the rerun even when a post-hook logged a problem or the run stopped during the hook, provided the change is still on the list and the logs place the run in the captured boot.

|ry-install version|Changes retried in the same boot|
|---|---|
|From 7.311.0|Pending restarts of systemd-resolved, NetworkManager and WirePlumber, plus reapplication of `environment.d` settings.|
|From 7.312.0|The earlier retries plus live updates for NetworkManager-dispatcher, `iw-regdomain`, Bluetooth, nftables, cpupower, sysctl and udev files.|

Use the ordinary post-hook action if the run could not save the list, if the file was removed because the change succeeded or NetworkManager was absent, or if the logs cannot place the run in the captured boot.

A NetworkManager restart deferred over Wi-Fi will be deferred again over the same route. Follow the ordinary action for that record. If a masked unit blocked a restart, a reboot cannot start it. Read the quoted `INFO` record, act manually and run ry-verify.

**Tasks** — a finding no failure action answers gets its rule's task: for a drive that fails its SMART health test, a unit that failed under a redacted name, the Wi-Fi P2P device, a HID joystick, or a JACK server. An action without commands points at its finding's card.

### Figures and Missing Data

**Figures** — 5, in navy tones: the boot chart, boot activity by subsystem, dmesg after the boot, the journal timeline (on a log scale once a bar holds 20; the current boot's panel is timed from the kernel start, or on the wall clock without one or after a step of the journal's clock), and ry-verify results by section. The boot chart covers the burst and the captures up to twice its length, within 600 s of the kernel start; a capture later than the chart appears in the timeline table and on the cover's uptime strip, one before the kernel start in the timeline table only.

**Missing data** — a log section without content is one sentence, which counts any lines that could not be read; a journal whose lines could not be read adds its overview table. A journal boot of which no line could be read counts as not read, never as zero. A figure without data is left out, and its section says so.

## Privacy and Reliability

**Masking.** Quotes and tool section names use placeholders such as `[root UUID]` and `[serial]`. Masked items include UUIDs, machine IDs in journal paths, USB4 domain IDs, USB serials, drive serials in `/dev/disk/by-id`, MAC and IP addresses (IPv4 and IPv6), home directories, email addresses and NetworkManager connection names in keyfile paths, including Wi-Fi SSIDs.

Home paths in the two JSONL logs identify logins. Names at least three characters long containing a letter or underscore become `<user>` wherever they appear. This mirrors the login redaction in the bug report. A larger identifier containing the login keeps its own placeholder, such as `[email]`. The combined limit is 32 home directories. Exceeding it causes exit `1`.

**Versions and addresses.** Facts preserve versions like `1.20.3.4`. Quotes usually mask them as IPv4 addresses. Version context includes a preceding letter, digit, underscore (`_`), period (`.`), hyphen, colon, single slash or inxi’s `v:`, as in `v1.20.3.4` and `linux-firmware-1.20.3.4`. A following letter, digit, underscore or fifth number also indicates a version. Numeric URL hosts after `//` and addresses after `-`, `:` or `/` followed by a port, as in `sshd@3-10.0.0.2:22-…`, remain masked. URL host names remain visible.

> [!WARNING]
> Attachments contain the original, unmasked logs. See [Quick Start](#quick-start) before sharing a report.

**Control characters** — ANSI escapes are removed. Other control characters (tab and line feed aside), the Unicode line and paragraph separators, format characters (Unicode category Cf, such as zero-width and tag characters), the private-use characters U+E000 to U+E002, and lone surrogates from JSON escapes show as U+FFFD, as do bytes that are not UTF-8, in an input or in its file name, and a tab or line feed in a ry-verify or ry-install version, profile, or mode.

**Missing glyphs** — a character that the IBM Plex face of its text lacks is set in IBM Plex Sans, as Greek in a quote or Cyrillic in a table cell. One that Plex Sans lacks as well, as Chinese, Japanese, or an emoji, shows as U+FFFD on the PDF's pages; the JSON summary and the attachments keep it.

**Limits** — what the report reads and shows has fixed bounds:

- **Rule matching.** Rules use the first 4,096 characters of each dmesg line, journal entry or inxi line. This same limit applies to boot milestones, dmesg, inxi and scheduler facts, and kernel command-line checks. If the command line is longer, the absence of an active token from the portion read does not establish a mismatch.
- A quote stops at 400 characters, as does a fact the cover or the health table states; a ry-verify or ry-install record or hint quoted in a sentence, a finding's note, or a command comment stops at 160 (the record before a hint in a comment, at 60 to 160), a run-summary row's check and evidence in a command comment at 60 and 90, and a line the pause table quotes at 90; a ry-verify or ry-install version, profile, or mode, and a ry-install run-summary result or verdict, stop at 40, and a section name at 60.
- A card quotes up to 8 lines. A Lines cell lists up to 40 line ranges per log (20 past line 999,999), a Record cell of the failures and notes tables up to 26 (13 past line 9,999), and both count the rest.
- The ry-verify and ry-install failures tables list 40 sections and 20 rows per section, the journal process table 20 processes, and the notes and unit-failure tables 40 rows; a last row counts the rest. In the record tables, 3 or more records of one section that share a status and the text after or before their first colon and space are one row. A ry-verify failure's row ends with the first 3 hints ry-verify logged under it, which the notes leave out; a row of 3 or more records, and the records a last row counts, keep all their hints in the notes.
- The ry-verify chart draws the 40 sections with the most `FAIL`, `GEN_FAIL`, and `WARN` records, and its caption counts the rest; a chart row draws at most 2,000 ticks, as do the sleeps in the chart of dmesg after the boot, and a figure 6,000; a panel of the journal timeline draws at most 2,000 bars.

**Outputs** — the PDF and the JSON summary are written to scratch files beside their targets, then renamed over them; each gets the permissions a new file gets there, or keeps the mode, group, and ACL of the regular file it replaces; when the user is not in that group, it gets the group a new file gets there, with no more access than other users and no ACL.

**Reproducible** — the same inputs under the same file names, with the same fonts, library versions, and zlib build, give a byte-identical PDF and JSON summary in any directory and under any output name.

## Adding Rules

Add an entry to `RULES`: key, title, area, severity (`HIGH`, `MED`, `LOW`, `INFO`, `WATCH`, `SETTING`, or `NOTE`), streams, patterns, and explanation (an empty one leaves the card's row out), plus an action unless none is needed. Optional fields:

- `window="shutdown"` — limit the rule to the previous boot's shutdown window
- `idents` — limit the rule to certain processes
- `mitigated_by` — let a ry-verify record mark the finding mitigated; with `covers="ids"`, that record or the sub-heading above it must name each device by its USB vendor and product IDs, and each evidence line must name one
- `context` — claim the other lines of one event
- `lead` — claim such a line only while the last line claimed is the rule's own match and fits no `context` pattern
- `cites` — quote ry-verify's record about the same setting
- `task`, `done` — the checklist action and its completion test, for a `HIGH`, `MED`, or `LOW` rule that no failure action covers

A function under the rule's key in `RULE_COMMANDS` builds a task's commands from the finding's evidence.

## Verify

```fish
sudo pacman -Syu --needed poppler ruff ty
set -l vj (path sort ~/ry-install/logs/*/verify-*.jsonl)[-1]
set -l ij (path sort ~/ry-install/logs/*/install-2*.jsonl)[-1]
./build_report.py --bugreport cachyos-bugreport.log --verify $vj --install $ij --check
set -l d (mktemp -d)
./build_report.py --bugreport cachyos-bugreport.log --verify $vj --install $ij --out $d/a.pdf
./build_report.py --bugreport cachyos-bugreport.log --verify $vj --install $ij --out $d/b.pdf
and cmp $d/a.pdf $d/b.pdf
and echo reproducible
pdffonts $d/a.pdf
pdfdetach -list $d/a.pdf
ruff check build_report.py
and ruff format --check build_report.py
and ty check build_report.py
```

Every `pdffonts` row shows `yes` in its `emb` column, and `pdfdetach` lists the three inputs. `ruff` reads `ruff.toml`; `ty` needs no settings.

## Troubleshooting

**Script not executable** — fish answers `exists but is not an executable file` when a download or a copy dropped the executable bit; `chmod +x build_report.py` restores it.

**Log lookup with `ls -t` fails** — CachyOS's fish config makes `ls` an alias for `eza`, which reads `-t` as `--time`; `path sort` picks the newest ry-verify or ry-install log by its timestamped name.

**Unresolved imports under `ty`** — `ty` resolves imports in the system Python, so it needs the pacman packages of Quick Start; after the `uv run` route alone, it reports them unresolved.

## Contributing

Questions and bug reports: [GitHub issues](https://github.com/ryanmusante/gtr9-postboot-log-analysis/issues). Single-host scope — open an issue before a PR.

## License

MIT — see [LICENSE](LICENSE).
