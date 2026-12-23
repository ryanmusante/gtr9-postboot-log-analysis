# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning is MAJOR.MINOR.PATCH. There is no entry for 7.24, 7.26 to 7.29,
7.37, or 7.38. A release that was not published by itself has the date and the
link of the next one.

## Unreleased

### Added

- Link the [post-boot log analysis guide](README.pdf) from the README.
- Add a diagram showing how input logs contribute to a report and a
  reference table for interpreting boot times across clock changes.

### Changed

- Clarify the conditions for reporting missing verification records,
  the scope of the 4,096-character limit and the checks for completed runs.
- Distinguish the documentation PDF from a generated report and describe
  the privacy implications of attaching the original logs.

## [7.42.0] - 2026-12-22

### Added

- ry-verify: a paired log that lacks FAIL, GEN_FAIL, or WARN records its run
  counted, as after a write that failed on a full disk, makes a finding (key
  verify-unlogged), MED, or LOW for WARN alone, which the rerun answers, and
  --compare counts the earlier findings of the phases cut as not compared; the
  cover read Healthy beside "2 FAIL, 1 WARN (exit 1)", and only a lost
  GEN_FAIL was named in the verdict
- rules: a drive that fails its SMART health test, in inxi's Drives block, is
  a HIGH finding (key drive-health) with a task whose command, sudo smartctl
  -a, names the drive; the report read Healthy beside it, and only the health
  table said FAILED, for the first drive alone
- rules: an uncorrected hardware error, as a machine check that ended the
  previous boot leaves in the next one's dmesg, is a HIGH finding (key
  machine-check) and an error class of its own, which counts as not checked in
  a dmesg that lost the boot, and a corrected or deferred one a watch item; no
  rule knew the lines, so the report read Healthy
- rules: a kernel call trace that no known line heads, save where its log can
  have lost that line, is a LOW finding (key kernel-trace) and an error class
  of its own, as are a failed memory allocation, an unchecked MSR access, and
  a task that holds up a suspend, RCU, or an io_uring exit; every trace
  counted as boilerplate, so a report with one could read Healthy

### Changed

- ry-verify: 7.312.0 logs parse as 7.311.0's do; Appendix B.2's version check
  and the README take 7.265.0 to 7.312.0 as tested
- ry-install: 7.312.0 logs parse as 7.311.0's do; Appendix B.2's version check
  and the README take 7.304.0 to 7.312.0 as tested
- cli: --brief draws the uptime strip alone, the one chart it places; it drew
  the full report's charts too, more than half of its CPU time
- checks: without a kernel-start estimate, the capture time less inxi's uptime
  places a run before or in the captured boot too, to the minute, or to the
  hour where daylight saving time can have changed since; only the previous
  boot's last journal entry, or an end past the capture, placed one
- checks: Appendix B.2's ry-verify start row names the reading that puts a run
  in the captured boot where another puts it before: its UTC offset, its end,
  the captured boot's clock, a step of the journal's clock, or the estimate's
  half-width; it named a step forward alone
- checks: a managed kernel parameter that ry-verify 7.312.0 finds followed by
  another value counts as on the command line, as does that value, when the
  log is paired with the bug report; such a row was not compared
- actions: from ry-install 7.312.0, the post-hook records of the
  NetworkManager-dispatcher, iw-regdomain, Bluetooth, nftables, cpupower,
  sysctl, and udev files keep the rerun too, which in the same boot repeats a
  live-apply that failed or was cut short; they got a reboot, or a ry-verify
  run after acting on them by hand
- lint: ruff.toml names attribute() (15), boot_clocks() (12), install_action()
  (11), and compare_text() (11) as the functions past C901's default limit of
  10; it named install_action() (13) and main() (11)
- build: build_report.py is 1,256 lines longer (9,036)
- docs: Adding Rules says that a lead line is claimed only after a match that
  fits no context pattern, as the code now reads it; it named the rule's own
  match alone
- docs: the Libraries row names svglib 2.6.0 as tested, and the Lint row ruff
  0.17.8 and ty 1.5.0
- docs: the CHANGELOG follows Keep a Changelog 1.1.0: each release has a date,
  its changes grouped by type, and a link to its diff; the releases before
  7.36.0 had no date

### Fixed

- ry-verify: a run that a startup gate stopped, as a COUNTRY ry-verify refuses
  does, reads as stopped, as one stopped for want of sudo does: the cover,
  Section 4.1, and the comment above the rerun name its ERR record, and
  --compare counts the earlier ry-verify findings as not compared; the cover
  gave its totals, 0 OK and 1 FAIL, and --compare called those findings
  resolved, though no check ran
- ry-verify: Section 8, Appendix B.3, and the README say of a run that did not
  finish that its log says nothing of the checks past its last record; they
  said that those checks did not run, which is not so where a failed write
  lost their records
- ry-install: a finished install's log that a failed write cut before the end
  of its run summary makes its findings from the FAIL and WARN records and the
  footer's counts, as Section 9, Appendix B.2, and the README say, and a
  failing exit makes one even uncounted; an install that exited 1 or 3 could
  read Healthy, without a finding or an action
- ry-install: a finding on FAIL or WARN records, and its action, say how many
  of those the footer counts the log lacks; they named only the records left
- ry-install: of a log without a footer, as a full disk or a kill leaves it,
  the report gives the time of the last record by that name and the timeline
  the run's start alone, and Appendix B.2 orders the run before ry-verify only
  where it ran in an earlier boot; that time read as the run's end, beside
  "result unknown (no footer)"
- cli: a run started in a directory that no longer exists exits 1, and one
  with a module file ReportLab cannot read as it loads exits 3, each with one
  line that says so, as Exit Codes says; both printed a Python traceback and
  exited 1
- cli: ReportLab runs no ~/.reportlab_settings file or reportlab_settings
  module as it loads, as Environment Overrides now says; a page size it does
  not know in either exited 1, and a fault in the module, or an
  unShapedFontGlob of False or a number in either, ended --check and every
  build in a Python traceback
- cli: --help and --version text that stdout cannot take, whole or in part,
  exits 1 also with Python's output unbuffered (PYTHONUNBUFFERED=1, python
  -u), as Exit Codes says; it exited 0
- cli: a default PDF name that is the --compare summary's fails the build
  before the layout, as the README's exit-1 row now says; the PDF replaced
  that summary and the run exited 0
- cli: a build whose PDF or summary another program moves away as it lands, as
  a hot folder's mover does, exits 0 with the PDF's path; it exited 1 with
  "build failed", though both files were written whole
- cli: a TMPDIR whose name is not UTF-8 builds the report a plain one does;
  the build failed with "unreadable figure uptime.svg"
- cli: Ctrl-C or SIGTERM as main() installs its handlers under nohup, or in a
  shell's & job, exits 130 with its message on Python 3.13 and later too, and
  a program that imported the script gets its handlers back; it printed a
  KeyboardInterrupt traceback
- cli: a signal that lands as SOURCE_DATE_EPOCH is set, or as the cleanup
  begins, leaves the variable neither in a program that imported the script
  nor in the processes it starts, nor svglib's `<use>` caps raised; it stayed,
  and the program's next PDF got this capture's date
- cli: a second Ctrl-C, SIGTERM, or SIGHUP right after one that lands as the
  chart directory's cleanup begins waits until the directory is gone; the two
  could leave /tmp/postboot-report-* behind with its charts
- parsing: a journal entry is read under the process name journalctl prints,
  also one with spaces, colons, or brackets in it, as Plex Media Server[1037],
  or an empty one, which the process table shows as a dash; such an entry and
  its continuation lines went unread, so the counts, the tables, and the rules
  missed them
- parsing: a journal line without a host name, as "systemd[1]: foo.service:
  Failed", is unread; it read as process foo.service's
- parsing: a bug report whose title or section titles cachyos-bugreport.sh
  redacted, as it does where the login, the host, or a Wi-Fi network is named
  as one of their words, is read in full; a host named CachyOS or a login
  named report had the file refused as "not a cachyos-bugreport.log", and a
  login named boot lost both journals
- parsing: a run starts at the first timestamp of its log that can be read,
  and a journal whose year neither the bug report nor the ry-verify log states
  is printed without one and compared with no ry-install run, as the README's
  Parsing now says; without a readable date line and header stamp, the report
  dated the journal in 1972, and ry-install "ended 19,723 d into the boot"
- parsing: a journal entry is dated at most half a year after the entry below
  it, as the README's Parsing now says, so a boot of over a year keeps its
  order; after 400 days of uptime, the oldest entries and the previous boot
  were dated a year late, and the change of the year read as a step of the
  clock
- parsing: a ten-digit dmesg stamp beside dates near the year 9999 no longer
  stops a run; it ended --check and the build in an OverflowError traceback
- checks: a ry-verify or ry-install run is placed before or in the captured
  boot, and timed, only where every clock that can have stamped it agrees, one
  from before a step back of the journal's clock included, as the README's new
  Runs paragraph and Appendix B.3 say; once daylight saving time had ended in
  the captured boot, an install that ended 30 min before the boot read "ended
  30 min into the boot"
- checks: a clock from before a step stamps no run past the first entry known
  to follow that step; where the hardware clock ran hours behind until NTP set
  it, a ry-verify log from 2 h before the boot passed as this boot's, so its
  FAIL made a finding, and the DEFER row of an install from before the boot
  read LOW
- checks: a run stamped from the captured boot's kernel start to a day past
  the previous boot's last journal entry is neither placed nor timed where
  that entry lies past that start on every clock of the captured boot, as the
  previous boot's clock then ran ahead and can have stamped the run; with a
  hardware clock hours behind and no network, an install from before the
  reboot read "ended 5 h into the boot"
- checks: a run logged in another UTC offset than the bug report's date line
  states is read, and shown in the timeline, in the bug report's, and as
  logged too where the two lie up to an hour apart and inxi's uptime does not
  settle it; once the time zone was set further east before the capture, a
  ry-verify run of the captured boot passed as an earlier boot's, so its FAIL
  made no finding, and set further west, an install from before the boot read
  as during it
- checks: either stamp of a run places both, as no run outlives its boot, and
  two on either side of the kernel start place neither, as the README's Runs
  says; without a kernel-start estimate, an install that outlasted the
  previous boot's last journal entry kept its DEFER row LOW, and the checklist
  asked for another reboot
- checks: the previous boot's last journal entry places a run also beside a
  kernel start that the capture time rules out; a ry-verify log from before
  that entry passed as this boot's, without a row in Appendix B.2
- checks: without a kernel-start estimate, the previous boot's last journal
  entry places no run once the captured boot holds a stamp before it, as that
  boot's clock then ran ahead, and Appendix B.2 and --check call the start
  open; a ry-verify run of the captured boot passed as an earlier boot's, so
  its FAIL made no finding, and a DEFER row whose step had not applied read
  INFO
- checks: ry-verify started before ry-install ended only where the report
  places the two so, or where one clock stamped both or their stamps lie
  further apart than the clocks; where the hardware clock ran hours behind
  until NTP set it, an install from before the reboot and a ry-verify run
  after it made the finding, its action, and a differing row in Appendix B.2
- checks: how long before the kernel start a ry-verify run started is the
  plain difference, as it is for a ry-install run's end; it fell 1 to 1.5 s
  short, so runs that ended and started at one instant read "ended 12 s" and
  "started 11 s" before it
- checks: Appendix B.2 and --check report ry-install's end against the kernel
  start also without a kernel-start estimate, wherever the logs place the run;
  the row was left out, though the key facts, the health table, and Section 9
  said that the run ended before the captured boot
- checks: Appendix B.2 and --check report the paired kernel messages also
  where a clock step left them all out, and the journal timeline's caption
  says that the clock stepped; the row was missing, so nothing said why the
  report had no kernel start
- checks: a CPU vendor that is the login, as Intel, counts in the check of
  ry-verify's and ry-install's CPU against the bug report's; the check was
  left out, and another machine's records read as this one's
- checks: ry-verify's kernel command line rows are compared with the first
  4,096 characters of the bug report's cmdline: line, twice a kernel's
  longest, as README Limits now say; 16,000 redacted tokens beside 5,000 rows
  took --check 21 s
- actions: an action that asks for a reboot comes last on the checklist, as
  the README's Actions now says; the journalctl -b and -b -1 look-ups below it
  read other boots once the reboot was done, and found nothing
- actions: a full install's WARN row for a systemd-resolved, NetworkManager,
  WirePlumber, or PowerDevil restart that failed or did not finish, or that a
  failed user daemon-reload held back, asks for a reboot, tested by ry-verify
  after it, and the row of a unit that is not enabled for a ry-verify run
  after acting on it by hand; they got a rerun, which skipped the restart and
  passed with the old settings live
- actions: an --install-file run cut after its file landed and before its
  post-hook ended adds a reboot to its rerun, tested by ry-verify after it,
  unless the captured boot started after the run or the rerun runs the hook
  again; the rerun alone found the file unchanged, skipped the hook, and
  passed with nothing applied
- actions: the note ry-install 7.312.0 logs below a NetworkManager restart
  deferred over Wi-Fi, that no boot starts the unit, is quoted with it, and
  the action asks for the full install where the unit is disabled, as that
  enables it, and for a ry-verify run after acting on it by hand where it is
  masked; it asked for a reboot, which starts neither
- actions: the ry-install rerun stands for a live-apply or a restart that a
  run left owed only where the logs place the run in the captured boot, as the
  next boot drops ~/ry-install/pending-apply; past a reboot, the record of a
  masked systemd-resolved or of a restart that did not finish got the rerun,
  which skipped the restart and passed
- actions: a ry-install rerun whose nft -c failed because an upgrade removed
  the running kernel's modules stands under a note to reboot first, in the
  action that pairs the logs too, unless the failure was boot-critical or the
  run did not finish; it came without one and failed the same way
- actions: a deferred step's completion test is that a report of a later boot
  lists no deferred step as LOW; it was that such a report shows none, but the
  row stays in it, as INFO
- actions: the action for a ry-install log names Section 9 for a finding on
  the run itself, as one that was interrupted, has no footer, or said DO NOT
  REBOOT, and for findings of both kinds; it named Section 9.1 or 9.2, which
  lists no such finding
- actions: a login that is a word of the lines an action goes by changes
  neither the action nor its commands, save one that would print it, as those
  lines are read as logged, not as quoted, where the login is masked; a login
  boot got a ry-verify run after acting by hand in place of the reboot where
  ry-install's record says "applies at next boot", and a login dev no nmcli
  command for the Wi-Fi P2P action's completion test
- actions: a rerun calls the script by the path its log records only when that
  path reads the same copied from the PDF, and --install-file by its arguments
  likewise; a directory with two spaces in a row, or a character IBM Plex
  lacks, as in a Chinese name, printed a command that fish does not find
- actions: a ry-verify record whose fix is "re-run ry-install", as for a unit
  that runs unmasked, is listed as a suggestion, and the README names the
  fixes that make a record one; such records were neither listed nor counted,
  and the README took any fix after a dash for a suggestion
- actions: a ry-verify suggestion whose fix is longer than its comment holds
  is cut at its end; one for a masked systemd-resolved lost its first command,
  the unmask, without which the restart is refused
- actions: a failed user unit is looked up in any user's manager, by the
  journal fields USER_UNIT and _SYSTEMD_USER_UNIT, a masked or long name
  completed from journalctl -F USER_UNIT, and a redacted one over every
  manager's messages; journalctl's --user-unit and --user see the caller's own
  units only, so a unit of the login greeter's manager was never found
- actions: failed units are counted by the name systemd logged and the kind of
  manager in each boot, one logged without a PID as the system manager's; two
  that read alike once an identifier was masked, as systemd-fsck@ units,
  counted as one, and one without a PID was left out
- actions: the core-dump finding and its action say a process crashed, and
  crashes are counted per boot and PID; they said it dumped core, also for a
  crash systemd-coredump logged as "without generating a coredump", and two
  crashes in two boots that shared a PID counted as one
- actions: kernel errors are looked up with journalctl -p notice, or -p info,
  where a line among them is that quiet, as the README's Actions now says of a
  taint, ext4's count of recorded errors, ntfs3's mark on a damaged volume,
  btrfs's error counts, and the firmware's record of an error in the previous
  boot; -p warning left out the line the finding quotes
- actions: the Wi-Fi P2P action's nmcli command names the whole device where
  its interface has a hyphen or a dot in its name, as p2p-dev-wifi-5g; it
  asked for the state of p2p-dev-wifi
- actions: Section 3 opens with "Each action with its fish commands, if any",
  as an action on a finding whose rule has no task, such as a sched_ext
  scheduler, points at its card; it said that it lists fish commands for each
  action
- analysis: a kernel message is matched against the times a journald ran in
  one lookup; 9,000 messages in a bug report that names as many stopped
  journald instances took --check 27 s
- report: the cover's verdict reads Healthy only where dmesg and the journal
  were read in full, as the README's cover paragraph now says; with unread
  lines, a dmesg without a line, a file cut short before its package list, or
  two reports joined in one, it says what is missing. A capture with month
  names in another language read Healthy, though its journal held a crash
- report: a sentence of Sections 6.2, 6.3, and 7.4 to 7.6 that denies a
  failure keyword, a repeat, or a unit failure, or that calls messages new in
  the current boot, counts the lines of that log the parser could not read, as
  does the cover's unit-failure tile; it denied what can stand in those lines
- report: a cover tile's detail holds 52 characters, which still take two
  lines; it was cut at 44, so a tile lost finding IDs
- report: the FAIL and WARN counts of a ry-install run without a whole run
  summary are its footer's, else its records', in the cover's strip and
  verdict, the key facts, the health table, Section 9, and Appendix B.1; an
  install that Ctrl-C ended read 0 WARN beside a footer that counts 1
- report: a machine for which inxi prints no System part, as it does where the
  board bears the same names, takes its name from the board; on the GTR9 Pro
  itself the cover, the running header, the PDF's title, and the JSON summary
  read "Unknown machine", and --compare did not name a summary from another
  machine
- report: a part inxi gives as N/A is left out of the key facts and the health
  table, as the version of a desktop or of Mesa, the board's fans beside a
  GPU's, a temperature, or the firmware's date; Software read "niri N/A", and
  Fan speeds "N/A gpu: amdgpu fan: 0"
- report: the key facts say that inxi lists nothing where the bug report's
  inxi section is there but empty; they said "inxi block not found", though
  Appendix B.1 listed the section
- report: the CPU vulnerabilities row names the kernel's "vulnerable module
  loaded" as module; it named the weak spot "-"
- report: Section 4.1 gives a count of 1,000 or more preamble records outside
  the totals its separator, as the key fact does; it read "1500 WARN"
- report: the timeline keeps the previous boot, and a run from before the
  captured boot, above the kernel start, and lists a run whose clock was set
  back as it ran by its later stamp; sorted by stamps of different clocks, the
  previous boot could stand below the kernel start, and a run of the boot
  below the bug report
- report: a timeline row below one without a time shows a dash as its step, as
  the step counts from the row above; it counted from the last timed row
  further up
- report: the timeline, the uptime strip, and the boot chart give a ry-verify
  run one time, or none where the clocks that can have stamped it disagree,
  which the boot caption then says; one from before daylight saving time
  started or ended in the captured boot stood an hour off, and where the clock
  stepped forward as the run went, the table showed a dash while the chart
  marked its end
- report: a run whose end is stamped before its start gets no time, nor does
  one beside a capture that shows the clock set back since the kernel start; a
  ry-verify run over a step back was timed from 3,624.9 to 44.9 s and marked
  at half an hour
- report: a run that started before the kernel start by less than the
  estimate's half-width, minutes where the first kernel message comes after
  weeks of uptime, gets no time, as the boot caption and Appendix B.2 say; it
  was timed to the second
- report: a journal line quoted in a card or the watch table, and Section
  7.5's First column, name the day where the entries of that boot fall on
  several, as the README's Quotes now says; they gave the time alone, so core
  dumps at 04:00:09 on three days read as three in one second
- report: a PID or an address in a message's first word no longer keeps equal
  messages apart, and a source is named without the PID, as the README's
  Sources and Repeats and Appendix B.3 now say; 306 faults of one program read
  as 306 messages from as many sources, of which none repeats
- report: the PDF's date reads a zone abbreviation on the bug report's date
  line in the UTC offset of the ry-verify start, whatever day that run
  started; on another day than the capture's, it took the capture time for
  UTC, hours off
- report: Appendix B.1 prints every space of an input's file name; a run of
  spaces printed as one, and a leading space not at all
- report: a Record cell of Sections 8.2, 8.3, and 9.2 lists at most 26 line
  ranges, 13 past line 9,999, and a Lines cell 20 past line 999,999, as README
  Limits now say, and counts the rest; 40 ranges of two lines each stood
  taller than a page, which failed the build
- report: the running header of a page that opens with the last line of a
  section names that section; with one line of text above the next section's
  heading it named the next, as "2 Findings" over the sentence that closes
  Section 1
- report: the contents page's severity levels name a crash or a reset under
  MED, a kernel fault under HIGH, a sign to watch under WATCH, and a call
  trace under any known event under NOTE, as the rules rate them; HIGH named
  crashes, WATCH only a limit or link state, and NOTE only a trace under a
  finding's event
- report: --compare counts the earlier run's ry-install findings as not
  compared when another run's lock refused this one (exit 5), or when this
  run's --install-file found its file unchanged and skipped the post-hook, as
  the README now says; they read resolved, a boot-critical failure too, though
  the run applied nothing
- report: --compare counts the earlier run's ry-install findings as not
  compared when a failed write cut this run's log before the end of its run
  summary, as the README now says; they read resolved unless this run exited 3
- report: --compare matches the ry-install findings of two --install-file runs
  only when both redeployed the same file, which the JSON summary's ry_install
  now names as file; after another file's redeploy, the first one's WARN or
  boot-critical failure read resolved, or a WARN of the second read same
- report: --compare counts an earlier finding on the FAIL or WARN records of a
  ry-install log without a whole run summary, which names no step, as not
  compared when this run's run summary shows a row of that status, or a DEFER
  row for WARN; it read resolved beside the row that can report the same
  failure
- report: --compare counts the earlier ry-verify findings of a section as not
  compared when this run's ry-verify skipped a check there or could not make
  it, as once its sudo cache lapsed, pacman -Qq failed, or NetworkManager gave
  no answer; they read resolved, though the check did not run
- report: --compare counts an earlier finding that only inxi showed, as the
  JACK server one, as not compared when this run's inxi lists nothing, and one
  on a failing drive when it states no SMART health for a drive; the first
  read resolved beside "inxi block not found"
- report: --compare counts an earlier finding whose lines were all in the
  journal as not compared when one of this run's two journal sections is
  missing or a line of them could not be read, and gives the unread lines,
  dmesg's too, as the reason; it read resolved, or gave as the reason that the
  journal holds no entries or that dmesg does not hold the boot
- report: --compare counts an earlier run's finding that ry-verify started
  before ry-install ended as not compared where this run's clocks leave the
  order of the two open, as the README's JSON Summary now says; it read
  resolved
- report: for a single finding of a step this run's ry-install run skipped,
  --compare says "skipped its step"; it said "their steps"
- report: when a stopped --install-file run follows a full install, --compare
  gives the two kinds of log as the reason that no ry-install finding is
  compared; it said that the run stopped early, though a whole one compares
  none either
- report: where this run's ry-verify or ry-install log has no footer or no
  exit code, --compare names that as the reason why an earlier finding is not
  compared, and Section 9 why the log holds no run summary; both said that the
  run stopped early, which such a log does not show
- rules: a login that is a word of a rule's pattern, a failure keyword, or a
  process name hides no line, as the rules, the counts, the facts, and the
  actions read a line with the login put back that the ry-verify and
  ry-install logs name; quotes keep the placeholder. A login dev hid a failed
  disk read and the drive's health row, a login user every core dump, with 0,
  checked and clean, in Section 4.2, and a login result the table of unit
  failures
- rules: a placeholder passes for dev before a block device's name and for
  Link in "Link is Down", so a host, a Wi-Fi network, or a login the logs do
  not name hides neither line; the README says what stays hidden
- rules: the storage errors take in the errors and error counts that ext4 and
  btrfs keep from before the mount, btrfs checksum failures, XFS shutting a
  file system down, the damage, lost data, and failed metadata checksums that
  ext4, its journal, XFS, FAT, exFAT, F2FS, or NTFS report, and an NVMe drive
  that does not start or come back; the report could read Healthy beside them,
  with 0, checked and clean, in Section 4.2
- rules: a soft lockup is a kernel splat in the journal too, where its first
  line, logged at emergency level, is missing, by the CPU load lines below it;
  the previous boot's read as checked and clean
- rules: a GPU compute queue that Linux 7.3 resets by itself, a ROCm job's or
  a user queue's, is a GPU hang, and the line on a failed ring reset is
  claimed however far below the timeout it stands; the queue's lines matched
  no rule, and the report read Healthy
- rules: a unit that systemd ends with the result oom-kill, as one
  systemd-oomd killed, makes the MED finding on an out-of-memory kill beside
  the LOW one on the failed unit, and an action looks the kill up in
  systemd-oomd's journal; Section 4.2 read 0, checked and clean, as the
  capture leaves that service's own lines out
- rules: a raw write to a CPU or PCI register, setcpuid= or clearcpuid= on the
  command line, VFIO without an IOMMU, a module from the staging directory,
  microcode loaded with its SHA check off, and amdgpu with overdrive enabled
  or a lockup timeout disabled are kernel taints, and the card asks for the
  module, option, or program; no rule matched the kernel's lines on them, and
  the error class read 0
- rules: the shutdown window opens only on a device's job that the system
  manager refused for its own stop; any refused job, as a user manager's at a
  logout, "context kaput", "PipeWire remote error", and a login helper's crash
  opened it too, though a running session logs them, so a unit that failed
  just before a power cut read as shutdown noise
- rules: systemd's `Failed to start <description>.` goes with the unit whose
  result the same manager logged right before it, as the README now says, and
  a D-Bus-activated unit whose name holds a hyphen is INFO like the others
  whose name is redacted; an autostart unit under a redacted name made two
  findings and two actions, and the D-Bus one a LOW finding and an action
- rules: a start attempt that the platform's failed-boot timer reset is a
  watch item (key start-failed); it read as an abnormal end of the previous
  boot, a MED finding, also after a reboot the system asked for
- rules: the bare "resetting controller" that nvme reset leaves in dmesg is no
  storage error; it made a HIGH finding that data may be at risk
- rules: the storage-errors card names smartmontools beside sudo smartctl -a
  as a package that CachyOS's installer selects by default; it put a full
  upgrade, sudo pacman -Syu smartmontools, before the check of a drive that
  reports I/O errors
- rules: AER kept by the firmware, a board without a fan speed, and USB LPM
  left off are three INFO findings (keys aer-firmware, fan-speed, and
  usb-lpm); one finding stated all three for a line of any, so a USB LPM line
  read "Firmware keeps PCIe error reporting (AER)" on a system whose kernel
  controls it
- rules: the watch item on a downgraded Wi-Fi link names the card's own limits
  beside the regulatory rules, as the kernel logs one message for both; it
  blamed the rules alone, also for a 160 MHz card at a 320 MHz access point,
  which no country code changes
- rules: the watch items on a Wi-Fi link that ended and on a wired link that
  is down, and the milestone Wi-Fi associated, take a device of any name, as
  wifi-5g, wlan.main, or lan0, and Section 6.1 counts a Wi-Fi device's
  messages on its link under Network; they knew only names that start with wl,
  eth, or en and hold no hyphen or dot
- rules: a default sink or source that is gone and no Bluetooth device, as a
  sleeping monitor's or an unplugged USB one, has an INFO finding of its own
  (key audio-default), and the text on a cached Bluetooth endpoint fits one
  the sound server has not registered too; the first read "Bluetooth audio
  device connects and disconnects", and the text blamed the device alone
- rules: a JACK server beside PipeWire is called that, and its package jack2
  or jack, in the finding, its task, and the README; JACK 0.126.0, the package
  jack, read "jack2 is installed beside PipeWire"
- rules: the zswap text covers a pool the kernel sets up at boot, as CachyOS's
  does without zswap.enabled=0, and one the first write to enabled sets up; it
  credited CachyOS's udev rule and the command line for either
- rules: a ry-verify record that names the devices of a HID joystick is read
  once, not once per joystick line of dmesg, and its sub-heading once for all
  its records, and ry-install's records are told apart by line; 5,000 joystick
  lines beside a record of 500 kB took --check 34 s, 4,000 records under a
  sub-heading of 400 kB 24 s, and 10,000 WARN records of an --install-file log
  5 s
- dmesg: a disk's partition line, as " nvme0n1: p1 p2", counts under Storage
  and has its disk as its source, as the README and Appendix B.3 now say; as
  the kernel indents it, it counted with the message above it, so NVMe
  partitions could stand under USB and a USB device as the source of a
  partition table that could not be read
- dmesg: the kernel's lines on an OOM kill or a hung task that name a process
  with a space in its name, as "Isolated Web Co invoked oom-killer", get the
  subsystem and source of any other process's, and those on a cache drop the
  subsystem; they fell to Other, and an OOM kill's source read Isolated
- dmesg: exFAT's and NTFS's lines, those of ext4's journal, and those of a
  SATA drive (ata3.00) and its controller count under Storage in Section 6.1,
  as FAT's, ext4's, and the SATA port's (ata3) do; they counted under Other
- journal: an entry a program logs under the tag kernel, which shows its PID,
  is not the kernel's; it raised a HIGH kernel finding or moved the
  kernel-start estimate
- journal: Sections 7.3 and 7.4 show a dash for a boot of which no line could
  be read, as the Register does, and 7.5 counts its unread lines; they showed
  0, and 7.5 said that only the other boot has journal entries
- boot: a kernel message marks a step of the journal's clock only where
  neither a slew below 0.4 s, which systemd-timesyncd makes in place of a
  step, nor a drift of dmesg's clock of up to 100 ppm explains its time, and
  the kernel start comes from the messages within 5 s of the first; a kernel
  warning after a day or more of uptime could read as a clock step, which
  dated the kernel start seconds off, outside its stated half-width
- boot: a journal entry stamped before the kernel start that the kernel
  messages give shows a step of the clock, as the README's Kernel start and
  Appendix B.3 now say; where no kernel message preceded the step, a ry-verify
  run from before it passed as an earlier boot's, so its FAIL made no finding
- boot: where daylight saving time ended in the captured boot while nothing
  was logged, the journal's clock counts as stepped back, as the README's
  Kernel start and Appendix B.3 say; the uptime strip marked a unit that
  failed 20 s into the boot at 3,619.5 s, and the DEFER row of an install from
  before the reboot asked for another reboot
- boot: the report gives no kernel start where inxi's uptime contradicts it,
  as after NTP set the clock forward with no kernel message since; it timed
  the ry-verify run and the capture hours after the start, and a ry-install
  run from before the boot during it
- boot: a hibernation ends the pairing of kernel messages, as a suspend does,
  and after a sleep whose entry line dmesg has lost none are paired, save
  after a suspend where inxi lists s2idle, which leaves dmesg's clock running,
  as the only mode; a boot that hibernated read a kernel start hours too late,
  and its ry-verify run could pass as an earlier boot's, so that its FAIL made
  no finding
- boot: without a kernel start, inxi's uptime tells whether a pause follows
  dmesg's last line; the boot's burst read as cut there, and userspace as
  lasting at least until it, though the capture came minutes later
- boot: the pause table and the longest silence follow the lines' times; a
  dmesg line stored out of time order, as a second CPU's can be, showed a
  pause or a silence that never was
- figures: the uptime strip leaves out, and its caption names, a finding whose
  first line can be one without a time since the kernel start; it marked a
  later line, hours on, as where the finding first shows
- figures: past a deep sleep or a hibernation, which stop dmesg's clock, the
  uptime strip times a finding by the journal alone, by the stamp of its first
  line or, where dmesg alone holds that line, of the next kernel message in
  both logs less dmesg's time between the two, as the README's new Sleep
  paragraph says, and Section 6.1 names the sleep its dmesg span does not
  count; the strip drew a finding first logged after a resume hours too early
- figures: where dmesg has lost the boot, and with it perhaps a sleep that
  stopped its clock, as inxi's uptime or an exit line without its entry shows,
  the uptime strip leaves the findings out, and Sections 5 and 6.1 say that a
  sleep is possibly not counted, as the README's Sleep says; a GPU hang on the
  third day was marked 16 h early
- figures: the caption of the dmesg chart after the boot says that dmesg time
  stops only for a deep sleep or a hibernation, which the chart now marks too,
  and neither counts a sleep the kernel gave up; it said so for
  suspend-to-idle, during which dmesg's clock runs on, and for suspends that
  failed
- figures: the uptime strip marks a kernel finding at dmesg's time, and at the
  journal's only where dmesg has lost its first line; it took the earlier of
  the two, so a taint at 2.21 s drew at 1.41 s, in the Kernel phase in place
  of the initrd
- figures: the uptime strip draws a finding stamped up to a second, and the
  estimate's half-width, before the estimated kernel start at its left edge;
  it left the finding out, and its caption named it as one without a time
  since kernel start
- figures: the uptime strip keeps the names of the boot phases 3 pt apart;
  "initrd" and "Userspace" printed over each other after a boot of a few
  seconds once the system had been up for days
- figures: the uptime strip's line to the last capture is drawn only where
  that capture comes after the boot phases; with a bug report whose date line
  cannot be read, it ran back through the userspace band to a ry-verify run of
  the boot's first minutes
- figures: the journal timeline counts an entry stamped before the estimated
  kernel start at 0, as journalctl cuts its stamps to the second; the first
  warnings of a boot could draw a bar before the start, from -2 h to 0 after 5
  days of uptime
- figures: the journal timeline's panel titles name a boot's unread lines, as
  "Current boot (4 entries; 3 lines unread)"; they gave the entries alone,
  though the README says every such total names them
- figures: the journal timeline leaves out a day's date label where a month's,
  which is wider, stands too near, and the time after the date at the end of a
  narrow panel's axis; "10-31" and "2026-11" printed over each other when the
  previous boot ran across the end of October, and the date and time over
  "Wall clock (local)"
- figures: the chart of dmesg after the boot draws sleeps on at most 2,000
  places, and a panel of the journal timeline at most 2,000 bars, wider than a
  day where days take more, as README Limits now say; 20,000 sleeps in a
  crafted dmesg took a build half a minute of CPU
- figures: the boot chart's caption says that a capture or milestone past the
  chart appears in Section 5.2, and the README that a later capture appears on
  the cover's uptime strip too; both said that it appears there only
- figures: no MPLBACKEND, matplotlibrc, or matplotlib style file reaches a
  build, as Environment Overrides says; a backend matplotlib does not know, or
  a file that is not UTF-8 or not readable, failed the build, and a
  matplotlibrc with axes.formatter.use_locale ended it in a traceback where
  the system lacks the locale
- layout: a character the IBM Plex face of its text lacks is set in IBM Plex
  Sans, as Greek in a quote or Cyrillic in a table cell, and one that Plex
  Sans lacks too, as Japanese or an emoji, shows as U+FFFD, as the README's
  Missing glyphs paragraph says; it vanished without a mark, so the core dump
  of a program with a Japanese name read "Process 77 ()"
- layout: a table whose rows leave no page room for two on each side of a
  split leaves one there, and stays under its heading; two or three rows that
  cite dozens of line ranges each, as the watch items after 40 Wi-Fi drops,
  failed the build, and after 38 drops the heading stood alone on a page
- layout: a table's column of numbers, and a boot phase's in the head of the
  dmesg subsystem table, grows with a number too wide for it, and a span of
  numbers breaks after its dash; a count of 12,345 journal entries in the
  findings register broke as "12," over "345", as did a boot phase's time from
  1,000 s on
- quotes: a ry-verify record or hint longer than 4,096 characters whose end,
  with its fix, stands in a command comment is masked from its first blank
  within the last 4,096 on, and a run summary's check and the bug report's
  date line up to their last blank within the first 4,096, unless a mask or an
  ANSI escape could span that blank; each was masked whole, and a 4 MB record
  that ended in its fix took --check 2.7 s, now 0.6 s
- docs: the README's Sources paragraph says that a closing (bug) is left out
  before a source's characters and words are counted, and that a first word is
  cut at 40 characters, as the source table has them; by its rule a line that
  opens "ACPI BIOS Error (bug): " had the source ACPI
- docs: the README says that a date line in another language is not read, that
  the cover and the JSON summary give it as written, and that the default file
  name and the PDF title then go by the ry-verify start; it said that the
  capture time was left unstated
- docs: README.pdf sets the squares beside Contents and Overview level with
  their headings, as the numbered ones are; they stood about 5 pt too high
- docs: the CHANGELOG's 7.41.0 entry says that ry-install does not install
  smartctl; it said that stock CachyOS does not either, though CachyOS's
  installer selects its package, smartmontools, by default
- docs: the CHANGELOG names a rule the README states and no entry did: a
  ry-verify run's failing exit that its counts do not explain reads FAIL;
  7.11.0's entry says that the result goes by the counts
- docs: the CHANGELOG's 7.11.0 entry names Linux 7.1 for the hung-task wording
  "blocked in I/O wait"; it named 7.3

### Security

- privacy: a login that starts with a digit, a dot, or a letter outside ASCII,
  ends with a hyphen, or holds a plus sign, as 3dguy, bob-, or tom+x, reads
  `<user>` like any other, and the README says that a login needs a letter or
  an underscore for it, as 1.5 is also a version; such a login stayed readable
  in quotes
- privacy: a home directory is masked whole where its login holds a plus sign
  or a letter outside ASCII, and an email address where its name holds a
  combining accent or vowel sign, as in Hindi and Thai; the mask stopped at
  that character, so the rest of the name showed
- privacy: an extension-less NetworkManager keyfile name that holds a colon
  and a space, as FBI: Surveillance Van, is masked whole in ry-verify's
  permission lines and NetworkManager's load and write warnings; the name
  ended at the colon, so the rest of the SSID showed
- privacy: an IPv6 address right before a colon, as in "Could not send to
  2001:db8::1: Network is unreachable", is masked, with its zone if it has
  one, and one with six groups of two digits in a row is masked whole; the
  first stayed readable, and the six groups read as a MAC address, so the
  others showed
- privacy: a ry-verify finding's key in the JSON summary masks its section's
  name where the title does, and the name is masked before it is cut at 60
  characters; a UUID, a MAC address, or a login in the name stood in the key.
  Sections that read alike once masked make one finding, and ry-verify's own
  sections keep their keys

## [7.41.0] - 2026-12-16

### Changed

- ry-verify: 7.311.0 logs parse as 7.310.0's do; Appendix B.2's version check
  and the README take 7.265.0 to 7.311.0 as tested
- ry-install: 7.311.0 logs parse as 7.310.0's do; Appendix B.2's version check
  and the README take 7.304.0 to 7.311.0 as tested
- checks: a ry-verify start and a ry-install end are also read as stamped
  before a step forward of the journal's clock that the kernel-start estimate
  leaves out; a ry-verify run is an earlier boot's, and a ry-install run is
  placed before or during the boot, only where every reading puts it there, as
  the README now says, and Appendix B.2's ry-verify start row names that
  reading where it alone places the run in the boot
- actions: from ry-install 7.311.0, the post-hook records of the
  systemd-resolved, NetworkManager, environment.d, or WirePlumber file keep
  the rerun, which in the same boot retries the apply an earlier run left owed
  in ~/ry-install/pending-apply; a NetworkManager restart deferred over Wi-Fi,
  which the retry defers again, one skipped because NetworkManager is not
  installed, which leaves nothing owed, and the records of a run that could
  not write that list keep the reboot
- report: the timeline labels a ry-install run without an end stamp
  "ry-install run starts", as it labels ry-verify's; it read "ry-install run"
- report: Appendix B.3 says a ry-install log of another machine or
  installation makes one LOW finding in place of all its others; it named its
  rows' and records' alone
- report: the ry-verify chart draws the 40 sections with the most FAIL,
  GEN_FAIL, and WARN records, its panel titles still counting each phase
  whole, and its caption counts the rest; Sections 8.2 and 9.2 list 40
  sections, then a row counting the rest by line, as README Limits say; build
  time grew faster than the section count, and 150 more sections of one WARN
  each in both logs took 14 s and 33 pages, now 7 s and 22
- report: Section 9.2 says above its table that a section lists its first 20
  rows when one is cut, as Section 8.2 does; it gave no lead
- report: Appendix B.3's boot-phase note gives the burst's 600 s window, a
  capture 30 s or more past dmesg's last line as a pause, and the cut at the
  window's last line without one, as the README does; it said only that the
  burst ends at its first 30 s pause after the last milestone
- privacy: ry-verify and ry-install logs that name more than 32 home
  directories between them exit 1, under --check too; every quote was masked
  against each login they named, so a log naming thousands slowed --check and
  the build by seconds
- lint: install_action()'s docstring says the FAIL and WARN records of a log
  without a run summary stand in for its rows
- lint: INSTALL_BOOT_CRITICAL's comment names the full install's boot cascade
  beside --install-file's, and InstallLog's docstring the frame both tools
  write; they named --install-file's and ry-verify's alone
- lint: fix_start()'s docstring says it returns a parenthesized fix's opening
  parenthesis; it said where the command starts
- lint: unjudged()'s docstring names every case it covers; it left out the
  --install-file log
- lint: inxi_blocks()'s docstring names the Drive-1 entry it returns beside
  inxi's top-level blocks
- lint: out_kind()'s docstring names no regular file, not no file, among what
  an output must not replace, and ruff.toml's PLR2004 reason names
  record_rows()'s tuple index
- lint: the comments on MONO_ADVANCE, KPI_SIZE, and KPI_MIN_SIZE, and the
  docstrings of mono_esc(), hidden(), and verify_target(), say what the code
  does
- lint: message_template()'s docstring says a first word with a letter before
  a space keeps its numbers
- lint: burst_end() drops a max() that never applied, and phase_lines()'s
  docstring says it returns line counts
- lint: comment()'s docstring says a word longer than a line is broken inside
  it and what keep does, and plan_actions()'s that an action may have no
  commands
- lint: tile_rows()'s comment names Section 4.2's table; it named Table 4
- lint: footer()'s docstring names the ry-verify date the footer falls back
  to, as README Every page does
- build: build_report.py is 316 lines longer (7,780)
- docs: the ry-verify rerun paragraph names the record that stopped the run
  and the count of suggestions and notes past the sixth
- docs: both rerun paragraphs say a header's script path falls back to ~/src/…
  when it needs a mask, holds whitespace other than a space, or does not fit
  one line; they named only a path that is not absolute
- docs: Pairing says a ry-install log of another machine or installation makes
  one LOW finding in place of every other the log would make, its result's and
  its pairing's with ry-verify too; it named its rows' and records' alone
- docs: Privacy and Reliability says U+FFFD also stands for a byte that is not
  UTF-8 in an input and for a lone surrogate from a JSON escape; it named only
  a file name's bytes
- docs: the README's ry-verify log paragraph lists the summary lines that
  close each phase and the run ("Results: …", "Combined (…)") among the lines
  that are no results; the list left them out
- docs: Exit Codes lists under exit 1 the default PDF name naming a directory,
  a symbolic link, anything else that is not a regular file, or an input, and
  --json naming it; only the exit-2 row named such cases, for --out and --json
- docs: The Report says the PDF title takes the ry-verify start's date when
  the bug report states no capture date, else undated, and the footer labels
  that date as the ry-verify run's; it named the capture date alone
- docs: the CHANGELOG quotes the report and tool text five older bullets cite,
  keeps 7.35.0 within 76 columns, gives its privacy change one bullet, and
  adds the words two bullets lacked (ASPM record, the README)

### Fixed

- ry-install: a run is placed before or during the captured boot only where
  its end, read in its own UTC offset and in ry-verify's, falls on one side of
  the kernel start, as ry-install Findings now says, and the timeline times it
  from the kernel start only then; after a daylight saving end, an install
  that ended 5 min before the boot read "ended 55 min into the boot", and
  Appendix B.2 said it ended during the boot
- ry-install: a log of another system gives its end as logged; it read "ended
  5 min before the kernel start of the captured boot" beside "its log comes
  from another root file system"
- ry-install: without a kernel-start estimate, a run that ended before the
  previous boot's last journal entry ended before the captured boot, so its
  DEFER row is INFO and the checklist asks for no reboot; the row stayed LOW
  and the checklist asked for one, though the bug report's previous-boot
  journal ran past the install
- ry-install: a log without a run summary titles its FAIL or WARN record
  finding by the records it cites, and by the footer's count only when it
  cites none; two WARN records under a footer's warn=1 read "ry-install WARN
  record"
- ry-install: a run summary row without its closing quote is read in one pass;
  one that repeated "' result=PASS evidence='" 16,000 times took --check 24 s
- cli: --compare refuses a summary whose ry_install is a non-empty string, a
  non-zero number, true, or a non-empty list, exiting 1 with its no-summary
  message; such a summary ended the build in an AttributeError traceback
- cli: a build that cannot import a module matplotlib or svglib needs, as
  numpy or lxml, exits 3 naming it and its pacman package, or the error's own
  text when it names none, as the README's exit-3 row now says; it died with a
  traceback and exit 1
- cli: a value ReportLab rejects as it loads, from an `RL_*` variable,
  ~/.reportlab_settings, or a reportlab_settings module, exits 1 with one line
  giving ReportLab's reason; it printed a Python traceback
- cli: Ctrl-C, SIGTERM, or SIGHUP as main() installs its handlers exits 130
  with its message, and a program that imported the script gets its handlers
  back; it printed a KeyboardInterrupt traceback, and the program kept the
  script's SIGINT handler
- cli: an output that is another user's file in a sticky directory, as /tmp,
  fails the build before the layout runs; it failed after the layout, naming a
  hidden scratch file, and with --json there the PDF had already replaced its
  target
- cli: main() called from another program gives svglib back its own `<use>`
  expansion caps; svg_drawing() left them at sys.maxsize, so the program's
  later conversions ran without svglib's guards
- parsing: a ry-install run-summary result or verdict stops at 40 characters,
  as a version, profile, or mode does, and README Limits say so; a forged
  2,000-character result or 20,000-character verdict passed --check and failed
  the build with a flowable too large for its page
- parsing: a ry-verify or ry-install log whose footer landed, once space
  freed, on the line of a record a full disk cut short reads that footer and
  leaves the cut record out, as the README now says; the whole log was refused
  (exit 1)
- parsing: a Feb 29 journal entry takes the latest leap year at most a day
  after the capture time, up to 8 years back (the gap across 2100); when that
  year lay 4 or more years back, as for a capture early in a leap year, the
  line was unread
- parsing: inxi's numbered items from 100 up, as repo servers and core speeds,
  read "100:" as inxi prints them without color; the IRC color code's digits
  stuck to the number, as "12100 https://…"
- parsing: the root mount and root switch milestones read a line's first 4,096
  characters, as the README says; another file system's mount line that named
  the root UUID past them set the root mount's time
- checks: Appendix B.2's kernel-message row counts the earlier messages a
  clock step left out; it counted only those kept
- checks: Appendix B.2 and --check name each bug-report section held more than
  once, as joined reports hold: how many later blocks it has, the lines they
  start at, and that they are not read; the sections row read match while a
  second dmesg or journal block went unread
- checks: a kernel command line token cachyos-bugreport.sh redacted, as
  `resume=UUID=<uuid-redacted>`, excuses only the ry-verify rows it could
  hide, as Cross-Checks now says; any one such token but root='s excused every
  row ry-verify saw active, so a ry-verify log of another command line paired
- checks: without a kernel-start estimate, a ry-verify log that started before
  the previous boot's last journal entry is an earlier boot's, and Appendix
  B.2 and --check show the comparison; it passed every pairing check, so its
  records made findings and its OK records lowered others
- actions: an --install-file log whose record says the full install adds a
  package, as the nft(8)-absent record does, gets the full install, tested by
  its run summary; it got a rerun of the same file, which found the bytes
  unchanged and passed with nftables still absent
- actions: an --install-file post-hook record that leaves its change to the
  next boot or login, as a NetworkManager restart deferred over Wi-Fi, adds a
  reboot, tested by ry-verify after it, unless the captured boot started after
  the run; it got a rerun of the same file, which skipped the post-hook and
  passed with nothing applied
- actions: a 7.311.0 rerun that stays beside a NetworkManager restart deferred
  over Wi-Fi, as for a cut run, sets that warning aside in its test, as the
  rerun retries the restart and defers it again; the test could not pass in
  that boot
- actions: any other --install-file post-hook record, as a key sysctl --system
  rejected or a governor or ruleset live until reboot only under a masked
  unit, gets a ry-verify run after acting on it by hand; it got a rerun of the
  same file, which skipped the post-hook and passed
- actions: a ry-install run-summary row whose check ends in "records" is
  quoted once above the rerun, and the action points at Section 9.1; it was
  quoted twice and pointed at Section 9.2
- actions: an --install-file header whose argv holds an item that is no string
  gets the comment naming the header's line; the rerun printed --install-file
  without its path, which ry-install refuses
- actions: a ry-install log of ry-verify's version and profile that ended
  after ry-verify started is answered by the ry-verify rerun alone, after a
  reboot and a new bug report that follow any ry-install rerun the checklist
  asks for; the action reran ry-install: the whole install, or the same
  --install-file
- actions: the ry-verify rerun's sudo-lapse comment reads "ry-verify skipped
  checks once its sudo cache lapsed" and cites the lapse records; it counted
  each record as one skipped check, though ry-verify logs one WARN per lapse
  and skips the rest of the list
- actions: the Wi-Fi P2P task counts the devices past the 6 it lists, as the
  core-dump action counts its rest; it left them out uncounted
- analysis: the kernel-start estimate leaves out the kernel messages stamped
  before the current journal's clock last stepped either way, found also where
  a message's bounds share no time with those of the messages since the step
  before; a step forward (the start of daylight saving time, an NTP step of a
  clock that ran behind), one back by a minute or less, or the end of daylight
  saving time in an hour without entries left no estimate, so the ry-verify
  start check, the uptime strip's captures, and the DEFER rows' placement were
  lost
- report: without a kernel-start estimate, the timeline puts a wall-clock time
  up to the previous boot's last journal entry ahead of the boot's milestones,
  so a ry-install or ry-verify run of the previous boot sits in time order;
  such a run sorted after the milestones
- report: a duration reads 2 min, 2 h, or 2 d where it rounds to two of that
  unit; 119.5 s read "120 s", 7,170 to 7,199 s "120 min", and 47.5 to 48 h "48
  h"
- report: --compare counts an earlier ry-install finding of a step that this
  run's run summary marks SKIP (the steps after a boot-critical failure, for
  one) as not compared, as the README now says; it read resolved, though the
  step did not run
- report: --compare gives a ry-verify log of another boot or machine as the
  reason the earlier install-pair and install-pairing findings are not
  compared when this run reads an --install-file log, beside that log's reason
  for the rest; it gave the --install-file reason for all
- report: the --compare line says "this run's ry-verify log comes from another
  boot or machine"; it said "this run's log", though a run reads two or three
  logs
- report: --compare names no other machine for a summary whose machine is
  blank; it read "from another machine, :"
- report: the cover's count strip shows a dash over DMESG or JOURNAL for a log
  of which no line could be read, as Section 4.2's error-class table does and
  the README's Cover row now says; it showed 0
- report: the cover's count strip gives the WATCH column room for its name
  whenever the labels and counts alone fit the strip; with wide counts, as
  ry-verify's FAIL, WARN, and GEN_FAIL at 999,999,999, WATCH wrapped as "WATC"
  over "H"
- report: the action checklist's outline entry and Section 3's page reference
  follow a checklist that moves whole to the page after the cover, and Section
  3 says to tick an action in the checklist; both pointed to the cover, which
  held none of it
- report: the contents page's MED level names a failed ry-install step beside
  a failed ry-verify check; it named the ry-verify check alone, though
  ry-install's FAIL rows and records make MED findings
- report: a verdict whose head names only the GEN_FAIL that ry-verify counted
  past its records opens its LOW count with "Also,"; it read "Another LOW
  finding" after a head that named no finding
- report: the abnormal-reset class reads a dash in the journal columns of
  Section 4.2's table, and the lead says a dash also marks a log the class
  never reaches; they read 0, checked and clean, though the captured journal
  holds warning to alert and the kernel states the previous reset at info
  level
- report: Section 2.1's lead says "the ry-verify finding is" or "the
  ry-install finding is" for a single finding; it said "findings are"
- report: Appendix B.3 says quotes outside the message tables keep their line
  numbers; it said all quotes did
- rules: the storage-errors card checks the drive with sudo nvme smart-log
  (nvme-cli, which ry-install adds), or with sudo smartctl -a after sudo
  pacman -Syu smartmontools; it named smartctl -a alone, which ry-install does
  not install
- rules: the redacted-unit card inspects a user unit with systemctl --user
  status; it named systemctl status alone, which asks the system manager and
  does not find a user unit
- rules: an amdgpu error or kfd notice, or an audit denial or failed result,
  is no boilerplate wherever in the line the error stands, so its failure
  keywords count; a line that named amdgpu or audit again after the error, as
  'apparmor="DENIED" audit(…)', passed as boilerplate
- dmesg: subsystems whose earliest lines share a time follow the order of
  those lines in the charts and tables that list subsystems; the tie went by
  each subsystem's first line in the file, which can follow the other's
  earliest line when dmesg stores lines out of time order
- dmesg: a block-layer error named outside the storage rule's list, as
  "operation not supported error, dev sda, sector …", takes its device as its
  source in Section 6.2; it took its first word, so an "operation" row merged
  two devices and split a device's errors from its own row
- journal: Section 7.6 reads a systemd unit failure logged without a PID as
  the system manager's, as the redacted-unit action's command does; it read it
  as the user manager's
- boot: Wi-Fi associating inside the burst's 600 s window, which runs from the
  latest start of init, root mount, or root switch, holds the burst open; past
  600 s from the kernel start it did not, so after a slow disk passphrase
  userspace ended at the pause before the association, which counted as after
  the boot
- figures: the uptime strip leaves out a finding's current-journal lines above
  the first one known to follow the journal's last clock step, and its caption
  names a finding so left without a time; a core dump stamped an hour ahead
  before NTP set the clock back drew past the capture
- figures: the journal timeline draws the current boot on the wall clock once
  its clock stepped, and the caption says "wall clock, which stepped during
  this boot"; it timed every entry from the kernel start, so entries stamped
  before a step back sat an hour late and the bars widened, and those before a
  step forward drew before the start
- layout: ReportLab runs no ~/.reportlab_mods file or reportlab_mods module as
  it loads, as Environment Overrides now says; either ran before the settings
  reset, so one that set the producer changed the PDF
- quotes: a message or section name longer than 4,096 characters is masked up
  to its last blank within them, not whole, before a quote, a header field, or
  a heading cuts it to 400, 40, or 60 characters, unless it holds a character
  that opens an ANSI escape; masking a 4 MB message whole took seconds for
  each quote of it
- docs: the README's Rules and Adding Rules and Appendix B.3 state the
  mitigation's device conditions for covers="ids" rules only, as the code
  applies them: the record or the sub-heading above it names each device, and
  each evidence line names one; they stated them for every mitigation, refused
  only evidence that named no device at all, and had the record itself name
  each device
- docs: ry-install Findings says the register links the record-count findings
  of a log without a run summary to Section 9.2; it said "the section"
- docs: the README says a ry-verify suggestion is a FAIL or WARN record's fix
  after a dash, parenthesis, or semicolon, or a hint's command after Run:,
  Install missing:, or a dash before sudo; it gave hints the records' rule
- docs: the ry-install rerun paragraph says up to 6 FAIL and WARN rows stand
  above the rerun, or above the reboot or ry-verify run in its place; it said
  failing rows
- docs: Privacy and Reliability names the forms machine IDs and serials are
  masked in, a journal path's machine ID, a USB serial number, and a
  /dev/disk/by-id name's drive serial, and says a URL's host is masked as an
  IPv4 address but kept as a host name; it said machine IDs, serials, and a
  URL's host were masked
- docs: the README's --install-file rule for --compare leaves out install-pair
  and install-pairing, which concern the logs' pairing rather than the
  install's outcome; it counted every earlier ry-install finding as not
  compared
- docs: the README's --compare paragraph names the mode in the earlier
  summary's ry_install among the fields it reads; it left it out, though the
  --install-file rule depends on it
- docs: Limits name the 160-character cut of a record or hint quoted in a
  sentence, a finding's note, or a command comment, and the 60 to 160 of the
  record before a hint in a comment, the 60 and 90 of a run-summary row's
  check and evidence in a command comment, the 90 of a pause-table line, and
  the process table's 20 processes; they named 400 for every quote and no
  process cap
- docs: the --compare bullet says the line under the register names the first
  8 resolved findings, each title cut to 70 characters, and counts the rest;
  it read as naming them all
- docs: Limits say that a row of 3 or more ry-verify records, and the records
  a last row counts, keep all their hints in the notes; they said every
  failure's row ends with its first 3 hints
- docs: the README's Cover row says the cover counts a ry-install log without
  a run summary by the FAIL and WARN counts its footer states, else by its
  records but the DO NOT REBOOT banner; it said by its FAIL and WARN records
- docs: the README names unread dmesg and journal lines wherever the report
  totals the log's dmesg lines or the log's or a boot's journal entries, the
  cover's count strip aside; it said wherever dmesg lines or journal entries
  are counted, which took in the strip, the counts by subsystem and by
  process, and a finding's counts, none naming them
- docs: the README says a last JSONL line is left out when no newline ends it
  and it does not parse; it said any last line without a newline was, though a
  whole record is kept
- docs: Requirements says CachyOS runs Quick Start and Verify as written, and
  Arch, which lacks cachyos-bugreport.sh, builds the report and runs Verify on
  a bug report and logs copied from a CachyOS system; it said Arch ran both as
  written, then that it lacked the script
- docs: --install in Usage names `install-2*.jsonl` for a full install's log,
  beside `install-file-*.jsonl`; it offered `install-*.jsonl`, which matches
  the redeploys' logs too
- docs: Print says a severity reads from its mark, filled, half-filled, or
  open, or from its chip's word; it said the chips were filled, half-filled,
  or open too, though the MED chip is filled slate
- docs: Quotes says a card quotes its evidence lines as logged and the message
  tables of Sections 6 and 7 quote repeats as their template, giving counts,
  not line numbers; it said every quote kept its line numbers and repeats read
  as their template
- docs: the CHANGELOG's 7.40.0 entry says a replaced output's scratch file
  never starts out with a wider mode than that file, and takes or leaves out
  that file's ACL; it said no other user could open the scratch file while the
  report was written, and gave it that file's ACL or none, though a
  directory's default ACL stayed
- docs: the CHANGELOG's 7.40.0 entry leaves stat out of the modules a signal
  can interrupt as they load, keeps install-pair and install-pairing out of
  the findings an --install-file run leaves not compared, and keeps the
  README's exit 1 for a value ReportLab rejects; it named stat, counted those
  two as not compared, and said such settings changed nothing
- docs: the CHANGELOG's 7.40.0 entry names the error-class table Section
  4.2's, and says the cover tile shows its dash when no line was read; it
  named Table 4, a number that changes from run to run, and said when neither
  log held a line
- docs: the CHANGELOG files 7.40.0's BORE fix under parsing, as the scheduler
  section's probe, quotes its btrfs error line one way, and quotes
  `<username-redacted>` and `__future__` as code; it filed the fix under dmesg
  and quoted the line two ways, and GitHub dropped the one token and set the
  other as a bold future
- docs: the CHANGELOG spells startup and cachyos-settings as the code does,
  and names 7.35.0's zlib-ng builds by the version they report; it named
  zlib-ng 1.3.1, which is no zlib-ng release

### Security

- cli: a PDF or summary that replaces a file without an ACL, or a file of
  another group, drops the ACL its scratch file took from the directory's
  default, as the README's Outputs paragraph says; it kept that ACL, so a user
  the ACL named could read a 0640 report
- privacy: an extension-less NetworkManager keyfile name with a quote inside,
  as Joe's iPhone or Chris' Net, is masked whole in ry-verify's permission
  lines and NetworkManager's load line, and one that a line feed inside a
  record ends is masked; the name ended at its first quote, so the rest of the
  SSID showed, and one with no quote before a line feed showed whole
- privacy: a serial, a /dev/disk/by-id name, a home directory, or an email
  address that an ANSI escape splits is masked whole, but for some cuts in one
  that holds the login; part of it showed beside the placeholder. A login that
  an escape splits reads `<user>`; it was never masked
- privacy: a tab or line feed in a ry-verify or ry-install version, profile,
  or mode shows as U+FFFD; a line feed split a --check line, so a log could
  print lines of its own
- privacy: a ry-install finding's key in the JSON summary is built from its
  masked check, as its title is; a check that named a login, an email address,
  a UUID, or an IP or MAC address put it in the key. ry-install's own checks
  keep their keys
- privacy: a section name is masked before its case changes as well as after,
  and a ry-install one before it is cut at 60 characters; names were
  lowercased before masking, and ry-install ones cut first, so a heading
  showed part of a UUID, a FAT volume ID, a USB serial, or a login that opened
  the name
- privacy: a dmesg source's first word is masked before it is cut at 40
  characters, so sources that differ only in a masked identifier share a row;
  it was cut first, and Section 6.2 showed part of a UUID in a by-uuid path or
  a luks name

## [7.40.0] - 2026-12-09

### Changed

- ry-verify: 7.310.0 logs parse as 7.309.0's do; Appendix B.2's version check
  and the README take 7.265.0 to 7.310.0 as tested
- ry-install: 7.310.0 logs parse as 7.309.0's do; Appendix B.2's version check
  and the README take 7.304.0 to 7.310.0 as tested
- report: the uptime strip's caption names the acting findings it leaves out,
  those without a time since kernel start
- report: Appendix B.3 names the finding per status that the FAIL and WARN
  records of a log without a run summary make, and the one of an interrupted
  run or of a log without a footer or exit code
- lint: the comments on COMMENT_RUNS, a finding's anchor, INSTALL_ANCHOR,
  JsonlLog.events, and the font preflight say what the code does
- lint: ruff.toml names C901 among the rules --select ALL adds, as
  install_action() and main() now reach a complexity of 11, one past mccabe's
  default limit
- lint: section_title()'s docstring names ry-install section names too,
  RANGES_CLIP's comment both the BR and the VJ ranges it clips, and the
  cleanup comment what the block guarantees
- build: build_report.py is 276 lines longer (7,464)
- docs: Requirements names cachyos-settings 1.4.9 as tested, with its
  cachyos-bugreport.sh in CachyOS
- docs: Requirements says Cross-Checks flags a ry-verify or ry-install log
  outside its tested range, and that a bug report states no cachyos-settings
  version, so only its 7 sections are checked; --brief names the contents page
  in the option list and its --help
- docs: the CHANGELOG names 7.37 and 7.38 among the versions with no entry,
  and splits the 7.39.0 ry-install action bullet by the log it concerns
- docs: the Lint row names ty 1.3.0 as tested, the ty CachyOS's pacman
  installs

### Fixed

- cli: a usage error with stderr closed prints nothing; it printed argparse's
  usage on stdout
- cli: --help, --version, and a usage error into a broken pipe or a full disk
  exit as documented, not 120 with a Python notice; --help or --version text
  that a closed, full, or broken stdout cannot take exits 1, as ry-install and
  ry-verify do with a full or broken one
- cli: --out or --json ending in /. or /.. names a directory, a usage error;
  /. wrote a regular file named after the directory, and /.. exited 1
- cli: SOURCE_DATE_EPOCH with a blank or newline around its digits exits 2, as
  the README says of any value but a whole number; the README and the usage
  error name the 20-digit cap
- cli: an output directory without search permission fails the build before
  the layout runs, as a read-only one does; it failed after the layout, naming
  a hidden scratch file
- cli: the chart directory is made and removed with interrupts deferred, so a
  second Ctrl-C, or a closed terminal's second SIGHUP, waits until it is gone;
  the run left /tmp/postboot-report-* with its charts
- cli: the early signal handlers are in place before contextlib loads, so
  Ctrl-C, SIGTERM, or SIGHUP while contextlib and the later modules load exits
  130 with its message; it printed a KeyboardInterrupt traceback or exited 143
  or 129
- cli: main() called from another program gives back the caller's SIGINT,
  SIGTERM, and SIGHUP handlers and its unraisable hook; it left its own, so
  the caller's Ctrl-C was only recorded
- cli: --json counts each finding's inxi lines, as its card does; a finding
  with inxi lines alone, as jack2 beside PipeWire, counted no evidence
- cli: --help or --version with stdout closed prints nothing, as a usage error
  with stderr closed does; it printed its text on stderr
- cli: a signal after an output has replaced its target ends only a script run
  with os._exit(130); a program that imported the script gets main()'s 130 and
  its handlers back
- cli: a script run runs the atexit hooks before os._exit(), so matplotlib
  removes the cache directory it made in /tmp when HOME was unusable; every
  build left one there
- preflight: a font file whose checksums fail, or whose cmap names a glyph
  past its maxp count, is no TrueType font (exit 3), in --check too; damaged
  glyph data passed and the build died with a traceback
- preflight: a missing Python module exits 3 with stderr a broken pipe or a
  full disk too, not 120; a program that imports the script still gets
  SystemExit(3)
- parsing: without a capture time, as a German date line leaves it, the newest
  journal entry stands in for it, in the year that puts it within half a year
  of the ry-verify start; each entry took the latest year at most a day after
  that start, so a ry-verify log from an earlier boot passed the pairing check
- parsing: inxi's CPU model ends at the socket that admin mode prints before
  bits:; the Hardware key fact read "CPU … 8060S socket: FP11"
- parsing: the scheduler section's BORE line matches without the parenthesized
  name, as CachyOS's BORE patches for 6.12, 6.18, and 7.3 print it; the
  scheduler row named no BORE on those kernels
- checks: Appendix B.2's tested-version check flags a ry-verify or ry-install
  log whose version is not three numbers, as 7.309, shown as written, or null,
  shown as ?; such a log got no version row
- ry-install: the hardware-mismatch warning an override logs makes no finding,
  and the ry-install done test sets it aside, as for ry-verify
- ry-install: a log of another system reads on the cover, in the Section 9
  lead, and in Appendix B.3 as making no finding from its rows or records; it
  named its rows only
- ry-install: the Section 9 lead of a log of another profile says ry-verify
  checks what its own profile deploys, and of one that ended after ry-verify
  started adds no such clause; both named the version
- actions: a failed unit's journalctl pattern tries only the cuts short enough
  to fit the command; a 100,000-character unit name in a journal entry took
  --check 20 s
- actions: the failed unit's name in the unit action stops at 400 characters,
  as a quote does; it printed whole, so a 100,000-character name in a journal
  entry added 19 pages
- actions: an action without commands points at its finding's card by page
  alone; Section 3 said no command applied, though the sched_ext card's action
  is a journalctl command
- actions: the ry-install action reads "Run ry-install to its end" for an
  interrupted or unfinished run with no failing step; it read "Fix the failing
  ry-install steps"
- report: --compare counts an earlier bug-report finding whose lines were all
  in a log this run lacks, a dmesg without the boot or an empty journal, as
  not compared, not as resolved
- report: --compare counts an earlier install-pairing finding as not compared
  when this run reads no ry-install log, and an install-pair or
  install-pairing one this run cannot judge, with a ry-verify log of another
  boot or machine, as not compared too; all were named resolved
- report: --compare names an earlier summary as from another machine only when
  inxi names the machine in both runs; it did so when either named none
- report: the cover's error-class tile shows a dash when no line of either log
  was read, as Section 4.2's table does, and keeps "dmesg only" beside a count
  of unread dmesg lines; it said the classes were checked
- report: the CPU vulnerabilities row counts an itlb_multihit KVM mitigation,
  which inxi prints without its "Mitigation: ", as mitigated; it counted as
  unknown
- report: an input attaches under the next free numbered name when its own and
  the numbered one are taken; it replaced that input's attachment
- report: once dmesg has lost the boot, the abnormal-reset class reads a dash
  in the dmesg column of Section 4.2's table and leaves the cover tile's count
  of checked classes, as the README's Lost boot paragraph now says; it read 0,
  checked and clean, though only the boot's dmesg states the previous reset
- report: a ry-verify failure's row in Section 8.2 carries its first 3 hints
  and the notes list the rest; about 18 long hints made the row taller than a
  page and the build failed
- report: the Register and Appendix A show a dash for a journal boot of which
  no line could be read; they printed 0
- report: --compare counts an earlier full install's ry-install findings,
  install-pair and install-pairing aside, as not compared when this run reads
  an --install-file log; they read resolved
- rules: the shutdown window leaves out the previous boot's entries stamped
  before its clock last went back by more than a minute, as Appendix B.3 now
  says; a clock set back during a short session moved the window off the stop
  sequence
- rules: btrfs's "BTRFS: error (device …) in …" line, printed as btrfs forces
  the file system read-only, is a storage error; it matched no rule, so the
  error class read 0 and --compare called an earlier storage finding resolved
- dmesg: a btrfs line with state letters, as after an error, or in the "BTRFS:
  error (device …) in …" form takes its device as its source; one device took
  two rows in Section 6.2
- dmesg: repeated warnings take First and Last from the earliest and the
  latest line, as Sections 6.1 and 6.2 do; lines stored out of time order
  showed First after Last
- journal: the overview's Entries cell for a boot of which no line could be
  read counts its unread lines alone; it read "0; 1 line unread"
- journal: a boot's span in the key facts, the timeline, and the journal
  overview ends at its last entry after its clock last went back by more than
  a minute, as the kernel start and the shutdown window take it; a clock set
  back during the previous boot ran that boot's span past this boot's kernel
  start
- boot: a burst that runs to dmesg's last line is cut there unless the capture
  comes 30 s or more later, so userspace reads as at least its span (≥), and
  the boot caption says why
- boot: the burst's 600 s window runs from the latest start of init, root
  mount, or root switch; it ran from the kernel start, so a root switch just
  before 600 s, as after a slow disk passphrase, cut userspace short
- boot: an XFS root that replays its log after an unclean shutdown marks Root
  mounted at "Ending recovery", as a clean mount does at "Ending clean mount";
  it got none
- boot: BOOT_MIN_SPAN floors only the boot chart's span; a burst that ends
  before 1 s is reported where it ends, as is its Userspace phase; it read
  1.00 s
- figures: a journal timeline panel draws at most 60 bars, unless even
  day-wide bars would be more; one whose entries straddled a bar edge drew 61
- figures: the subsystem, after-boot, and journal timeline captions say when a
  row holds more lines or seconds than its tick limit; they said one tick per
  line or second throughout
- layout: a word holding U+FFFD in a table cell is measured as it is set, in
  Plex Sans, so it breaks after a separator, not mid-run
- layout: Appendix A sets an INFO finding's title as the register does, so its
  U+FFFD shows; the condensed face dropped it
- layout: the PDF starts from ReportLab's shipped settings, as the charts
  start from matplotlib's defaults, so RL_* variables, ~/.reportlab_settings,
  and a reportlab_settings module change nothing, as Environment Overrides now
  says, though a value ReportLab rejects still exits 1 as it loads;
  RL_pageCompression=0 gave an uncompressed PDF
- privacy: every format character shows as U+FFFD, tag characters and number
  signs among them; 138 were left, and the PDF dropped them unseen
- privacy: a ry-install section name in a Section 9.2 heading is sanitized as
  a quote is; escape remnants showed there and its controls were dropped
  unseen
- docs: Quick Start and Verify split the two fish lines README.pdf wrapped
  mid-command, and references to the report's sections say so
- docs: the README's JSON Summary key example reads
  install-FAIL-services-enable-units, as ry-install names the check; the
  reruns name a script under a home directory with ~, as the actions print it
- docs: the README names the script's `__future__` import, beside its signal
  import, as a time a signal is Python's to handle; it named the signal import
  alone
- docs: Privacy and Reliability names every place a quote keeps four dotted
  numbers as a version: after a letter, a digit, _, ., or inxi's v:, before a
  letter, a digit, _, or a fifth number, and after -, :, or a single / unless
  a port follows; it named -, :, a single /, and v: alone

### Security

- cli: the scratch file for a replaced PDF or summary is created with that
  file's mode, such as 0600, and no group bits, so its mode never starts out
  wider than that file's, then takes that file's group and any ACL it has
  where the user can set the group, or else a new file's group with no more
  access than other users and without that file's ACL; the scratch file was
  created as a new file is, as 0644, and the ACL was dropped
- privacy: quotes mask an IPv4 address after //, as a URL's host, before a
  port, as in sshd@3-10.0.0.2:22-…, or after a word that only ends in v, as in
  dev: 10.0.0.1; four numbers after -, :, a single /, or inxi's v: stay a
  version, as the README now says
- privacy: quotes mask an IPv6 address after a label's colon, as in
  addr:2001:db8::1 or src:fe80::1, and one with an IPv4 tail after six groups
  or after any :: prefix, ::FFFF: included; they were kept
- privacy: an email address that holds the login, or whose name
  cachyos-bugreport.sh redacted, reads [email]; a login reads `<user>` after
  the identifiers are masked, so one that is also a hex word, as cafe, no
  longer splits a UUID or an IPv6 address, and no placeholder changes
- privacy: quotes drop an 8-bit CSI, an OSC, DCS, SOS, PM, or APC string, 7-
  or 8-bit, and an escape such as tput sgr0's ESC ( B, as they drop a CSI;
  their remnants showed, and an identifier right after one was kept
- privacy: a FAT or exFAT volume ID and an NTFS serial read [UUID] after
  UUID=, by-uuid/, or a unit name's by\x2duuid-, as the ESP's in a failed
  systemd-fsck unit
- privacy: a /dev/disk/by-id name, a drive's model and serial or its WWN or
  EUI, reads [serial] up to its -partN, in a path and in a unit name; the
  serial showed in quotes, Section 7.6, and the journalctl action
- privacy: an email address whose local part ends in a redacted login, as
  `john.<username-redacted>@example.com`, is masked whole; john. stayed
- privacy: a MAC address in IEEE's dash form, or in a NIC's name by MAC, as
  enx00e04c680001, is masked; the P2P action names no device from a masked
  name
- privacy: a NetworkManager keyfile's name in a system-connections path, a
  Wi-Fi network's SSID unless renamed, is masked as [connection]

## [7.39.0] - 2026-12-05

### Changed

- ry-verify: 7.309.0 logs parse as 7.308.0's do; Appendix B.2's version check
  and the README take 7.265.0 to 7.309.0 as tested
- ry-install: 7.309.0 logs parse as 7.308.0's do; Appendix B.2's version check
  takes 7.304.0 to 7.309.0 as tested, and the README's Requirements and
  Cross-Checks now give that same range (7.304.0 and 7.305.0 logs as their
  source writes them)
- lint: annotations for mypy; the comments on argparse's usage errors, KWin's
  EACCESS, and the time axis say what the code does
- build: build_report.py is 63 lines longer (7,188)
- docs: the README names cachyos-settings 1.4.8 among the layouts read; it
  ships 1.4.5's cachyos-bugreport.sh
- docs: the CHANGELOG quotes two log globs and `<user>` as code, dates its two
  newest entries, adds two build counts, and names the versions with no entry

### Fixed

- cli: --json naming the --out PDF exits 2, as the other usage errors do; it
  exited 1 after parsing; a symbolic link loop in either path reaches the
  build, which reports it, even on Python 3.12
- cli: --out naming the --compare summary exits 2; the PDF overwrote that
  summary and the run exited 0
- cli: a signal ignored at startup, as under nohup or for a script's & job,
  stays ignored; the build ended with exit 130
- cli: an interrupt after the summary replaced its target names it with the
  PDF
- parsing: a ry-verify or ry-install log whose last line was cut short (no
  newline ends it), as a full disk or a kill leaves it, reads without that
  line; it was rejected whole; a line that is not JSON names its column
- ry-install: a log without a run summary takes its FAIL and WARN counts from
  the footer; an ERR's continuation lines raised the cover's count
- ry-install: a run summary row names only its own finding; a log cut off on a
  row listed a PASS row as a step to fix, a FAIL row twice, or an applied
  DEFER as waiting for a reboot
- actions: the ry-install action for a log without a run summary cites Section
  9.2 and counts its records past the sixth
- actions: the ry-install action for one pending DEFER row reads "1 deferred
  step (IJ n) applies"
- actions: a reason such as (journalctl and dmesg both empty) no longer reads
  as a suggested command
- actions: an --install-file log whose record says the full install enables a
  unit gets the full install, tested by its run summary; a rerun of the same
  file left the unit disabled and passed
- analysis: kernel messages stamped before the current journal's clock last
  went back by more than a minute no longer pair; a clock set back after the
  boot moved the kernel-start estimate; Appendix B.3 says so
- layout: a cover count of 100,000 or more keeps to one line; its column
  widens for it at the smallest size
- preflight: a damaged font that divides by zero, or has no name, exits 3 as
  not a TrueType font; it raised a traceback and exited 1

### Security

- cli: --out or --json naming a symbolic link exits 2, and a default output
  name that is one fails the build: an output replaces its target and never
  writes through a link another user planted
- cli: a replaced PDF or summary keeps its file mode, as 0600; it came back
  0644

## [7.36.0] - 2026-12-03

### Changed

- ry-verify: follows 7.306.0 to 7.308.0, whose records need no parser change;
  the README names 7.265.0 to 7.308.0 as tested
- ry-install: 7.306.0 to 7.308.0 logs read as 7.305.0's do; B.2 takes 7.304.0
  to 7.308.0 as tested
- actions: a rerun falls back to ~/src/ry-verify/ry-verify.fish or
  ~/src/ry-install/ry-install.fish, as the READMEs clone them from 7.307.0
- layout: the cover sets its title, verdict, and counts on a navy ground; the
  tiles, uptime strip, and checklist stand on a white sheet below
- layout: a section heading opens on a navy square with its number; table
  heads, card heads, chips, and command bars take navy, rows a light tint
- layout: the running header leads with the report's name in navy over a
  two-weight rule; the footer sets the page number in navy
- layout: card labels read in capitals; the card bar and the tile rule end
  flush with their boxes
- figures: navy tones replace the grays; each prints as a gray of its own
- build: build_report.py is 128 lines longer (7,125)
- docs: Quick Start and Verify install with pacman -Syu --needed and call
  ry-verify from ~/src/ry-verify
- docs: the README says how the colors print, and names the library floors and
  ReportLab 5.0.1 as tested
- docs: the README names cachyos-settings 1.4.6 and 1.4.7 among the layouts
  read; both ship 1.4.5's cachyos-bugreport.sh
- lint: ty 1.1.0 as tested

### Fixed

- layout: a checklist too long for the cover runs onto a body page headed
  Action checklist; it took the cover's page template again

## [7.35.0] - 2026-12-01

### Added

- ry-install: --install PATH reads a ry-install log (`install-*.jsonl`, or
  `install-file-*.jsonl`) as 7.304.0 and 7.305.0 write it; the PDF attaches it
- ry-install: a FAIL row is a MED finding and a WARN row a LOW one; a DEFER
  row is LOW, or INFO once the captured boot follows the install
- ry-install: a boot-critical verdict or a DO NOT REBOOT record is HIGH;
  without a run summary, FAIL and WARN records make a finding per status
- ry-install: an interrupted run, or a log with no footer or exit code, is a
  LOW finding (key install-unfinished)
- ry-install: a log whose CPU vendor or root file system differs is one LOW
  finding (key install-pairing) in place of its rows' findings
- ry-install: a log of another version or profile than ry-verify's, or one
  that ended after ry-verify started, adds a LOW finding (key install-pair)
- report: Section 9 shows the run and its result, the run summary with the
  finding each row makes, and the FAIL, ERR, and WARN records by step
- report: the cover counts the run's FAIL, WARN, and DEFER rows, or its FAIL
  and WARN records when the log holds no run summary
- report: the verdict, key facts, Section 4, the timeline, and Appendix B name
  the ry-install run
- report: Section 9.3 lists the manual steps a ry-install run leaves, from its
  Manual step records
- actions: each failing ry-install row is quoted above a rerun as the log ran,
  after sudo -v; deferred steps add a reboot
- actions: a boot-critical failure says to reboot only once a rerun passes; a
  log of another system lists this system's install logs
- checks: B.2 checks the run summary against its MATRIX_RENDERED counts, and
  the run's CPU vendor, root file system, version, profile, and end
- checks: B.2 checks each log's version against the range the README names as
  tested; a log outside it is reported, not refused
- rules: a sched_ext BPF scheduler in dmesg is a LOW finding (key sched-ext);
  this host's profile runs without sched_ext
- rules: systemd 260's wording of a skipped unit counts as boilerplate too
- cli: --json adds ry_install and install- finding keys; --compare matches
  them, or counts them as not compared without this system's install log

### Changed

- ry-verify: follows 7.305.0, whose records need no parser change; the README
  names 7.265.0 to 7.305.0 as tested
- report: B.3 says where a finding's advice and commands come from: its rule,
  the record it quotes, the evidence, or the tools' own hints
- actions: the jack2 task runs pacman -Syu pipewire-jack without --needed, as
  ry-install's conflict-swap hint does
- layout: the cover's count strip sizes each column to its label, so GEN_FAIL
  keeps one line beside the ry-install counts
- build: build_report.py is 129 lines shorter (6,997) with ry-install in:
  docstrings keep a summary line, tables pack, and both logs share a reader
- docs: the README covers --install, Section 9, and the ry-install findings;
  Quick Start and Verify pass the newest install log
- docs: the README names ReportLab 5.1.3 and svglib 2.5.0 as tested, and says
  where a finding's advice comes from
- lint: ty 0.0.115 and 1.0.0 as tested

### Fixed

- report: B.1 breaks a long file name after a hyphen, dot, or underscore; a
  ry-verify log with a PID of 5 digits or more broke mid-word
- rules: an exFAT volume left dirty no longer reads as a FAT one
- cli: --check refuses --out and --no-attach, as it refuses --brief, --json,
  and --compare; it ignored the file --out named
- text: a cut at a run of spaces leaves no space beside the ellipsis and no
  comma before it, as a cut after one space does
- docs: the README ties a byte-identical PDF to one zlib build; two zlib-ng
  builds that report 1.3.1.zlib-ng compress the same PDF to different bytes

### Security

- privacy: a login that a home directory in the ry-verify or ry-install log
  names reads `<user>` wherever it shows, as cachyos-bugreport.sh masks it;
  ry-verify's owner checks and ry-install's usermod hint showed the login

## [7.34.0] - 2026-11-26

### Changed

- ry-verify: follows 7.303.0 and 7.304.0, whose records need no parser change;
  the README names 7.265.0 to 7.304.0 as tested
- lint: ty 0.0.112 as tested

## [7.33.0] - 2026-11-25

### Changed

- figures: svglib converts each figure once per build, not on every layout
  pass; the conversions took half of a build's time
- build: build_report.py is 10 lines longer (7,126)
- docs: the README names ReportLab 5.1.2 as tested
- lint: ty 0.0.110 to 0.0.111 as tested

### Fixed

- actions: a command ry-verify suggests starts its own comment line; the
  comment's (VJ n), or the record it cites, could read as its start
- figures: the ry-verify chart's caption reads Section 8.2's hints once; a log
  of 3,500 preamble records took 43 s to build

## [7.32.0] - 2026-11-21

### Added

- ry-verify: a paired run that was interrupted, or whose log has no footer or
  exit code, is a LOW finding (key verify-unfinished) the rerun answers
- rules: a Wi-Fi link that ended and one the regulatory domain downgraded are
  watch items; the second cites ry-verify's regulatory record

### Changed

- ry-verify: follows 7.302.0, which changes no record; the README names
  7.265.0 to 7.302.0 as tested
- actions: a record that names journalctl or coredumpctl after a dash, or
  findmnt after other words, reads as a suggestion, as one with systemctl
- actions: a hint is cited with the record ry-verify logged it under, as VJ
  100-101, so a suggestion names what it fixes
- actions: the note under the record that stopped ry-verify is left out, as
  the comment on the stop quotes that record
- report: Section 8.2 ends a failure's row with its hints; Section 8.3 leaves
  those out and makes one row of 3 or more notes worded alike
- build: build_report.py is 130 lines longer (7,116)
- docs: the README names the semicolon among the marks a suggested command
  follows

## [7.31.0] - 2026-11-21

### Fixed

- docs: the README names a DRM function tag, not a DRM error, as wording that
  sets a dmesg line's source and subsystem, and drops two repeats

## [7.30.0] - 2026-11-21

### Changed

- ry-verify: follows 7.300.0, whose boot-entry hints drop "Run:" before their
  fix: a sudo command after a dash reads as a suggestion, not a note
- ry-verify: the README names 7.265.0 to 7.300.0 as tested; it named the
  records of 7.272.0 to 7.274.0 as read from its source
- consistency: the stop-gate docstring quotes the sudo hint as 7.274.0 and
  later log it, "Verification requires sudo"
- build: build_report.py is 2 lines longer (6,986)
- docs: the README names cachyos-settings 1.4.5 among the layouts read, and
  how Section 3 tells a ry-verify suggestion from a note

### Fixed

- actions: a ry-verify hint that names its fix keeps its end when cut, as a
  record does, so a long hint no longer loses its command

## [7.25.0] - 2026-11-19

### Changed

- report: no numeral opens a sentence; the cover verdict, Sections 6 and 7,
  Appendix B, two captions, and the missing-data lines are recast
- report: temperatures read CPU, board, and GPU in place of inxi's cpu, mobo,
  and gpu
- report: the PDF author is gtr9-postboot-log-analysis, not build_report.py
- layout: five named stroke weights replace ten; the cover's band names the
  edition, full report or brief report, in place of the capture date
- figures: log-scale count axes read 1, 10, and 100, not 10^0, 10^1, 10^2
- cli: a failed import also names the other missing modules, so one pacman
  line installs them all
- build: build_report.py is 16 lines longer (6,984)
- docs: the README reads in shorter paragraphs, How It Works in subsections,
  and The Report before the JSON Summary
- docs: the README names the dmesg lines whose wording sets their source:
  splats, OOM kills, machine checks, and block, file-system, and DRM lines
- docs: the README names CachyOS beside Arch Linux as running Quick Start and
  Verify as written
- lint: ruff.toml gives each ignored and excluded rule its reason on a line of
  its own

### Fixed

- actions: a ry-verify hint that names no fix, such as a sudo-lapse note,
  reads as a note in Section 3, not as a suggestion
- ry-verify: iw counts as a fix command only in iw reg; after a dash, a
  parenthesis, or a semicolon, iw alone no longer reads as a fix

## [7.23.1] - 2026-11-19

### Changed

- report: B.3's kernel-start note names the suspend cut its estimate applies
- ry-verify: the README names the records of 7.272.0 to 7.274.0 as its source
  writes them
- consistency: the module docstring carries the version and date; a comment
  dates the two INFO notes it skips by the release that made each
- lint: ruff 0.17.6 as tested

## [7.23.0] - 2026-11-18

### Changed

- ry-verify: the README names 7.265.0 to 7.271.0 as tested; it named the
  records of 7.266.0 to 7.268.0 as read from its source
- cli: --help lists the charts among what --verbose reports
- build: build_report.py is 3 lines shorter (6,968)
- docs: the README names sudo among the Section 3 commands
- lint: ty 0.0.105 to 0.0.107 as tested

### Fixed

- actions: a ry-verify stop that says sudo -v cached nothing (verifypw) reruns
  after sudo true, as ry-verify 7.269.0 does; sudo -v left it stopped

## [7.22.0] - 2026-11-16

### Changed

- build: build_report.py is 2 lines shorter (6,971)
- docs: the README trims repeats, examples, and finer detail

## [7.21.0] - 2026-11-16

### Changed

- build: build_report.py is 12 lines shorter (6,973)

### Removed

- rules: the requires field, a limit to hardware the bug report names, is
  gone; no rule set it

## [7.20.1] - 2026-11-16

### Changed

- build: build_report.py is 2 lines shorter (6,985)

## [7.20.0] - 2026-11-16

### Changed

- build: build_report.py is 125 lines shorter (6,987)

## [7.19.1] - 2026-11-16

### Changed

- build: build_report.py is 35 lines longer (7,112) over 7.19.0 and 7.19.1

### Fixed

- report: the key facts state unread dmesg lines as they state the journal's;
  they read "0 dmesg lines" when 79 could not be read

## [7.19.0] - 2026-11-15

### Added

- rules: the mitigations rule knows Register File Data Sampling, Transient
  Scheduler Attacks, and Speculative Return Stack Overflow
- checks: a cross-check reads every dmesg line as a message, a continuation,
  or an unread line; --check, --verbose, and the report count unread lines

### Changed

- report: a count of 1,000 or more takes its separator in the units and core
  dumps an action leaves out, a template row, and the preamble's records
- ry-verify: the README names the records of 7.266.0 to 7.268.0 as read from
  its source

### Fixed

- actions: units that failed in different boots are counted per boot; 3 in the
  current boot and 1 in the previous read "4 units failed in both boots"
- figures: the uptime strip's caption names the boot phases only when the
  strip draws one; a phase that ends within 0.1 s is not drawn
- parsing: a dmesg line before the first timestamp is counted as unread; it
  was dropped, and a ring buffer without timestamps read as empty

## [7.18.0] - 2026-11-14

### Changed

- build: build_report.py is 14 lines shorter (7,077)

## [7.17.1] - 2026-11-14

### Changed

- build: build_report.py is 4 lines longer (7,091)

### Fixed

- actions: a suggested fix is found in one pass over its record; 100,000
  spaces after a parenthesis took --check 72 s
- figures: a figure file without a size, as one cut short, fails the build as
  an unreadable figure; it raised ZeroDivisionError
- rules: the Wi-Fi P2P rule reads a device name once; a megabyte of journal
  lines with names of 4,000 letters took --check 15 s
- parsing: an inxi fact reads a run of spaces once; 4,000 after a key took
  --check 18 s, after the GPU's key 84 s
- parsing: an inxi value neither opens nor ends with spaces; of two or more
  spaces after a key without a value, one had been read as its value
- parsing: inxi in IRC form reads the spaces after a key once; 100,000 took
  --check 31 s
- parsing: inxi's vulnerability rows are read in one pass; a megabyte of
  values of 4,000 letters took --check 29 s

## [7.17.0] - 2026-11-14

### Changed

- build: build_report.py is 8 lines shorter (7,087)

## [7.16.1] - 2026-11-14

### Changed

- build: build_report.py is 215 lines shorter (7,095)
- lint: ruff.toml drops the ISC001 ignore, unused under ruff 0.17.5

## [7.16.0] - 2026-11-14

### Changed

- docs: the README takes ry-install's and ry-verify's shape: a warning alert,
  tables for requirements, exit codes, and the report; shorter paragraphs

## [7.15.1] - 2026-11-14

### Fixed

- figures: the message for a figure svglib cannot read carries svglib's
  reason, which 7.14.1 took off stderr and dropped
- parsing: an inxi fact is read where its line first names its key; a megabyte
  of lines that repeat one took --check 33 s

## [7.15.0] - 2026-11-14

### Fixed

- figures: svglib's limit of 10,000 `<use>` elements is lifted; in 7.14.1 a
  ry-verify log of 600 sections failed the build over its chart's labels
- ry-verify: the README names 7.265.0 as tested and 7.266.0 as read from its
  source; 7.14.1 called 7.266.0 tested
- parsing: the package rows are again those 7.14.0 counted; 7.14.1 left out a
  row that opens with a slash
- cli: --compare knows its own machine's summary again where the name holds a
  version of four numbers; 7.14.1 took it for another machine's

## [7.14.1] - 2026-11-14

### Changed

- ry-verify: 7.266.0 logs parse as 7.265.0 logs do

### Fixed

- report: an unread date line stops at 400 characters on the cover and in
  --json; a card shows the ry-verify record its rule cites
- figures: a figure draws at most 6,000 ticks, the journal timeline too;
  svglib from 2.3.1 drops an SVG's `<use>` elements past 10,000
- figures: an error svglib logs over a figure fails the build, and its
  warnings go to --verbose; neither prints on stderr unprefixed
- parsing: the boot milestones, the inxi rules, and the facts read a line's
  first 4,096 characters; an inxi line of 16,000 took --check 14 min
- parsing: inxi's system and firmware vendor end at the first product: or v:
  after them; a later one is no longer tried
- parsing: a package row is read in one pass; one of 200,000 characters took
  --check 24 s
- privacy: a fact keeps a version of four numbers (firmware 1.20.3.4), which
  read [IPv4]; a quote masks such a number as before
- quotes: the private-use characters U+E000 to U+E002 show as U+FFFD; from a
  log they read as `, *, and { in running text
- cli: a JSON line with an over-long number is named without Python's hint on
  raising its limit

## [7.14.0] - 2026-11-12

### Added

- cli: --verbose names where a ry-verify log from another boot or machine
  comes from; --json lists it as the one finding verify-pairing

### Changed

- report: a ry-verify log from another machine or boot makes one LOW finding
  in place of its records' own; its FAIL and WARN records make none
- report: the verdict counts no failure or GEN_FAIL of such a log, and Section
  8 opens with a sentence on where the log comes from
- actions: a ry-verify log from another machine or boot gets one action, first
  on the checklist: a run of ry-verify in the captured boot

### Fixed

- rules: the rules read a message's first 4,096 characters; a line of 200,000
  characters of one rule's keyword took --check 64 s
- checks: a bug report dated before its own kernel start shows a clock set
  back since the boot; a ry-verify start before it then claims nothing
- cli: --compare counts the earlier run's ry-verify findings as not compared,
  not as resolved, while this run's log is from another boot

## [7.13.0] - 2026-11-12

### Added

- checks: B.2 compares the CPU vendor and the kernel release, so --check names
  a log from another machine or another kernel

### Changed

- report: a run from before the captured boot lowers no finding and cites no
  record, as a log from another machine does; the verdict names it
- report: the health table's ry-verify row names a log from another machine or
  boot as such
- figures: the run of a ry-verify log from another machine or boot is on no
  chart; the timeline lists it without a time since the kernel start
- ry-verify: follows 7.265.0, which logs the kernel release it runs on; a log
  from another kernel than the bug report's lowers no finding
- ry-verify: the CPU its hardware gate detected is read from HARDWARE_MATCH
  (7.251.0) too, not only from the mismatch warning

### Fixed

- ry-verify: a mismatch warning that holds 100,000 blanks is read at once;
  --check took 20 s over it

## [7.12.0] - 2026-11-11

### Added

- checks: B.2 checks a finished run's exit code against its counts: 1 with a
  FAIL or GEN_FAIL, else 0

### Changed

- ry-verify: 7.264.0 logs parse as 7.262.0 logs do

### Removed

- ry-verify: follows 7.264.0, which dropped --report and its HTML report: a
  report-*.jsonl log is refused; B.1 and --help name no report

### Fixed

- figures: the uptime strip marks a capture within 0.1 s of the kernel start
  at its left edge; one at 0 s no longer fails the build
- figures: the strip's capture labels stand a row below the phase names when
  one would print over a name

## [7.11.0] - 2026-11-11

### Added

- report: the health table names the CPU scheduler: BORE with its version,
  sched_ext with its state or loaded scheduler
- actions: tasks for a unit failed under a redacted name, the Wi-Fi P2P
  device, a HID joystick, and jack2; one without commands points at its card
- rules: Linux 7.1's hung-task line ("blocked in I/O wait") is a kernel splat;
  KWin 6.8's "Atomic commit failed: EACCESS" a refused commit
- rules: a GPU hang claims the "device wedged" line; a FAT volume not cleanly
  unmounted is a watch item, the DRM panic boot line boilerplate
- checks: B.2 compares ry-verify's kernel command line with the bug report's
  and its start with the kernel start; cachyos-settings 1.4.2 redacts UUIDs

### Changed

- report: a ry-verify log from another kernel command line lowers no finding;
  the verdict names it, the key facts a run from before the boot
- actions: every HIGH, MED, and LOW finding is on the checklist; one that no
  failure action answers gets its rule's task, commands, and test
- dmesg: more boot prefixes belong to their subsystem instead of Other:
  secureboot, SMBIOS, PM, kfence, raid6, libata, io scheduler, and others
- rules: usb-volume is INFO, as the kernel warns on every probe whatever the
  mixer; --compare against a 7.10.3 summary names it resolved
- ry-verify: 7.262.0 logs parse as 7.260.0 logs do; a fix named mid-clause is
  listed, and a hint is quoted without its arrow

### Fixed

- boot: where dmesg lacks systemd's "Switching root", the stop of the initrd's
  journald before systemd's banner is the root switch
- layout: a field of thousands of characters no longer fails the build: a fact
  is cut at 400, a version or profile at 40, a section name at 60
- rules: `Failed to start dbus-:<email-address-redacted>` belongs to the
  redacted D-Bus unit, so it raises no unit-failure action
- analysis: a kernel message printed between the initrd's journald and the
  root's bounds the kernel start from above only
- ry-verify: the result goes by the counts: a --report run whose HTML report
  was not written keeps its PASS
- parsing: a separator line with blanks at its end still splits sections

## [7.10.3] - 2026-11-04

### Changed

- ry-verify: 7.260.0 logs parse as 7.258.0 logs do; its sharper lapse wording
  keeps read errors out of the count

### Fixed

- layout: U+FFFD in monospace fills one cell, so a full line no longer wraps
- cli: the scratch files get the permissions a new file gets there, from the
  umask or a default ACL; a signal as cleanup starts leaves none

### Security

- cli: the PDF and the summary go to scratch files made exclusively under
  unpredictable names, so a link planted beside an output redirects nothing

## [7.10.2] - 2026-11-03

### Changed

- report: Hardware says when inxi states none; a one-boot journal names its
  boot; preamble records read as VJ ranges; B.2 is retitled

### Fixed

- report: 8.2's lead stands only above a cut section and counts rows
- report: the verdict and B.3 treat a ry-verify log from another root file
  system as they treat one from another machine
- report: shutdown noise names a reboot or power-off, and bt-esco the enhanced
  synchronous-connection setup the controller lacks
- actions: a suggested fix past 400 characters keeps its command; status lists
  read FAIL, GEN_FAIL, or WARN throughout
- figures: the boot chart's initrd stripes keep the legend's spacing once the
  charts align; the uptime strip measures its axis as saved
- layout: U+FFFD shows in monospace text with older Plex Mono builds, and the
  pause table right-aligns its durations
- ry-verify: a record whose text spans lines stays a result
- parsing: an event of the current boot no longer claims the previous boot's
  first journal entries; inxi keys may carry a background color
- privacy: a nil UUID in a unit name stays readable
- cli: a default output name that names a directory fails before layout; a
  summary that fails after the PDF names it; cleanup survives signals
- cli: --brief titles the PDF brief; a relative XDG_DATA_HOME is ignored; the
  font error says missing or unreadable

### Security

- privacy: email masking covers domains of several labels, as in
  `a.b@mail.example.com`

## [7.10.1] - 2026-11-03

### Fixed

- actions: a command ry-verify suggests starts a comment line of its own when
  a line break would split it
- figures: charts start from matplotlib's defaults; a matplotlibrc in the
  working directory, $MATPLOTLIBRC, or ~/.config/matplotlib changes nothing

## [7.10.0] - 2026-11-03

### Added

- checks: B.2 checks ry-verify's records against its footer, its root file
  system against the bug report's, and the 7 bug-report sections

### Changed

- report: a ry-verify log from another root file system lowers no finding; B.1
  names the HTML report a --report run wrote
- actions: ry-verify's hints are read as its --report reads them, and a record
  that ends with its fix (a chown, a restart) is quoted too
- actions: the rerun starts with sudo -v after a sudo stop or lapse and names
  the checks a lapse skipped
- figures: the cover's uptime strip marks the ry-verify run; two capture
  labels that would meet share one
- rules: bt-esco cites ry-verify's Bluetooth roles record and names the
  hands-free (HFP/HSP) voice links it affects
- ry-verify: from 7.257.0 an interrupted run's footer counts every section;
  older logs rebuild the totals from the phases
- ry-verify: VERIFY_RESULT counts belong to the phase scope= names (7.258.0);
  the result reads PASS, PASS-WITH-WARNINGS, FAIL, or PREFLIGHT
- parsing: section titles match in any case, as cachyos-settings after 1.4.1
  lowercases two; ry-verify's root UUID stands in for a redacted one
- cli: a ry-verify log of another mode, such as --check, holds no results and
  is refused with exit 1

### Fixed

- ry-verify: a run or phase stopped at a gate reads as stopped; 7.257.0 logs
  an INFO hint under the gate's ERR

## [7.9.2] - 2026-10-28

### Added

- rules: storage-errors matches the block layer's device offline and
  reservation conflict errors (critical nexus before 6.5)

### Changed

- report: Section 6.2 names a block-layer error's source by its device;
  Appendix B.3 names the lines a rule claims for an event
- figures: axis titles share one type size, text inside a chart another
- cli: --help lists the options in the README's order with PATH and DIR
  values; a preflight error names why an input or font cannot be read
- cli: --verbose names the font directory and the Python and library versions,
  under --check too, and the summaries read and written

## [7.9.1] - 2026-10-28

### Added

- cli: --json adds ry_verify.exit_code

### Changed

- cli: --json writes ASCII

### Fixed

- report: a machine name too long for the running header is cut, so the HIGH,
  MED, and LOW tally always shows
- figures: an uptime label stands above the ticks it reaches; labels that
  reach each other's ticks merge; the axis writes 1,000,000 s, not 1e+06 s
- rules: gpu-hang claims the ring-reset lines, and the process line right
  after a timeout, as kernels 6.12 to 7.3 word them
- rules: gpu-hang matches GPU Recovery Failed, and its explanation covers a
  recovery that fails
- parsing: a lone surrogate from a JSON escape shows as U+FFFD
- cli: --compare names a summary from another machine as such; a finding INFO
  then counts as new, one INFO now as resolved
- cli: --compare names resolved findings by title and earlier ID
- cli: --compare rejects a pipe, a device, or JSON nested too deeply with exit
  1

## [7.9.0] - 2026-10-27

### Added

- report: severity marks (a filled, half-filled, or open square) stand beside
  the levels, and each running header tallies HIGH, MED, and LOW
- report: the PDF carries both inputs as attachments unless --no-attach; B.3
  counts the failure keywords
- rules: gpu-hang claims the process and ring-reset lines of its event; a
  WATCH rule covers MT79xx firmware timeouts and cites ry-verify's ASPM record
- cli: --brief builds the cover and Sections 1 to 3; a reference past them
  names the full report
- cli: --json writes a summary and --compare reads one: the register marks
  findings new, worse, better, or same and names those resolved

### Changed

- report: the action checklist moves to the cover from Section 1.3, with the
  findings each action answers, under a log-scale uptime strip
- report: the footer names each input's SHA256 prefix; the PDF opens with its
  bookmarks, states en-US, and names the machine in its title
- figures: WARN, GEN_FAIL, and the initrd phase are striped
- layout: ry-verify records that share a template are one row; 6.3 drops its
  table when the after-boot table lists every repeat
- layout: a word too wide for a table cell breaks after a separator

## [7.8.1] - 2026-10-27

### Changed

- report: temperatures carry a degree sign; a word too wide for its Appendix A
  column breaks after a separator, not mid-name

### Fixed

- report: the cover counts share one type size at which the widest fits its
  column; a four-digit count no longer wraps over its label
- report: the method says ERR is a FAIL only where ry-verify counts it

## [7.8.0] - 2026-10-27

### Removed

- report: the dmesg lines by rule family chart and Section 6.4 are gone; the
  6.1 lead counts the lines a NOTE rule matches
- rules: usb-volume loses its soft-mixer mitigation, which no ry-verify record
  has named since 7.229.0; mitigations name devices by USB ID

### Fixed

- actions: the ry-verify rerun falls back to ~/ry-verify/ry-verify.fish, where
  ry-verify's README clones it, not ~/ry-install/ry-verify.fish
- ry-verify: ERR lines it logs without counting them (continuations, the
  boot-path note) are no results; 7.256.0 as tested

## [7.7.0] - 2026-10-21

### Changed

- report: Section 1.3, now Action checklist, merges the actions table and the
  checklist; Section 3 keeps each action's commands
- report: the verdict no longer repeats the tiles' note on a journal that was
  not read when no error class was seen
- report: times since the kernel start use thousands separators in the dmesg
  tables, pauses, milestones, and chart labels too
- boot: 5.2 is Milestones and captures; when dmesg has lost the boot, 5.1
  alone says where it starts
- dmesg: one table in 6.1 replaces the boot phases table of 5.2, the dmesg
  overview, and the subsystem table of 6.2, now By source
- dmesg: the 6.1 table counts each subsystem's lines per boot phase and after
  the boot; a lead gives the lines' span and how many a rule matches
- dmesg: a subsystem's first and last line show once dmesg has lost the boot;
  otherwise the boot and after-boot charts show when it logs

### Removed

- report: the cover's document-control table is gone; Appendix B.1 gives the
  inputs and their SHA256, the footer and PDF metadata the generator

### Fixed

- report: a ry-verify run whose ends round to the same tenth of a second shows
  one time in the timeline table and the boot chart
- actions: a script path with whitespace other than a space (a tab, a line
  break) reruns ry-verify as ~/ry-install/ry-verify.fish

## [7.6.0] - 2026-10-20

### Changed

- report: system health keeps the ry-verify result and the hardware checks;
  error classes, dmesg, and unit failures have their own tables
- report: the error-class lead names journal lines that could not be read; the
  verdict no longer repeats the error classes its tile names
- actions: the ry-verify rerun names the script by the absolute path in the
  log's header, a home directory as ~, else ~/ry-install/ry-verify.fish
- boot: the boot phases table folds into the subsystem table: each phase heads
  its column with its span, and a last row totals the lines
- boot: phase durations, >= for a cut userspace, move to the boot chart's
  legend; During boot shows only when phases leave lines out

### Removed

- figures: journal entries by process and by finding are no longer drawn;
  tables count them, and message classes keep their timeline rows

## [7.5.1] - 2026-10-15

### Changed

- report: the verdict adds only what its head line and tiles omit
- report: the quiet gap reads as the longest silence, with its span
- report: long ry-verify and unit-failure tables list their first rows and
  count the rest; crowded charts draw fewer labels
- boot: the chart names later milestones, states a cut burst, draws the
  ry-verify run as a bar, and shows short phases on long axes

### Fixed

- report: a journal boot that could not be read counts as not read
- report: templates keep placeholders; counts and section numbers stay with
  their labels
- actions: a failed unit is looked up by its logged name, masked identifiers
  as * patterns, and every command fits one line
- boot: milestones past 600 s extend the burst; phases keep their measured
  spans, and a cut userspace reads as a lower bound
- rules: a ry-verify mitigation lowers a USB device's finding only when the
  record names that device; gpu-hang covers soft recovery
- ry-verify: a footer count outside 0 to 999,999,999 is an input error
- parsing: a journal entry logged just after the capture across a month or
  year end takes the right year
- parsing: continuation lines join in linear time; absurd dmesg stamps, dates,
  and zone offsets no longer stop a build
- cli: --out may not name an input; the path prints as its bytes; a signal
  after the write or the run ends cleanly, never a traceback

### Security

- privacy: masking covers IPv6 addresses, invisible format characters,
  ry-verify section names, and file names that are not UTF-8

## [7.5.0] - 2026-10-15

### Added

- boot: a table counts each subsystem's dmesg lines in each boot phase
- dmesg: a table lists the sources with failure keywords (a device such as usb
  1-4, a subsystem), findings that call for action first
- journal: a boot comparison lists the current boot's messages that the
  previous boot did not log, numbers aside, the 10 most frequent

### Changed

- report: system health gives each check's result, detail, and source in
  columns; ry-verify's totals name GEN_FAIL only when counted
- report: a message logged once is quoted as logged, repeats as their
  template; 6.2 is now By subsystem and source, 7.5 Boot comparison
- text: the verdict, key facts, reading guide, severity levels, leads,
  captions, Method, and rule explanations are shorter

## [7.4.0] - 2026-10-14

### Added

- dmesg: a chart of the lines after the boot, one tick per line and row per
  subsystem, marks each suspend and names a burst the 600 s window cut
- dmesg: tables quote the messages after the boot, the first 10, and the
  repeated warnings, the 10 most frequent
- journal: a table of repeated warnings per process, with entries per boot and
  their rules; the process table counts entries with failure keywords
- checks: the parser cross-checks test that dmesg and the journal agree on the
  kernel start, and Method says how it is estimated

### Changed

- report: the explained (INFO) messages move to Appendix A, after the logs;
  Inputs and method become Appendix B
- report: System health splits into its checks and an Error classes table: the
  lines each class matched in dmesg and in each journal boot
- report: the verdict names GEN_FAIL only when ry-verify counted one; a health
  fact inxi gives as N/A is left out
- dmesg: common boot lines (keyrings, taskstats, serial ports, NUMA, XFRM,
  traffic control, cache drops) leave Other for their subsystems
- journal: the current boot's timeline counts in seconds, minutes, or hours by
  its span; a long uptime no longer reads as an offset
- layout: a paragraph never leaves its last line alone atop a page, and a
  number in prose or a caption stays on the line of its time unit
- text: rule explanations, watch-item meanings, captions, and Method say the
  same in fewer words; the key facts name the bug report, not inxi

### Removed

- rules: the inxi mislabel rule goes with the inxi dump it explained; the
  jack2 explanation no longer narrates inxi

### Fixed

- cli: an interrupt while the PDF replaces its target waits for the step to
  end, so the message names the PDF as written

## [7.3.0] - 2026-10-14

### Added

- boot: the boot chart draws a band of the phases: the kernel until init, the
  initrd until the switch to the root file system, then userspace
- boot: a phases table gives each phase's span, duration, and dmesg lines;
  init without an initramfs ends the kernel phase too
- boot: a switch of the root file system shows an initrd whatever its init is
  called; only userspace counts the line at its end
- dmesg: an overview table counts lines during and after the boot, subsystems,
  rule matches, and lines with failure keywords
- journal: an overview table per boot gives the span, entries, processes, rule
  matches, entries with failure keywords, and unit failures
- journal: a new chart compares each finding's entries in the two boots, drawn
  when both boots have entries a rule matches

### Changed

- report: sections run Summary, Findings, Actions, System health, Boot, dmesg,
  Journal, ry-verify, then Appendix A Inputs and method
- report: watch items and settings join the findings, and the health checks
  get a section of their own
- report: a log section without content is one sentence; its empty subsections
  leave the section and the contents
- dmesg: a splat's banner, task, taint, and register lines count under Kernel
  core, hardware errors under CPU and memory
- journal: the timeline draws entries per bar above the matched ticks, on a
  log scale once a bar holds 20
- text: the reading guide keeps IDs, lines, and the boot columns; Method is
  shorter and leaves inxi parsing to the README

### Removed

- report: the inxi dump appendix and the Log streams table are gone; the inxi
  block still feeds the key facts, the tiles, and the health checks

### Fixed

- actions: a unit named only by "Failed to start" gets its journalctl command;
  extra core dumps point at coredumpctl list
- boot: dmesg that lost the boot draws no boot chart and says where it starts;
  a report without dmesg says that instead
- journal: a boot of which no line could be read shows dashes, and the key
  facts and the health table name the unread lines
- figures: a ry-verify run past the boot chart reaches its edge, a capture
  before the boot is named so, and no lane is drawn empty
- rules: a mitigation that lists devices lowers a finding only when it names
  every device the evidence shows
- rules: the shutdown window holds only with a line that only a stop sequence
  logs, so a quiet shutdown keeps the session's failures
- ry-verify: a generator failure, logged as FAIL, counts as GEN_FAIL in the
  chart, the tables, the cross-checks, and a finding of its own
- ry-verify: a runtime phase stopped for want of sudo is named beside the
  totals that leave it out
- parsing: inxi's numeric keys in IRC form, per-core speeds and repository
  lists, read as in terminal output
- cli: --out must name a regular file or a new one, and a path Python cannot
  stat fails the build instead of raising a traceback
- cli: font files that do not parse fail the preflight with exit 3;
  SOURCE_DATE_EPOCH takes at most 20 digits
- cli: Ctrl-C, SIGTERM, and SIGHUP exit 130 from the script's first line; an
  interrupt after the PDF has replaced its target names it

## [7.2.1] - 2026-10-13

### Added

- rules: storage errors add the block layer's medium, transport, and timeout
  errors and NVMe I/O timeouts that abort
- rules: failure keywords add aborted, aborting, critical temperature, and
  hardware protection; unknown kernel parameters are boilerplate

### Changed

- report: the cover groups its counts as FINDINGS, WATCH, LOGS, and RY-VERIFY;
  its ry-verify line says interrupted, as the key facts do
- actions: past 6 failed units, the overflow comment points to Section 5.6
- dmesg: errors without a prefix take their subsystem from the wording: DRM
  errors, I/O errors, OOM kills, and kernel splats
- dmesg: acpiphp, acpi_cpufreq, zswap, CPU mitigations, sp5100-tco,
  usb-storage, ACP devices, and partition lines sort to their subsystems
- rules: redacted units read "failed under a redacted name", and their actions
  filter with journalctl -g, so no command needs ripgrep
- privacy: the USB4 placeholder spells ID in caps

### Fixed

- report: a Lines cell lists at most 40 line ranges per log and counts the
  rest, so a message repeated thousands of times still builds
- report: GEN_FAIL records count in the verdict, the cover counts, the
  ry-verify action, and its completion test
- report: the pause table stays inside the boot's burst of dmesg lines; a
  pause or quiet gap is the difference of its printed ends
- report: counts are of messages, a continuation with its entry and a wrapped
  inxi line once; Method says so and covers indented lines
- figures: milestone labels closer than 12 percent of the axis stack; section
  names cannot open math text
- layout: a group's last record or an inxi block label no longer opens or ends
  a page alone; monospace text breaks after its indentation
- rules: the OOM explanation covers memory cgroup limits; an undetermined
  Secure Boot state is recognized
- rules: amdgpu errors and kfd notices no longer pass as optional-feature
  boilerplate, so their failure keywords count
- analysis: the kernel-start estimate pairs a message journald read late as an
  upper bound only, and skips messages after a suspend
- parsing: ry-verify's "Caught SIG..." cleanup notice is no result; ANSI
  escapes with colon parameters are removed
- parsing: an IRC inxi value starting with digits stays a value; package lines
  are counted under a redacted repository name
- cli: an interrupt during a callback, a module load, or the teardown exits
  130, writes nothing, and reports only the interrupt
- cli: SIGINT takes its default action before the standard library loads, and
  Ctrl-C at launch no longer reads as a SyntaxError
- cli: with stderr closed, nothing goes to stdout; a missing module names its
  own package

### Security

- privacy: the root UUID in an escaped unit name and machine IDs under
  /run/log/journal are masked

## [7.2.0] - 2026-10-13

### Added

- report: the timeline table gives the step between events, and a new table
  lists the 5 longest pauses in dmesg during the boot
- report: Section 5 adds dmesg lines by subsystem, journal entries by process,
  and every unit failure systemd logged in either boot
- figures: new Figure 2 draws boot activity by subsystem, one tick per dmesg
  line, aligned under the boot timeline; later figures renumber
- figures: new Figure 5 compares journal entries per process across the two
  boots; process names cannot open matplotlib math text

### Changed

- report: Coverage becomes Section 5 Logs and Actions becomes Section 6; the
  cover counts dmesg lines and journal entries instead
- actions: no command names an input file, so sed is no longer needed
- figures: the journal timeline draws the entries a rule explains

### Removed

- report: Section 5 Identifiers, the identifiers finding, and the redaction
  action are gone; quotes stay masked
- report: unclassified lines are no longer listed, counted, or given an
  action; Section 6.4 and its sed commands are gone

### Fixed

- figures: charts use the IBM Plex files the report text uses, even where
  another copy of the family is installed

## [7.1.0] - 2026-10-10

### Added

- rules: an abnormal previous reset (thermal trip, watchdog, sync flood) is a
  MED finding; a reboot or power-off stays boilerplate
- rules: kernel splats add the new WARN format, UBSAN, hung tasks, lockups,
  RCU stalls, and unhandled IRQs, not user GP faults or traces
- rules: taint at module load, XFS corruption, NVMe I/O timeouts, and cgroup
  OOM kills are recognized

### Changed

- report: the verdict quotes where a ry-verify run stopped and names a profile
  run on other hardware or a log from another machine
- report: key facts give ry-verify's profile, mode, and result once, cite its
  preamble records by VJ number, and date the journal span
- report: the register drops the Area column, and Cur. and Prev. when no
  finding has journal entries; IDs follow severity, then the first line
- report: ry-verify failures sit under a heading row per section that a new
  page repeats; the parser cross-checks move to Appendix B.2
- report: records before a phase's first section are named so, and the
  headings show ERR records as ERR, counted as FAIL
- report: Appendix A gives a wrapped line's range; the cover names
  placeholders
- report: the unit-failure row counts both boots, the tile the current one,
  and each names the findings that cover them
- actions: kernel errors use journalctl -p warning -o short-monotonic, with -b
  -1 for previous-boot evidence; a reset has its own action
- actions: the ry-verify action quotes its suggested fixes, or where it
  stopped, in wrapped comments, and counts findings and sections apart
- actions: the unit action names the failed unit and its boot; the ry-verify
  test sets the hardware-mismatch warning aside
- actions: unit actions start with systemctl --failed; a path in any home
  directory reads ~/
- figures: ry-verify panels share one scale and stack statuses in the order
  their labels name them; zero segments and phase banners go
- figures: the journal timeline dates any span in ISO form; one entry gets a
  minute either side; captions name only what is drawn
- layout: a section or appendix, Section 7 included, starts on the current
  page when 160 pt remain, so fewer pages end half empty
- cli: an unreadable font is a preflight failure (exit 3); fonts are also
  searched in $XDG_DATA_HOME/fonts

### Fixed

- report: ry-verify totals name the preamble WARN records they omit; an
  interrupted run reads "interrupted, exit 130" with complete totals
- report: a journal the parser cannot read is named so, not empty, on the
  cover, in the key facts, and in the health table
- report: a quote from wrapped inxi output cites the line it shows
- report: a mitigation that leaves a part vulnerable (spectre_v2 BHI) counts
  as partly vulnerable and is named
- report: input file names, inxi values, and ry-verify header fields print as
  written; their markup characters cannot break a build
- boot: the root mount ignores mounts after switch-root and of other UUIDs; a
  ring buffer that lost the boot yields no milestones
- layout: monospace text keeps its spacing; long paths wrap after a slash
- rules: the kernel error classes read dmesg only, so a program that logs
  "Oops" to the journal is not taken for the kernel
- rules: failed amdgpu firmware is no boilerplate
- rules: a redacted unit name is INFO only for D-Bus activation; the
  unit-failed rule reads systemd's own lines only
- rules: a mitigation that a FAIL or WARN record contradicts leaves the
  finding as it was; the note cites the last OK record
- rules: a ry-verify log naming another CPU vendor than the bug report lowers
  no finding; its hardware-mismatch warning is no finding
- analysis: the kernel-start estimate skips messages printed twice; failure
  keywords add inflected forms and skip boilerplate lines
- ry-verify: the phase banners (INFO: Static verification, ...) are no longer
  counted as notes or results
- parsing: VJ numbers are lines of the ry-verify log, blank lines counted; the
  log is read once; deep nesting is a wrong-format input
- parsing: inxi in IRC form keeps a wrapped value's leading digits; a line
  below an unread journal line no longer joins an earlier entry
- parsing: without a capture time, journal years follow the ry-verify start;
  February 29 in a common year takes the year before
- parsing: the date line accepts ChST and offsets with a colon; the package
  count reads repository/package lines only
- privacy: a root hub's PCI address and the nil UUID are not identifiers
- privacy: the email pattern stays fast on long runs of word characters
- cli: SIGTERM and SIGHUP exit 130 and clean up as Ctrl-C does; a closed
  stderr no longer changes an exit code
- cli: SOURCE_DATE_EPOCH is set for one build only; a numeric zone on the date
  line dates the PDF; figure warnings go to the verbose log
- cli: startup skips the slow xml.sax import, so Ctrl-C at launch exits
  without a traceback

### Security

- privacy: the machine ID, Bluetooth addresses after dev_, and identifiers
  touching an escape sequence are found and masked
- privacy: a serial with spaces is masked whole; IPv4 may end a sentence

## [7.0.0] - 2026-10-07

### Added

- report: a boot and capture timeline table, a journal timeline figure, and an
  error-class health row and cover tile, oops to core dump
- report: the register links each finding to its card or ry-verify rows, and
  the actions table links each action to its command block
- actions: core dumps get coredumpctl commands; an OOM kill joins the kernel
  errors to investigate
- parsing: the capture time reads in every English locale glibc ships, en_GB
  included, and with numeric zone names such as +04
- parsing: firmware and NVMe data written are read in inxi 3.3's layout
  (Firmware: UEFI vendor:, written-units:) as well as the older one

### Changed

- report: restructured as Summary, System health, Findings, ry-verify,
  Identifiers, Coverage, and Actions, with appendices A (inxi) and B
- report: cards only for bug-report findings that call for action; INFO
  findings share one table; ry-verify detail appears once, in Section 4
- report: the contents page holds the reading guide and severity levels
- report: the cover tiles show the system alone; ry-verify stays in the
  verdict and the count strip
- figures: the boot timeline ends at the first 30 s pause after the last
  milestone, so later lines cannot squeeze the boot; the caption counts them
- layout: a heading or lead paragraph stays with the figure, card, or command
  block below it; section headings get room above their rule
- parsing: the kernel release falls back to the header's uname line when the
  inxi block is missing
- cli: --check also runs the parser cross-checks and names any that differ

### Removed

- report: the "print edition" label is gone from the cover and the metadata

### Fixed

- actions: file and unit names are quoted for fish, not POSIX sh; a failed
  unit is looked up in its boot and manager, with -b -1 or --user-unit
- figures: row-scaled charts stop growing at 8 in
- layout: a table split twice keeps two rows on each side (ReportLab 5 shifts
  the hold once per command list); a short table moves whole
- rules: the x86 PCI host-bridge notice is boilerplate, not an unclassified
  "report a bug" line
- ry-verify: OK, FAIL, WARN, and GEN_FAIL totals come from the footer, else
  the combined record, the phase records, or the result records themselves
- ry-verify: a log without a footer reads "no footer" in the verdict, the key
  facts, and the health table instead of exit "?" with zero counts
- parsing: inxi output in IRC form (no terminal on stdin) reads like terminal
  output; a wrapped inxi line joins even after a trailing key
- parsing: lines are numbered at newlines only, as rg -n numbers them; a form
  feed or U+2028 inside a line no longer shifts later numbers
- parsing: a ry-verify footer count that is not a whole number is a
  wrong-format input (exit 1) instead of a Python traceback
- quotes: C1 controls and the Unicode line separators show as U+FFFD; a
  clipped mitigation note keeps the path it cites
- cli: Ctrl-C during startup exits 130 without a traceback
- cli: SOURCE_DATE_EPOCH past 9999-12-31 is a usage error; importing the
  script leaves the caller's Ctrl-C handling alone
- cli: a second build in the same process starts from a clean state

### Security

- report: inxi facts, the date line, and ry-verify header fields are sanitized
  like quotes, so no escape sequence reaches the PDF or stderr
- privacy: every field of every ry-verify record is scanned, so the home
  directory in the header's argv is counted and masked

## [6.1.0] - 2026-10-07

### Added

- rules: kernel taint in its bracketed [W]=WARN form; "NIC Link is Down";
  amdgpu notices without a PCI address
- parsing: journal lines the parser cannot read are counted and reported by
  --check, --verbose, and the cross-checks table

### Changed

- actions: ry-verify commands name ~/ry-install/ry-verify.fish

### Fixed

- figures: the boot timeline keeps its scale when ry-verify or the capture ran
  after 600 s; such captures are named in the caption
- rules: the mitigation note needs the upper-case acronym; lines that merely
  contain "its" or "tsa" are left to the other rules
- analysis: CPU vulnerabilities read from inxi's CPU block, one count per Type
  row; identifier lines counted once per line, not once per class
- quotes: ANSI escapes are removed and control characters show as U+FFFD;
  report markup in quoted text is inert, so no log line can break a build
- cli: a failed --check is reported as a check failure; startup no longer
  needs a resolvable home directory

## [6.0.0] - 2026-10-04

### Added

- parsing: cachyos-bugreport.sh sections and ry-verify JSONL phases; ERR
  records count as FAIL; totals are reconciled with the result records
- parsing: UTF-8 with or without a byte order mark; blank JSONL lines are
  skipped; journal entries from before New Year take the previous year
- privacy: identifiers counted per class and masked in every quote; version
  strings are not IPv4 addresses; quotes stop at 400 characters
- cli: --bugreport and --verify are required

### Changed

- actions: fish commands with file and unit names quoted; a long command
  shrinks to fit on one line
- figures: all 7 drawn from the inputs; the boot timeline marks the ry-verify
  run and the capture
- layout: long tables split across pages under a repeated header, never fewer
  than two rows on a side; a title or heading never ends a page alone
- analysis: findings, health, identifiers, coverage, and actions come from the
  inputs on each run; rules carry patterns and meanings, never results
- cli: --check parses both inputs; the default output is named by the capture
  date

### Removed

- figures: assets/ and its images removed
- cli: --assets is gone

### Fixed

- cli: an output directory that is missing or read-only fails the build before
  the layout runs; Ctrl-C leaves no temporary file behind

## [5.0.0] - 2026-10-04

### Added

- figures: 2, 5, 6, 7, and 10 added
- checks: content cross-checks and table geometry run before layout; an
  unsettled layout or an unresolved page reference fails the build
- cli: --out, --fonts, --assets, --check, and --verbose; exits 0-3 and 130;
  --help and --version work without the dependencies

### Changed

- figures: 1, 4, and 8 redrawn as vector; all grayscale for black-and-white
  printing
- layout: rewrite on IBM Plex: cover dashboard, contents, finding cards,
  running headers, and page references settled in a second pass
- text: revision 32; wording edited, values and evidence unchanged
- build: replaces build_report.py 4.4.1, which built revision 28; output is
  byte-reproducible, dated by SOURCE_DATE_EPOCH or the issue date

[7.42.0]: https://github.com/ryanmusante/gtr9-postboot-log-analysis/compare/dd5c5227ce2dd26ab488ed01b54876d35ebc63db...HEAD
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
