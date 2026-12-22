#!/usr/bin/env python3
"""Bluetooth accessory buttons: the module's real messages, found on a speaker mic.

Seen on hardware (DM36, speaker mic over AG + SPP):
  +HFREQ:1 / +HFREQ:0                the mic's PTT button, pressed / released (repeats of the same value are sent)
  +ADATA:00,7 then 7 bytes "C:FN3=P"   a programmable button (function key 3, pressed; "=R" would be released)
The module's data frame carries exactly the announced number of bytes with no line ending inside the count. The driver
used to read those bytes as an ordinary line, so a frame that was not line-shaped waited in the line buffer until the
receive timeout and faulted the session (the radio then switched the module off and the mic disconnected). Now the bytes
are counted off as a frame, whatever they are, and a frame that stalls is dropped instead of faulting the session.
Shown in Settings > Bluetooth > Last button as "PTT down", "PTT up", "FN3 down"; Button events counts presses.
Run after bt_menu.py and bt_devices.py.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')


def edit(rel, pairs):
	p = root / rel
	s = p.read_text()
	for old, new in pairs:
		if s.count(old) != 1:
			sys.exit(f'{rel}: expected one match, found {s.count(old)} for {old[:70]!r}')
		s = s.replace(old, new, 1)
	p.write_text(s)


edit('drivers/bt/atmodule/atmodule.h', [
	('\tuint8_t ctl_len, ctl_at;\n',
	 '\tuint8_t ctl_len, ctl_at;\n'
	 '\tchar acc[12];\t\t// the last accessory button event as text ("PTT down", "FN3 up"), "" = none since the module started\n'
	 '\tchar adata[ATMODULE_ADATA_MAX];\t// the +ADATA frame being read\n'
	 '\tbool ptt_down, adata_frame;\n'),
	('#define ATMODULE_DEVICES 6u\n', '#define ATMODULE_DEVICES 6u\n#define ATMODULE_ADATA_MAX 16u\t// longest accessory data frame read; a longer one is ignored (its bytes read as lines)\n'),
	('bool atmodule_control(atmodule_t *s, const char *cmd);\n',
	 'bool atmodule_control(atmodule_t *s, const char *cmd);\nvoid atmodule_stream_accessory_text(char *out, size_t len);\t// "" until a button event\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('\ts->pending = s->version_seen = s->discard = false;\n\ts->version[0] = 0;',
	 '\ts->pending = s->version_seen = s->discard = false;\n\ts->ptt_down = s->adata_frame = false;\t// a lost link is a released button\n\ts->version[0] = 0;'),
	('\ts->device_count = s->raw_at = s->raw_count = 0;\n\ts->peer[0] = 0;',
	 '\ts->device_count = s->raw_at = s->raw_count = 0;\n\ts->peer[0] = s->acc[0] = 0;'),
	# the data frame: bytes read as bytes
	('static void line(atmodule_t *s, uint32_t now)\n{',
	 '''// What the speaker mic sends (seen on hardware), as the text for the Last button row. "press" counts toward Button events
//   PTT: +PTT=P / +PTT=R    function keys: C:FN<d>=P / =R, and =SHORT or =LONG between them
//   volume rocker: C:VP* (up) / C:VM* (down)    emergency: C:SP* (down), C:SR* (up), C:SOS=SHORT, C:SOS* (a long press)
static void adata_event(atmodule_t *s, const char *t)
{
	static const struct {
		const char *frame, *text;
		bool press, ptt;
	} events[] = {
		{ "+PTT=P", "PTT down", true, true }, { "+PTT=R", "PTT up", false, true },
		{ "C:VP*", "Volume up", true, false }, { "C:VM*", "Volume down", true, false },
		{ "C:SP*", "SOS down", true, false }, { "C:SR*", "SOS up", false, false },
		{ "C:SOS=SHORT", "SOS short", false, false }, { "C:SOS*", "SOS long", false, false },
	};
	for (unsigned i = 0; i < sizeof events / sizeof events[0]; i++) {
		if (strcmp(t, events[i].frame) == 0) {
			if (events[i].ptt) {	// one PTT state, shared with +HFREQ: a repeat of it is not an event
				if (events[i].press == s->ptt_down) {
					return;
				}
				s->ptt_down = events[i].press;
			}
			s->counts.ptt += events[i].press;
			snprintf(s->acc, sizeof s->acc, "%s", events[i].text);
			return;
		}
	}
	if (strncmp(t, "C:FN", 4) == 0 && t[4] >= '0' && t[4] <= '9' && t[5] == '=') {
		const char *v = t + 6;
		const char *what = strcmp(v, "P") == 0 ? "down" : strcmp(v, "R") == 0 ? "up" :
				   strcmp(v, "SHORT") == 0 ? "short" : strcmp(v, "LONG") == 0 ? "long" : NULL;
		if (what != NULL) {
			s->counts.ptt += v[0] == 'P';
			snprintf(s->acc, sizeof s->acc, "FN%c %s", t[4], what);
		}
	}
}

// A finished +ADATA frame. Text is logged as is; anything else as hex, so the screen shows exactly what arrived.
static void adata_done(atmodule_t *s)
{
	char t[2u * ATMODULE_ADATA_MAX + 2u];
	size_t n = s->payload_len;
	if (n > 1 && s->adata[n - 1] == 0) {
		n--;	// the module ends some frames with a zero byte
	}
	bool text = true;
	for (size_t i = 0; i < n; i++) {
		text = text && (uint8_t)s->adata[i] >= 0x20 && (uint8_t)s->adata[i] < 0x7f;
	}
	if (text) {
		memcpy(t, s->adata, n);
		t[n] = 0;
	} else {
		t[0] = 'x';
		for (size_t i = 0; i < n && i < 15; i++) {
			static const char hex[] = "0123456789ABCDEF";
			t[1 + 2 * i] = hex[(uint8_t)s->adata[i] >> 4];
			t[2 + 2 * i] = hex[(uint8_t)s->adata[i] & 15];
		}
		t[1 + 2 * (n < 15 ? n : 15)] = 0;
	}
	log_line(s, t);
	if (text) {
		adata_event(s, t);
	}
	s->payload_len = s->payload_at = 0;
	s->adata_frame = false;
}

// A frame that stops arriving is dropped; it is not a fault (the link is fine, a button press was lost)
static void adata_stall(atmodule_t *s, uint32_t now)
{
	if (s->adata_frame && now - s->last_rx >= s->module->profile->rx_ms) {
		s->payload_len = s->payload_at = 0;
		s->adata_frame = false;
		s->counts.timeouts++;
	}
}

static void line(atmodule_t *s, uint32_t now)
{'''),
	('\tif (*l != 0 && strncmp(l, "+DATA", 5) != 0 && strncmp(l, "+PTT", 4) != 0) {',
	 '\tif (*l != 0 && strncmp(l, "+DATA", 5) != 0 && strncmp(l, "+PTT", 4) != 0 && strncmp(l, "+HFREQ", 6) != 0 &&\n'
	 '\t    strncmp(l, "+ADATA", 6) != 0) {'),
	('\t} else if (strncmp(l, "+PTTKEY:", 8) == 0 || strncmp(l, "+PTTBATT:", 9) == 0) {',
	 '''	} else if (strncmp(l, "+HFREQ:", 7) == 0) {
		// the speaker mic's PTT button; the module repeats a value, so only a change is an event
		if ((l[7] == '0' || l[7] == '1') && l[8] == 0 && (l[7] == '1') != s->ptt_down) {
			s->ptt_down = l[7] == '1';
			s->counts.ptt += s->ptt_down;
			snprintf(s->acc, sizeof s->acc, "%s", s->ptt_down ? "PTT down" : "PTT up");
		}
	} else if (strncmp(l, "+ADATA:", 7) == 0) {
		// +ADATA:<channel>,<n>, then exactly n bytes: the accessory's own data. A header that is not that is ignored
		size_t count = 0, i = 10;
		bool ok = strlen(l) >= 11 && l[7] >= '0' && l[7] <= '9' && l[8] >= '0' && l[8] <= '9' && l[9] == ',';
		for (; ok && l[i] != 0; i++) {
			ok = l[i] >= '0' && l[i] <= '9' && i < 12;
			count = count * 10u + (unsigned)(l[i] - '0');
		}
		if (ok && count >= 1 && count <= ATMODULE_ADATA_MAX && (s->state == ATMODULE_IDLE || s->state == ATMODULE_CONNECTED)) {
			s->payload_len = count;
			s->payload_at = 0;
			s->adata_frame = true;
		} else {
			s->counts.unknown++;
		}
	} else if (strncmp(l, "+PTTKEY:", 8) == 0 || strncmp(l, "+PTTBATT:", 9) == 0) {'''),
	# a frame that stalls is dropped, not a fault
	('\tif (active(s) && (s->line_len || s->payload_len) && now - s->last_rx >= s->module->profile->rx_ms) {',
	 '\tif (active(s)) {\n\t\tadata_stall(s, now);\n\t}\n'
	 '\tif (active(s) && (s->line_len || s->payload_len) && now - s->last_rx >= s->module->profile->rx_ms) {'),
	('\tif (((s->line_len || s->payload_len) && now - s->last_rx >= p->rx_ms) ||',
	 '\tadata_stall(s, now);\n\tif (((s->line_len || s->payload_len) && now - s->last_rx >= p->rx_ms) ||'),
	('\t\tif (s->payload_len != 0) {\n\t\t\tif (!s->discard) {\n\t\t\t\ts->rx[s->rx_len + s->payload_at] = b;',
	 '\t\tif (s->payload_len != 0 && s->adata_frame) {\n\t\t\ts->adata[s->payload_at++] = (char)b;\n'
	 '\t\t\tif (s->payload_at == s->payload_len) {\n\t\t\t\tadata_done(s);\n\t\t\t}\n'
	 '\t\t} else if (s->payload_len != 0) {\n\t\t\tif (!s->discard) {\n\t\t\t\ts->rx[s->rx_len + s->payload_at] = b;'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('\t*events = bound ? state.counts.ptt : 0;\n}\n',
	 '\t*events = bound ? state.counts.ptt : 0;\n}\n\n'
	 'void atmodule_stream_accessory_text(char *out, size_t len)\n{\n\tsize_t n = 0;\n'
	 '\tfor (; bound && n + 1 < len && n < sizeof state.acc - 1 && state.acc[n] != 0; n++) {\n\t\tout[n] = state.acc[n];\n\t}\n\tout[n] = 0;\n}\n'),
])
edit('core/ui/ui_svc.h', [
	('\tuint32_t events;\n} ui_bt_accessory_t;', '\tuint32_t events;\n\tchar text[12];\t// the last button event ("PTT down", "FN3 up"), "" = none\n} ui_bt_accessory_t;'),
])
edit('core/ui/ui_svc_stub.c', [
	('{ a->key = a->battery = -1; a->events = 0; }', '{ a->key = a->battery = -1; a->events = 0; a->text[0] = 0; }'),
])
edit('core/ui/ui_svc_storage.c', [
	('\thostlink_bluetooth_accessory(&a->key, &a->battery, &a->events);\n}\n',
	 '\thostlink_bluetooth_accessory(&a->key, &a->battery, &a->events);\n\tatmodule_stream_accessory_text(a->text, sizeof a->text);\n}\n'),
])
edit('core/ui/ui_menus.c', [
	('\t} else if (id == SA_BT_KEY) {\n\t\tif (a.key < 0)',
	 '\t} else if (id == SA_BT_KEY) {\n\t\tif (a.text[0] != 0)\n\t\t\tsb_str(&b, a.text);\n\t\telse if (a.key < 0)'),
])
print('bt_buttons ok')
