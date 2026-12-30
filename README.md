# gtr9-postboot-log-analysis

**Version 7.43.0** · [Changelog](CHANGELOG.md) · [Post-boot analysis guide (PDF)](README.pdf) · [MIT license](LICENSE)

Turn a CachyOS boot capture and a full [ry-verify](https://github.com/ryanmusante/ry-verify) log into a PDF for the Beelink GTR9 Pro. Each actionable finding points to evidence, a next step and a way to confirm the fix. Add a [ry-install](https://github.com/ryanmusante/ry-install) log to trace an installation or a single-file update.

[Quick start](#quick-start) · [Compare runs](#comparing-runs) · [Requirements](#requirements) · [Options](#usage) · [Exit codes](#exit-codes) · [Troubleshooting](#troubleshooting)

| I want to… | Start here |
|---|---|
| Check which logs belong together | [Pairing](#pairing) and [cross-checks](#cross-checks) |
| Understand a result | [Read the report](#the-report) and [trace the evidence](#quotes-and-actions) |
| Check whether an issue was resolved | [JSON summary](#json-summary) and [comparing runs](#comparing-runs) |
| Decide what to share | [Privacy and reliability](#privacy-and-reliability) |
| Inspect the analysis | [Parsing](#parsing), [rules](#rules), [counts](#counting) and [boot timeline](#boot-timeline) |

[build_report.py](build_report.py) computes results from your logs. The [PDF guide](README.pdf) explains input selection, boot timing and incomplete comparisons. Use the checklist on its last page before sharing a generated report.

## Quick Start

> [!WARNING]
> **Keep raw logs private.** By default, the builder embeds the original files in both full and brief reports. The example uses `--no-attach` to leave them out. The PDF title can identify your machine and its subject lists the input filenames. [Check the exact copy you plan to share](#check-a-sharing-copy).

### 1. Prepare the builder

Use fish on CachyOS as a regular user. If you already have the repository, open the directory containing `build_report.py` and skip the clone. Check the [requirements](#requirements) before installing packages.

```fish
git clone https://github.com/ryanmusante/gtr9-postboot-log-analysis.git ~/src/gtr9-postboot-log-analysis
and cd ~/src/gtr9-postboot-log-analysis
```

Check the interpreter and package versions. If they meet the [requirements](#requirements), skip the upgrade.

```fish
python --version
pacman -Q python-reportlab python-matplotlib python-svglib python-pillow ttf-ibm-plex
```

```fish
# DANGER  This performs a full system upgrade.
sudo pacman -Syu --needed python-reportlab python-matplotlib python-svglib python-pillow ttf-ibm-plex
```

From the directory containing the script, save its absolute path. Keep using this fish session for the rest of the quick start. Stop if setup fails or the version differs from the guide.

```fish
set -l builder "$PWD/build_report.py"
python "$builder" --version
```

```text
build_report.py 7.43.0
```

Alternatively, install `uv` and `ttf-ibm-plex` with pacman. Substitute `uv run "$builder"` for `python "$builder"` in the examples. This resolves the Python dependencies on demand.

### 2. Capture one boot

Keep the raw inputs outside the repository. Create a private working directory for each run. Save the printed path if you plan to [compare runs](#comparing-runs). If you have both logs already, copy the capture here as `cachyos-bugreport.log` and continue with [input selection](#3-select-the-inputs).

```fish
set -l run_dir (mktemp -d "$HOME/gtr9-report.XXXXXXXX")
and cd "$run_dir"
and pwd
```

Run the [CachyOS capture script](https://github.com/CachyOS/CachyOS-Settings/blob/master/usr/bin/cachyos-bugreport.sh) through `sudo` so it can redact your login. Answer **no** to the upload prompt. Keep the capture and verification on the same boot. The example assumes that [ry-verify](https://github.com/ryanmusante/ry-verify#quick-start) is ready in `~/src/ry-verify`. Run the verifier as your regular user.

```fish
sudo cachyos-bugreport.sh
and test -r cachyos-bugreport.log
and sudo -v
and fish ~/src/ry-verify/ry-verify.fish --verify
```

A verification failure can still produce a useful log. Check the path printed by ry-verify. Its `--check` mode produces a different log that the builder rejects.

### 3. Select the inputs

Use the exact verification path printed by ry-verify. If you need to locate the file, the commands below list up to five candidates in filename order. Paste the full absolute path without quotes at the prompt. Check the date and time, especially after a clock change or a reboot.

```fish
set -l logs ~/ry-install/logs/*/verify-*.jsonl
if set -q logs[1]
    path sort $logs | tail -n 5
end
```

```fish
set -l inputs
read -l -P 'Verification JSONL path > ' vj
and test -f "$vj"
and test -r "$vj"
and set inputs --bugreport cachyos-bugreport.log --verify "$vj"
and printf '%s\n' $inputs
```

Stop if the paths do not print. Correct the selection before continuing.

**Optional installation history.** Skip this block for a two-log report. Choose one log from `~/ry-install/logs/<date>/` for this system. Full installations use `install-2*.jsonl` and single-file updates use `install-file-*.jsonl`. To change or remove the installation log, recreate `inputs` using the previous block first.

```fish
read -l -P 'Installation JSONL path > ' ij
and test -f "$ij"
and test -r "$ij"
and set -a inputs --install "$ij"
and printf '%s\n' $inputs
```

### 4. Check the inputs and build

```fish
python "$builder" $inputs --check
echo $status
```

| Check result | Decision |
|---|---|
| Nonzero exit | Stop and use [exit codes](#exit-codes) to diagnose the failure. |
| `differs` | Check the named discrepancy. Reselect mismatched logs before building. |
| `open` | Confirm the boot and machine independently. The evidence cannot settle this check. |
| All reported checks match | Confirm the intended log paths. A check can be absent when a source lacks the relevant field. |

A successful check writes no report. Use a fresh output path to avoid replacing an earlier build.

```fish
python "$builder" $inputs --no-attach --out report.pdf
```

The builder prints the absolute PDF path on stdout. Reusing `report.pdf` replaces it. Without `--out`, the default filename depends on the [capture date](#usage).

Start with the [cover verdict](#read-the-cover). Review the evidence before following the checklist. Section 3 can include commands based on paths and suggestions from the logs. Confirm each target, especially before installing packages, changing permissions or rebooting.

## Requirements

| Requirement | Detail |
|---|---|
| Platform | Capture on CachyOS with `cachyos-settings`. To build on Arch Linux, copy the capture and logs from CachyOS. The examples use fish. The project records Python 3.14 and fish 4.10 for its distribution setup. |
| Python | 3.12 or later. The project reports byte-identical PDFs with 3.12, 3.13 and 3.14 when zlib and the other [build inputs](#privacy-and-reliability) match. |
| Python packages | The [script](build_report.py) requires ReportLab 5.0+, matplotlib 3.11+, svglib 2.2+ and Pillow 12+. The project records tests through 5.2, 3.11, 2.6 and 13 respectively. |
| Fonts | All nine IBM Plex TTF files in `FONT_FILES` must be readable in one directory. Use `ttf-ibm-plex` on CachyOS or Arch and `fonts-ibm-plex` on Debian. |
| Bug report | Tested with `cachyos-settings` 1:1.4.1-1, 1:1.4.9-1 and 1:1.5.0-1. The tests also cover the layout and redactions of 1.4.2 to 1.4.8. |
| ry-verify log | Tested with ry-verify 7.265.0 to 7.313.0. |
| ry-install log | Optional. Tested with 7.304.0 through 7.313.0. Coverage for 7.304.0 and 7.305.0 used the log formats defined in their source. |
| Action commands | Report section 3 uses fish, `sudo`, `systemctl`, `journalctl` and `coredumpctl`. The Wi-Fi P2P task also needs `nmcli` and the failing-drive task `smartctl`. The JACK server task and the command for a missing package use `pacman`. |
| Validation tools | Poppler for PDF inspection. Ruff and ty for source checks. See [Verify](#verify). |

**Compatibility.** The [cross-checks](#cross-checks) flag tool logs outside the listed ranges. A capture omits the `cachyos-settings` version, so the builder checks for the seven expected sections. See the [guide](README.pdf) for the recorded library and lint tool versions.

## Usage

Only the PDF's path, `--help` and `--version` go to stdout. Messages, the `--check` report and the `--verbose` output go to stderr.

| Option | Purpose |
|---|---|
| `--bugreport PATH` | Required. The log that `cachyos-bugreport.sh` writes. |
| `--verify PATH` | Required. The JSONL log of a ry-verify `--verify` run (`verify-*.jsonl`). The builder refuses a `--check` log. |
| `--install PATH` | The JSONL log of a ry-install run, `install-2*.jsonl` or `install-file-*.jsonl`. It contributes findings in both editions and adds section 9 in the full report. |
| `--out PATH` | The output PDF. The default is `./post-boot-log-analysis-<capture date>.pdf`. Without a readable capture date, the name takes the date of the ry-verify start, else `undated`. |
| `--brief` | Build only the cover, the contents page and report sections 1 to 3. The page count depends on the evidence. It leaves out the [cross-checks](#cross-checks), so run `--check` first. The default name ends in `-brief.pdf`. |
| `--json PATH` | Also write the findings as a [JSON summary](#json-summary). |
| `--compare PATH` | [Compare](#comparing-runs) with the JSON summary of an earlier run. |
| `--no-attach` | Leave the inputs out of the PDF. |
| `--fonts DIR` | Use only this directory for all nine IBM Plex TTF files. Without this option the builder searches `/usr/share/fonts/TTF`, `/usr/share/fonts/truetype/ibm-plex` and `$XDG_DATA_HOME/fonts`. |
| `--check` | Run the preflight, parse the inputs, report the [cross-checks](#cross-checks) and stop. |
| `--verbose` | Report the font directory, the Python and library versions, the parse, the analysis, the charts and their warnings, each layout pass and each file written. With `--check`, the only extra output is the font directory and versions. |
| `--version`, `--help` (`-h`) | Print the version or the usage. Both work without the Python dependencies. |

The input names above are conventions. The JSONL parser uses the header, including the mode when present. Renaming a silent probe log does not make it a verification log.

The run exits `2` if you omit `--bugreport` or `--verify` or combine `--check` with `--out`, `--brief`, `--json`, `--compare` or `--no-attach`.

**Output paths.** Give `--out` and `--json` different destinations. Neither may replace a log, directory, symbolic link or other nonregular file. The PDF also cannot replace the `--compare` summary. The builder **can replace a baseline** if `--json` and `--compare` name the same file. Use separate paths to [preserve both runs](#comparing-runs). Explicit path conflicts exit `2`. A conflict with the default PDF path exits `1`.

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | The report is built, or `--check` could parse the inputs. A differing [cross-check](#cross-checks) does not change the exit code. |
| `1` | The build or check failed, or the builder could not print help or version information to stdout. See [Diagnose Exit 1](#diagnose-exit-1). |
| `2` | Invalid arguments, a conflicting output path or an invalid `SOURCE_DATE_EPOCH`. See [Usage](#usage) and [Environment Overrides](#environment-overrides). |
| `3` | The preflight failed. A Python module is missing or does not load, or a font file or an input is missing or unreadable. The capture and tool logs must be regular files and the fonts must be valid TrueType files. |
| `130` | Ctrl-C, `SIGTERM` or `SIGHUP` ended the run. Nothing is written unless the message names a file already replaced. |

A successful `--check` does not validate a comparison baseline, test the output directory or load every chart dependency. A full build can still exit `3` if a plotting dependency fails to load. The [guide](README.pdf) covers these checks and signals ignored at startup. A closed stdout can hide the final PDF path even after a successful build.

### Diagnose Exit 1

- **Inputs.** Check the file format and mode. The bug report needs its header and dmesg section. Each JSONL log needs a versioned header. A missing, unreadable or invalid `--compare` baseline is a build error (`1`), even though a missing capture or tool log fails preflight (`3`). Use a [schema 1 summary](#json-summary). The two JSONL logs may name at most [32 home directories](#privacy-and-reliability) together.
- **Outputs.** An output cannot be written, the temporary directory for the charts (`$TMPDIR`, else `/tmp`) is full, or the current directory no longer exists. The message names the file or directory that could not be written. If the JSON summary fails after the PDF has replaced its target, the message also names the PDF.
- **Build.** Check for unstable pagination, an unresolved page reference or an incomplete conversion of a figure by svglib. Use `--verbose` to identify the failing stage.

## Environment Overrides

| Variable | Effect |
|---|---|
| `SOURCE_DATE_EPOCH` | Set the PDF timestamp to an integer from `0` to `253402300799` (9999-12-31) in at most 20 ASCII digits. Invalid values exit `2`. Without this setting, the builder uses the capture time, then verification start, then zero. |
| `XDG_DATA_HOME` | Add its `fonts` directory to the default font search. If it is unset or relative, the search uses `~/.local/share/fonts`. |

The build ignores `matplotlibrc` and ReportLab's `RL_*` variables and settings files. An `RL_*` value that ReportLab rejects as it loads still exits `1`.

## The Report

The full report has a cover, contents, eight sections and two appendices. An installation log adds section 9. The numbers below refer to the generated report. A brief report stops after section 3.

| Part | Content |
|---|---|
| Cover | The verdict, the counts, the health tiles, the uptime strip and the action checklist. |
| Contents | Sections and figures with their pages, a reading guide and the severity levels. |
| 1 Summary | Key facts and the register of findings that call for action. |
| 2 Findings | A card for each bug-report finding that calls for action, then the watch items and settings. |
| 3 Actions | Each action with its fish commands, if any, one line each. |
| 4 System health | Verification and optional installation results, hardware checks and CPU scheduler details. Error counts include separate dmesg and journal columns for each applicable source. |
| 5 Boot | Boot chart, subsystem activity, milestones, elapsed times between events, tool runs, capture and the longest dmesg pauses during boot. |
| 6 dmesg | Messages by phase and subsystem, [failure keywords](#counting), matched rules, the post-boot chart and messages, sources and repeated warnings. |
| 7 Journal | An overview per boot, the timeline, entries by process, repeated warnings, messages new in the current boot and the unit failures systemd logged. |
| 8 ry-verify | Results by section, failures and warnings with ry-verify's hints, then the notes. |
| 9 ry-install | Installation result, summary rows with corresponding findings, `FAIL`, `ERR` and `WARN` records, and manual or recovery steps. |
| Appendix A | The `INFO` findings, each with what it means. |
| Appendix B | Input files and full SHA-256 digests, parser cross-checks, methods and sources for the advice. |

### Read the cover

| Verdict | What to inspect |
|---|---|
| `Attention` | At least one `HIGH` or `MED` finding needs attention. Check the summary for missing evidence as well. |
| Findings limited to the lines read | The capture is incomplete, contains repeated sections or has unreadable lines. Inspect [cross-checks](#cross-checks) before drawing conclusions. |
| `Healthy` | No `HIGH` or `MED` finding and no detected gap in the required coverage. Still review any `LOW` actions. |

For `Healthy`, the builder requires at least one dmesg message, both journal section headings and the package-list section. It must find no repeated sections or unreadable dmesg or journal lines. An empty previous-boot section, as on a first boot, is allowed. The verdict covers the available evidence. The [capture script](https://github.com/CachyOS/CachyOS-Settings/blob/master/usr/bin/cachyos-bugreport.sh) filters each boot’s journal with `-p 4..1`. Missing messages can reflect that filter.

**Counts.** The cover shows findings by severity, watch items, dmesg lines and journal entries. It also shows `FAIL`, `WARN` and `GEN_FAIL` for verification and `FAIL`, `WARN` and `DEFER` for installation. A dash signals a log with no readable lines. The tiles show error classes, time to root mount, unit failures, GPU memory and temperatures.

**Uptime strip.** The strip marks boot phases, the first line of each actionable bug-report finding, the verification run and the capture. The caption identifies findings omitted because their first line lacks a reliable time since kernel start.

**Action checklist.** Each action names the findings it answers and its completion test. The commands are in report section 3. A long checklist runs onto the next page.

**Every page.** The footer names the generator, the capture date and the first eight hexadecimal digits of each input's SHA-256 digest. Without a capture date, it labels the verification date instead. After the cover, the header identifies the machine, section and `HIGH`, `MED` and `LOW` counts.

The [guide](README.pdf) also covers grayscale printing and the properties of the generated PDF.

## JSON Summary

Use `--json PATH` to save a baseline alongside a PDF. The summary is ASCII JSON, schema 1. Use the input list from [Quick Start](#quick-start) and pick unused output paths.

```fish
python "$builder" $inputs --no-attach --out baseline.pdf --json baseline.json
and realpath baseline.json
```

| Field | Contents |
|---|---|
| `schema`, `generator`, `day`, `captured` | Format version, builder version, reporting day and capture time. |
| `machine`, `kernel` | System and kernel identification. |
| `inputs` | Capture, verification and optional installation, in that order. Each has `file`, `bytes` and `sha256`. The comparison baseline is excluded. |
| `ry_verify` | Version, profile, mode, result, exit text, numeric or null `exit_code` and totals. |
| `ry_install` | Null without a log. Otherwise includes version, profile, mode, result, exit text, numeric or null `exit_code` and summary row counts. `started` gives the recorded start time. `file` identifies a single-file target with a home directory shortened to `~`. Both can be null. |
| `findings` | `id`, `key`, `severity`, `title`, `first_line` and counts for `dmesg`, `inxi`, `journal_current`, `journal_previous`, `ry_verify` and `ry_install`. For ry-verify, `checks` lists what the records tested. |
| `watch` | Key, kind, title and matching line count for watch items and settings. |
| `actions` | `id`, `title`, `findings` and the completion test (`done_when`). |

### Finding keys

Bug-report findings use the matching rule's key. Tool findings use the following names. When a check appears twice in the same installation summary with the same result, the builder numbers the repeated keys.

| Key or example | Meaning |
|---|---|
| `verify-FAIL-static-PACKAGES` | Verification records grouped by status, phase and section. |
| `verify-pairing` | Evidence points to another machine, installation or boot. |
| `verify-unfinished` | The [paired](#pairing) verification run did not finish. |
| `verify-unlogged` | A paired log lacks records that the run counted. |
| `install-FAIL-services-enable-units` | One run-summary row identified by result and check. |
| `install-FAIL-records`, `install-WARN-records` | Failures or warnings without a complete run summary. |
| `install-pairing` | The installation log belongs to another system. |
| `install-pair` | Installation and paired verification differ in version or profile, or the installation ended after verification started. |
| `install-unfinished` | The installation run did not finish. |
| `install-boot-critical` | Exit `4`, a `FAIL-BOOT-CRITICAL` verdict or a `DO NOT REBOOT` error. |

### Comparing Runs

Save the full path printed by `realpath` above. On the next boot, repeat the [quick start](#quick-start) in a fresh directory. After reviewing `--check`, paste that saved absolute path at the prompt.

```fish
read -l -P 'Earlier baseline.json path > ' baseline
and test -f "$baseline"
and python "$builder" $inputs --no-attach --compare "$baseline" --out current.pdf --json current.json
```

The PDF records the comparison. The JSON output describes the current run and can become the next baseline. It contains no change labels. A warning about another machine does **not** stop the comparison. Confirm the machine before treating any apparent improvement as a fix.

The builder matches findings by `key`. A finding’s `id` can change between runs. For verification it uses status, phase and section. For installation it uses result and check. Without a complete installation summary it can group records only by status.

| Change in the report | How to interpret it |
|---|---|
| New | A finding now requires action. Its prior severity may have been `INFO`. |
| Worse, better or same | The severity rose, fell or stayed the same. |
| Resolved | An actionable finding disappeared or fell to `INFO`, and the new run could assess it. |
| Not compared | The evidence needed to decide was unavailable. Check the reason before counting the issue as fixed. |

The verdict counts new and resolved findings. Below the register, the report lists the first eight resolved findings with titles limited to 70 characters and counts the rest. Different machine names from inxi trigger the warning. Matching names alone cannot prove identity.

#### Why a finding may be excluded

- A log is missing, comes from another system or boot, stopped early or lacks records.
- ry-verify skipped a check or could not make it, for example after its sudo cache lapsed or without a connected Bluetooth headset.
- The ry-install run summary marks the step `SKIP`.
- This run's ry-install log is older than the earlier run's.
- This run redeployed a single file, and the earlier one was a full install or redeployed another file.
- An earlier single-file update logged a `WARN` for a file with a post-hook. A later full installation did not apply that file in a separate step. A post-hook is a restart, reload, boot rebuild or other step that ry-install runs after a single-file update.

See the [guide](README.pdf) for additional cases involving incomplete comparisons.

## How It Works

[Parsing](#parsing) and [pairing](#pairing) determine which evidence the builder can use. [Rules](#rules) classify messages. [Cross-checks](#cross-checks) expose gaps and disagreements.

### Parsing

**Bug report.** The builder splits the log at the separator lines `cachyos-bugreport.sh` writes and numbers its lines as `rg -n` does. It reads the capture time from the `date` line in the C locale or any English locale glibc ships. In another language, the cover and the JSON summary give the line as written.

**Journal dates.** Journal entries carry no year. Each takes the latest year that puts it at most a day after the capture and at most half a year after the entry below it. Without a readable capture time, the newest entry takes the year that puts it within half a year of the ry-verify start. Without either, the report prints the journal's dates without a year.

**Unread lines.** The [cross-checks](#cross-checks) count lines the builder cannot read, such as a journal line with another locale's month names or a dmesg line whose timestamp was redacted because a Wi-Fi network is named `404`. The report also names them beside the totals and statements they affect, except in the cover's counts. The rules still read the text of a dmesg line with a redacted timestamp, but the line has no time.

**JSONL framing.** Keep each tool run in its own file. The parser reads the first header and the last footer, so concatenating runs can mix their records. Each nonblank line must be a JSON object. A malformed final record without a terminating newline can be discarded. A recognizable footer appended to a truncated record on the final newline-terminated line can still be recovered.

**ry-verify log.** The builder reads the header, footer, phases, sections and result records. It counts an `ERR` that ry-verify included in its totals as `FAIL` and a generator failure as `GEN_FAIL`. Failures yield `MED` findings and warnings yield `LOW` findings grouped by status, phase and section. The hardware-mismatch warning is excluded.

**ry-install log.** The builder reads section markers, progress steps and the run summary. A complete summary requires `PHASE_RESULT` rows and a closing `MATRIX_RENDERED` record. Without a complete summary, including after `--install-file`, the builder takes `FAIL` and `WARN` counts from the footer. If either count is absent, it counts records and excludes the `DO NOT REBOOT` banner.

**Run results.** The report gives each run one result. For a finished ry-install run with a summary verdict, that verdict takes precedence over an inference from the exit code. An interrupted run can also have a [separate boot-critical finding](#ry-install-findings).

| Result | Meaning |
|---|---|
| `PASS`, `PASS-WITH-WARNINGS` | The run finished without a failure, the second with warnings. |
| `FAIL` | The run counted a `FAIL` or `GEN_FAIL`, or it ended with a failing exit the counts do not explain. |
| `FAIL-BOOT-CRITICAL` | ry-install reported a boot-critical verdict or, without a verdict, exited `4`. |
| `PREFLIGHT` | The run exited `3`. |
| `interrupted` | A signal ended the run. |
| `unknown` | The log has no footer or no exit code, so it does not state how the run ended. |

**Incomplete ry-verify logs.** In a paired log, `interrupted` or `unknown` is a `LOW` finding, because the log says nothing of the checks past its last record. After a failed write, as on a full disk, ry-verify keeps counting but logs only its footer, if there is room. Missing `FAIL` or `GEN_FAIL` records are a `MED` finding, and missing `WARN` records alone a `LOW` one. A rerun answers each of them.

### Pairing

**ry-verify log.** A mismatch in the [pairing checks](#cross-checks) identifies a different machine, installation or boot. One `LOW` finding names the first mismatch. The builder excludes the log's records from findings, mitigations and citations. The checklist asks you to rerun ry-verify. Only a failing-drive backup and an installation rerun take priority. If you have rebooted, capture a fresh bug report first.

**Uncertain timing.** A verification log has no boot ID. If its timestamp is more than five minutes after capture, the timing check stays `open`. The builder still treats the log as paired unless another check contradicts it. Confirm the selected boot yourself.

**ry-install log.** The builder checks the CPU vendor and root filesystem where both sources provide that information. A paired verification log can supply a missing root UUID. On a mismatch, a single `LOW` finding replaces the installation findings. Its action lists local installation logs.

**Order and version.** If installation and paired verification differ in version or profile, the builder adds one `LOW` finding. Review the [installation guidance](#rerunning-ry-install) before rerunning both tools. If the only issue is that installation ended after verification started, confirm that rebooting is safe, reboot, capture a fresh report and rerun verification alone.

### ry-install Findings

| Evidence | Finding |
|---|---|
| `FAIL` row | `MED`, with the row's check and evidence. |
| `WARN` row | `LOW`, with the row's check and evidence. The row of a restart or a regulatory domain that the next boot makes up for is rated like a `DEFER` row. |
| `DEFER` row | `LOW` until the evidence places installation before the captured boot. The builder then infers that the reboot applied the change and rates the row `INFO`. Confirm the live state with ry-verify. See [Boot Timeline](#boot-timeline). |
| Incomplete or absent run summary | Group failures as `MED` and warnings as `LOW`, excluding the hardware-mismatch warning. A `FAIL` or `PREFLIGHT` result can produce a failure finding even when no failure was counted. |
| `FAIL-BOOT-CRITICAL` result or run summary, or `DO NOT REBOOT` record | `HIGH`, even if the run was interrupted. |
| `interrupted` or `unknown` result | `LOW`. |

In a full report, the register links installation findings to the summary row in section 9.1, the record counts in section 9.2 or the run details in section 9. These findings have no separate cards.

### Rules

Each rule identifies where a message can appear, the patterns that recognize it, its severity, what it means and what to do. The first matching rule claims a line. A systemd unit result of `oom-kill` also counts as an out-of-memory kill.

- **Redacted words.** With `sudo`, the capture script masks the login and host name at word boundaries. From `cachyos-settings` 1.4.2 onward it exempts the host name `cachyos`. From 1.4.5 onward it also masks Wi-Fi network names. Where it can recover the login, the builder uses it for matching and retains the placeholder in quotes. A masked host or network name can still prevent a match.
- **Call traces.** A kernel call trace is a `NOTE` within 50 lines below the line that heads it, such as an OOM report or a hung task. Any other trace makes a `LOW` finding.
- **Related lines.** A rule with context patterns also claims the other lines of the same event, within three lines after a line it claims and from the same source.
- **Mitigation.** A ry-verify `OK` record that shows a finding's mitigation lowers it to `INFO` and is cited, unless a `FAIL`, `GEN_FAIL` or `WARN` record contradicts it.

### Counting

**Subsystems.** A dmesg line belongs to the subsystem its wording names, else to the one its prefix names, else to Other. A journal entry belongs to the process that logged it.

**Sources.** The source is usually the text before the first colon, such as `usb 1-4`. Report section 6.2 lists up to 10 sources. It prioritizes actionable findings, followed by unexplained messages and then explained ones.

**Failure keywords.** The builder matches these 53 keywords as whole words, ignoring case.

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

**Burst.** The first 30-second pause after the last milestone ends the burst. The 600-second window starts at kernel start or the latest of init start, root mount and root switch. A capture at least 30 seconds after the last dmesg line can establish the pause unless sleep stopped the clock. Without a qualifying pause, the final line in the window gives a lower bound (≥) on userspace duration.

**Lost boot.** A ring buffer whose first line comes more than a second after the kernel start has lost the boot. The report then leaves out the boot charts, phases, milestones, pauses and lines after the boot. Report section 5 says where dmesg starts.

**Resets and hardware errors.** Hardware errors count as not checked once dmesg has lost its first line, even within the first second, unless dmesg still shows one. Abnormal resets count as not checked where dmesg does not say how the previous boot ended, as in a virtual machine or before Linux 6.16.

**Kernel start.** A kernel message logged exactly once in both dmesg and the current journal constrains kernel start to the journal's one-second interval. A message emitted while journald is inactive gives only an upper bound. The builder intersects the intervals from messages within five seconds of the first two-sided bound. It takes the midpoint as the estimate and half the width as the initial uncertainty. The uncertainty (±) the report gives also includes clock drift.

Messages after the first suspend or hibernation entry or before the journal's last clock step do not count. The builder discards an estimate that inxi's uptime contradicts. A clock step after the last message or a missing sleep interval may explain the discrepancy.

**Clock steps.** An NTP correction or a daylight saving change can step the journal's clock. Entries before the first confirmed post-step entry have no elapsed time. The uptime strip omits findings whose first line may fall there.

**Tool runs.** The timeline, the uptime strip, the boot chart, the pairing checks and the `DEFER` rows share one assessment of each run. The report places a run before or in the boot and gives it a time only where every clock that could have stamped it agrees. A run stamped after the capture, for ry-verify more than five minutes after it, can lie in a later boot and gets no time. A ry-verify run without a time appears in the timeline table only.

**Time zones.** journalctl prints the journal in the time zone of the capture. If a run was logged in another UTC offset, the timeline converts it to the one the bug report's `date` line states, such as `-03` or `UTC`. An abbreviation such as `EST` states none.

**Sleep.** dmesg's clock stops in deep sleep (S3) and in hibernation and runs on in suspend-to-idle (`s2idle`). The chart of dmesg after the boot marks each sleep that begins after the boot's burst. After one that stopped the clock, the uptime strip times a finding by the journal alone. If dmesg may have lost such a sleep, there is no kernel-start estimate. Report sections 5 and 6.1 then say that a sleep is possibly not counted.

The [guide](README.pdf) describes the signs of a clock step and the clocks that could have timestamped a run.

### Cross-Checks

`--check` and appendix B.2 of the full report use the same checks. The appendix lists each one. On stderr, `--check` prints a match count and identifies exceptions. Its denominator includes matches and differences. An `open` result means the available evidence cannot settle the question and is excluded from that denominator.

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

**Line references.** `BR` identifies a bug-report line, `VJ` a verification line and `IJ` an installation line. Blank lines count. A card quotes up to eight masked evidence lines. Its Lines row gives the line numbers. Journal quotes omit the host name and, unless the boot spans several days, the date. Message tables in sections 6 and 7 use counts.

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

> [!WARNING]
> Resolve boot-critical failures before following any reboot advice below. Check the rebuilt images and entries first.

| Condition | Action |
|---|---|
| Boot-critical failure | Reboot only after a successful rerun. For a full install, look for `PASS` or `PASS-WITH-WARNINGS`. For a single-file run, require exit `0`. |
| Only a full install can enable a unit or add its package | If a single-file log identifies this dependency, run the full install without arguments. Confirm that the summary has no `FAIL` or `WARN` rows. Redeploying an unchanged file can pass while leaving the dependency unresolved. The full install does not add `cpupower`, `bluez` or `networkmanager`. If the log of either run says that one is missing, the checklist lists its `pacman` command first. |
| Deferred step | Reboot to apply it, capture a new bug report and run ry-verify again. In a report from the later boot the step should no longer appear as `LOW`. |
| Single-file hook awaiting boot or login | Reboot and test with ry-verify. If the captured boot already followed the run, it applied the change. In that case retain the rerun. |
| Other single-file post-hook messages | Act on the cited records manually, then run ry-verify in place of a redeploy. Check the [same-boot retry rules](#pending-changes-in-the-same-boot) before deciding whether a hook still needs manual work. |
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

**Figures.** A full report can include five figures covering the boot, boot activity by subsystem, dmesg after boot, journal timing and verification results by section. The journal timeline uses a log scale when a bar reaches 20. The boot chart covers the burst. It also shows verification and capture up to twice the burst length, within 600 seconds of kernel start. Look for later events in the timeline table and, when their times are known, the uptime strip.

**Missing data.** A log section without content is one sentence, which counts any lines that could not be read. A journal with such lines also keeps its overview table. A journal boot that the bug report lacks or of which no line could be read counts as not read, never as zero. A figure without data is left out, and its section says so.

## Privacy and Reliability

> [!WARNING]
> The builder attaches the original capture, verification log and any installation log by default. The `--compare` baseline is never attached. Use `--no-attach` to exclude the raw logs. Input filenames appear in the PDF subject metadata even when attachments are disabled. Review the report, filenames and any JSON summary for identifying details before sharing.

### Check a sharing copy

Run these Poppler checks in the directory containing the quick-start PDF.

```fish
pdfdetach -list report.pdf
and pdfinfo report.pdf
```

Expect zero embedded files. Review the title and subject, then inspect the pages for host names, paths, command arguments and other identifiers. Check any JSON summary separately. A brief report can still contain the raw logs. Masking applies to displayed data and never rewrites an attached file.

**Masking.** Quotes and tool section names use placeholders such as `[root UUID]` and `[serial]`. Masked items include UUIDs, machine IDs in journal paths, USB4 domain IDs, USB serials and drive serials in `/dev/disk/by-id` names and UDisks2 paths. They also include MAC and IP addresses (IPv4 and IPv6), home directories, email addresses and NetworkManager connection names in keyfile paths, including Wi-Fi SSIDs.

Home paths in the two JSONL logs identify logins. Names at least three characters long containing a letter or underscore become `<user>` wherever they stand as words, but not inside a longer word such as `backup_alex`. This mirrors the login redaction in the bug report. A larger identifier containing the login keeps its own placeholder, such as `[email]`. The combined limit is 32 home directories. Exceeding it causes exit `1`.

**Versions and addresses.** Facts preserve versions like `1.20.3.4`. Quotes usually mask them as IPv4 addresses. Version context includes a preceding letter, digit, underscore (`_`), period (`.`), hyphen, colon, single slash or inxi's `v:`, as in `v1.20.3.4` and `linux-firmware-1.20.3.4`. A following letter, digit, underscore or fifth number also indicates a version. Numeric URL hosts after `//` and addresses after `-`, `:` or `/` followed by a port, as in `sshd@3-10.0.0.2:22-…`, remain masked. URL host names remain visible.

**Characters.** The builder removes ANSI escapes. Format characters, bytes that are not UTF-8 and control characters other than tab and line feed show as `U+FFFD`. So does text that IBM Plex Sans lacks, such as Chinese, Japanese or emoji. The JSON summary and the attachments keep that text.

**Output files.** The builder writes temporary files beside their destinations, then replaces the PDF first and the JSON summary second. A failure between steps can leave a new PDF and an older summary. The builder tries to preserve existing permissions, group and access ACL. Check permissions before sharing.

**Reproducible builds.** Keep the builder version, input contents and filenames, build options, comparison baseline, fonts, library versions, zlib build and `SOURCE_DATE_EPOCH` fixed. The project reports byte-identical results under these conditions. The [repeat-build test](#test-the-report) checks this locally.

### Limits

| What | Limit |
|---|---|
| Rule matching | The first 4,096 characters of each dmesg line, journal entry or inxi line. Boot milestones, facts and kernel command-line checks keep the same limit. |
| Quotes and facts | 400 characters. A tool's record quoted in a sentence, a finding's note or a command comment gets 160, but a hint or ry-install record that gives a command gets 400 in the comment. |
| Cards | 8 quoted evidence lines. The Lines row lists 40 line ranges per log. |
| Failure tables | 40 sections per tool and 20 rows per section. |
| Other tables | 20 processes in the journal, 40 rows of notes and 40 of unit failures. |
| ry-verify chart | The 40 sections with the most `FAIL`, `GEN_FAIL` and `WARN` records. |

A last row, the Lines row or the chart's caption counts what is left out. Three or more similar records of one section share one row. The [guide](README.pdf) lists additional display limits.

## Adding Rules

Add a `RULES` entry with its key, title, area, severity, streams, patterns and explanation. Choose `HIGH`, `MED`, `LOW`, `INFO`, `WATCH`, `SETTING` or `NOTE`. Supply an action for an actionable finding. For `INFO`, appendix A prints only the explanation. An empty explanation omits the corresponding row on a card. The following fields are optional.

- `window="shutdown"` — Limit the rule to the previous boot's shutdown window, within 15 s of its last entry.
- `idents` — Limit the rule to certain processes.
- `mitigated_by` — Let a ry-verify record mark the finding mitigated. With `covers="ids"`, that record or the sub-heading above it must name each device by its USB vendor and product IDs. Each evidence line must name one.
- `context` — Claim the other lines of one event.
- `lead` — Claim such a line only while the last line claimed is the rule's own match and fits no `context` pattern.
- `cites` — Quote ry-verify's record about the same setting.
- `task`, `done` — Set the checklist action and its completion test for a `HIGH`, `MED` or `LOW` rule that no failure action covers.

A function under the rule's key in `RULE_COMMANDS` builds a task's commands from the finding's evidence.

## Verify

### Test the report

Use the selected inputs from [Quick Start](#quick-start). First check the logs and review the cross-checks even when the exit code is `0`.

```fish
python "$builder" $inputs --check
```

The following test builds two private PDFs with the original logs attached. It also compares the JSON outputs and checks a separate attachment-free PDF. Skip the upgrade if Poppler, Ruff and ty are already installed.

```fish
# DANGER  Review the full system upgrade before confirming.
sudo pacman -Syu --needed poppler ruff ty
```

```fish
set -l d (mktemp -d)
and python "$builder" $inputs --out "$d/a.pdf" --json "$d/a.json"
and python "$builder" $inputs --out "$d/b.pdf" --json "$d/b.json"
and cmp "$d/a.pdf" "$d/b.pdf"
and cmp "$d/a.json" "$d/b.json"
and echo reproducible
and pdffonts "$d/a.pdf"
and pdfdetach -list "$d/a.pdf"
and python "$builder" $inputs --no-attach --out "$d/review.pdf"
and pdfdetach -list "$d/review.pdf"
and pdfinfo "$d/review.pdf"
```

| Check | Expected result |
|---|---|
| Both `cmp` calls | Each pair matches byte for byte. The next line prints `reproducible`. |
| `pdffonts` | Every row has `yes` in the `emb` column. |
| `pdfdetach -list` on `a.pdf` | Two attached inputs, or three with `--install`. |
| `pdfdetach -list` on `review.pdf` | Zero attachments. |
| `pdfinfo` | Review the title and input filenames before [sharing](#check-a-sharing-copy). |

The files remain under `$d` for inspection. A reproducible report can still be based on mismatched logs.

### Check the source

Run from the repository root. Ruff reads [ruff.toml](ruff.toml). The ty check needs no project configuration.

```fish
cd (path dirname "$builder")
and ruff check build_report.py
and ruff format --check build_report.py
and ty check build_report.py
```

## Troubleshooting

| Symptom | Next step |
|---|---|
| fish says the script exists but is not executable | Run `python "$builder"` as in [setup](#1-prepare-the-builder). Direct execution from the source directory also works after `chmod u+x build_report.py`. |
| No capture or unreadable capture | Check `pwd` and `stat cachyos-bugreport.log`. Confirm you are in the private run directory and the file is readable as the invoking user. Keep the builder unprivileged. |
| No matching verification log | Run ry-verify with `--verify`. Confirm its reported path and check for log write failures. |
| `ls -t` fails or selects the wrong log | If `ls` resolves to `eza`, `-t` means `--time`. Use [input selection](#3-select-the-inputs) and confirm the filename. |
| The builder exits `0` with an unexpected result | Read the [cross-checks](#cross-checks) on stderr with `--check`. Confirm the capture, verification and optional installation refer to the intended runs. |
| No new PDF after a check | `--check` writes no files. Run the build separately. For a failed build, see [exit codes](#exit-codes). |
| ty reports unresolved imports | Check the Python environment ty uses. For the system interpreter, install the [pacman dependencies](#1-prepare-the-builder). Running the script through uv alone leaves those imports unresolved in the system environment. |

## Contributing

This project targets the GTR9 Pro. Use [GitHub issues](https://github.com/ryanmusante/gtr9-postboot-log-analysis/issues) for questions and bug reports. Include the builder version, exit code and a reviewed excerpt. Remove identifying information before posting. Open an issue before submitting a pull request.

## License

[MIT](LICENSE) · Ryan Musante
