# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions are MAJOR.MINOR.PATCH. The history starts with 5.0.0, the first
published release, and has no entry for 7.24, 7.26 to 7.29, 7.37 or 7.38. A
release that was not published on its own has the date and link of the next
one. The last changes of 6.0.0 were first published with 7.0.0, and those of
7.0.0 with 7.1.0.

## [7.43.0] - 2026-12-30

### Added

- Add a `MED` finding (`kwin-pageflip`) for display updates that time out in
  KWin.
- Add a `LOW` finding (`device-timeout`) for a device that systemd gave up on,
  such as the missing drive of an `/etc/fstab` entry.
- Add the checks behind each ry-verify finding (`checks`) and the start of the
  ry-install run (`started`) to the JSON summary.
- Add a [post-boot log analysis guide](README.pdf), a PDF/X-4 file for print,
  in place of the PDF copy of the README.

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.313.0, ry-install
  7.304.0 to 7.313.0, `cachyos-settings` 1.5.0 and ReportLab 5.2.0.
- Suggest `nvme log smart`, not the deprecated `nvme smart-log`, for storage
  errors.
- Word the checklist's titles to suit warnings as well as failures, and one
  item as well as several.
- Show an undecided cross-check as `open`, and call a stretch without dmesg
  output a pause throughout the report.
- Give the README the same structure, terms and formatting as the READMEs of
  ry-install and ry-verify, and move long lists and exceptions to the guide.
- Document that some commands in the report come from the logs, so each needs
  a look before it runs.
- Document what `Healthy` does not cover, and when a reboot must wait for a
  ry-install rerun.
- Document that a new JSON summary leaves out findings that its run could not
  judge.
- Document in the README's Quick Start how to clone the repository.
- Shorten this changelog to one short entry for each notable change.

### Fixed

- Report the failures of an interrupted or killed ry-install run as `MED` and
  its warnings as `LOW`, instead of calling the system `Healthy`.
- Rate a boot-critical ry-install failure `HIGH` also when the log ends right
  after the run summary.
- Report `amdgpu` page flips that time out and a GPU that does not start or
  resume as a GPU failure (`gpu-hang`).
- Rate an NVMe timeout whose request had completed as a watch item
  (`nvme-polled`), not as a `HIGH` storage error.
- Recognize unit failures and reset reasons when a redacted host or Wi-Fi
  name, such as `result` or `control`, hides a word of them.
- Find errors in dmesg lines whose timestamp was redacted, as by a Wi-Fi
  network named `404`, and count these lines as unread.
- Count hardware errors and abnormal resets as not checked where dmesg does
  not cover them.
- Show a journal boot that the bug report lacks as missing, not with 0
  entries, and name a missing log of the previous boot on the cover.
- Count earlier findings as not compared, not as resolved, in more cases that
  `--compare` cannot judge, such as a headset check without a headset.
- Leave open whether a run belongs to the captured boot when it is stamped
  after the capture or, for ry-verify, more than 5 minutes after it.
- Leave open whether a run belongs to the captured boot also when the previous
  boot's clock can have stamped it before that clock was set back.
- Place runs and findings correctly in more cases where daylight saving time
  ended during the captured boot, and give the right reason for a missing
  time.
- Keep the kernel-start estimate in more cases where dmesg has lost the boot.
- Count a suspend or hibernation as a sleep only once the kernel has frozen
  the tasks.
- Give the userspace time as a lower bound when a deep sleep or hibernation
  hides whether a pause ended the boot's burst.
- Rate a restart or regulatory domain that ry-install missed `INFO`, not
  `LOW`, once a boot has applied it, and stop advising a full install for it.
- Stop comparing ry-install's version and profile with a ry-verify log of
  another boot or machine.
- Show the UTC offset of a ry-install run when it differs from that of the
  ry-verify run.
- List the backup of a failing drive first on the checklist, and the
  ry-install rerun before the ry-verify run that checks it.
- Advise a manual step, not the same rerun, where a masked or missing unit
  blocked a restart or systemd-resolved cannot read its drop-ins.
- List the command for a missing cpupower, BlueZ or NetworkManager package
  before the full install, which does not add it.
- Repeat the hardware override in the rerun of a ry-install run that used it.
- List the steps for an unpaired log in order: capture, ry-verify, new report.
- Keep the whole command of ry-verify's boot repair hints and of ry-install's
  records on the checklist.
- Show beside the failed check why udev ignores a rule, as ry-verify logs it.
- Show ry-install's numbered manual and recovery steps in Section 9.3, and in
  Section 9.2 how many records a cut log lacks.
- Give every drive that inxi lists a row in the system health table, and the
  fan speeds their unit.
- Label only the UUID of the mounted root `[root UUID]`, not a stale one in a
  boot entry or one from another machine's log.
- Explain the startup noise of more Plasma programs and of the desktop portal
  as `INFO`.
- Sort dmesg lines of `ixgbe`, `amd-pmf`, `snd-usb-audio` and other drivers,
  and those reworded in Linux 7.0 and 7.3, into their subsystems.
- Correct the advice on sched_ext schedulers, kernel taints, redacted D-Bus
  units, a locked wallet, Wi-Fi firmware timeouts and truncated workqueue
  names.
- Show on stderr which cross-checks differ when `--brief` leaves out their
  table.
- Correct the labels, marks and alignment of charts, tables and cards.
- Draw the same charts when `MPL_IGNORE_SYSTEM_FONTS` is set, which hid IBM
  Plex Sans from matplotlib 3.11.
- Name the file when a full disk or temporary directory stops a build, and the
  reason when an installed Python module does not load.
- Report a Ctrl-C during the reading of a font only as an interrupt, not also
  as a damaged font.
- Restore the ReportLab settings of a program that calls the builder, so that
  its later PDFs keep their date and font.
- Correct the README on what `cachyos-bugreport.sh` redacts: your login only
  with `sudo`, and Wi-Fi names from `cachyos-settings` 1.4.5 on.
- Correct the README on `--check`, the evidence on a card, sleeps in the dmesg
  chart and ry-verify's log after a failed write.

### Security

- Mask the serial numbers of USB sound cards, Steam Controllers and drives in
  the names that PipeWire, the kernel and UDisks2 give them.
- Mask a login after an escaped separator, as in `mnt-backup\x2dlogin.mount`,
  and a login with a hyphen in a unit name.
- Mask UUIDs written with underscores, as in KDE Connect IDs.
- Mask a connection name without `.nmconnection` in full when another path
  follows it.
- Mask email and IPv6 addresses in more cases where other text adjoins them,
  such as a digit, a port number or a hyphen.

## [7.42.0] - 2026-12-22

### Added

- Add a `HIGH` finding (`drive-health`) for a drive that fails its SMART
  health test.
- Add a `HIGH` finding (`machine-check`) for uncorrected hardware errors and a
  watch item (`machine-check-corrected`) for corrected or deferred ones.
- Add a `LOW` finding (`kernel-trace`) for kernel call traces of no known
  cause and for events such as failed memory allocations or blocked suspends.
- Add a finding (`verify-unlogged`) for a ry-verify log that lacks records its
  run counted: `MED`, or `LOW` for `WARN` records alone.

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.312.0, ry-install
  7.304.0 to 7.312.0, svglib 2.6.0, ruff 0.17.8 and ty 1.5.0.
- Compare overridden kernel parameters as well when pairing the logs, within
  the first 4,096 characters of the kernel command line.
- Build `--brief` reports and read some huge logs faster, and draw at most
  2,000 sleeps or bars in a chart panel.

### Fixed

- Call a system `Healthy` only when dmesg and the journal were read in full,
  and name what could not be read.
- Report a failed ry-install run also when its log was cut short, going by the
  footer's counts and exit code.
- Report more filesystem and NVMe failures as storage errors, but no longer a
  plain `nvme reset`.
- Report systemd-oomd kills (`MED`), GPU compute queue resets, soft lockups in
  the journal and more kernel taints.
- Stop logins such as `dev` and `boot` from hiding errors or altering advice,
  and accept the bug report of a host named `CachyOS`.
- Read journal entries of processes with spaces or brackets in their names,
  and tell programs tagged `kernel` from the kernel.
- Place ry-verify and ry-install runs in the right boot, or in none, after
  clock or time zone changes, and say why in Appendix B.2.
- Count each failed unit once, also one that failed just before a power loss,
  and rate every D-Bus-activated unit with a redacted name `INFO`.
- List a failed start attempt before this boot as a watch item
  (`start-failed`), not as a `MED` finding.
- Report lost links of devices named like `wifi-5g` or `lan0`, and give the
  card's limits as a possible cause of a downgraded Wi-Fi link.
- Split the `INFO` finding on PCIe error reporting, fan speed and USB link
  power into `aer-firmware`, `fan-speed` and `usb-lpm`.
- Give a missing default audio device that is not a Bluetooth one an `INFO`
  finding of its own (`audio-default`).
- Refuse a default PDF name that would replace the `--compare` summary (exit
  `1`), and exit `0` when another program moves the finished PDF away.
- Exit `1` when unbuffered `--help` or `--version` output is lost and `3` when
  ReportLab cannot read a module file, and name a deleted start directory.
- Exit `130` on an early Ctrl-C under `nohup` on Python 3.13 or later, and
  delete the chart directory after a second signal too.
- Advise a reboot or manual step where a rerun would skip the change or fail,
  and a rerun where ry-install 7.312.0 or later retries it.
- Put the reboot last on the checklist, and call a deferred step done once a
  later boot's report no longer rates it `LOW`.
- Give the right commands for unusual script paths, hyphenated Wi-Fi devices,
  other users' units and kernel errors logged as notices.
- List ry-verify's "re-run ry-install" fixes as suggestions, and keep the
  first command of a fix that is cut to fit.
- Correct the advice on storage errors, crashes without a core dump, JACK
  servers and zswap.
- Count earlier findings as not compared, not as resolved, in more cases that
  `--compare` cannot judge, and correct the reasons it gives.
- Compare `--install-file` findings only for the same file, which the JSON
  summary names as `file` in `ry_install`.
- Show a ry-verify run as stopped, with the reason, when a startup check
  refused it.
- Take the machine's name from its board where inxi gives none, as on the GTR9
  Pro, and leave out parts given as `N/A`.
- Correct the kernel start, pauses and times of runs after hibernation, long
  uptime or clock changes, or leave them out when uncertain.
- Place findings correctly on the uptime strip, also after a sleep, or leave
  them out when uncertain, and mark hibernations in the dmesg chart.
- Name the day of a quoted journal line when the boot spans several, and date
  entries correctly after a year of uptime.
- Count partition, SATA, exFAT and NTFS lines under Storage, and group
  messages that differ only in a PID or address.
- Fall back to IBM Plex Sans, then to `U+FFFD`, for characters that a font
  lacks, instead of dropping them.
- Show up to 52 characters of a cover tile's detail, and list fewer line
  ranges in Record cells and, for very long logs, in Lines cells.
- Stop long table rows from failing the build, wide numbers from breaking and
  figure labels from overlapping.
- Ignore ReportLab and matplotlib settings files and `MPLBACKEND`, and accept
  a `TMPDIR` whose name is not UTF-8.
- Correct section references, the severity levels on the contents page and the
  README on bug report dates in other languages.

### Security

- Mask logins that start with a digit, dot or non-ASCII letter, end with a
  hyphen or hold a plus sign; one without a letter or `_` stays readable.
- Mask home directories in full when the login holds a plus sign or non-ASCII
  letter, and email addresses with combining accents or vowel signs.
- Mask in full a connection name that holds a colon and a space, in messages
  of NetworkManager and ry-verify.
- Mask an IPv6 address and its zone right before a colon, and all of an
  address with 6 two-digit groups in a row.
- Mask UUIDs, MAC addresses and logins in the JSON summary's ry-verify keys;
  sections that then read alike make one finding.

## [7.41.0] - 2026-12-16

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.311.0 and ry-install
  7.304.0 to 7.311.0.
- Refuse ry-verify and ry-install logs that together name more than 32 home
  directories (exit `1`).
- Suggest a rerun where ry-install 7.311.0 or later retries a pending
  `--install-file` change in the same boot.
- Show at most 40 log sections in the ry-verify chart and in Sections 8.2 and
  9.2, and say how much is left out.

### Fixed

- Stop taking findings from some ry-verify logs of an earlier boot or of a
  boot with another kernel command line.
- Stop placing ry-install and ry-verify runs in the wrong boot after some
  clock changes.
- Read a ry-verify or ry-install log whose footer landed on the line of a
  record that a full disk cut short.
- Suggest the full install, a reboot or a fix by hand where rerunning
  `--install-file` would change nothing.
- Suggest a new ry-verify run, not another install, when ry-install ended
  after ry-verify started but version and profile match.
- Rate a deferred ry-install step `INFO`, not `LOW`, also where only the
  previous boot's journal shows the reboot after it.
- Stop treating some `amdgpu` errors and audit denials as boilerplate, so that
  their failure keywords count.
- Suggest `nvme smart-log` for storage errors and `systemctl --user status`
  for user units with redacted names.
- Count earlier findings on a step that ry-install now marks `SKIP` as not
  compared under `--compare`, not as resolved.
- Exit `3`, not `1`, when a module that matplotlib or svglib needs is missing,
  and name its pacman package.
- Report a malformed `--compare` summary or ReportLab setting in one line
  (exit `1`), and ignore `~/.reportlab_mods`.
- Fail before the layout when the output is another user's file in a sticky
  directory such as `/tmp`.
- Exit `130` on a Ctrl-C at startup, and restore a calling program's signal
  handlers and svglib limits.
- Estimate the kernel start after more kinds of clock change, and keep the
  timeline and charts in order.
- Count a late Wi-Fi association as part of the boot when a slow disk
  passphrase delayed it.
- Show a dash, not `0`, on the cover for a log with no readable line and in
  Section 4.2's journal columns for abnormal resets.
- Show in Appendix B.2 and under `--check` which sections a bug report holds
  more than once; the builder reads only the first of each.
- Group more disk errors by device in Section 6.2, and name the system manager
  for unit failures without a PID in Section 7.6.
- Read older journal entries of February 29, inxi items numbered from 100 up
  and very long mount lines correctly.
- Cut ry-install results and verdicts at 40 characters, and handle malformed
  rows and huge messages faster.
- Correct small errors in the report's wording, order and page links, such as
  `120 s` for 2 min.
- Correct the README on the masking of machine IDs and serials, and on host
  names in URLs, which stay visible.
- Correct the README on Arch Linux, which needs the bug report and logs of a
  CachyOS system, and on the log names of full installs (`install-2*.jsonl`).
- Correct the README and Appendix B.3 on limits, pairing, `--compare`, exit
  `1`, quotes and boot phases.

### Security

- Stop section names and Section 6.2's dmesg sources from showing part of a
  UUID, FAT volume ID, USB serial or login.
- Mask in full a connection name that holds a quote (`Joe's iPhone`) or ends
  at a line feed, in messages of NetworkManager and ry-verify.
- Mask logins that an ANSI escape splits, and in most cases serials, drive
  names, home directories and email addresses too.
- Mask identifiers in the JSON keys of ry-install findings; the keys of
  ry-install's own checks stay the same.
- Show tabs and line feeds in a log's version, profile or mode as `U+FFFD`, so
  that it cannot forge `--check` lines.
- Keep the directory's default ACL off a PDF or summary that replaces a file,
  as it could let other users read it.

## [7.40.0] - 2026-12-09

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.310.0, ry-install
  7.304.0 to 7.310.0, `cachyos-settings` 1.4.9 and ty 1.3.0.
- Show in the captions what the uptime strip and the charts leave out.

### Fixed

- Count the Btrfs error that forces a filesystem read-only as a storage error,
  and list more Btrfs lines by device.
- Recognize a ry-verify log of an earlier boot even when the bug report's date
  is in a language the builder cannot read, such as German.
- Stop listing ry-install's hardware-mismatch warning as a finding, and
  failing steps for an interrupted run that had none.
- Flag a ry-verify or ry-install log with a malformed version in Appendix B.2.
- Count findings this run cannot check as not compared under `--compare`, and
  name another machine only if both runs name theirs.
- Show a dash, not `0` or a clean check, where dmesg lost the boot or no line
  of a log could be read.
- Exit as documented, not `120`, when messages cannot be written, and `1` when
  `--help` or `--version` cannot print.
- Exit `2` when `--out` or `--json` ends in `/.` or `/..` or when
  `SOURCE_DATE_EPOCH` has blanks around its digits.
- Check font files for damaged glyph data (exit `3`) and the output directory
  for search permission before the layout.
- Exit `130` on a Ctrl-C while modules load, leave no temporary directory and
  restore a calling program's signal handlers.
- Correct boot, shutdown and warning times in more cases, such as after a
  clock change, a slow passphrase or an XFS log replay.
- Show BORE on kernels 6.12, 6.18 and 7.3, count KVM's `itlb_multihit`
  mitigation and drop the socket from the CPU model.
- Cut a unit name in an action at 400 characters, and list a failure's first 3
  hints in Section 8.2 and the rest in the notes.
- Keep every input attached to the PDF when filenames collide.
- Count a finding's inxi lines as evidence in the JSON summary, as its card
  does.
- Ignore `RL_*` variables and ReportLab settings files when building the PDF;
  a value ReportLab rejects still means exit `1`.
- Correct the README on a JSON key and on version numbers in quotes, and split
  2 commands that the PDF copy of the README wrapped.

### Security

- Mask IPv4 addresses in URLs, before a port and after words such as `dev:`,
  and IPv6 addresses after a label or with an IPv4 tail.
- Mask email addresses, UUIDs and IPv6 addresses in full when part of them is
  a login or a redacted name.
- Mask FAT, exFAT and NTFS volume IDs after `UUID=` or in a `by-uuid` name as
  `[UUID]`, and `/dev/disk/by-id` names as `[serial]`.
- Mask MAC addresses with dashes or in interface names, and NetworkManager
  connection names in keyfile paths as `[connection]`.
- Remove more terminal escapes from quotes and section names, mask identifiers
  after them and show format characters as `U+FFFD`.
- Never write a replaced PDF or summary with a wider mode than the old file's,
  and keep its group and ACL where possible.

## [7.39.0] - 2026-12-05

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.309.0 and ry-install
  7.304.0 to 7.309.0, and cover bug reports of `cachyos-settings` 1.4.8.

### Fixed

- Read a ry-verify or ry-install log whose last line was cut short, as by a
  full disk, instead of rejecting it.
- Exit `2` when `--json` names the `--out` PDF, or `--out` the `--compare`
  summary, which the PDF overwrote.
- Exit `3` instead of `1` for some damaged font files and for a font file
  without a name.
- Keep ignoring a signal ignored at startup, as under `nohup` or in a script's
  `&` job, instead of ending with exit `130`.
- Suggest the full install instead of a rerun when an `--install-file` log
  says that the full install enables a unit.
- Count and list a ry-install log's results correctly even without a whole run
  summary; its action quotes 6 records and counts the rest.
- Estimate the kernel start correctly when the clock was set back by more than
  a minute after the boot.
- Stop showing a reason in a ry-verify record, such as
  `(journalctl and dmesg both empty)`, as a suggested command.
- Name the JSON summary as well as the PDF when an interrupt comes after both
  are written.

### Security

- Exit `2` when `--out` or `--json` names a symbolic link, which another user
  could plant, and fail the build when the default output name is one.
- Keep the file mode of a replaced PDF or summary, such as `0600`, instead of
  resetting it to `0644`.

## [7.36.0] - 2026-12-03

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.308.0, ry-install
  7.304.0 to 7.308.0, ReportLab 5.0.1, ty 1.1.0 and the lowest required
  version of each library, and cover bug reports of `cachyos-settings` 1.4.6
  and 1.4.7.
- Suggest reruns of ry-verify and ry-install from their clones in `~/src` when
  the log gives no usable script path.
- Restyle the report in navy, with figure tones that stay distinct when
  printed in gray.

### Fixed

- Continue a checklist too long for the cover on a page headed "Action
  checklist", not on a second cover.

## [7.35.0] - 2026-12-01

### Added

- Add `--install PATH` to read the log of a full or single-file ry-install run
  (7.304.0 or 7.305.0) and attach it to the PDF.
- Add Section 9 on the ry-install run and its manual steps, and show the run
  on the cover and in the key facts, Section 4, the timeline and Appendix B.
- Rate ry-install results: `HIGH` if boot-critical or `DO NOT REBOOT`, `MED`
  for `FAIL`, `LOW` for `WARN` or `DEFER` and `INFO` for an applied `DEFER`.
- Add a `LOW` finding for an unfinished ry-install run (`install-unfinished`),
  and a single one for a log of another system (`install-pairing`).
- Add a `LOW` finding for a ry-install log of another version or profile than
  ry-verify's, or one that ended after ry-verify started (`install-pair`).
- Suggest a rerun for failed ry-install steps, a reboot for deferred ones and,
  after a boot-critical failure, a reboot only once a rerun passes.
- Cross-check the ry-install run and the version of each log in Appendix B.2,
  and name the sources of a finding's advice in Appendix B.3.
- Add `ry_install` and `install-` finding keys to the JSON summary; without
  this system's ry-install log, `--compare` counts them as not compared.
- Add a `LOW` finding for a sched_ext BPF scheduler in dmesg (`sched-ext`).

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.305.0, ReportLab 5.1.3,
  svglib 2.5.0 and ty 0.0.115 and 1.0.0.
- Clarify in the README that a byte-identical PDF needs the same zlib build.

### Fixed

- Count systemd 260's message for a skipped unit as boilerplate, and stop
  calling an unclean exFAT volume a FAT one.
- Refuse `--check` with `--out` or `--no-attach` (exit `2`).

### Security

- Mask a login as `<user>` wherever it appears when a home directory in the
  ry-verify or ry-install log names it.

## [7.34.0] - 2026-11-26

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.304.0 and ty 0.0.112.

## [7.33.0] - 2026-11-25

### Changed

- Build reports faster, above all for ry-verify logs with thousands of records
  before the checks.
- Extend the tested versions to ReportLab 5.1.2 and ty 0.0.110 and 0.0.111.

### Fixed

- Start a command that ry-verify suggests on a new comment line, so that
  nothing before it reads as part of the command.

## [7.32.0] - 2026-11-21

### Added

- Add a `LOW` finding when the captured boot's ry-verify run was interrupted
  or its log has no footer or exit code (`verify-unfinished`).
- Add watch items for a Wi-Fi link that ended and for one that the regulatory
  domain downgraded.

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.302.0.
- Show `journalctl`, `coredumpctl` and `findmnt` commands in ry-verify's
  failures and warnings as suggestions, and cite each hint with its record.
- Show ry-verify's hints in the row of their failure (Section 8.2), and make
  one row of 3 or more notes worded alike (Section 8.3).

## [7.31.0] - 2026-11-21

### Fixed

- Correct the README on the source and subsystem of a dmesg line: a DRM
  function tag sets them, not a DRM error.

## [7.30.0] - 2026-11-21

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.300.0, and cover bug
  reports of `cachyos-settings` 1.4.5.
- Show a `sudo` command after a dash as a suggestion, as in the boot entry
  hints of ry-verify 7.300.0.

### Fixed

- Keep the command at the end of a long ry-verify hint when the hint is cut.

## [7.25.0] - 2026-11-19

### Changed

- Name the edition, full report or brief report, in the cover's band in place
  of the capture date, and the project as the PDF's author.
- Use CPU, board and GPU as temperature labels, and 1, 10 and 100 instead of
  10^0, 10^1 and 10^2 on log-scale count axes.
- Name all missing Python modules at once, so that one `pacman` command
  installs them.
- Divide the README into shorter parts, and document that Quick Start and
  Verify run on CachyOS as on Arch Linux.

### Fixed

- Show a ry-verify hint without a fix command, such as one on a lapsed sudo
  cache or a mention of `iw`, as a note, not as a suggestion.

## [7.23.1] - 2026-11-19

### Changed

- Support ry-verify 7.272.0 to 7.274.0 logs, going by its source rather than
  by tests, and test with ruff 0.17.6.
- Document in Appendix B.3 that the kernel-start estimate skips messages after
  a suspend.

## [7.23.0] - 2026-11-18

### Changed

- Extend the tested versions to ry-verify 7.265.0 to 7.271.0 and ty 0.0.105 to
  0.0.107.

### Fixed

- Suggest `sudo true` instead of `sudo -v` before a rerun when `verifypw`
  keeps `sudo -v` from caching a credential.

## [7.22.0] - 2026-11-16

### Changed

- Trim repeats, examples and finer detail from the README.

## [7.21.0] - 2026-11-16

### Removed

- Remove the unused `requires` field, which could limit a rule to hardware
  that the bug report names.

## [7.20.1] - 2026-11-16

### Changed

- Simplify the code of `build_report.py`; the results stay the same.

## [7.20.0] - 2026-11-16

### Changed

- Simplify the code of `build_report.py`; the results stay the same.

## [7.19.1] - 2026-11-16

### Fixed

- Show the number of unreadable dmesg lines in the key facts, instead of "0
  dmesg lines".

## [7.19.0] - 2026-11-15

### Added

- Add a cross-check of dmesg lines that cannot be read, also before the first
  timestamp; the report, `--check` and `--verbose` count them.
- Recognize CPU mitigation messages on Register File Data Sampling, Transient
  Scheduler Attacks and Speculative Return Stack Overflow.

### Changed

- Support ry-verify 7.266.0 to 7.268.0 logs, going by its source rather than
  by tests.

### Fixed

- Count units that failed in different boots per boot, not as if all had
  failed in both.
- Name the boot phases in the uptime strip's caption only when the strip draws
  one.

## [7.18.0] - 2026-11-14

### Changed

- Simplify the code of `build_report.py`; the results stay the same.

## [7.17.1] - 2026-11-14

### Fixed

- Keep `--check` fast on very long runs of spaces, names or values.
- Stop reading a space as the value of an inxi key that has none.
- Report a truncated figure file as unreadable, instead of raising
  `ZeroDivisionError`.

## [7.17.0] - 2026-11-14

### Changed

- Simplify the code of `build_report.py`; the results stay the same.

## [7.16.1] - 2026-11-14

### Changed

- Simplify the code of `build_report.py` and drop an unused exception from
  `ruff.toml`; the results stay the same.

## [7.16.0] - 2026-11-14

### Changed

- Structure the README like the ry-install and ry-verify ones, with tables for
  requirements and exit codes.

## [7.15.1] - 2026-11-14

### Fixed

- Give svglib's reason again when it cannot read a figure.
- Keep `--check` fast on inxi output that repeats one key many times.

## [7.15.0] - 2026-11-14

### Fixed

- Stop the build from failing on a ry-verify log with hundreds of sections.
- Stop `--compare` from taking the same machine for another when its name
  holds a version of 4 numbers.
- Include rows that open with a slash in the package count again.
- Correct the README on ry-verify 7.266.0, whose support rests on its source,
  not on tests.

## [7.14.1] - 2026-11-14

### Changed

- Support ry-verify 7.266.0 logs.

### Fixed

- Show versions such as `1.20.3.4` in the key facts and the system health
  table instead of `[IPv4]`; quotes still mask them.
- Show the ry-verify record that a rule cites on the finding's card.
- Cut an unreadable date line at 400 characters on the cover and in the JSON
  summary.
- Limit a figure to 6,000 ticks, fail the build on an error from svglib and
  show its warnings with `--verbose`.
- Show the private-use characters `U+E000` to `U+E002` as `U+FFFD` instead of
  as punctuation.
- Keep `--check` fast on very long lines: milestones, inxi rules and facts
  read a line's first 4,096 characters.

## [7.14.0] - 2026-11-12

### Changed

- Show a ry-verify log from another machine or boot as one `LOW` finding
  (`verify-pairing`) and count none of its failures.
- Put a new ry-verify run first on the checklist when the log is from another
  machine or boot.

### Fixed

- Stop claiming that a ry-verify run predates the boot when the clock was set
  back since the kernel start.
- Count ry-verify findings as not compared, not as resolved, when `--compare`
  runs on a log from another boot.
- Keep `--check` fast on very long messages: rules read a message's first
  4,096 characters.

## [7.13.0] - 2026-11-12

### Added

- Cross-check CPU vendor and kernel release, so that `--check` names a log
  from another machine or kernel.

### Changed

- Support ry-verify 7.265.0 logs, and let no run from another kernel or from
  before the captured boot lower a finding.
- Name a ry-verify log from another machine or boot in the system health
  table, and leave its run out of the charts.

### Fixed

- Keep `--check` fast on a hardware-mismatch warning with a very long run of
  blanks.

## [7.12.0] - 2026-11-11

### Added

- Cross-check the exit code of a finished ry-verify run against its counts.

### Changed

- Support ry-verify 7.264.0 logs.

### Removed

- Remove support for `report-*.jsonl` logs, as ry-verify 7.264.0 dropped
  `--report`.

### Fixed

- Stop the build from failing on a capture at the kernel start, and keep the
  uptime strip's labels off the phase names.

## [7.11.0] - 2026-11-11

### Added

- Add a watch item for a FAT volume not cleanly unmounted; recognize wedged
  GPUs, Linux 7.1's hung tasks and KWin 6.8's refused commits.
- Cross-check ry-verify's start and kernel command line; a log with another
  kernel command line lowers no finding.
- Show the CPU scheduler in the system health table: BORE with its version, or
  sched_ext with its state or scheduler.

### Changed

- Support ry-verify 7.262.0 logs, and keep the `PASS` of a `--report` run
  whose HTML report was not written.
- Rate a USB audio device's tiny volume range (`usb-volume`) `INFO`;
  `--compare` against an older summary names it resolved.
- Put every `HIGH`, `MED` and `LOW` finding on the checklist, but no
  unit-failure action for a redacted D-Bus unit.

### Fixed

- Find the end of the initrd without systemd's "Switching root" line, and sort
  more boot messages into their subsystem.
- Read separator lines with trailing blanks, and cut overlong fields: facts at
  400 characters, versions and profiles at 40, section names at 60.

## [7.10.3] - 2026-11-04

### Changed

- Support ry-verify 7.260.0 logs, whose clearer wording keeps read errors out
  of the count of checks that a lapsed sudo cache skipped.

### Fixed

- Give the PDF and the summary a new file's usual permissions, and clean up
  after a late signal too.

### Security

- Write the PDF and the summary through scratch files with unpredictable
  names, so that a planted link redirects nothing.

## [7.10.2] - 2026-11-03

### Changed

- Show when inxi lists no hardware, and name the boot of a journal that holds
  only one.

### Fixed

- Treat a ry-verify log from another root filesystem in the verdict like one
  from another machine.
- Count ry-verify records that span several lines, and keep the previous
  boot's entries out of the current boot's events.
- Keep the command in a suggested fix of more than 400 characters.
- Show `U+FFFD` with older IBM Plex Mono builds, align durations and correct
  the wording of 2 findings.
- Fail before the layout when the default output name is a directory, and
  ignore a relative `XDG_DATA_HOME`.
- Leave a nil UUID in a unit name unmasked.

### Security

- Mask email addresses with several domain labels (`a.b@mail.example.com`).

## [7.10.1] - 2026-11-03

### Fixed

- Print a command that ry-verify suggests on a line of its own when a line
  break would split it.
- Ignore any `matplotlibrc`, so that charts start from matplotlib's defaults.

## [7.10.0] - 2026-11-03

### Added

- Cross-check ry-verify's footer, both root filesystems and the 7 bug-report
  sections; a log from another root filesystem lowers no finding.

### Changed

- Support ry-verify 7.257.0 and 7.258.0 logs, and show a run's result as
  `PASS`, `PASS-WITH-WARNINGS`, `FAIL` or `PREFLIGHT`.
- Read the lowercase section titles of `cachyos-settings` after 1.4.1, and
  take a redacted root UUID from ry-verify.
- Refuse a ry-verify log of another mode, such as `--check`, with exit `1`.
- Quote more of ry-verify's suggested fixes, and start a rerun with `sudo -v`
  when sudo stopped the run or its cache lapsed.
- Cite ry-verify's Bluetooth roles in the `bt-esco` finding, and name the
  hands-free (HFP/HSP) links it affects.
- Mark the ry-verify run on the cover's uptime strip.

### Fixed

- Show a ry-verify run or phase that ended before its checks as stopped.

## [7.9.2] - 2026-10-28

### Added

- Count the block layer's device offline and reservation conflict errors as
  storage errors (`storage-errors`).

### Changed

- Name the device behind a block-layer error in Section 6.2 and the lines a
  rule claims in Appendix B.3.
- Give the reason when an input or font cannot be read, and name the font
  directory and library versions with `--verbose`.

## [7.9.1] - 2026-10-28

### Added

- Add `ry_verify.exit_code` to the JSON summary, which is now plain ASCII.

### Fixed

- Count failed GPU recoveries and the ring-reset lines of kernels 6.12 to 7.3
  as a GPU hang (`gpu-hang`).
- Name a summary from another machine as such under `--compare`; a finding
  raised from `INFO` counts as new, one lowered to it as resolved.
- Refuse a pipe, a device or deeply nested JSON in `--compare` with exit `1`.
- Keep the running header's tally visible beside a long machine name, and
  uptime labels clear of the ticks.
- Show a lone surrogate from a JSON escape as `U+FFFD`.

## [7.9.0] - 2026-10-27

### Added

- Add `--json` to write a summary and `--compare` to mark findings new, worse,
  better, same or resolved against an earlier one.
- Add `--brief`, which builds only the cover, the contents page and Sections 1
  to 3.
- Attach both inputs to the PDF unless `--no-attach` is given.
- Add a watch item for MT79xx Wi-Fi firmware timeouts, and list the process
  and ring-reset lines of a GPU hang.
- Mark severities with squares, tally them in each running header and stripe
  `WARN` and `GEN_FAIL` bars.

### Changed

- Move the action checklist from Section 1.3 to the cover, below a new uptime
  strip, and name each action's findings.
- Show ry-verify records worded alike as one row, and drop Section 6.3's table
  when it would repeat another.
- Name the inputs' SHA256 prefixes in the footer and the machine in the PDF's
  title, and open the PDF with its bookmarks shown.
- List the failure keywords in the README, no longer in Appendix B.3.

## [7.8.1] - 2026-10-27

### Changed

- Show temperatures with a degree sign, and keep wide counts and words within
  their columns.

### Fixed

- Correct Appendix B.3 on `ERR` records, which are a `FAIL` only where
  ry-verify counts them.

## [7.8.0] - 2026-10-27

### Removed

- Stop lowering the severity of `usb-volume` for a soft mixer, which no
  ry-verify record has named since 7.229.0.
- Remove the chart of dmesg lines by rule family and Section 6.4.

### Fixed

- Leave out `ERR` lines that ry-verify logs without counting, and test with
  ry-verify 7.256.0.
- Fall back to `~/ry-verify/ry-verify.fish` for the rerun, where ry-verify's
  README clones the script.

## [7.7.0] - 2026-10-21

### Changed

- Merge the actions table and the checklist into Section 1.3; Section 3 keeps
  each action's commands.
- Replace the boot phases, dmesg overview and subsystem tables with one in
  Section 6.1 that counts lines per boot phase.

### Removed

- Remove the document-control table from the cover; Appendix B.1 names the
  inputs and their SHA256.

### Fixed

- Suggest `~/ry-install/ry-verify.fish` for the rerun when the logged path
  holds a tab or a line break.

## [7.6.0] - 2026-10-20

### Changed

- Name ry-verify in the rerun command by the absolute path in its log, else as
  `~/ry-install/ry-verify.fish`.
- Limit the system health table to ry-verify and hardware checks, and name
  unreadable journal lines above the error classes.
- Merge the boot phases table into the subsystem table, and leave the phase
  durations to the boot chart's legend.

### Removed

- Remove the charts of journal entries by process and by finding; tables count
  them.

## [7.5.1] - 2026-10-15

### Changed

- Cut long ry-verify and unit-failure tables to their first rows and a count,
  and label crowded charts less.
- Name milestones past 600 s in the boot chart's caption, draw the ry-verify
  run as a bar and give the span of the longest pause before the root mount.

### Fixed

- Refuse an `--out` that names an input, and a ry-verify footer count outside
  0 to 999,999,999.
- Lower a USB finding only when ry-verify names its device, and count soft
  recovery as a GPU hang (`gpu-hang`).
- Look up a failed unit by its logged name, with `*` for masked identifiers,
  and fit every command on one line.
- Build despite out-of-range timestamps, show an unreadable journal boot as
  not read and put an entry from just after the capture in the right year.

### Security

- Mask IPv6 addresses, and extend masking to ry-verify section names,
  invisible format characters and filenames that are not UTF-8.

## [7.5.0] - 2026-10-15

### Added

- Add a boot comparison, Section 7.5, with the 10 most frequent messages that
  the previous boot did not log.
- Add tables of each subsystem's dmesg lines per boot phase and of the sources
  of lines with failure keywords.

### Changed

- Show each health check's result, detail and source in columns.
- Quote a message logged once as written, and repeated ones with placeholders
  for their numbers.

## [7.4.0] - 2026-10-14

### Added

- Add a chart of the dmesg lines after the boot, a table of the first 10 and
  one of the 10 most repeated warnings.
- Add a table of repeated journal warnings per process, and count failure
  keywords in the process table.
- Cross-check that dmesg and the journal agree on the kernel start, and
  explain its estimate in Appendix B.3.

### Changed

- Move the explained (`INFO`) messages to Appendix A and the inputs and method
  to Appendix B.
- Split System health into its checks and an Error classes table, and leave
  out facts that inxi gives as `N/A`.
- Sort common boot messages into their subsystem instead of Other, and scale
  the journal timeline to seconds, minutes or hours.

### Removed

- Remove the finding on an inxi mislabel, as the inxi dump that it explained
  has been gone since 7.3.0.

### Fixed

- Name the PDF as written when an interrupt arrives while it replaces its
  target.

## [7.3.0] - 2026-10-14

### Added

- Add the kernel, initrd and userspace phases to the boot chart, and a table
  of their spans and dmesg lines.
- Add overview tables of dmesg and of each journal boot, with rule matches and
  failure keywords.
- Add a chart of each finding's journal entries in both boots, and show all
  entries in the journal timeline.

### Changed

- Reorder the report: Summary, Findings with watch items and settings,
  Actions, System health, Boot, dmesg, Journal, ry-verify and Appendix A.

### Removed

- Remove the inxi dump appendix, the Log streams table and empty subsections;
  inxi still feeds the key facts and the health checks.

### Fixed

- Let a ry-verify record that lists devices lower a finding only if it names
  each one shown, and rate messages as shutdown noise only in a real shutdown.
- Count generator failures as `GEN_FAIL`, with their own finding, and name a
  runtime phase stopped for lack of sudo.
- Refuse an `--out` that is not a regular file or a `SOURCE_DATE_EPOCH` of
  over 20 digits; exit `3` on broken fonts and `130` on a signal at startup.
- Give a unit named only by "Failed to start" its `journalctl` command, and
  name `coredumpctl list` for further core dumps.
- Read more of inxi's non-terminal output, name unreadable journal lines and
  draw no boot chart if dmesg lost the boot.

## [7.2.1] - 2026-10-13

### Added

- Count more block-layer errors and NVMe timeouts that abort a request as
  storage errors, and add failure keywords such as "aborted".

### Changed

- Filter a redacted unit's messages with `journalctl -g` instead of ripgrep,
  and point to Section 5.6 past 6 failed units.

### Fixed

- Count `GEN_FAIL` records in the verdict and on the cover, which groups its
  counts as FINDINGS, WATCH, LOGS and RY-VERIFY.
- Stop dismissing `amdgpu` errors and `kfd` notices as boilerplate, and sort
  more dmesg lines into their subsystem.
- Correct the kernel start after a suspend, the pause table and some counts of
  messages, packages and ry-verify results.
- Exit `130` and write nothing on an interrupt at launch or at the end, and
  name the package of a missing module.
- List at most 40 line ranges per log in a cell, so that a message repeated
  thousands of times still builds.

### Security

- Mask the root UUID in an escaped unit name and machine IDs under
  `/run/log/journal`.

## [7.2.0] - 2026-10-13

### Added

- Add Figure 2, boot activity by subsystem, and Figure 5, journal entries per
  process in both boots.
- Show dmesg lines by subsystem, journal entries by process and every unit
  failure of both boots in Section 5.
- Add a table of the 5 longest pauses in dmesg during the boot, and show the
  step between timeline events.

### Changed

- Rename Coverage to Logs (Section 5), move Actions to Section 6 and count log
  lines on the cover.
- Draw the entries a rule explains in the journal timeline, and use the
  report's own IBM Plex files in all charts.

### Removed

- Remove the Identifiers section, its finding and the redaction action; quotes
  stay masked.
- Remove Section 6.4, its `sed` commands and all counts of unclassified lines.

## [7.1.0] - 2026-10-10

### Added

- Add a `MED` finding for an abnormal previous reset, such as a thermal trip,
  a watchdog or a sync flood.
- Recognize lockups, hung tasks and RCU stalls as kernel splats, and also XFS
  corruption, NVMe timeouts and cgroup OOM kills.

### Changed

- Suggest commands for the boot with the fault (`journalctl -b -1`), and quote
  ry-verify's fixes or where it stopped.
- Move the parser cross-checks to Appendix B.2, group ry-verify failures by
  section and drop the register's Area column.
- Give the ry-verify panels one scale and the journal timeline ISO dates, and
  leave fewer pages half empty.
- Exit `3` on an unreadable font, and search `$XDG_DATA_HOME/fonts` for fonts
  too.

### Fixed

- Name a ry-verify log from another machine in the verdict; it lowers no
  finding, and its hardware-mismatch warning makes none.
- Keep a finding's severity when a ry-verify `FAIL` or `WARN` record
  contradicts the `OK` record that would lower it.
- Take kernel errors from dmesg and unit failures from systemd only; a
  redacted unit name is `INFO` only for D-Bus activation.
- Stop counting ry-verify's phase banners as results, an unreadable journal as
  empty and a partial CPU mitigation as full.
- Exit `130` on `SIGTERM` or `SIGHUP`, and keep exit codes when stderr is
  closed.
- Show no milestones when dmesg has lost the boot, and date journal entries
  correctly without a capture time.
- Cite ry-verify records (`VJ`) and wrapped inxi output by their line in the
  log, and show names and values as written.
- Leave a nil UUID and a root hub's PCI address unmasked, and stay fast on
  long runs of word characters.

### Security

- Mask machine IDs, Bluetooth addresses after `dev_`, serials with spaces,
  IPv4 addresses that end a sentence and identifiers beside escape sequences.

## [7.0.0] - 2026-10-07

### Added

- Add a boot and capture timeline table, a journal timeline figure and counts
  of error classes.
- Link each finding in the register to its card or ry-verify rows, and each
  action to its commands.
- Read inxi 3.3 output from runs with or without a terminal, and capture times
  in every English locale of glibc.

### Changed

- Restructure the report: Summary, System health, Findings, ry-verify,
  Identifiers, Coverage, Actions and 2 appendices.
- Draw cards only for findings that call for action; list `INFO` findings in
  one table and ry-verify details in Section 4.
- Keep ry-verify out of the cover's tiles, and put the reading guide and
  severity levels on the contents page.
- End the boot chart at the first 30 s pause after the last milestone; its
  caption counts the later lines.
- Run the parser cross-checks under `--check` too, and name any that differ.

### Fixed

- Count ry-verify's records when its footer is missing, and refuse a footer
  count that is not a whole number (exit `1`).
- Exit `130` cleanly on Ctrl-C during startup, and refuse a
  `SOURCE_DATE_EPOCH` past 9999-12-31 with exit `2`.
- Quote names in commands by fish's own rules, look up a failed unit in its
  own boot and manager and offer `coredumpctl` for core dumps.
- Number lines as `rg -n` does, also past a form feed, and show C1 controls
  and line separators as `U+FFFD`.

### Security

- Strip escape sequences from inxi facts, the date line and ry-verify header
  fields, so that none reaches the PDF or stderr.
- Mask identifiers in every field of every ry-verify record, such as the home
  directory in the header's arguments.

## [6.1.0] - 2026-10-07

### Added

- Recognize kernel taint in its `[W]=WARN` form, "NIC Link is Down" and
  `amdgpu` notices without a PCI address.
- Count unreadable journal lines in `--check`, `--verbose` and the
  cross-checks table.

### Changed

- Name ry-verify as `~/ry-install/ry-verify.fish` in the suggested commands.

### Fixed

- Count each CPU vulnerability once, and stop taking words such as "its" or
  "tsa" for a mitigation note.
- Keep the boot chart's scale when ry-verify or the capture ran after 600 s;
  the caption names such captures.
- Remove ANSI escapes from quotes, show control characters as `U+FFFD` and
  keep log text from breaking the build.
- Name a failed `--check` as a check failure, and start without a resolvable
  home directory.

## [6.0.0] - 2026-10-04

### Added

- Add `--bugreport` and `--verify`, both required, to read a
  `cachyos-bugreport.sh` log and a ry-verify JSONL log.

### Changed

- Take findings, health, coverage and actions from the inputs on each run; the
  rules hold no results.
- Draw all 7 figures from the inputs, and mark the ry-verify run and the
  capture in the boot chart.
- Quote names in fish commands, fit each command on one line and repeat the
  header of a table split across pages.
- Parse both inputs under `--check`, and name the default output by the
  capture date.

### Removed

- Remove `--assets` and the images in `assets/`.

### Fixed

- Fail early when the output directory is missing or read-only, and leave no
  temporary file after Ctrl-C.

### Security

- Mask identifiers, but no version strings, in every quote, count them per
  class and cut a quote at 400 characters.

## [5.0.0] - 2026-10-04

### Added

- Add `--out`, `--fonts`, `--assets`, `--check` and `--verbose`, with exit
  codes `0` to `3` and `130`.
- Add Figures 2, 5, 6, 7 and 10; all figures are now grayscale for
  black-and-white printing.
- Check content and table geometry before the layout, and fail the build on an
  unresolved page reference.

### Changed

- Rewrite the layout on IBM Plex, with a cover dashboard, contents, finding
  cards and running headers.
- Make the PDF byte-reproducible, dated by `SOURCE_DATE_EPOCH` or the issue
  date.

[7.43.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/9f27868da668390fa87faf44c1d5ac2bbca7a7df...HEAD
[7.42.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/dd5c5227ce2dd26ab488ed01b54876d35ebc63db...9f27868da668390fa87faf44c1d5ac2bbca7a7df
[7.41.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/3ee6fb11858b214801313f8ea79052b6a0fc1930...dd5c5227ce2dd26ab488ed01b54876d35ebc63db
[7.40.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/4336579747e29314a4e044e436d17b171bfae50d...3ee6fb11858b214801313f8ea79052b6a0fc1930
[7.39.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/b98d38c17bf98fcfe5162624f71bc972eef7f728...4336579747e29314a4e044e436d17b171bfae50d
[7.36.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/718c3dded9ce1fdff070bfae343aad444b511a2e...b98d38c17bf98fcfe5162624f71bc972eef7f728
[7.35.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/708654516ecf36038c3c85c8d63d377d9146139f...718c3dded9ce1fdff070bfae343aad444b511a2e
[7.34.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/60e9bc847d62910d433cfe7d6279b0c765d5eb27...708654516ecf36038c3c85c8d63d377d9146139f
[7.33.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/0c6fdb48ff0a236e21dc3eb68ca171bf550657fe...60e9bc847d62910d433cfe7d6279b0c765d5eb27
[7.32.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/9171bf9b42ee2594b4f837d234aa7ab1076b3fb7...0c6fdb48ff0a236e21dc3eb68ca171bf550657fe
[7.31.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/49adbb3b0e4a88eb6a0ad2f8b66240488422b98e...9171bf9b42ee2594b4f837d234aa7ab1076b3fb7
[7.30.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/49adbb3b0e4a88eb6a0ad2f8b66240488422b98e...9171bf9b42ee2594b4f837d234aa7ab1076b3fb7
[7.25.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/ce2d21ab41ad8bed7caafa0e2d0c24af1862acf0...49adbb3b0e4a88eb6a0ad2f8b66240488422b98e
[7.23.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/ce2d21ab41ad8bed7caafa0e2d0c24af1862acf0...49adbb3b0e4a88eb6a0ad2f8b66240488422b98e
[7.23.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/9f75b470c80887da91fd9c50f161afa50195ce85...ce2d21ab41ad8bed7caafa0e2d0c24af1862acf0
[7.22.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/247e270a01cc821c565e0e00a4030485d9545ca9...9f75b470c80887da91fd9c50f161afa50195ce85
[7.21.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/58176b6c898ac35d7eef047560cc9555eba60c6d...247e270a01cc821c565e0e00a4030485d9545ca9
[7.20.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/58176b6c898ac35d7eef047560cc9555eba60c6d...247e270a01cc821c565e0e00a4030485d9545ca9
[7.20.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/58176b6c898ac35d7eef047560cc9555eba60c6d...247e270a01cc821c565e0e00a4030485d9545ca9
[7.19.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/58176b6c898ac35d7eef047560cc9555eba60c6d...247e270a01cc821c565e0e00a4030485d9545ca9
[7.19.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/f5e4fadb88943948335b1f96e29c8f9ef8c2ca42...58176b6c898ac35d7eef047560cc9555eba60c6d
[7.18.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/ce93af3230fcae2e12d1c861cd0b2d50b30222ce...f5e4fadb88943948335b1f96e29c8f9ef8c2ca42
[7.17.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/ce93af3230fcae2e12d1c861cd0b2d50b30222ce...f5e4fadb88943948335b1f96e29c8f9ef8c2ca42
[7.17.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/ce93af3230fcae2e12d1c861cd0b2d50b30222ce...f5e4fadb88943948335b1f96e29c8f9ef8c2ca42
[7.16.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/d3a021cdac46a9cb88f8c2557bfcd59b6c0f646b...ce93af3230fcae2e12d1c861cd0b2d50b30222ce
[7.16.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/3a4146766511a144f95efc5bdcd8b1c9c34c8492...d3a021cdac46a9cb88f8c2557bfcd59b6c0f646b
[7.15.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/0f05243f3fabb4b62923ef49ab0ff766c801af09...3a4146766511a144f95efc5bdcd8b1c9c34c8492
[7.15.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/0f05243f3fabb4b62923ef49ab0ff766c801af09...3a4146766511a144f95efc5bdcd8b1c9c34c8492
[7.14.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/0f05243f3fabb4b62923ef49ab0ff766c801af09...3a4146766511a144f95efc5bdcd8b1c9c34c8492
[7.14.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/b5b00cd29b249cf5d1bbcbcc2a59df2c7fa9e10e...0f05243f3fabb4b62923ef49ab0ff766c801af09
[7.13.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/be4fdc3809fde5e30fd26d3f32f8453ab6ba6e7d...b5b00cd29b249cf5d1bbcbcc2a59df2c7fa9e10e
[7.12.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/527fa3d6e1e00a0a0a463b34b41a92ea4e635339...be4fdc3809fde5e30fd26d3f32f8453ab6ba6e7d
[7.11.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/759c43ef0a0d75cbbf226ac3879510a1c627cd51...527fa3d6e1e00a0a0a463b34b41a92ea4e635339
[7.10.3]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/9643017557ae32f5a6d8ecbf9a14da3e86d4eede...759c43ef0a0d75cbbf226ac3879510a1c627cd51
[7.10.2]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/44f158d7b750bb43f058875158914c3f3b3d4292...9643017557ae32f5a6d8ecbf9a14da3e86d4eede
[7.10.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/01be34e42e45cc83887b77d2b79f1f37250381b2...44f158d7b750bb43f058875158914c3f3b3d4292
[7.10.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/01be34e42e45cc83887b77d2b79f1f37250381b2...44f158d7b750bb43f058875158914c3f3b3d4292
[7.9.2]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/d3f0b65f9f873ba55697779cf831b619c64c30aa...01be34e42e45cc83887b77d2b79f1f37250381b2
[7.9.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/d3f0b65f9f873ba55697779cf831b619c64c30aa...01be34e42e45cc83887b77d2b79f1f37250381b2
[7.9.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/5e3d8115e474c9705b2617dd84b57faf69148e6a...d3f0b65f9f873ba55697779cf831b619c64c30aa
[7.8.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/368cb799a161c8013fb170b4f3b4927ba0e84d42...5e3d8115e474c9705b2617dd84b57faf69148e6a
[7.8.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/368cb799a161c8013fb170b4f3b4927ba0e84d42...5e3d8115e474c9705b2617dd84b57faf69148e6a
[7.7.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/69bfec5b3df3dbedb7a76822321c204e979bc3dd...368cb799a161c8013fb170b4f3b4927ba0e84d42
[7.6.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/68f213c12fb7433bc9a9d7926dbde558cb655e27...69bfec5b3df3dbedb7a76822321c204e979bc3dd
[7.5.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/1d4cbd6ecf666abe06a81e513d3bec1f0ee0f5d3...68f213c12fb7433bc9a9d7926dbde558cb655e27
[7.5.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/d64c31c748cfd492c4218ce1a050e900a6d59f47...1d4cbd6ecf666abe06a81e513d3bec1f0ee0f5d3
[7.4.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/8dae11b37840f1e1853bec1affcd68b05eee0e83...d64c31c748cfd492c4218ce1a050e900a6d59f47
[7.3.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/8dae11b37840f1e1853bec1affcd68b05eee0e83...d64c31c748cfd492c4218ce1a050e900a6d59f47
[7.2.1]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/6e13606bfc0538f01252f4e86aa7aec4f23a3014...8dae11b37840f1e1853bec1affcd68b05eee0e83
[7.2.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/6e13606bfc0538f01252f4e86aa7aec4f23a3014...8dae11b37840f1e1853bec1affcd68b05eee0e83
[7.1.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/19ba8f3443f8972c55f7befc590cd708967bf1b3...6e13606bfc0538f01252f4e86aa7aec4f23a3014
[7.0.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/5639ca2a01f6182e0734153492f875fbbb345789...19ba8f3443f8972c55f7befc590cd708967bf1b3
[6.1.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/5639ca2a01f6182e0734153492f875fbbb345789...19ba8f3443f8972c55f7befc590cd708967bf1b3
[6.0.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/fa58995b01514d9993770ddf8bbecf0b80755ba3...5639ca2a01f6182e0734153492f875fbbb345789
[5.0.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/tree/fa58995b01514d9993770ddf8bbecf0b80755ba3
