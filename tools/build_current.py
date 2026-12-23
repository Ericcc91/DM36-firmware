#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 lyra XE1POC
"""Build the XE1POC firmware from pinned RadioFoundry sources and local patches.

    python3 tools/build_current.py [--board dm32|dm36] [--tree DIRECTORY] [--cross PREFIX] [--jobs N]

The full image is TREE/build/BOARD/rfoundry_BOARD.bin. It contains no stock AMBE codec.
"""
import argparse
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import shlex

ROOT = Path(__file__).resolve().parents[1]
PIN = 'e89121e97a314f0ddd0475f848713ba10710d7db'
UPSTREAM = 'https://github.com/RadioFoundry/RadioFoundry.git'
PATCH_DIR = ROOT / 'integration/current'
DM36_PATCH = ROOT / 'integration/dm36/bringup.patch'
VARIANT_DIR = ROOT / 'integration/variants'
RELEASE_VARIANTS = ('full', 'multimode', 'dmr-fm')
OPTIONAL_MODULES = {
	'aprs': 'APRS', 'dstar': 'DSTAR', 'm17': 'M17', 'mdc1200': 'MDC1200',
	'nxdn': 'NXDN', 'p25': 'P25', 'rssi-graph': 'RSSI_GRAPH', 'ysf': 'YSF',
	'monitor-scan': 'MONITOR_SCAN', 'cw': 'CW',
}
EXPERIMENTAL_MODULES = {'monitor-scan': 'MONITOR_SCAN', 'cw': 'CW', 'satellite': 'SATELLITE_TLE'}
DEFAULT_RECEIVE_TOOLS = frozenset(('monitor-scan', 'cw'))
PATCHES = (
	'base.patch', 'channel-aes-ysf.patch', 'vfo-rx-bands.patch', 'ysf-tx-pcm.patch',
	'ysf-vfo-identity.patch',
	'vfo-digital.patch',
	'dmr-motorola-privacy.patch',
	'digital-repeater-interop.patch',
	'ysf-dn-narrow.patch',
	'ysf-group-dest.patch',
	'ysf-callsign-fich.patch',
	'fast-scan.patch',
	'unified-tx-splash.patch',
	'radiofoundry-660-audio-fifo.patch',
	# MDC-1200 ID on FM channels (the firmware, then the web editor); off unless CONFIG_MDC1200=y
	'mdc1200-ptt-id.patch',
	'mdc1200-decode.patch',
	'mdc1200-editor.patch',
	# Per-channel FM squelch, including an explicit always-open level 0
	'channel-squelch.patch',
	# Bulk Edit RX Only: apply to every selected row and close without a false Boolean error
	'rxonly-bulk-edit.patch',
	# Bulk Edit: keep Field and Value in labelled form rows, not underneath their selectors
	'bulk-edit-dialog.patch',
	# Quick menu: NAC/RAN/DG-ID and talk group/destination selectors on P25, NXDN and YSF channels
	'quick-digital-selectors.patch',
	# Host tests: the VFO AES flows need CONFIG_AIR_AES (the NoColor build has no air modes)
	'nocolor-aes-flows.patch',
	# DMR: channel-local recent activity, TX hang time, and correct burst-F PI for ARC4/AES late entry
	'dmr-activity-hang-late-entry.patch',
	# Tools: independent, persistent zone-scan dwell; FM 50 ms, digital at least 75 ms
	'zone-scan-speed.patch',
	# DMR scan: discard an unsynchronized carrier after 450 ms; valid sync keeps full late-entry time
	'dmr-scan-probe-speed.patch',
	# Air band AM: use stock's AM audio gain instead of FM's word, and restore FM on exit
	'am-airband-af-gain.patch',
	# P25: alternate the IMBE frame-sync bit through LDU1/LDU2, before FEC and AES
	'p25-imbe-sync.patch',
	# Zone scan: empty digital channels advance after 50 ms; signal probes stay unchanged
	'zone-digital-scan-50ms.patch',
	# Zone scan: 25 ms settle and empty-channel dwell; VFO and dual watch keep their timing
	'zone-scan-25ms.patch',
	# P25/YSF VW: calibrate the software IMBE microphone input to the reference encoder's level
	'p25-tx-voice-level.patch',
	# RadioFoundry #856: dual-watch DMR row fits the full color code beside the PTT pill
	'radiofoundry-856-dual-watch.patch',
	# NXDN dual watch: retain independent digital-monitor latches across same-mode retunes
	'nxdn-dual-monitor.patch',
	# YSF: receive the call's actual AMBE/IMBE mode and restore the configured TX voice path
	'ysf-cross-dt-rx.patch',
	# NXDN96: admit trunked RTCH voice; keep DMon on the selected channel and report its real state
	'nxdn-trunked-dmon.patch',
	# FD6818: clear the FM receive sub-audio on entering DMR; a toned FM channel left it keyed on every digital TX
	'digital-tx-subaudio-off.patch',
	# Codec 2 (LGPL-2.1, 3200 bit/s files only) and M17 stream voice as a per-channel mode; --no-m17 leaves it out
	'codec2-vendor.patch',
	'm17-mode.patch',
	# M17 TX: integer Codec 2 3200 analysis; reference floating-point RX and the 15 ms guard stay in place
	'm17-fixed-tx.patch',
	# DM-32UV: experimental FM RX through 1120 MHz, nine-digit GHz VFO entry, always RX-only
	'dm32-rx-1120.patch',
	# DM-32UV: optional extended RX in Tools, off until the owner enables it and persistent across restarts
	'dm32-rx-tools.patch',
	# CPS CSV: keep conventional NXDN channels as NXDN (rate, RAN and squelch), not FM
	'nxdn-csv-mode.patch',
	# P25 TX (and YSF VW, same voice path): 4:1 soft limiter above a 3/4-scale knee instead of hard clipping
	'p25-tx-limiter.patch',
	# User guide: the ninth VFO digit for GHz RX, and the Tools > RX past bands gate that refuses it while Off
	'vfo-ghz-entry-doc.patch',
	# RX past bands: every mode there (VFO and channels), and GHz channel records with a 0xA/0xB marker nibble
	'rx-ext-ghz-channels.patch',
	# NXDN48/NXDN96 Type-C trunking: follow voice grants, register and request calls on TX-enabled channels
	'nxdn-trunking.patch',
	# The APRS preset uses a new ID so saved Custom settings remain compatible.
	'aprs-brazil.patch',
	# Preserve Fusion channel settings in CSV and use the same deviation rule as the radio.
	'ysf-csv-mode.patch',
	'ysf-cps-deviation.patch',
	'ysf-csv-interop.patch',
	# Restore the selected channel's digital monitor before starting its modem.
	'dual-vfo-monitor.patch',
	'dual-air-monitor.patch',
	'dual-watch-dwell.patch',
	'battery-voltage.patch',
	'scan-carrier-and-persistence.patch',
	'broadcast-fm-scan.patch',
	'gps-position-format.patch',
	'dual-dmr-idle-activity.patch',
	'voice-privacy-indicators.patch',
	'large-channel-name.patch',
	'nxdn-800-diagnostics.patch',
	'issue76-dual-digital-busy.patch',
	'issue63-zone-dwell-observability.patch',
	'issue66-nxdn-dual-monitor-tests.patch',
	'issue26-gps-motion-freshness.patch',
	'issue75-aprs-brazil-menu.patch',
	'issue69-preserve-fusion-mode.patch',
	'issue51-voice-privacy-lock.patch',
	'issue54-ui-settings.patch',
	'issue54-startup-image.patch',
	'issue32-spanish-name-option.patch',
	'issue24-broadcast-fm-vfo.patch',
	'issue53-aes-bulk.patch',
	'issue61-p25-talkgroup.patch',
	'issue33-dmr-dial.patch',
	'issue50-tone-search.patch',
	'issue53-home-display.patch',
	'issue47-dmr-aes128.patch',
	'issue53-lrrp-position.patch',
	'issue61-p25-des.patch',
	'issue53-flasher-startup.patch',
	'issue41-nxdn-scrambler.patch',
	'issue61-des-combined-dropdown.patch',
	'issue53-clear-voice.patch',
	'issue53-zh-glyphs.patch',
	'issue76-dual-preserve-decoded-voice.patch',
	'issue29-p25-rx-wrap.patch',
	'remaining-user-features.patch',
	'dm32-ram-defaults.patch',
	'tier3-codeplug-rx.patch',
	'optional-access-pins.patch',
	# DM-32UV issue regressions: keep scan scheduling responsive and refresh FM, GPS and YSF receive state.
	'issue85-scan-watchdog.patch',
	'issue82-fm-squelch.patch',
	'issue81-gps-session.patch',
	'issue79-ysf-caller.patch',
	'issue80-display-cps.patch',
	'low-band-nfm.patch',
	'air-fm-capture-handoff.patch',
	'hrc7000-air-copy-recovery.patch',
	'dm32-tools-menu.patch',
	'issue79-ysf-channel-deviation.patch',
	'dm32-vfo-broadcast.patch',
	'ysf-caller-crc.patch',
)


def run(*args, cwd=None):
	command = [str(a) for a in args]
	if args[:2] == ('git', 'apply'):
		# The build tree is checked out with LF. Some overlay patches have CRLF in the repository.
		patch = Path(args[-1]).read_bytes().replace(b'\r\n', b'\n')
		subprocess.run([*command[:-1], '-'], input=patch, cwd=cwd, check=True)
	else:
		subprocess.run(command, cwd=cwd, check=True)


def out(*args, cwd=None):
	return subprocess.check_output([str(a) for a in args], cwd=cwd, text=True).strip()


def prepare(tree, dstar=False, board='dm32', data_rx=False):
	if not (tree / '.git').exists():
		tree.mkdir(parents=True, exist_ok=True)
		if any(tree.iterdir()):
			raise SystemExit(f'{tree} is not empty: choose a separate build tree')
		run('git', 'init', '-q', tree)
		run('git', 'config', 'core.autocrlf', 'false', cwd=tree)
		run('git', 'remote', 'add', 'origin', UPSTREAM, cwd=tree)
		run('git', 'fetch', '-q', '--depth=1', 'origin', PIN, cwd=tree)
		run('git', 'checkout', '-q', '--detach', PIN, cwd=tree)
	# Always from the pin: a tree left by an earlier build is reset, so the image is the patch's and nothing else
	if out('git', 'rev-parse', 'HEAD', cwd=tree) != PIN:
		raise SystemExit('%s is not at %s: remove it and build again' % (tree, PIN))
	run('git', 'reset', '-q', '--hard', PIN, cwd=tree)
	run('git', 'clean', '-q', '-fdx', '-e', 'build/', cwd=tree)
	for patch in PATCHES:
		run('git', 'apply', '--binary', PATCH_DIR / patch, cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-mode.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-channels.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-hotspot-routing.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-channel-editor.patch', cwd=tree)
		shutil.copytree(ROOT / 'src/dstar', tree / 'core/dstar')
	# This patch introduces the shared per-profile fit threshold consumed by
	# M17 and P25. It adds no D-STAR sources or enabled modes to lean builds.
	run('git', 'apply', '--binary', PATCH_DIR / 'dstar-gmsk-rx.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'rssi-graph.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'scan-delay-monitor-fields.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dmr-roger.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'scan-monitor-roger-tests.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-preset-stacks.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'mbe-q15-speed.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-voice-deadline.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'vfo-ysf-label.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'vfo-ysf-voice.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'vfo-ysf-quick-data-type.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'vfo-scan-limits-and-digital-sweep.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dmr-fast-empty-scan.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'low-band-fm-bandwidth.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-quick-width.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-bench-tx-1p25m.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'vfo-am-rx.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-auto-vfo-deviation.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-satcom-rx-memories.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'release-decode-captures.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'release-mmdvm-captures.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'release-decode-dstar.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'issue108-dstar-mic-gain.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue105-channel-tx-contact.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'fm-mdc-roger.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'signaling-tones.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue117-tx-mic-gain.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-color-startup-image.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'issue117-dstar-mic-gain-tests-docs.patch', cwd=tree)
	for name in RELEASE_VARIANTS[1:]:
		shutil.copyfile(VARIANT_DIR / (name + '.mk'), tree / 'config/variants' / (name + '.mk'))
	run('git', 'apply', '--binary', PATCH_DIR / 'issue120-module-config.patch', cwd=tree)
	for header in ('monitor_cw.h', 'monitor_session.h'):
		shutil.copyfile(ROOT / 'experimental/monitor-cw' / header, tree / 'core/radio' / header)
	for patch in ('monitor-scan-runtime.patch', 'issue120-cw-envelope.patch', 'issue120-monitor-cw-ui.patch',
	              'monitor-scan-air-validation.patch'):
		run('git', 'apply', '--binary', PATCH_DIR / patch, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-kiss-tnc-afsk.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'nxdn-scan-call-replay.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue121-aprs-dual-watch.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue119-tier3-rx.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dmr-tms-text-prefix.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue118-m17-voice-deadline.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue117-mic-gain-range.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'issue117-dstar-gain-range-test.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-fm-rx-squelch.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue130-scan-digital-monitor.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'issue133-dstar-pcm-preamp.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'nearby-repeaters-aprs-frame.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'aprs-scope-waterfall.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'gps-list-mixed-rx.patch', cwd=tree)
	shutil.copyfile(ROOT / 'experimental/sonde/imet.h', tree / 'core/aprs/imet.h')
	if data_rx:
		shutil.copyfile(ROOT / 'experimental/data-rx/data_rx.h', tree / 'core/radio/data_rx.h')
	run('git', 'apply', '--binary', PATCH_DIR / 'imet-sonde-rx.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue127-131-139-dmr.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue125-pin-migration.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'zone-priority-caller-display.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'scan-channel-number.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ui-zone-scratch.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-tx-destination.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dmr-rx-id48.patch', cwd=tree)
	run('python3', ROOT / 'tools/adapt_portrait_ui.py', tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue-fixes-nov29.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C2', PATCH_DIR / 'satellite-tracking.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'monitor-dmr-control.patch', cwd=tree)
	# P25/NXDN: contact names for the called group; a late-entered trunked call keeps its grant's group; an NXDN
	# channel with no contact calls all (#155, #156)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue155-156-air-talk-names.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue159-radio-regressions.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'issue159-dstar-integration-tests.patch', cwd=tree)
	# Digital RX level "Auto": a gain for quiet decoded voice (DMR, NXDN, YSF, P25, M17, D-STAR)
	run('git', 'apply', '--binary', PATCH_DIR / 'digital-rx-auto-level.patch', cwd=tree)
	run('python3', tree / 'tools/i18n.py', '--sync', cwd=tree)
	run('git', 'apply', '--binary', '--unidiff-zero', PATCH_DIR / 'issue159-chinese-translations.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-wiresx.patch', cwd=tree)
	run('python3', tree / 'tools/i18n.py', '--sync', cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / 'dmr-crc-diagnostics.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / 'm17-fixed-rx.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'nxdn48-hotspot-interop.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue155-nxdn-rx-list.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'fm-mdc-ptt-default.patch', cwd=tree)
	# Dual watch: the selected VFO keeps its manual AM RX in the UI while the receiver is on the other channel (#166)
	run('git', 'apply', '--binary', PATCH_DIR / 'issue166-dual-watch-vfo-am.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'vox-talkaround-nxdn-ran-only.patch', cwd=tree)
	# Keep live caller and destination names visible in monitored and Large Text Home layouts (#174).
	run('git', 'apply', '--binary', PATCH_DIR / 'issue174-home-caller.patch', cwd=tree)
	# Show M17 RX metadata, preserve scan stops, and expose D-STAR DV slow-data settings.
	run('git', 'apply', '--binary', PATCH_DIR / 'issue187-m17-rx-metadata.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'scan-dstar-am-ui.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-slow-data-tests.patch', cwd=tree)
	run('python3', tree / 'tools/i18n.py', '--sync', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'scan-dstar-translations.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'monitor-dmr-voice-without-lc.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'p25-trunk-rx-groups.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'm17-hotspot-voice.patch', cwd=tree)
	# Retain received D-STAR text/positions and expose monitor toggle / scan skip on short or held keys.
	run('git', 'apply', '--binary', PATCH_DIR / 'dstar-rx-side-keys.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-rx-integration-tests.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'remove-diagnostic-logging.patch', cwd=tree)
	# Optional, persistent Classic visual style; no factory assets or codec material.
	run('git', 'apply', '--binary', PATCH_DIR / 'classic-ui.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C2', PATCH_DIR / 'classic-ui-multimode-followup.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / 'tools-visible-shortcuts.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / 'dec02-radio-cps.patch', cwd=tree)
	# M17 RX: the high-fidelity integer Codec 2 3200 decoder (CONFIG_M17_HIFI_DEC, on with M17), not the fixed-point
	# spectral synthesis: 18 dB SNR against the floating-point decoder instead of 5 to 6, full level, 19 KB more flash
	run('git', 'apply', '--binary', '-C2', PATCH_DIR / 'm17-codec2-hifi-decoder.patch', cwd=tree)
	# Debug link view section m17: the call heard, Codec 2's encode and decode times, the voice path counters
	run('git', 'apply', '--binary', PATCH_DIR / 'm17-debug-view.patch', cwd=tree)
	# MMDVM hotspot as an M17 modem (CONFIG_HOTSPOT_M17): host-coded frames on air, raw frames up, no FEC in the radio.
	# Its screen: M17, the CAN and the last call from each LSF; RX locks only on an LSF or a confirmed stream sync
	run('git', 'apply', '--binary', PATCH_DIR / 'hotspot-m17.patch', cwd=tree)
	# M17 '#' addresses: "#PARROT" is 40^9 plus base-40 of the up to 8 characters after the '#', sent and shown
	run('git', 'apply', '--binary', PATCH_DIR / 'm17-hash-address.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-dtmf-gnss-home-frequency.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'dm32-gps-bds-default.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C0', PATCH_DIR / 'ysf-hotspot-profile.patch', cwd=tree)
	run('python3', tree / 'tools/i18n.py', '--sync', cwd=tree)
	if board == 'dm36':
		run('git', 'apply', '--binary', '-C2', DM36_PATCH, cwd=tree)
		# Verified NRFB.01.015 program-flash codec, alongside the original .020 profile.
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/stock-015.patch', cwd=tree)
		# .026 tables are relocated into the same reserved window using the flasher's checked map.
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/stock-026.patch', cwd=tree)
		# Includes Spencer Fowler N4NQV's RadioFoundry 108d464b fix for fast simplex replies.
		run('git', 'apply', '--binary', '-C1', ROOT / 'integration/dm36/receiver-controls.patch', cwd=tree)
	# Shared appearance and microphone controls, after the board's wiring and calibration overlays.
	run('git', 'apply', '--binary', PATCH_DIR / 'black-orange-theme.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-tx-eq.patch', cwd=tree)
	if board == 'dm36':
		run('git', 'apply', '--binary', '-C0', ROOT / 'integration/dm36/receive-audio-and-lock.patch', cwd=tree)
	# Tier III: the engine owns the grant's slot, base-station timing, and effective system ID.
	run('git', 'apply', '--binary', PATCH_DIR / 'tier3-grant-parameters.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'tier3-access-alignment.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'tier3-send-completion.patch', cwd=tree)
	# Sweep every enabled receive band while retaining the selected raster and analog receive routes.
	run('git', 'apply', '--binary', PATCH_DIR / 'scanner-all-rx-bands.patch', cwd=tree)
	if board == 'dm36':
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/monitor-scan-pll.patch', cwd=tree)
	if board == 'dm36':
		# UART3 Bluetooth data transport; explicit runtime selection, cable at every boot.
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/bluetooth-data.patch', cwd=tree)
		# Frequency discovery and Morse are available in standard builds; explicit overrides remain supported.
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/frequency-morse-defaults.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'frequency-scan-morse-ui.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'signal-tools-docs.patch', cwd=tree)
	# Receive Morse tones on FM even when APRS is omitted, with PCM discontinuity reporting.
	platform_patch = 'morse-fm-rx-platform.patch' if board == 'dm36' else 'morse-fm-rx-platform-dm32.patch'
	run('git', 'apply', '--binary', PATCH_DIR / platform_patch, cwd=tree)
	for patch in ('morse-audio-dsp.patch', 'morse-audio-receive.patch', 'morse-rx-source-ui.patch',
	              'morse-request-test.patch'):
		run('git', 'apply', '--binary', PATCH_DIR / patch, cwd=tree)
	if board == 'dm36':
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/receiver-speaker-volume.patch', cwd=tree)
	run('python3', tree / 'tools/i18n.py', '--sync', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-station-info.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / 'auto-digital.patch', cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / ('auto-digital-dstar.patch' if dstar else 'auto-digital-nodstar.patch'), cwd=tree)
	run('git', 'apply', '--binary', '-C1', PATCH_DIR / 'auto-mappings.patch', cwd=tree)
	if board == 'dm36':
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/low-band-fm.patch', cwd=tree)
		run('git', 'apply', '--binary', ROOT / 'integration/dm36/quiet-receive.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-hotspot-rx-padding.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-tx-gmsk.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'talkaround-key-vfo-home.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'battery-poll.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'p25-trunk-display.patch', cwd=tree)
	if dstar:
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-shared-interop.patch', cwd=tree)
		# Jeff Gustafson's D-STAR TX audio update, jeffgus/DM32-nxdn-p25 b50da3a8.
		run('git', 'apply', '--binary', PATCH_DIR / 'dstar-voice-tone.patch', cwd=tree)
	run('git', 'submodule', 'update', '--init', '--depth=1', 'third_party/FreeRTOS-Kernel', cwd=tree)


def check_monitor_cw():
	"""Run portable RX scan and Morse tests using a native compiler, not C-SKY."""
	root = ROOT / 'experimental/monitor-cw'
	with tempfile.TemporaryDirectory(prefix='dm32-monitor-cw-') as tmp:
		binary = Path(tmp) / 'monitor-cw-test'
		run(*shlex.split(os.environ.get('HOSTCC', 'cc')), '-std=c11',
		    '-Wall', '-Wextra', '-Werror', '-pedantic', '-Os',
		    root / 'test.c', '-o', binary)
		run(binary)
	with tempfile.TemporaryDirectory(prefix='dm32-imet-') as tmp:
		binary = Path(tmp) / 'imet-test'
		run(*shlex.split(os.environ.get('HOSTCC', 'cc')), '-std=c11',
		    '-Wall', '-Wextra', '-Werror', '-pedantic', '-Os',
		    ROOT / 'experimental/sonde/test_imet.c', '-lm', '-o', binary)
		run(binary)
	with tempfile.TemporaryDirectory(prefix='dm-data-rx-') as tmp:
		binary = Path(tmp) / 'data-rx-test'
		run(*shlex.split(os.environ.get('HOSTCC', 'cc')), '-std=c11',
		    '-Wall', '-Wextra', '-Werror', '-pedantic', '-Os',
		    ROOT / 'experimental/data-rx/test_data_rx.c', '-lm', '-o', binary)
		run(binary)


def main():
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument('--board', choices=('dm32', 'dm36'), default='dm32', help='target radio')
	ap.add_argument('--tree', type=Path,
	                help='dedicated source tree, default build/current (DM32) or build/dm36 (DM36)')
	ap.add_argument('--cross', default=os.environ.get('CROSS', str(ROOT / 'toolchain/bin/csky-elf-')))
	ap.add_argument('--jobs', type=int, default=min(os.cpu_count() or 2, 8))
	ap.add_argument('--variant', choices=RELEASE_VARIANTS, default='full', help='firmware preset')
	ap.add_argument('--without', action='append', choices=OPTIONAL_MODULES, default=[], metavar='MODULE',
	                help='omit a module (repeatable): ' + ', '.join(OPTIONAL_MODULES))
	ap.add_argument('--with', dest='with_modules', action='append', choices=EXPERIMENTAL_MODULES, default=[],
	                metavar='MODULE',
	                help='include a module (repeatable; monitor-scan and cw are standard): ' + ', '.join(EXPERIMENTAL_MODULES))
	ap.add_argument('--dstar', action=argparse.BooleanOptionalAction, default=True,
	                help='build experimental D-STAR DV for the VFO and stored channels (RF unverified)')
	ap.add_argument('--no-m17', action='store_true', help='build with CONFIG_M17=n (M17 voice; Codec 2 real time on the MCU unverified)')
	ap.add_argument('--no-mdc1200', action='store_true', help='build with CONFIG_MDC1200=n (MDC-1200 ID on FM channels)')
	ap.add_argument('--weak-uhf-rx', action=argparse.BooleanOptionalAction, default=True,
	                help='experimental DM36 adaptive receive gain on 600-900 MHz (default on)')
	ap.add_argument('--p25-phase2', action='store_true',
	                help='enable experimental P25 Phase 2 trunked voice')
	ap.add_argument('--p25-phase2-calibration', type=Path, metavar='FILE',
	                help='measured per-board RF profiles for Phase 2 transmit')
	extended = ap.add_mutually_exclusive_group()
	extended.add_argument('--extended-tx', action='store_true',
	                      help='experimental multimode RX/TX, 200-350 MHz, in a separate build directory')
	extended.add_argument('--extended-fm', action='store_true',
	                help='experimental manual narrow FM, 200-350 MHz, in a separate build directory')
	ap.add_argument('--bench-tx-1p25m', action='store_true',
	                help='write the 220–230 MHz bench build with a separate name and output directory')
	ap.add_argument('--monitor-cw-tests-only', action='store_true',
	                help='run native Monitor Scan/CW regression tests without fetching or building firmware')
	args = ap.parse_args()
	if (args.extended_fm or args.extended_tx) and args.board != 'dm36':
		ap.error('extended TX profiles require --board dm36')
	if args.p25_phase2_calibration and not args.p25_phase2:
		ap.error('--p25-phase2-calibration requires --p25-phase2')
	if args.p25_phase2 and 'p25' in args.without:
		ap.error('--p25-phase2 requires P25')
	if args.bench_tx_1p25m and args.board != 'dm32':
		ap.error('--bench-tx-1p25m requires --board dm32')
	conflicting = set(args.with_modules) & set(args.without)
	if conflicting:
		ap.error('choose either --with or --without for: ' + ', '.join(sorted(conflicting)))
	check_monitor_cw()
	if args.monitor_cw_tests_only:
		return
	default_tree = 'current' if args.board == 'dm32' else args.board
	if args.p25_phase2:
		default_tree += '-p25-phase2'
	tree = (args.tree or ROOT / 'build' / default_tree).resolve()
	disabled = set(args.without)
	if not args.dstar or args.variant != 'full' or 'p25' in disabled:
		disabled.add('dstar')
	if 'satellite' in args.with_modules:
		disabled.update(('dstar', 'm17'))
	if args.no_m17 or args.variant != 'full' or {'p25', 'nxdn', 'ysf'} <= disabled:
		disabled.add('m17')
	if args.p25_phase2 and args.board == 'dm36':
		disabled.add('m17')  # The Phase 2 buffers and M17 together exceed this board's RAM.
	if args.no_mdc1200 or 'aprs' in disabled:
		disabled.add('mdc1200')
	dstar = 'dstar' not in disabled
	prepare(tree, dstar, args.board, data_rx=args.p25_phase2 and args.board == 'dm36')
	if args.p25_phase2:
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-phase2.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-phase2-rx-acquisition.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-phase2-follow-clock.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-phase2-sync-fade.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-phase2-display-test.patch', cwd=tree)
		if args.p25_phase2_calibration:
			from p25_phase2_profiles import write_profiles
			try:
				write_profiles(tree, args.board, args.p25_phase2_calibration)
			except (KeyError, OSError, TypeError, ValueError) as error:
				ap.error(str(error))
	if args.board == 'dm36' and args.weak_uhf_rx:
		run('git', 'apply', '--binary', PATCH_DIR / 'weak-uhf-rx.patch', cwd=tree)
	for patch in ('ui-bubble-palettes.patch', 'startup-cat.patch'):
		run('git', 'apply', '--binary', PATCH_DIR / patch, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'tier3-control-replies.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'night-shift-green.patch', cwd=tree)
	for patch in ('ui-bubble-channels.patch', 'ui-bubble-light-pink.patch'):
		run('git', 'apply', '--binary', PATCH_DIR / patch, cwd=tree)
	# WIRES-X acquisition and reply handling on YSF channels and the VFO
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-wiresx-reply.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-wiresx-soft-rx.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'update-cat.patch', cwd=tree)
	if args.p25_phase2:
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-sync-entry.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'm17-rx-recovery.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'p25-simulcast.patch', cwd=tree)
	if args.board == 'dm36' and args.p25_phase2:
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-phase2-rx-tracking.patch', cwd=tree)
	if args.board == 'dm36':
		run('git', 'apply', '--binary', PATCH_DIR / 'tier3-group-dialing-and-fm-release.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'fd6818-dcs-turnoff.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'dcs-qualified-release.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'p25-adp.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'capacity-plus.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'rx-scan-squelch.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'air-grid-dtmf.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'easy-controls.patch', cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'dm36-digital-voice.patch', cwd=tree)
		# The D-STAR tone menu and its translations exist only in builds with D-STAR.
		alias_ui = 'dm36-alias-ui-full.patch' if dstar else 'dm36-alias-ui-lean.patch'
		run('git', 'apply', '--binary', PATCH_DIR / alias_ui, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'my-radio-digital-identity.patch', cwd=tree)
	identity_patch = 'my-radio-digital-identity-dstar.patch' if dstar else 'my-radio-digital-identity-nodstar.patch'
	run('git', 'apply', '--binary', PATCH_DIR / identity_patch, cwd=tree)
	if args.board == 'dm36':
		order = 'dm36-nxdn-order-full.patch' if dstar else 'dm36-nxdn-order-lean.patch'
		run('git', 'apply', '--binary', PATCH_DIR / order, cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'dm36-nxdn-selector.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'wiresx-status-confirmation.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-wiresx-directory.patch', cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'ysf-wiresx-reply-diagnostics.patch', cwd=tree)
	if args.board == 'dm36':
		run('git', 'apply', '--binary', PATCH_DIR / 'dm36-ysf-budget.patch', cwd=tree)
	if args.extended_fm or args.extended_tx:
		run('git', 'apply', '--binary', PATCH_DIR / 'extended-fm.patch', cwd=tree)
	if args.extended_tx:
		run('git', 'apply', '--binary', PATCH_DIR / 'extended-tx.patch', cwd=tree)
	if args.p25_phase2 and args.board == 'dm36':
		run('git', 'apply', '--binary', PATCH_DIR / 'data-rx.patch', cwd=tree)
	# RadioWorks screen styles (Standard, Tactical, Modern + tile-grid hub); MIT, see core/ui/ui_w2_styles.c
	run('git', 'apply', '--binary', PATCH_DIR / 'w2-screen-styles.patch', cwd=tree)
	run('python3', PATCH_DIR / 'w2-screen-styles-settings.py', tree, cwd=tree)
	if args.board == 'dm36':
		# Settings > Bluetooth: Host port, status and the accessory button monitor (the module's +PTTKEY events)
		run('python3', PATCH_DIR / 'bluetooth-menu.py', tree, cwd=tree)
		run('git', 'apply', '--binary', PATCH_DIR / 'bluetooth-menu-tests.patch', cwd=tree)
	# Settings > Bluetooth > Devices: scan, connect, disconnect and the module's last lines
	run('python3', PATCH_DIR / 'bluetooth-devices.py', tree, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'bluetooth-devices-tests.patch', cwd=tree)
	# The accessory's real button messages (+HFREQ, +ADATA frames), read as frames so a button press cannot fault the session
	run('python3', PATCH_DIR / 'bluetooth-buttons.py', tree, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'bluetooth-buttons-tests.patch', cwd=tree)
	# Assign a radio function to each speaker-mic button (B1, B2, B3, emergency; short and long)
	run('python3', PATCH_DIR / 'bluetooth-keys.py', tree, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'bluetooth-keys-tests.patch', cwd=tree)
	# Audio test screen for a speaker mic: send the module's audio commands, see its replies
	run('python3', PATCH_DIR / 'bluetooth-audio.py', tree, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'bluetooth-audio-tests.patch', cwd=tree)
	# Settings > Bluetooth > HF: the folder and monitor for investigating the hands-free link
	run('python3', PATCH_DIR / 'bluetooth-hf.py', tree, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'bluetooth-hf-tests.patch', cwd=tree)
	# Voice announcement: say the channel name (zone one) and the zone number when they change
	run('python3', PATCH_DIR / 'voice-prompts.py', tree, cwd=tree)
	run('git', 'apply', '--binary', PATCH_DIR / 'voice-prompts-tests.patch', cwd=tree)
	run('python3', tree / 'tools/i18n.py', '--sync', cwd=tree)
	# The version is this repository's commit, the time its commit time: the patched tree is never committed
	version = out('git', 'rev-parse', '--short=8', 'HEAD', cwd=ROOT)
	git_time = out('git', 'log', '-1', '--format=%ct', 'HEAD', cwd=ROOT)
	p25_phase2_options = ()
	if args.p25_phase2:
		version += '-p25p2'
		p25_phase2_options = ('CONFIG_P25=y', 'CONFIG_P25_TRUNK=y', 'CONFIG_DMR_REPLAY=n', 'CONFIG_AIR_RAW=n')
	# Reserve more main RAM for the private D-STAR build while keeping the host link and APRS enabled.
	dstar_options = ('CONFIG_NET_HTTP=n', 'CONFIG_SFR=n') if dstar or 'satellite' in args.with_modules or args.p25_phase2 else ()
	variant = ('VARIANT=' + args.variant,) if args.variant != 'full' else ()
	bench_options = ()
	if args.bench_tx_1p25m:
		variant_suffix = '' if args.variant == 'full' else '-' + args.variant
		bench_options = (f'BUILD=build/dm32{variant_suffix}-bench-1p25m',)
		version += '-bench-1p25m'
	extended_options = ()
	if args.extended_fm or args.extended_tx:
		variant_suffix = '' if args.variant == 'full' else '-' + args.variant
		profile = 'tx' if args.extended_tx else 'fm'
		extended_options = (f'BUILD=build/dm36{variant_suffix}-ext-{profile}',)
		version = version[:11] + '-x' + profile
	custom = args.without or args.with_modules or not args.dstar or args.no_m17 or args.no_mdc1200 or bench_options or args.p25_phase2
	preset = 'custom' if custom else args.variant
	options = {name: 'n' for key, name in OPTIONAL_MODULES.items() if key in disabled}
	options['M17'] = 'n' if 'm17' in disabled else 'y'
	options['MDC1200'] = 'n' if 'mdc1200' in disabled else 'y'
	options['DSTAR'] = 'y' if dstar else 'n'
	options.update({name: 'y' if key in args.with_modules or
	                (key in DEFAULT_RECEIVE_TOOLS and key not in disabled) else 'n'
	                for key, name in EXPERIMENTAL_MODULES.items()})
	run('make', '-j%d' % args.jobs, 'BOARD=' + args.board, 'CROSS=' + args.cross, 'GITVERSION=' + version,
	    'GITDIRTY=', 'RFOUNDRY_GIT_TIME=' + git_time, 'RFOUNDRY_PRESET=' + preset, *variant, *bench_options, *extended_options,
	    *(f'CONFIG_{name}={value}' for name, value in options.items()), *dstar_options, *p25_phase2_options, 'all', 'stack-check', cwd=tree)


if __name__ == '__main__':
	main()
