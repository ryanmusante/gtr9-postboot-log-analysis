# gtr9-postboot-log-analysis

**Version 7.43.0** · [Changelog](CHANGELOG.md) · [Post-boot log analysis guide (PDF)](README.pdf)

Build a post-boot report for a GTR9 Pro running CachyOS. `build_report.py` reads `cachyos-bugreport.log`, a [ry-verify](https://github.com/ryanmusante/ry-verify) JSONL log and an optional [ry-install](https://github.com/ryanmusante/ry-install) JSONL log. It contains analysis rules and computes results from the inputs. No results are embedded in the script.

The report opens with findings, evidence and actions, followed by system health, boot timing, dmesg, the journal, verification and, if supplied, installation results.

**Inside the PDF.** The guide explains which logs belong together, how to read incomplete comparisons and how the boot timeline handles clock changes. Sections 8 and 9 cover evidence and privacy limits. The guide is a PDF/X-4 file for print, so page numbers and bookmarks take the place of links.

## Quick Start

> [!WARNING]
> The **generated report** embeds the original logs, including unmasked identifiers, unless you pass `--no-attach`. Review the visible text before sharing. The [documentation PDF](README.pdf) is a separate guide.
>
> Run `cachyos-bugreport.sh` with `sudo`. Only then does it redact your login. Answer **no** when it offers to upload the log.

```fish
git clone https://github.com/ryanmusante/gtr9-postboot-log-analysis.git ~/src/gtr9-postboot-log-analysis
cd ~/src/gtr9-postboot-log-analysis
sudo pacman -Syu --needed python-reportlab python-matplotlib python-svglib python-pillow ttf-ibm-plex
chmod +x build_report.py
sudo cachyos-bugreport.sh
~/src/ry-verify/ry-verify.fish --verify
./build_report.py --bugreport cachyos-bugreport.log \
    --verify (path sort ~/ry-install/logs/*/verify-*.jsonl)[-1] \
    --install (path sort ~/ry-install/logs/*/install-2*.jsonl)[-1]
```

From `chmod` on, run these commands in the directory containing `build_report.py`. The builder writes `post-boot-log-analysis-<capture date>.pdf` there. A later report for the same capture date overwrites the first. Use `--out` to keep both. If the builder produces no PDF, check the error message and [exit code](#exit-codes).

**Read the report.** Start with the verdict and the action checklist on the cover. Work through the actions in order and confirm each with its completion test. See [The Report](#the-report).

**Log paths.** `cachyos-bugreport.sh` writes `cachyos-bugreport.log` to the current directory. The example runs `~/src/ry-verify/ry-verify.fish`, where ry-verify's README clones the script. Both ry-verify and ry-install log to `~/ry-install/logs/<date>/`.

**Installation log.** `install-2*.jsonl` matches the logs of full installs and leaves out the `install-file-*.jsonl` logs of single-file redeploys. `--install` takes both kinds. To omit report section 9, remove the `--install` line and the trailing backslash on the preceding line.

**Alternative setup.** Install `uv` with pacman and use `uv run build_report.py` with the same options. It installs the Python dependencies in place of the pacman packages and needs no executable bit. The fonts still come from `ttf-ibm-plex`.

## Requirements

| Requirement | Detail |
|---|---|
| OS | CachyOS or Arch Linux with its own packages (Python 3.14 and fish 4.10). Only the CachyOS package `cachyos-settings` ships `cachyos-bugreport.sh`. On Arch, copy the bug report and the logs from a CachyOS system. |
| Python | 3.12 or newer. Tested with 3.12, 3.13 and 3.14, which build a byte-identical PDF where they link the same zlib build. |
| Libraries | At least ReportLab 5.0, matplotlib 3.11, svglib 2.2 and Pillow 12. Tested up to ReportLab 5.2, matplotlib 3.11, svglib 2.6 and Pillow 13. |
| Fonts | The 9 IBM Plex TTF files named at the top of the script. Install `ttf-ibm-plex` on CachyOS and Arch or `fonts-ibm-plex` on Debian. |
| Bug report | Tested with `cachyos-settings` 1:1.4.1-1, 1:1.4.9-1 and 1:1.5.0-1. The tests also cover the layout and redactions of 1.4.2 to 1.4.8. |
| ry-verify log | Tested with ry-verify 7.265.0 to 7.313.0. |
| ry-install log | Tested with ry-install 7.304.0 to 7.313.0. |
| Action commands | Report section 3 uses fish, `sudo`, `systemctl`, `journalctl` and `coredumpctl`. The Wi-Fi P2P task also needs `nmcli` and the failing-drive task `smartctl`. The JACK server task and the command for a missing package use `pacman`. |
| Lint | ruff and ty, for [Verify](#verify) only. |

**Tested versions.** The [cross-checks](#cross-checks) flag a ry-verify or ry-install log outside its range. A bug report states no `cachyos-settings` version, so the builder checks only its seven sections. Section 2 of the [guide](README.pdf) lists the tested library, ruff and ty versions.

## Usage

Only the PDF's path, `--help` and `--version` go to stdout. Messages, the `--check` report and the `--verbose` output go to stderr.

| Option | Purpose |
|---|---|
| `--bugreport PATH` | Required. The log that `cachyos-bugreport.sh` writes. |
| `--verify PATH` | Required. The JSONL log of a ry-verify `--verify` run (`verify-*.jsonl`). The builder refuses a `--check` log. |
| `--install PATH` | The JSONL log of a ry-install run, `install-2*.jsonl` or `install-file-*.jsonl`. It adds report section 9 and its findings. |
| `--out PATH` | The output PDF. The default is `./post-boot-log-analysis-<capture date>.pdf`. Without a readable capture date, the name takes the date of the ry-verify start, else `undated`. |
| `--brief` | Build only the cover, the contents page and report sections 1 to 3, about six pages for paper. It leaves out the table of [cross-checks](#cross-checks) and names those that differ on stderr. The default name ends in `-brief.pdf`. |
| `--json PATH` | Also write the findings as a [JSON summary](#json-summary). |
| `--compare PATH` | [Compare](#comparing-runs) with the JSON summary of an earlier run. |
| `--no-attach` | Leave the inputs out of the PDF. |
| `--fonts DIR` | The directory with the 9 IBM Plex TTF files. The default search covers `/usr/share/fonts/TTF`, `/usr/share/fonts/truetype/ibm-plex` and `$XDG_DATA_HOME/fonts`. |
| `--check` | Run the preflight, parse the inputs, report the [cross-checks](#cross-checks) and stop. |
| `--verbose` | Report the font directory, the Python and library versions, the parse, the analysis, the charts and their warnings, each layout pass and each file written. With `--check`, report only the font directory and the versions. |
| `--version`, `--help` (`-h`) | Print the version or the usage. Both work without the Python dependencies. |

The run exits `2` if you omit `--bugreport` or `--verify` or combine `--check` with `--out`, `--brief`, `--json`, `--compare` or `--no-attach`.

**Output paths.** `--out` and `--json` must name different files. Neither may name an input or anything that is not a regular file, such as a directory or a symbolic link. `--out` must not name the `--compare` summary either. A conflict exits `2`, or `1` when the default PDF name causes it.

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | The report is built, or `--check` could parse the inputs. A differing [cross-check](#cross-checks) does not change the exit code. |
| `1` | The build or check failed. See [Diagnose Exit 1](#diagnose-exit-1). Help or version output lost to a closed, full or broken stdout. |
| `2` | Invalid arguments, a conflicting output path or an invalid `SOURCE_DATE_EPOCH`. See [Usage](#usage) and [Environment Overrides](#environment-overrides). |
| `3` | The preflight failed. A Python module is missing or does not load, or a font file or an input is missing or unreadable. An input that is not a regular file or a font that is not TrueType also exits `3`. |
| `130` | Ctrl-C, `SIGTERM` or `SIGHUP` ended the run. Nothing is written unless the message names a file already replaced. |

See section 4 of the [guide](README.pdf) for import checks and ignored signals.

### Diagnose Exit 1

- **Inputs.** An input has the wrong format or is a log of the wrong mode, or the `--compare` file is no JSON summary. The logs can also name too many home directories. See [Privacy and Reliability](#privacy-and-reliability).
- **Outputs.** An output cannot be written, the temporary directory for the charts (`$TMPDIR`, else `/tmp`) is full, or the current directory no longer exists. The message names the file or directory that could not be written. If the JSON summary fails after the PDF has replaced its target, the message also names the PDF.
- **Build.** The layout does not settle, a page reference stays unresolved or svglib cannot convert a figure whole.

## Environment Overrides

| Variable | Effect |
|---|---|
| `SOURCE_DATE_EPOCH` | Date the PDF with this time instead of the capture time or, without one, the ry-verify start. Use whole seconds up to `253402300799` (9999-12-31) in at most 20 digits. Any other value exits `2`. |
| `XDG_DATA_HOME` | Add its `fonts` directory to the default font search. If it is unset or relative, the search uses `~/.local/share/fonts`. |

The build ignores `matplotlibrc` and ReportLab's `RL_*` variables and settings files. An `RL_*` value that ReportLab rejects as it loads still exits `1`. See section 5 of the [guide](README.pdf).

## The Report

The report has a cover, a contents page, eight sections (nine with a ry-install log) and two appendices.

| Part | Content |
|---|---|
| Cover | The verdict, the counts, the health tiles, the uptime strip and the action checklist. |
| Contents | Sections and figures with their pages, a reading guide and the severity levels. |
| 1 Summary | Key facts and the register of findings that call for action. |
| 2 Findings | A card for each bug-report finding that calls for action, then the watch items and settings. |
| 3 Actions | Each action with its fish commands, if any, one line each. |
| 4 System health | The ry-verify and ry-install results, the hardware checks and the CPU scheduler with result, detail and source. The lines each error class matched in dmesg and in each journal boot. |
| 5 Boot | The boot chart, boot activity by subsystem, the milestones, tool runs and bug-report capture with the time between them and the longest pauses in dmesg during the boot. |
| 6 dmesg | Each subsystem's lines per boot phase, its lines with [failure keywords](#counting) and the rules they match. The chart and messages after the boot, the sources of failure-keyword lines and repeated warnings. |
| 7 Journal | An overview per boot, the timeline, entries by process, repeated warnings, messages new in the current boot and the unit failures systemd logged. |
| 8 ry-verify | Results by section, failures and warnings with ry-verify's hints, then the notes. |
| 9 ry-install | The run and its result, the run summary with the finding each row makes, the `FAIL`, `ERR` and `WARN` records and the manual or recovery steps ry-install logged. |
| Appendix A | The `INFO` findings, each with what it means. |
| Appendix B | The inputs with their full SHA256, the cross-checks and the method, including where each finding's advice comes from. |

**Verdict.** It reads `Healthy` only where the builder could read dmesg and the journal in full, though a missing log of the previous boot, as on a first boot, is only named and does not rule it out. Otherwise its summary says what is missing and counts the lines not read, even beside a `HIGH` or `MED` finding.

**Counts.** The cover counts the findings by severity, the watch items, the dmesg lines and the journal entries. It also counts ry-verify's `FAIL`, `WARN` and `GEN_FAIL` results and ry-install's `FAIL`, `WARN` and `DEFER` rows. A dash marks a log of which no line could be read. The tiles show the error classes, the time to root mount, unit failures, GPU memory and temperatures.

**Uptime strip.** It marks the boot phases, the first line of each bug-report finding that calls for action, the ry-verify run and the bug-report capture. Its caption names the findings it leaves out because their first line may have no time since kernel start.

**Action checklist.** Each action names the findings it answers and its completion test. The commands are in report section 3. A long checklist runs onto the next page.

**Every page.** The footer names the generator, the capture date and the first eight hex digits of each input's SHA256. Without a capture date it gives the ry-verify run's date, labeled so. After the cover, the header names the machine, the `HIGH`, `MED` and `LOW` counts and the section.

See section 6 of the [guide](README.pdf) for the conditions of a `Healthy` verdict, grayscale printing and the PDF's properties.

## JSON Summary

`--json PATH` writes the run as ASCII JSON, schema 1:

- `schema`, `generator`, `day`, `captured` — The schema, the generator and the day and time of the capture.
- `machine`, `kernel` — The system and its kernel.
- `inputs` — Each input's filename, bytes and SHA256.
- `ry_verify` — Version, profile, mode, the result in the report's words, the exit as text, `exit_code` as a number or null and the totals.
- `ry_install` — Null without a ry-install log. Otherwise the same fields, with the run summary's rows per result instead of totals. `started` is the time the run began, as its log states it, else null. `file` is the path an `--install-file` run redeploys, a home directory as `~`, else null.
- `findings` — ID, rule key, severity, title, first line and the evidence lines counted per log, inxi section and journal boot. A ry-verify finding also lists in `checks` what its records check.
- `watch` — The watch items and settings.
- `actions` — IDs, titles, the findings each answers and the completion tests.

**Finding keys.** A bug-report finding has the key of its rule. The findings from the ry-verify and ry-install logs have these keys:

- `verify-FAIL-static-PACKAGES` — The `FAIL` records of one ry-verify section, as an example. The key names their status, phase and section.
- `verify-pairing` — The ry-verify log comes from another machine, installation or boot.
- `verify-unfinished` — A [paired](#pairing) ry-verify run did not finish.
- `verify-unlogged` — A paired ry-verify log lacks records its run counted.
- `install-FAIL-services-enable-units` — One row of the run summary, as an example. The key names its result and check.
- `install-FAIL-records`, `install-WARN-records` — The `FAIL` or `WARN` records of a log without a whole run summary.
- `install-pairing` — The ry-install log comes from another system.
- `install-pair` — The ry-install log differs from a paired ry-verify log in version or profile, or the install ended after ry-verify started.
- `install-unfinished` — The ry-install run did not finish.
- `install-boot-critical` — The ry-install run exited `4`, logged the verdict `FAIL-BOOT-CRITICAL` or logged `DO NOT REBOOT`.

### Comparing Runs

`--compare PATH` reads an earlier JSON summary. Findings match by `key`, ry-verify findings by status, phase and section and ry-install findings by result and check. Findings on the records of a ry-install log without a whole run summary match by status alone.

- The register gains a Change column: new, worse, better or same. A finding that was `INFO` is new.
- A line under the register names the first eight findings resolved since, which are gone or lowered to `INFO`. It cuts each title to 70 characters and counts the rest.
- The verdict counts the new and the resolved findings.
- The report names a summary from another machine as such, if inxi names the machine in both runs.

**Not compared.** An earlier finding that this run cannot judge counts as not compared, never as resolved. The usual causes are:

- A log is missing, comes from another system or boot, stopped early or lacks records.
- ry-verify skipped a check or could not make it, for example after its sudo cache lapsed or without a connected Bluetooth headset.
- The ry-install run summary marks the step `SKIP`.
- This run's ry-install log is older than the earlier run's.
- This run redeployed a single file, and the earlier one was a full install or redeployed another file.
- The earlier run logged a `WARN` when it redeployed a file that a post-hook applies live, and this one is a full install that did not apply that file in a step of its own. A post-hook is the step, such as a restart, a reload or a boot rebuild, that ry-install runs after a single-file redeploy.

Section 7 of the [guide](README.pdf) lists every case.

## How It Works

Section 8 of the [guide](README.pdf) explains each step with its exceptions and reasons.

### Parsing

**Bug report.** The builder splits the log at the separator lines `cachyos-bugreport.sh` writes and numbers its lines as `rg -n` does. It reads the capture time from the `date` line in the C locale or any English locale glibc ships. In another language, the cover and the JSON summary give the line as written.

**Journal dates.** Journal entries carry no year. Each takes the latest year that puts it at most a day after the capture and at most half a year after the entry below it. Without a readable capture time, the newest entry takes the year that puts it within half a year of the ry-verify start. Without either, the report prints the journal's dates without a year.

**Unread lines.** The [cross-checks](#cross-checks) count lines the builder cannot read, such as a journal line with another locale's month names or a dmesg line whose timestamp was redacted because a Wi-Fi network is named `404`. The report also names them beside the totals and statements they affect, except in the cover's counts. The rules still read the text of a dmesg line with a redacted timestamp, but the line has no time.

**ry-verify log.** The builder reads the header, footer, phases, sections and every `OK`, `INFO`, `WARN`, `FAIL` and `ERR` record. An `ERR` that ry-verify counts is a `FAIL`, and a generator failure is a `GEN_FAIL`. The hardware-mismatch warning is no finding.

**ry-install log.** The builder also reads the section markers, the progress steps and the run summary. A whole run summary has `PHASE_RESULT` rows and a closing `MATRIX_RENDERED` record. Without one, as after every `--install-file` run, the `FAIL` and `WARN` counts come from the footer.

**Run results.** The report gives each run one result. For a finished ry-install run with a run summary, it is the summary's verdict.

| Result | Meaning |
|---|---|
| `PASS`, `PASS-WITH-WARNINGS` | The run finished without a failure, the second with warnings. |
| `FAIL` | The run counted a `FAIL` or `GEN_FAIL`, or it ended with a failing exit the counts do not explain. |
| `FAIL-BOOT-CRITICAL` | ry-install exited `4`. |
| `PREFLIGHT` | The run exited `3`. |
| `interrupted` | A signal ended the run. |
| `unknown` | The log has no footer or no exit code, so it does not state how the run ended. |

**Incomplete ry-verify logs.** In a paired log, `interrupted` or `unknown` is a `LOW` finding, because the log says nothing of the checks past its last record. After a failed write, as on a full disk, ry-verify keeps counting but logs only its footer, if there is room. Missing `FAIL` or `GEN_FAIL` records are a `MED` finding, and missing `WARN` records alone a `LOW` one. A rerun answers each of them.

### Pairing

**ry-verify log.** The pairing checks (see [Cross-Checks](#cross-checks)) tell whether the log describes the captured boot. If none differs, the log is paired. If one differs, the log comes from another machine, installation or boot. Its records then make no findings, lower none and are not cited. One `LOW` finding names the first difference. Its action reruns ry-verify alone. Only the backup of a failing drive and a ry-install rerun come before it on the checklist. If you have rebooted, capture the bug report again first.

**Later run.** A ry-verify log does not name its boot. If the run is stamped more than five minutes after the capture, it can belong to a later boot. The check of its start then stays open, and the log still counts as paired.

**ry-install log.** It describes the captured system when its CPU vendor matches inxi's and its root filesystem matches the bug report's. If the bug report names no root filesystem, a paired ry-verify log's stands in for it. When one differs, a single `LOW` finding replaces all others the log would make. Its action lists this system's ry-install logs.

**Order and version.** Beside a paired ry-verify log, a ry-install log of another version or profile, or one that ended after ry-verify started, adds one `LOW` finding. Rerun both tools to answer it. If only the order is wrong, reboot, capture a new bug report and rerun ry-verify alone.

### ry-install Findings

| Evidence | Finding |
|---|---|
| `FAIL` row | `MED`, with the row's check and evidence. |
| `WARN` row | `LOW`, with the row's check and evidence. The row of a restart or a regulatory domain that the next boot makes up for is rated like a `DEFER` row. |
| `DEFER` row | `LOW` until the captured boot starts after the install ends. The step has applied then, and the row is `INFO`. See [Boot Timeline](#boot-timeline). |
| No whole run summary | One finding per status ry-install counted, `MED` for `FAIL` and `LOW` for `WARN`. A failing exit makes the `FAIL` one even without a counted `FAIL`. |
| `FAIL-BOOT-CRITICAL` result or run summary, or `DO NOT REBOOT` record | `HIGH`, even if the run was interrupted. |
| `interrupted` or `unknown` result | `LOW`. |

These findings get no cards. The register links a row's finding to its row in report section 9.1, record counts to section 9.2 and the others to section 9.

### Rules

Each rule names a message class: where it appears, the patterns that recognize it, its severity, what it means and what to do. The first matching rule claims a line. A systemd unit result of `oom-kill` also counts as an out-of-memory kill.

- **Redacted words.** `cachyos-bugreport.sh`, run with `sudo`, always redacts the login and the host name (from `cachyos-settings` 1.4.2 on, not `cachyos`), and from 1.4.5 on also Wi-Fi network names, wherever they stand as words. The builder puts the login back before it matches a line. A redacted host or network name can still keep a rule from matching. Quotes keep the placeholder.
- **Call traces.** A kernel call trace is a `NOTE` within 50 lines below the line that heads it, such as an OOM report or a hung task. Any other trace makes a `LOW` finding.
- **Related lines.** A rule with context patterns also claims the other lines of the same event, within three lines after a line it claims and from the same source.
- **Mitigation.** A ry-verify `OK` record that shows a finding's mitigation lowers it to `INFO` and is cited, unless a `FAIL`, `GEN_FAIL` or `WARN` record contradicts it.

### Counting

**Subsystems.** A dmesg line belongs to the subsystem its wording names, else to the one its prefix names, else to Other. A journal entry belongs to the process that logged it.

**Sources.** A line's source is usually the text before its first colon, such as `usb 1-4`. The source table in report section 6.2 lists 10 sources: those of findings that call for action first, then those no rule explains, then explained ones.

**Failure keywords.** The builder matches 53 keywords case-insensitively as whole words:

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

**Counts.** The report counts messages, so a continuation belongs to its entry. Lines that a `NOTE` rule claims do not count as failure-keyword lines.

**Repeats.** Repeated warnings group messages whose text differs only in numbers and hex values after the first word. Each table lists the 10 most frequent. The boot comparison lists the 10 most frequent messages of the current boot that the previous boot did not log.

### Boot Timeline

**Boot phases.** The kernel phase runs until init starts and the initrd phase until the switch to the root filesystem. Userspace runs until the boot's burst of dmesg lines ends. A phase dmesg does not bound is left out.

**Burst.** The burst ends at the first 30 s pause after the last milestone, in a window of 600 s. Without a pause, it is cut at the window's last line, and userspace lasts at least its span (≥).

**Lost boot.** A ring buffer whose first line comes more than a second after the kernel start has lost the boot. The report then leaves out the boot charts, phases, milestones, pauses and lines after the boot. Report section 5 says where dmesg starts.

**Resets and hardware errors.** Hardware errors count as not checked once dmesg has lost its first line, even within the first second, unless dmesg still shows one. Abnormal resets count as not checked where dmesg does not say how the previous boot ended, as in a virtual machine or before Linux 6.16.

**Kernel start.** A kernel message logged exactly once in both dmesg and the current journal constrains kernel start to the journal's one-second interval. A message emitted while journald is inactive gives only an upper bound. The builder intersects the intervals from messages within five seconds of the first two-sided bound. It takes the midpoint as the estimate and half the width as the initial uncertainty. The uncertainty (±) the report gives also includes clock drift.

Messages after the first suspend or hibernation entry or before the journal's last clock step do not count. The builder discards an estimate that inxi's uptime contradicts. A clock step after the last message or a missing sleep interval may explain the discrepancy.

**Clock steps.** An NTP correction or a daylight saving change can step the journal's clock. Entries before the first confirmed post-step entry have no elapsed time. The uptime strip omits findings whose first line may fall there.

**Tool runs.** The timeline, the uptime strip, the boot chart, the pairing checks and the `DEFER` rows share one assessment of each run. The report places a run before or in the boot and gives it a time only where every clock that could have stamped it agrees. A run stamped after the capture, for ry-verify more than five minutes after it, can lie in a later boot and gets no time. A ry-verify run without a time appears in the timeline table only.

**Time zones.** journalctl prints the journal in the time zone of the capture. If a run was logged in another UTC offset, the timeline converts it to the one the bug report's `date` line states, such as `-03` or `UTC`. An abbreviation such as `EST` states none. A ry-install run then keeps its logged time and shows its offset if that is not ry-verify's.

**Sleep.** dmesg's clock stops in deep sleep (S3) and in hibernation and runs on in suspend-to-idle (`s2idle`). The chart of dmesg after the boot marks each sleep that begins after the boot's burst. After one that stopped the clock, the uptime strip times a finding by the journal alone. If dmesg may have lost such a sleep, there is no kernel-start estimate. Report sections 5 and 6.1 then say that a sleep is possibly not counted.

Section 8.6 of the [guide](README.pdf) lists the signs of a clock step and the clocks that could have stamped a run.

### Cross-Checks

`--check` and report appendix B.2 cover the same checks. The appendix lists each one, and `--check` counts the matches and names the others. Read them before you act on the findings, because a difference does not stop a build.

| Subject | Check |
|---|---|
| ry-verify log | Compare each phase total with its records, combined totals with the footer and individual records with a complete footer. For a finished run, also compare the exit code with the counts. |
| ry-install log | Compare the run summary's rows with the counts its `MATRIX_RENDERED` record states. |
| Versions | Compare the version of each log with its range in [Requirements](#requirements). |
| Bug report | Find each of the seven sections once. A later block of a section, as in two joined reports, is named and not read. Classify every dmesg and journal line, unread lines included. |
| Kernel clock | Compare the kernel starts that the messages in both dmesg and the journal give. Count the earlier messages a clock step left out. |

**Pairing checks.** They apply where both logs state the fact.

| Log | Check |
|---|---|
| ry-verify log | Compare its CPU vendor with inxi's. Compare its root filesystem, kernel release and kernel command line tokens with the bug report's. Compare its start with the kernel start or, without an estimate, with the previous boot's last journal entry. |
| ry-install log | Compare its CPU vendor and root filesystem as under [Pairing](#pairing) and its end with the kernel start. Compare its version and profile with a paired ry-verify log's and its end with that run's start. |

If one reading of a ry-verify run's start or end puts it in the boot and another before it, the run counts as the boot's. The check names that reading.

### Quotes and Actions

**Line references.** BR is a line of the bug report, VJ of the ry-verify log and IJ of the ry-install log, blank lines counted. A card quotes up to eight evidence lines as logged and lists the line numbers in its Lines row. Journal quotes leave out the host name and, unless the boot spans several days, the date. The message tables of report sections 6 and 7 give counts instead of line numbers.

**Sources.** A finding's meaning and advice come from its rule in `RULES`, written for this host, or from the ry-verify or ry-install record it quotes. Its commands come from that rule's task, the evidence, a rerun or the hints those tools logged. The builder looks nothing up online.

#### Investigating Failures

Every `HIGH`, `MED` and `LOW` finding has an action. Complete journal lookups while still in the captured boot. With `journalctl`, `-b` selects the running boot and `-b -1` selects the previous boot. Rebooting changes both references, so the checklist places an action that calls for a reboot last. It places the backup of a failing drive first, because a rerun writes to the drive.

| Evidence | Journal lookup |
|---|---|
| Failed system unit | Use the unit's logged name with `-u` and select the boot in which it failed. A masked identifier can match any text. |
| Failed user unit | Search `USER_UNIT` and `_SYSTEMD_USER_UNIT` for the complete name, regardless of whose manager logged it. For a masked name or one too long for a line, `journalctl -F USER_UNIT` lists candidate names. |
| Kernel error | Search the kernel journal with `journalctl -k` for the affected boot, starting at warning priority and including more severe entries. Extend the search to notice for a taint, recorded ext4 errors, ntfs3 damage markers or a looped F2FS node chain. Include info for Btrfs error counts or firmware records of previous-boot errors. |
| Unit OOM result | Look up the affected boot with `-u systemd-oomd`. Its notices identify what it killed and why. |

**Other tasks.** Inspect crashes with `coredumpctl` and read the end of the previous boot's journal after an abnormal reset. Rules supply the action for the remaining findings, such as a failed SMART health test, a unit that failed under a redacted name, a device that did not appear in time, a display update that timed out in KWin, the Wi-Fi P2P device, a HID joystick or a JACK server. An action without commands points at its finding's card.

#### Rerunning ry-verify

The checklist runs the script with `--verify`. It uses the absolute path in the log header, shortening a home directory to `~`. The command must fit one line. The path must need no masking, contain no whitespace except single spaces and have no character that displays as `U+FFFD`. Otherwise the command uses `~/src/ry-verify/ry-verify.fish`.

The checklist puts `sudo -v` before verification if sudo stopped the run or its cache expired. If the stopping record says `sudo -v` cached nothing, the checklist uses `sudo true` instead.

For a paired log, comments above the rerun show the stopping record and the checks skipped after cache expiry. If records are missing, they remind you to free space. They also show up to six suggestions or notes in log order, and the report counts the rest. Each hint cites the record under which ry-verify logged it.

A `FAIL` or `WARN` record qualifies as a suggestion when a dash, parenthesis or semicolon introduces a restart, a ry-install rerun or a command using `systemctl`, `journalctl`, `coredumpctl`, `findmnt`, `chown`, `chmod`, `mount` or `iw reg`. Report section 8.2 quotes fixes expressed in other words. Hints giving a command after `Run:` or `Install missing:`, or a `sudo` or `ry-install` command after a dash, a colon or `then`, also qualify. Other hints are notes.

#### Rerunning ry-install

After `sudo -v`, the checklist uses the same script-path rules, falling back to `~/src/ry-install/ry-install.fish`. Full installs take no arguments. For a single file, the header's `--install-file` arguments must also satisfy the display rules and fit on one line with the command. Otherwise a comment points to the header line containing the arguments. If the logged run passed the hardware check only with `RY_INSTALL_SKIP_HARDWARE_CHECK=1`, the command sets it again.

The ry-install rerun comes before any ry-verify run, so that ry-verify checks its result. If the rerun also calls for a reboot, it comes last and asks for ry-verify again.

Comments above the rerun show up to six `FAIL` and `WARN` rows or, if the log lacks a whole run summary, up to six records, and count the rest. This evidence also appears when a reboot or verification replaces the rerun. A file whose bytes are unchanged can pass a redeploy without running its post-hook. Use the action and completion test together.

| Condition | Action |
|---|---|
| Only a full install can enable a unit or add its package | If a single-file log identifies this dependency, run the full install without arguments. Confirm that the summary has no `FAIL` or `WARN` rows. Redeploying an unchanged file can pass while leaving the dependency unresolved. The full install does not add `cpupower`, `bluez` or `networkmanager`. If the log of either run says that one is missing, the checklist lists its `pacman` command first. |
| Deferred step | Reboot to apply it, capture a new bug report and run ry-verify again. In a report from the later boot the step should no longer appear as `LOW`. |
| Single-file hook awaiting boot or login | Reboot and test with ry-verify. If the captured boot already followed the run, it applied the change. In that case retain the rerun. |
| Other single-file post-hook messages | Act on the cited records manually, then run ry-verify in place of a redeploy. Check the [same-boot retry rules](#pending-changes-in-the-same-boot) before deciding whether a hook still needs manual work. |
| Boot-critical failure | Reboot only after a successful rerun. For a full install, look for `PASS` or `PASS-WITH-WARNINGS`. For a single-file run, require exit `0`. |
| Full install missed a restart or did not set the regulatory domain | A rerun can skip a failed or unconfirmed restart of systemd-resolved, NetworkManager, WirePlumber or PowerDevil. For PowerDevil this includes a failed, unfinished or skipped user `daemon-reload`. Reboot and run ry-verify in place of a rerun, unless other work requires one. If the captured boot already followed the install, it applied the change. The row is then `INFO` and needs no action. |
| Unit disabled or drop-in missing | A boot cannot start a disabled unit automatically. Act on the row manually and run ry-verify. Do the same if systemd-resolved restarted but could not read its drop-in directory. A missing drop-in needs a rerun to restore the file. |
| Restart still owed | Keep the rerun for a restart deferred while its unit was disabled or for restarts left by a run interrupted in the captured boot before its summary. |
| Interrupted single-file hook | If the file landed but its hook did not finish, rerun and then reboot. The [same-boot retry rules](#pending-changes-in-the-same-boot) can let a rerun complete the change directly. |
| `nft -c` failed after an upgrade removed running-kernel modules | The checklist advises rebooting before a rerun and running ry-verify after it. It omits that advice after a boot-critical failure or if the captured boot already followed the run. The same applies after an unfinished run that may have stopped during a boot rebuild. |

#### Pending Changes in the Same Boot

A rerun in the same boot can retry changes recorded in `~/ry-install/pending-apply`. A new boot discards that list. For the files below, the checklist keeps the rerun even when a post-hook logged a problem or the run stopped during the hook. The change must still be on the list, and the logs must place the run in the captured boot.

| ry-install version | Changes retried in the same boot |
|---|---|
| From 7.311.0 | Pending restarts of systemd-resolved, NetworkManager and WirePlumber, plus reapplication of `environment.d` settings. |
| From 7.312.0 | The earlier retries plus live updates for NetworkManager-dispatcher, `iw-regdomain`, Bluetooth, nftables, cpupower, sysctl and udev files. |

Use the ordinary post-hook action if the run could not save the list or the logs cannot place the run in the captured boot. Do the same if the run struck the file from the list because the change succeeded or NetworkManager was absent.

A NetworkManager restart deferred over Wi-Fi will be deferred again over the same route. Follow the ordinary action for that record. If a unit that is masked or no longer installed blocked a restart, neither a rerun nor a reboot can start it. Read the quoted record, act manually and run ry-verify. A mask that lasts only until the next boot needs just the reboot.

### Figures and Missing Data

**Figures.** The report has five: the boot chart, boot activity by subsystem, dmesg after the boot, the journal timeline and ry-verify results by section. The journal timeline uses a log scale once a bar holds 20. The boot chart covers the burst and, up to twice its length, the ry-verify run and the bug-report capture, within 600 s of the kernel start. A later one appears in the timeline table and on the uptime strip.

**Missing data.** A log section without content is one sentence, which counts any lines that could not be read. A journal with such lines also keeps its overview table. A journal boot that the bug report lacks or of which no line could be read counts as not read, never as zero. A figure without data is left out, and its section says so.

## Privacy and Reliability

> [!WARNING]
> Attachments contain the original, unmasked logs. See [Quick Start](#quick-start) before sharing a report.

**Masking.** Quotes and tool section names use placeholders such as `[root UUID]` and `[serial]`. Masked items include UUIDs, machine IDs in journal paths, USB4 domain IDs, USB serials and drive serials in `/dev/disk/by-id` names and UDisks2 paths. They also include MAC and IP addresses (IPv4 and IPv6), home directories, email addresses and NetworkManager connection names in keyfile paths, including Wi-Fi SSIDs.

Home paths in the two JSONL logs identify logins. Names at least three characters long containing a letter or underscore become `<user>` wherever they stand as words, but not inside a longer word such as `backup_alex`. This mirrors the login redaction in the bug report. A larger identifier containing the login keeps its own placeholder, such as `[email]`. The combined limit is 32 home directories. Exceeding it causes exit `1`.

**Versions and addresses.** Facts preserve versions like `1.20.3.4`. Quotes usually mask them as IPv4 addresses. Version context includes a preceding letter, digit, underscore (`_`), period (`.`), hyphen, colon, single slash or inxi's `v:`, as in `v1.20.3.4` and `linux-firmware-1.20.3.4`. A following letter, digit, underscore or fifth number also indicates a version. Numeric URL hosts after `//` and addresses after `-`, `:` or `/` followed by a port, as in `sshd@3-10.0.0.2:22-…`, remain masked. URL host names remain visible.

**Characters.** The builder removes ANSI escapes. Format characters, bytes that are not UTF-8 and control characters other than tab and line feed show as `U+FFFD`. So does text that IBM Plex Sans lacks, such as Chinese, Japanese or emoji. The JSON summary and the attachments keep that text.

**Output files.** The builder writes the PDF and the JSON summary to scratch files beside their targets, then renames them into place. If you belong to its group, a replaced file keeps its mode, group and ACL.

**Reproducible builds.** The same inputs under the same filenames, with the same fonts, library versions, zlib build and `SOURCE_DATE_EPOCH`, give a byte-identical PDF and JSON summary. The directory and the output name do not matter.

### Limits

| What | Limit |
|---|---|
| Rule matching | The first 4,096 characters of each dmesg line, journal entry or inxi line. Boot milestones, facts and kernel command-line checks keep the same limit. |
| Quotes and facts | 400 characters. A tool's record quoted in a sentence, a finding's note or a command comment gets 160, but a hint or ry-install record that gives a command gets 400 in the comment. |
| Cards | 8 quoted evidence lines. The Lines row lists 40 line ranges per log. |
| Failure tables | 40 sections per tool and 20 rows per section. |
| Other tables | 20 processes in the journal, 40 rows of notes and 40 of unit failures. |
| ry-verify chart | The 40 sections with the most `FAIL`, `GEN_FAIL` and `WARN` records. |

A last row, the Lines row or the chart's caption counts what is left out. Three or more similar records of one section share one row. Section 9 of the [guide](README.pdf) lists more limits.

## Adding Rules

Add an entry to `RULES`: key, title, area, severity (`HIGH`, `MED`, `LOW`, `INFO`, `WATCH`, `SETTING` or `NOTE`), streams, patterns and explanation. Add an action if the finding needs one, but not to an `INFO` rule: Appendix A prints its explanation only. An empty explanation leaves the card's row out. Optional fields:

- `window="shutdown"` — Limit the rule to the previous boot's shutdown window, within 15 s of its last entry.
- `idents` — Limit the rule to certain processes.
- `mitigated_by` — Let a ry-verify record mark the finding mitigated. With `covers="ids"`, that record or the sub-heading above it must name each device by its USB vendor and product IDs. Each evidence line must name one.
- `context` — Claim the other lines of one event.
- `lead` — Claim such a line only while the last line claimed is the rule's own match and fits no `context` pattern.
- `cites` — Quote ry-verify's record about the same setting.
- `task`, `done` — Set the checklist action and its completion test for a `HIGH`, `MED` or `LOW` rule that no failure action covers.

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

Review the cross-checks that `--check` reports, even if it exits `0`. The two PDFs match when `reproducible` appears. Every `pdffonts` row shows `yes` in its `emb` column, and `pdfdetach` lists the three inputs. ruff reads `ruff.toml`, and ty needs no settings.

## Troubleshooting

**Script not executable.** fish answers `exists but is not an executable file` when a download or a copy dropped the executable bit. Restore it with `chmod +x build_report.py`.

**Log lookup with `ls -t` fails.** CachyOS's fish config makes `ls` an alias for `eza`, which reads `-t` as `--time`. Use `path sort`, which picks the newest ry-verify or ry-install log by its timestamped name.

**Unresolved imports under ty.** ty resolves imports in the system Python. Install the pacman packages of [Quick Start](#quick-start). After `uv run` alone, the imports stay unresolved.

## Contributing

Use [GitHub issues](https://github.com/ryanmusante/gtr9-postboot-log-analysis/issues) for questions and bug reports. This project targets a single host. Open an issue before a pull request.

## License

MIT. See [LICENSE](LICENSE).
