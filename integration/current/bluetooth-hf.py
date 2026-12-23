#!/usr/bin/env python3
"""Settings > Bluetooth > HF: a folder to work out of while the speaker mic's hands-free (HF) link is investigated.

The module reports the mic's PTT over the hands-free link (+HFREQ:) and the driver reads only the values 0 and 1 of it;
the log on screen leaves out every line of the kind that arrives often (+HFREQ, +PTTKEY, +PTTBATT), so whatever else the
link carries (the volume rocker, the battery level) is invisible. This adds:
 - "Capture all lines" (off at every start): the log also keeps those lines, one line once however often it repeats
 - a count of the +HFREQ lines
 - the HF folder with an "HF monitor" screen: the capture switch, the count, the module's audio and link commands, the log
Nothing here transmits, and nothing changes while capture is off. Run after bluetooth-audio.py.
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


# ---- driver: capture mode and the +HFREQ count ----
edit('drivers/bt/atmodule/atmodule.h', [
	('\tbool keep_log;\t// the next enable keeps the module log',
	 '\tbool capture;\t// the log also keeps the lines that arrive often (+HFREQ, +PTTKEY, +PTTBATT), once each while they repeat\n'
	 '\tuint16_t hf_lines;\t// +HFREQ lines seen (wraps at 65535)\n'
	 '\tbool keep_log;\t// the next enable keeps the module log'),
	('void atmodule_stream_log(uint8_t newest_first, char *out, size_t len);',
	 'void atmodule_stream_hf_capture(bool on);\t// keep the often-repeated accessory lines in the log too (off at every start)\n'
	 'bool atmodule_stream_hf_capturing(void);\n'
	 'uint16_t atmodule_stream_hf_lines(void);\t// +HFREQ lines the module has sent\n'
	 'void atmodule_stream_log(uint8_t newest_first, char *out, size_t len);'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('\tif (*l != 0 && strncmp(l, "+DATA", 5) != 0 && strncmp(l, "+PTT", 4) != 0 && strncmp(l, "+HFREQ", 6) != 0 &&\n'
	 '\t    strncmp(l, "+ADATA", 6) != 0) {\n\t\tlog_line(s, l);\n\t}\n',
	 '\tbool often = strncmp(l, "+PTT", 4) == 0 || strncmp(l, "+HFREQ", 6) == 0;\n'
	 '\tif (strncmp(l, "+HFREQ", 6) == 0) {\n\t\ts->hf_lines++;\n\t}\n'
	 '\tif (*l != 0 && strncmp(l, "+DATA", 5) != 0 && strncmp(l, "+ADATA", 6) != 0) {\n'
	 '\t\tif (!often) {\n\t\t\tlog_line(s, l);\n'
	 '\t\t} else if (s->capture && (s->raw_count == 0 ||\n'
	 '\t\t\t   strncmp(s->raw[(s->raw_at + 7u) % 8u], l, sizeof s->raw[0] - 1u) != 0)) {\t// not the line just logged\n'
	 '\t\t\tlog_line(s, l);\n\t\t}\n\t}\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('static void service(void)\n{\n\tif (bound) {\n',
	 'static volatile bool hf_capture;\t// the UI\'s switch; the host task copies it into the driver each pass\n\n'
	 'void atmodule_stream_hf_capture(bool on)\n{\n\thf_capture = on;\n}\n\n'
	 'bool atmodule_stream_hf_capturing(void)\n{\n\treturn hf_capture;\n}\n\n'
	 'uint16_t atmodule_stream_hf_lines(void)\n{\n\treturn bound ? state.hf_lines : 0;\n}\n\n'
	 'static void service(void)\n{\n\tif (bound) {\n\t\tstate.capture = hf_capture;\n'),
])

# ---- the UI service: the switch and the count ----
edit('core/ui/ui_svc.h', [
	('\tchar log[UI_BT_LOG][33];\t// newest first, "" = none\n} ui_bt_devices_t;',
	 '\tchar log[UI_BT_LOG][33];\t// newest first, "" = none\n\tuint16_t hf_lines;\t// +HFREQ lines the module has sent\n\tbool hf_capture;\t// the log keeps the often-repeated accessory lines too\n} ui_bt_devices_t;'),
	('void ui_svc_bluetooth_devices(ui_bt_devices_t *d);\n',
	 'void ui_svc_bluetooth_devices(ui_bt_devices_t *d);\nvoid ui_svc_bluetooth_hf_capture(bool on);\t// Settings > Bluetooth > HF > HF monitor: the log keeps +HFREQ, +PTTKEY and +PTTBATT lines too\n'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK uint32_t ui_svc_bluetooth_wake(void) { return 0; }',
	 'WEAK uint32_t ui_svc_bluetooth_wake(void) { return 0; }\nWEAK void ui_svc_bluetooth_hf_capture(bool on) { (void)on; }'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tfor (uint8_t i = 0; i < UI_BT_LOG; i++) {\n\t\tatmodule_stream_log(i, d->log[i], sizeof d->log[i]);\n\t}\n}\n',
	 '\tfor (uint8_t i = 0; i < UI_BT_LOG; i++) {\n\t\tatmodule_stream_log(i, d->log[i], sizeof d->log[i]);\n\t}\n'
	 '\td->hf_lines = atmodule_stream_hf_lines();\n\td->hf_capture = atmodule_stream_hf_capturing();\n}\n\n'
	 'void ui_svc_bluetooth_hf_capture(bool on)\n{\n\tatmodule_stream_hf_capture(on);\n}\n'),
])

# ---- the screen and the folder ----
edit('core/ui/ui_nav.h', [
	('\tSCR_BT_DEVICES,', '\tSCR_BT_HF,\t\t\t// Settings > Bluetooth > HF > HF monitor (CONFIG_BT_MODULE_TRANSPORT)\n\tSCR_BT_DEVICES,'),
])
edit('core/ui/ui_menus.c', [
	('SA_BT_BUTTONS, SA_BT_SETTINGS, SA_BT_TESTING };', 'SA_BT_BUTTONS, SA_BT_SETTINGS, SA_BT_TESTING, SA_BT_HF, SA_BT_HF_MONITOR };'),
	('\tACTION(TRN(SET_ROW_BT_TESTING, "Testing"), "speaker mic last button events audio test", SA_BT_TESTING),\n};',
	 '\tACTION(TRN(SET_ROW_BT_TESTING, "Testing"), "speaker mic last button events audio test", SA_BT_TESTING),\n'
	 '\tACTION(TRN(SET_ROW_BT_HF, "HF"), "hands free hfp link volume rocker battery capture", SA_BT_HF),\n};'),
	('\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n};\n#endif',
	 '\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n};\n'
	 '// Settings > Bluetooth > HF: where the hands-free link is investigated\nstatic const set_item_t s_bt_hf[] = {\n'
	 '\tACTION(TRN(SET_ROW_BT_HF_MONITOR, "HF monitor"), "hands free hfp capture log lines link", SA_BT_HF_MONITOR),\n};\n#endif'),
	('#define BT_SUBS\t3u\t// the Bluetooth folders, before Zone scan speed', '#define BT_SUBS\t4u\t// the Bluetooth folders, before Zone scan speed'),
	('\tGROUP(TRN(SET_ROW_BT_TESTING, "Testing"), s_bt_testing),\n',
	 '\tGROUP(TRN(SET_ROW_BT_TESTING, "Testing"), s_bt_testing),\n\tGROUP(TRN(SET_ROW_BT_HF, "HF"), s_bt_hf),\n'),
	('s->id == SA_BT_SETTINGS || s->id == SA_BT_TESTING)))',
	 's->id == SA_BT_SETTINGS || s->id == SA_BT_TESTING || s->id == SA_BT_HF || s->id == SA_BT_HF_MONITOR)))'),
	('\t\tcase SA_BT_TESTING: ui_push(SCR_GROUP, GROUPS - BT_SUBS + 1u); break;\n',
	 '\t\tcase SA_BT_TESTING: ui_push(SCR_GROUP, GROUPS - BT_SUBS + 1u); break;\n'
	 '\t\tcase SA_BT_HF: ui_push(SCR_GROUP, GROUPS - BT_SUBS + 2u); break;\n'
	 '\t\tcase SA_BT_HF_MONITOR: ui_push(SCR_BT_HF, 0); break;\n'),
	('static const ui_scr_def_t bt_devices_screen = {',
	 '''// ======================= Settings > Bluetooth > HF > HF monitor ====================================================
// Rows: the capture switch, the +HFREQ count, the module's link and audio commands, then its last lines (dim)

static const struct { tr_id_t label; const char *value; uint8_t seq; } bthf_rows[] = {
	{ TRN(BT_AUDIO_LINK_ON, "Link on"), "AGHF=1", 0 }, { TRN(BT_AUDIO_LINK_OFF, "Link off"), "AGHF=0", 1 },
	{ TRN(BT_AUDIO_ASK_LINK, "Ask link"), "AGHF?", 8 }, { TRN(BT_HF_RECONNECT, "Reconnect last"), "CONN=", 9 },
	{ TRN(BT_HF_ASK_SPK, "Ask speaker gain"), "SPKGAIN?", 16 }, { TRN(BT_HF_ASK_MIC, "Ask mic gain"), "MICGAIN?", 17 },
};
#define BTHF_HEAD 2u
#define BTHF_CMDS (sizeof bthf_rows / sizeof bthf_rows[0])

static uint16_t bthf_count(void)
{
	ui_svc_bluetooth_devices(&btd);
	return (uint16_t)(BTHF_HEAD + BTHF_CMDS + btd_logs());
}

static void bthf_item(uint16_t i, ui_item_t *it)
{
	it->label[0] = it->value[0] = 0;
	if (i == 0) {
		str_copy(it->label, sizeof it->label, TR(BT_HF_CAPTURE, "Capture all lines"));
		str_copy(it->value, sizeof it->value, btd.hf_capture ? TR(BT_HF_ON, "On") : TR(BT_HF_OFF, "Off"));
	} else if (i == 1) {
		str_copy(it->label, sizeof it->label, TR(BT_HF_LINES, "HF messages"));
		sbuf_t b;
		sb_init(&b, it->value, sizeof it->value);
		sb_u32(&b, btd.hf_lines, 1);
	} else if (i < BTHF_HEAD + BTHF_CMDS) {
		str_copy(it->label, sizeof it->label, tr(bthf_rows[i - BTHF_HEAD].label));
		str_copy(it->value, sizeof it->value, bthf_rows[i - BTHF_HEAD].value);
	} else {
		str_copy(it->label, sizeof it->label, btd.log[i - BTHF_HEAD - BTHF_CMDS]);
		it->flags |= UI_ITEM_DIM;
	}
}

static void bthf_select(uint16_t i, bool hold)
{
	(void)hold;
	if (i == 0) {
		ui_svc_bluetooth_hf_capture(!btd.hf_capture);
		return;
	}
	if (i < BTHF_HEAD || i >= BTHF_HEAD + BTHF_CMDS)
		return;	// the count, or a log line
	int r = ui_svc_bluetooth_audio(bthf_rows[i - BTHF_HEAD].seq);
	if (r == -1)
		ui_toast(TR(BLUETOOTH_TOAST_NEEDS_PORT, "Host port must be Bluetooth"));
	else if (r == -2)
		ui_toast(TR(BT_DEV_NOT_READY, "Bluetooth not ready"));
	else
		ui_toast(TR(BT_AUDIO_SENT, "Sent"));
}

static const ui_scr_def_t bt_hf_screen = {
	.name = "bt-hf", .flags = SF_LIST, .prefix = TRN(SET_ROW_BT_HF_MONITOR, "HF monitor"),
	.hint = TRN(HINT_OK_PICK_BACK, "OK pick  Back"),
	.count = bthf_count, .item = bthf_item, .select = bthf_select,
};

static const ui_scr_def_t bt_devices_screen = {'''),
	('\t[SCR_BT_AUDIO] = &bt_audio_screen,\n', '\t[SCR_BT_AUDIO] = &bt_audio_screen,\n\t[SCR_BT_HF] = &bt_hf_screen,\n'),
])

print('bluetooth HF folder applied')
