#!/usr/bin/env python3
"""Bluetooth accessory audio, first step: an "Audio test" screen (Settings > Bluetooth > Audio test).

The stock firmware's module commands for audio are known (link on/off, microphone and speaker enable, gains, audio
on/off) but not the order it sends them in, or whether the radio switches an audio path of its own. So each command, and a
few sequences, is a row the person can press while a speaker mic is connected, and the module's last replies show below
them. Whatever sound moves tells which sequence the radio needs; the next step makes it automatic.
Nothing here transmits and nothing is sent by itself. Run after bt_keys.py.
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


# ---- driver: the command table ----
edit('drivers/bt/atmodule/atmodule.h', [
	('uint8_t atmodule_key_pop(atmodule_t *s);',
	 '// The module commands for headset audio (the stock firmware\'s), in sequences the audio test screen sends one by one:\n'
	 '// 0 link on, 1 link off, 2 gains, 3 mic on, 4 speaker on, 5 audio on, 6 all on, 7 all off, 8 ask the link. NULL past\n'
	 '// the last command of a sequence, or for a sequence there is not\n'
	 '#define ATMODULE_AUDIO_SEQS 9u\n'
	 'const char *atmodule_audio_cmd(uint8_t seq, uint8_t pos);\n'
	 'uint8_t atmodule_key_pop(atmodule_t *s);'),
	('uint8_t atmodule_stream_accessory_key(void);',
	 'uint8_t atmodule_stream_accessory_key(void);\nbool atmodule_stream_audio(uint8_t seq);'),
	('ATMODULE_OP_DISCONNECT,\n', 'ATMODULE_OP_DISCONNECT, ATMODULE_OP_AUDIO,\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('// A programmable or emergency button press for the UI',
	 'static const char *const audio_cmd[] = {\n'
	 '\t"AT+AGHF=1", "AT+AGHF=0", "AT+MICGAIN=15", "AT+SPKGAIN=25", "AT+MICEN=1", "AT+MICEN=0", "AT+SPKEN=1", "AT+SPKEN=0",\n'
	 '\t"AT+AUDIO=1", "AT+AUDIO=0", "AT+AGHF?",\n'
	 '};\n'
	 '// Indexes into audio_cmd, 0xff ends a sequence\n'
	 'static const uint8_t audio_seq[ATMODULE_AUDIO_SEQS][7] = {\n'
	 '\t{ 0, 0xff }, { 1, 0xff }, { 2, 3, 0xff }, { 4, 0xff }, { 6, 0xff }, { 8, 0xff },\n'
	 '\t{ 0, 2, 3, 4, 6, 8, 0xff },\t// all on\n'
	 '\t{ 9, 7, 5, 1, 0xff },\t// all off, the reverse\n'
	 '\t{ 10, 0xff },\n'
	 '};\n'
	 '\n'
	 'const char *atmodule_audio_cmd(uint8_t seq, uint8_t pos)\n{\n'
	 '\tif (seq >= ATMODULE_AUDIO_SEQS || pos >= sizeof audio_seq[0] || audio_seq[seq][pos] == 0xff) {\n\t\treturn NULL;\n\t}\n'
	 '\treturn audio_cmd[audio_seq[seq][pos]];\n}\n'
	 '\n'
	 '// A programmable or emergency button press for the UI'),
])

# ---- stream: send a sequence, one command every 250 ms ----
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('static char ctl_mac[13];\n',
	 'static char ctl_mac[13];\nstatic volatile uint8_t ctl_seq;\nstatic uint8_t ctl_pos;\nstatic uint32_t audio_next;\t// the next audio command goes out at this time\n'),
	('\tcase ATMODULE_OP_STOP:\n\t\tif (send_stop()) {',
	 '\tcase ATMODULE_OP_AUDIO: {\n'
	 '\t\tif (scanning != 0) {\n\t\t\tif (send_stop()) {\n\t\t\t\tscanning = 0;\n\t\t\t}\n\t\t\tbreak;\n\t\t}\n'
	 '\t\tconst char *c = atmodule_audio_cmd(ctl_seq, ctl_pos);\n'
	 '\t\tif (c == NULL) {\n\t\t\tctl_op = 0;\n\t\t} else if ((int32_t)(now - audio_next) >= 0 && atmodule_control(&state, c)) {\n'
	 '\t\t\tctl_pos++;\n\t\t\taudio_next = now + 250u;\n\t\t}\n'
	 '\t\tbreak;\n\t}\n'
	 '\tcase ATMODULE_OP_STOP:\n\t\tif (send_stop()) {'),
	('uint8_t atmodule_stream_scanning(void)\n',
	 'bool atmodule_stream_audio(uint8_t seq)\n{\n'
	 '\tif (!bound || reported_state != ATMODULE_IDLE || ctl_op != ATMODULE_OP_NONE || atmodule_audio_cmd(seq, 0) == NULL) {\n\t\treturn false;\n\t}\n'
	 '\tctl_seq = seq;\n\tctl_pos = 0;\n\tctl_op = ATMODULE_OP_AUDIO;\t// last: the host task acts on it once it is set\n\treturn true;\n}\n\n'
	 'uint8_t atmodule_stream_scanning(void)\n'),
])

# ---- UI service ----
edit('core/ui/ui_svc.h', [
	('uint8_t ui_svc_bluetooth_key(void);\n',
	 'uint8_t ui_svc_bluetooth_key(void);\n'
	 '// Send an audio test sequence to the module (atmodule_audio_cmd): 0 sent, -1 Host port is not Bluetooth, -2 not ready\n'
	 'int ui_svc_bluetooth_audio(uint8_t seq);\n'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK uint8_t ui_svc_bluetooth_key(void) { return 0; }\n',
	 'WEAK uint8_t ui_svc_bluetooth_key(void) { return 0; }\nWEAK int ui_svc_bluetooth_audio(uint8_t seq) { (void)seq; return -1; }\n'),
])
edit('core/ui/ui_svc_storage.c', [
	('uint8_t ui_svc_bluetooth_key(void)\n{\n',
	 'int ui_svc_bluetooth_audio(uint8_t seq)\n{\n'
	 '\tif (!hostlink_bluetooth_selected()) {\n\t\treturn -1;\n\t}\n'
	 '\treturn atmodule_stream_audio(seq) ? 0 : -2;\n}\n\n'
	 'uint8_t ui_svc_bluetooth_key(void)\n{\n'),
])

# ---- the screen ----
edit('core/ui/ui_nav.h', [
	('\tSCR_BT_DEVICES,', '\tSCR_BT_AUDIO,\t\t\t// Settings > Bluetooth > Audio test: the module\'s audio commands (CONFIG_BT_MODULE_TRANSPORT)\n\tSCR_BT_DEVICES,'),
])
edit('core/ui/ui_menus.c', [
	('SA_BT_BATT, SA_BT_DEVICES };', 'SA_BT_BATT, SA_BT_DEVICES, SA_BT_AUDIO };'),
	('s->id == SA_BT_BATT || s->id == SA_BT_DEVICES)))', 's->id == SA_BT_BATT || s->id == SA_BT_DEVICES || s->id == SA_BT_AUDIO)))'),
	('\t\tcase SA_BT_DEVICES: ui_push(SCR_BT_DEVICES, 0); break;\n',
	 '\t\tcase SA_BT_DEVICES: ui_push(SCR_BT_DEVICES, 0); break;\n\t\tcase SA_BT_AUDIO: ui_push(SCR_BT_AUDIO, 0); break;\n'),
	('UI_SET_BT_KEY_FIRST + 7, v_btfn, n_btfn),\n};',
	 'UI_SET_BT_KEY_FIRST + 7, v_btfn, n_btfn),\n'
	 '\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n};'),
	('static const ui_scr_def_t bt_devices_screen = {',
	 '''// ======================= Settings > Bluetooth > Audio test: send the module's audio commands, see its replies ======
// One row per command or sequence (atmodule_audio_cmd), then the module's last lines like the Devices screen

static const struct { tr_id_t label; const char *value; } btau_rows[] = {
	{ TRN(BT_AUDIO_LINK_ON, "Link on"), "AGHF=1" }, { TRN(BT_AUDIO_LINK_OFF, "Link off"), "AGHF=0" },
	{ TRN(BT_AUDIO_GAINS, "Gains"), "MIC 15 SPK 25" }, { TRN(BT_AUDIO_MIC_ON, "Mic on"), "MICEN=1" },
	{ TRN(BT_AUDIO_SPK_ON, "Speaker on"), "SPKEN=1" }, { TRN(BT_AUDIO_AUDIO_ON, "Audio on"), "AUDIO=1" },
	{ TRN(BT_AUDIO_ALL_ON, "All on"), "6 commands" }, { TRN(BT_AUDIO_ALL_OFF, "All off"), "4 commands" },
	{ TRN(BT_AUDIO_ASK_LINK, "Ask link"), "AGHF?" },
};

static uint16_t btau_count(void)
{
	ui_svc_bluetooth_devices(&btd);
	return (uint16_t)(sizeof btau_rows / sizeof btau_rows[0] + btd_logs());
}

static void btau_item(uint16_t i, ui_item_t *it)
{
	it->label[0] = it->value[0] = 0;
	if (i < sizeof btau_rows / sizeof btau_rows[0]) {
		str_copy(it->label, sizeof it->label, tr(btau_rows[i].label));
		str_copy(it->value, sizeof it->value, btau_rows[i].value);
		return;
	}
	str_copy(it->label, sizeof it->label, btd.log[i - sizeof btau_rows / sizeof btau_rows[0]]);
	it->flags |= UI_ITEM_DIM;
}

static void btau_select(uint16_t i, bool hold)
{
	(void)hold;
	if (i >= sizeof btau_rows / sizeof btau_rows[0])
		return;	// a log line
	int r = ui_svc_bluetooth_audio((uint8_t)i);
	if (r == -1)
		ui_toast(TR(BLUETOOTH_TOAST_NEEDS_PORT, "Host port must be Bluetooth"));
	else if (r == -2)
		ui_toast(TR(BT_DEV_NOT_READY, "Bluetooth not ready"));
	else
		ui_toast(TR(BT_AUDIO_SENT, "Sent"));
}

static const ui_scr_def_t bt_audio_screen = {
	.name = "bt-audio", .flags = SF_LIST, .prefix = TRN(BT_AUDIO_TITLE, "Audio test"),
	.hint = TRN(HINT_OK_PICK_BACK, "OK pick  Back"),
	.count = btau_count, .item = btau_item, .select = btau_select,
};

static const ui_scr_def_t bt_devices_screen = {'''),
	('\t[SCR_BT_DEVICES] = &bt_devices_screen,\n', '\t[SCR_BT_DEVICES] = &bt_devices_screen,\n\t[SCR_BT_AUDIO] = &bt_audio_screen,\n'),
])
# ---- fault diagnostics: why the session faulted, and the last bytes the module sent ----
edit('drivers/bt/atmodule/atmodule.h', [
	('\tuint8_t raw_at, raw_count;\n',
	 '\tuint8_t raw_at, raw_count;\n'
	 '\tuint8_t last[32], last_at;\t// the last bytes received, for the fault note\n\tchar why;\t// what is about to fault the session: B bad line, T time-out, U UART error, D disconnect mid-command\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('void atmodule_fault(atmodule_t *s, uint32_t now)\n{\n',
	 'static void log_line(atmodule_t *s, const char *l);\n\n// A fault leaves two lines in the module log (shown on the Devices and Audio test screens): the reason and the last 28\n'
	 '// bytes as text, then the last 14 as hex, so the module\'s last words can be read off the radio\n'
	 'static void fault_note(atmodule_t *s)\n{\n'
	 '\tstatic const char hex[] = "0123456789ABCDEF";\n'
	 '\tchar t[33], x[33];\n'
	 '\tt[0] = \'!\';\n\tt[1] = s->why != 0 ? s->why : \'?\';\n\tt[2] = \' \';\n'
	 '\tfor (uint8_t i = 0; i < 28; i++) {\n'
	 '\t\tuint8_t b = s->last[(uint8_t)(s->last_at + 4u + i) & 31u];\n'
	 '\t\tt[3 + i] = b >= 32 && b < 127 ? (char)b : \'.\';\n\t}\n'
	 '\tt[31] = 0;\n'
	 '\tx[0] = \'x\';\n\tx[1] = \' \';\n'
	 '\tfor (uint8_t i = 0; i < 14; i++) {\n'
	 '\t\tuint8_t b = s->last[(uint8_t)(s->last_at + 18u + i) & 31u];\n'
	 '\t\tx[2 + 2 * i] = hex[b >> 4];\n\t\tx[3 + 2 * i] = hex[b & 15];\n\t}\n'
	 '\tx[30] = 0;\n'
	 '\tlog_line(s, x);\n\tlog_line(s, t);\n\ts->why = 0;\n}\n\n'
	 'void atmodule_fault(atmodule_t *s, uint32_t now)\n{\n\tif (s->state != ATMODULE_FAULT && s->state != ATMODULE_DISABLED) {\n\t\tfault_note(s);\n\t}\n'),
	('static void bad(atmodule_t *s, uint32_t now)\n{\n',
	 'static void bad(atmodule_t *s, uint32_t now)\n{\n'
	 '\tif (s->state == ATMODULE_STARTING) {\n'
	 '\t\ts->counts.malformed++;\n\t\ts->line_len = 0;\t// a module that is starting drives its line with noise until +READY: skipped\n\t\treturn;\n\t}\n'
	 '\ts->why = \'B\';\n'),
	('\t\ts->last_rx = now;\n', '\t\ts->last_rx = now;\n\t\ts->last[s->last_at++ & 31u] = b;\n'),
	('\t\ts->counts.timeouts++;\n\t\tatmodule_fault(s, now);\n\t}\n\tfor (size_t i = 0;', '\t\ts->counts.timeouts++;\n\t\ts->why = \'T\';\n\t\tatmodule_fault(s, now);\n\t}\n\tfor (size_t i = 0;'),
	('\t\ts->counts.timeouts++;\n\t\tatmodule_fault(s, now);\n\t\treturn;\n\t}\n\tuint8_t buf[64]', '\t\ts->counts.timeouts++;\n\t\ts->why = \'T\';\n\t\tatmodule_fault(s, now);\n\t\treturn;\n\t}\n\tuint8_t buf[64]'),
	('\tif (s->state == ATMODULE_STARTING) {\n\t\treturn false;\n\t}\n\tatmodule_fault(s, now);\n\treturn true;',
	 '\tif (s->state == ATMODULE_STARTING) {\n\t\treturn false;\n\t}\n\ts->why = \'U\';\n\tatmodule_fault(s, now);\n\treturn true;'),
	('\t\tif (s->pending) {\n\t\t\tatmodule_fault(s, now);', '\t\tif (s->pending) {\n\t\t\ts->why = \'D\';\n\t\t\tatmodule_fault(s, now);'),
])
# ---- a NUL before the module says +READY is line noise, not a fault (the photo: the first byte it sent was 00) ----
edit('drivers/bt/atmodule/atmodule.c', [
	('\t\t} else if (b == 0 || b == \'\\n\' || s->line_len == 128 ||',
	 '\t\t} else if (b == 0 && s->line_len == 0 && s->state == ATMODULE_STARTING) {\n'
	 '\t\t\ts->counts.unknown++;\t// the module drives its line while it starts: skipped until +READY, as the UART errors are\n'
	 '\t\t} else if (b == 0 || b == \'\\n\' || s->line_len == 128 ||'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('void atmodule_feed(atmodule_t *s, const uint8_t *buf, size_t len, uint32_t now)\n{\n\tif (active(s)) {\n\t\tadata_stall(s, now);\n\t}\n',
	 '// Noise from a module that is starting (the photos: 00 bytes, then FF FE FF FF 80 02 44 80 00) is a partial line that\n'
	 '// never ends: dropped at the receive time-out, not a fault\n'
	 'static void starting_noise(atmodule_t *s, uint32_t now)\n{\n'
	 '\tif (s->state == ATMODULE_STARTING && s->line_len != 0 && now - s->last_rx >= s->module->profile->rx_ms) {\n\t\ts->line_len = 0;\n\t}\n}\n\n'
	 'void atmodule_feed(atmodule_t *s, const uint8_t *buf, size_t len, uint32_t now)\n{\n\tif (active(s)) {\n\t\tadata_stall(s, now);\n\t\tstarting_noise(s, now);\n\t}\n'),
	('\tadata_stall(s, now);\n\tif (((s->line_len || s->payload_len)',
	 '\tadata_stall(s, now);\n\tstarting_noise(s, now);\n\tif (((s->line_len || s->payload_len)'),
])
# ---- a module that changes its audio setting may restart or glitch its serial line: for a few seconds after an audio
# command a line error, noise or a partial line is dropped, and a fresh +READY re-identifies it ----
edit('drivers/bt/atmodule/atmodule.h', [
	('D disconnect mid-command\n', 'D disconnect mid-command\n\tbool settle;\t// an audio command went out: the module may restart, so line noise is skipped for a while\n\tuint32_t settle_until;\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('static void bad(atmodule_t *s, uint32_t now)\n{\n\tif (s->state == ATMODULE_STARTING) {\n',
	 'static bool settling(atmodule_t *s, uint32_t now)\n{\n'
	 '\tif (!s->settle) {\n\t\treturn false;\n\t}\n'
	 '\tif ((int32_t)(now - s->settle_until) >= 0) {\n\t\ts->settle = false;\n\t\treturn false;\n\t}\n'
	 '\treturn true;\n}\n\n'
	 'static void bad(atmodule_t *s, uint32_t now)\n{\n\tif (s->state == ATMODULE_STARTING || settling(s, now)) {\n'),
	('\tif (s->state == ATMODULE_STARTING) {\n\t\treturn false;\n\t}\n\ts->why = \'U\';',
	 '\tif (s->state == ATMODULE_STARTING) {\n\t\treturn false;\n\t}\n'
	 '\tif (settling(s, now)) {\n\t\ts->line_len = s->payload_len = s->payload_at = 0;\n\t\ts->adata_frame = false;\n\t\treturn false;\n\t}\n'
	 '\ts->why = \'U\';'),
	('b == 0 && s->line_len == 0 && s->state == ATMODULE_STARTING)', 'b == 0 && s->line_len == 0 && (s->state == ATMODULE_STARTING || settling(s, now)))'),
	('\tif (s->state == ATMODULE_STARTING && s->line_len != 0 &&', '\tif ((s->state == ATMODULE_STARTING || settling(s, now)) && s->line_len != 0 &&'),
	('\ts->since = now;\n\ts->state = ATMODULE_STARTING;\n\treturn true;', '\ts->since = now;\n\ts->settle = false;\n\ts->state = ATMODULE_STARTING;\n\treturn true;'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('\t\t\tctl_pos++;\n\t\t\taudio_next = now + 250u;\n', '\t\t\tctl_pos++;\n\t\t\taudio_next = now + 250u;\n\t\t\tstate.settle = true;\t// the module may restart after this command\n\t\t\tstate.settle_until = now + 4000u;\n'),
])
# ---- Connect last: the link setting drops the mic and blocks scanning, so reconnect to the remembered address ----
edit('drivers/bt/atmodule/atmodule.h', [
	('#define ATMODULE_AUDIO_SEQS 9', '#define ATMODULE_AUDIO_SEQS 10'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('"AT+AUDIO=1", "AT+AUDIO=0", "AT+AGHF?",\n', '"AT+AUDIO=1", "AT+AUDIO=0", "AT+AGHF?", "AT+CONN=",\n'),
	('\t{ 10, 0xff },\n', '\t{ 10, 0xff }, { 11, 0xff },\t// ask the link, connect to the last address (the caller adds it)\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('static bool send_stop(void)\n',
	 '// "AT+CONN=" in an audio sequence stands for a connect to the last address the UI asked for\n'
	 'static const char *audio_text(const char *c, char *buf, size_t n)\n{\n'
	 '\tif (strcmp(c, "AT+CONN=") == 0) {\n\t\tsnprintf(buf, n, "AT+CONN=%s", ctl_mac);\n\t\treturn buf;\n\t}\n\treturn c;\n}\n\n'
	 'static bool send_stop(void)\n'),
	('atmodule_control(&state, c)) {\n\t\t\tctl_pos++;', 'atmodule_control(&state, audio_text(c, cmd, sizeof cmd))) {\n\t\t\tctl_pos++;'),
	('atmodule_audio_cmd(seq, 0) == NULL) {\n\t\treturn false;', 'atmodule_audio_cmd(seq, 0) == NULL ||\n\t    (seq == 9 && ctl_mac[0] == 0)) {\n\t\treturn false;'),
])
edit('core/ui/ui_menus.c', [
	('{ TRN(BT_AUDIO_ASK_LINK, "Ask link"), "AGHF?" },\n};', '{ TRN(BT_AUDIO_ASK_LINK, "Ask link"), "AGHF?" }, { TRN(BT_AUDIO_CONNECT_LAST, "Connect last"), "AT+CONN" },\n};'),
])
# ---- the module can also stay silent after an audio command (the photo: a time-out, the last bytes all 00): restart its
# session by itself, twice at most, the way switching Host port off and on does ----
edit('drivers/bt/atmodule/atmodule.h', [
	('\tuint32_t settle_until;\n', '\tuint32_t settle_until;\n\tbool keep_log;\t// the next enable keeps the module log: a restart after a fault must not erase the fault note\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('\ts->device_count = s->raw_at = s->raw_count = 0;\n',
	 '\ts->device_count = 0;\n\tif (!s->keep_log) {\n\t\ts->raw_at = s->raw_count = 0;\n\t}\n\ts->keep_log = false;\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('static uint32_t audio_next;\t// the next audio command goes out at this time\n',
	 'static uint32_t audio_next;\t// the next audio command goes out at this time\n'
	 'static uint8_t recover;\t// restarts left after a fault that follows an audio command\n'
	 'static uint32_t recover_until;\n'),
	('\t\t\tstate.settle = true;\t// the module may restart after this command\n',
	 '\t\t\tstate.settle = true;\t// the module may restart after this command\n\t\t\trecover = 2;\n\t\t\trecover_until = now + 15000u;\n'),
	('\t\treported_state = state.state;\n\t\tif (was != state.state) {',
	 '\t\tif (state.state == ATMODULE_FAULT && recover != 0 && (int32_t)(clock_ms() - recover_until) < 0) {\n'
	 '\t\t\trecover--;\n\t\t\tstate.keep_log = true;\n\t\t\tatmodule_enable(&state, clock_ms());\n\t\t}\n'
	 '\t\treported_state = state.state;\n\t\tif (was != state.state) {'),
])
# ---- probe rows: each setting off on its own, and a few speaker gains, to find what silences the mic and what sets its volume ----
edit('drivers/bt/atmodule/atmodule.h', [
	('#define ATMODULE_AUDIO_SEQS 10', '#define ATMODULE_AUDIO_SEQS 16'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('"AT+AGHF?", "AT+CONN=",\n', '"AT+AGHF?", "AT+CONN=", "AT+SPKGAIN=5", "AT+SPKGAIN=15", "AT+SPKGAIN=31",\n'),
	('{ 10, 0xff }, { 11, 0xff },\t// ask the link, connect to the last address (the caller adds it)\n',
	 '{ 10, 0xff }, { 11, 0xff },\t// ask the link, connect to the last address (the caller adds it)\n'
	 '\t{ 5, 0xff }, { 7, 0xff }, { 9, 0xff }, { 12, 0xff }, { 13, 0xff }, { 14, 0xff },\t// mic off, speaker off, audio off, speaker gain 5, 15, 31\n'),
])
edit('core/ui/ui_menus.c', [
	('{ TRN(BT_AUDIO_CONNECT_LAST, "Connect last"), "AT+CONN" },\n};',
	 '{ TRN(BT_AUDIO_CONNECT_LAST, "Connect last"), "AT+CONN" },\n'
	 '\t{ TRN(BT_AUDIO_MIC_OFF, "Mic off"), "MICEN=0" }, { TRN(BT_AUDIO_SPK_OFF, "Speaker off"), "SPKEN=0" },\n'
	 '\t{ TRN(BT_AUDIO_AUDIO_OFF, "Audio off"), "AUDIO=0" }, { TRN(BT_AUDIO_SPKG_5, "Speaker gain 5"), "SPKGAIN=5" },\n'
	 '\t{ TRN(BT_AUDIO_SPKG_15, "Speaker gain 15"), "SPKGAIN=15" }, { TRN(BT_AUDIO_SPKG_31, "Speaker gain 31"), "SPKGAIN=31" },\n};'),
])
# ================= Automatic mic audio: Settings > Bluetooth > Mic audio and Mic volume, a volume button for B1-B3 =================
# Settings: the two reserved bytes after the W2 style fields (an older record reads 0: audio Off, volume 25, no extended keys)
edit('core/settings/settings.h', [
	('\tuint8_t w2_reserved[2];\n',
	 '\tuint8_t bt_audio;\t// Settings > Bluetooth: bits 0-1 mic audio (0 Off, 1 On receive, 2 Always on), bits 2-6 mic volume 0..31, bit 7 volume set (clear: 25)\n'
	 '\tuint8_t bt_keyx;\t// bit n: speaker-mic slot n runs a function past the 4-bit table (nibble 1 volume up, 2 volume down)\n'),
	('settings_t *settings_begin(void);\n',
	 'settings_t *settings_begin(void);\n'
	 'uint8_t settings_bt_audio(void);\t// the Bluetooth mic audio byte without copying the settings\n'
	 'void settings_set_bt_audio(uint8_t v, uint32_t now_ms);\n'),
])
edit('core/settings/settings.c', [
	('settings_t *settings_begin(void)\n{',
	 'uint8_t settings_bt_audio(void)\n{\n\tstorage_quick_lock();\n\tensure();\n\tuint8_t v = live.bt_audio;\n\tstorage_quick_unlock();\n\treturn v;\n}\n\n'
	 'void settings_set_bt_audio(uint8_t v, uint32_t now_ms)\n{\n\tsettings_t *st = settings_begin();\n\tst->bt_audio = v;\n\tsettings_end(now_ms);\n}\n\n'
	 'settings_t *settings_begin(void)\n{'),
])
# Driver: the host task keeps the mic's audio the way the settings say
edit('drivers/bt/atmodule/atmodule.h', [
	('bool atmodule_stream_audio(uint8_t seq);\n',
	 'bool atmodule_stream_audio(uint8_t seq);\n'
	 'void atmodule_stream_policy(uint8_t mode, uint8_t volume, bool receiving);\t// from the UI: mic audio 0 off, 1 on receive, 2 always; volume 0..31\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('static uint8_t recover;\t// restarts left after a fault that follows an audio command\n',
	 'static uint8_t recover;\t// restarts left after a fault that follows an audio command\n'
	 '// The mic audio the settings ask for: set up when a device connects, the audio link open only while receiving\n'
	 'static volatile uint8_t pol_mode, pol_vol, pol_rx;\n'
	 'static uint8_t pol_step, pol_vol_done = 0xff;\n'
	 'static bool pol_on;\n'
	 'static uint32_t pol_rx_ms;\n'
	 '#define POL_TAIL_MS 1500u\n'),
	('static bool send_stop(void)\n',
	 'void atmodule_stream_policy(uint8_t mode, uint8_t volume, bool receiving)\n{\n'
	 '\tpol_vol = volume > 31 ? 31 : volume;\n\tpol_rx = receiving;\n\tpol_mode = mode;\n}\n\n'
	 '// One command per pass at most, 250 ms apart: gains, mic and speaker on once per connection, the volume when it changed,\n'
	 '// then the audio link as the receive state says\n'
	 'static void policy_step(uint32_t now)\n{\n'
	 '\tif (state.peer[0] == 0) {\n\t\tpol_step = 0;\n\t\tpol_on = false;\n\t\tpol_vol_done = 0xff;\n\t\treturn;\n\t}\n'
	 '\tif ((int32_t)(now - audio_next) < 0) {\n\t\treturn;\n\t}\n'
	 '\tuint8_t mode = pol_mode, vol = pol_vol;\n'
	 '\tif (pol_rx) {\n\t\tpol_rx_ms = now;\n\t}\n'
	 '\tchar cmd[16];\n\tconst char *c = NULL;\n'
	 '\tif (mode == 0 || mode > 2) {\n\t\tif (pol_on) {\n\t\t\tc = "AT+AUDIO=0";\n\t\t}\n\t} else if (pol_step == 0) {\n\t\tc = "AT+MICGAIN=15";\n'
	 '\t} else if (pol_step == 1) {\n\t\tc = "AT+MICEN=1";\n\t} else if (pol_step == 2) {\n\t\tc = "AT+SPKEN=1";\n'
	 '\t} else if (pol_vol_done != vol) {\n\t\tsnprintf(cmd, sizeof cmd, "AT+SPKGAIN=%u", (unsigned)vol);\n\t\tc = cmd;\n'
	 '\t} else {\n\t\tbool want = mode == 2 || pol_rx || (int32_t)(now - pol_rx_ms) < (int32_t)POL_TAIL_MS;\n'
	 '\t\tif (want != pol_on) {\n\t\t\tc = want ? "AT+AUDIO=1" : "AT+AUDIO=0";\n\t\t}\n\t}\n'
	 '\tif (c == NULL || !atmodule_control(&state, c)) {\n\t\treturn;\n\t}\n'
	 '\taudio_next = now + 250u;\n'
	 '\tif (strcmp(c, "AT+AUDIO=1") == 0) {\n\t\tpol_on = true;\n\t} else if (strcmp(c, "AT+AUDIO=0") == 0) {\n\t\tpol_on = false;\n'
	 '\t} else if (strncmp(c, "AT+SPKGAIN=", 11) == 0) {\n\t\tpol_vol_done = vol;\n\t} else if (pol_step < 3) {\n\t\tpol_step++;\n\t}\n}\n\n'
	 'static bool send_stop(void)\n'),
	('\tchar cmd[24];\n\tswitch (op) {',
	 '\tif (op == ATMODULE_OP_NONE && scanning == 0) {\n\t\tpolicy_step(now);\n\t\treturn;\n\t}\n\tchar cmd[24];\n\tswitch (op) {'),
])
# UI service: the settings, the poll from the UI task, the volume button
edit('core/ui/ui_svc.h', [
	('\tUI_SET_BT_KEY_LAST = UI_SET_BT_KEY_FIRST + 7,\n',
	 '\tUI_SET_BT_KEY_LAST = UI_SET_BT_KEY_FIRST + 7,\n\tUI_SET_BT_AUDIO,\t// mic audio: 0 Off, 1 On receive, 2 Always on\n\tUI_SET_BT_VOLUME,\t// mic speaker volume 0..31 (the module'"'"'s SPKGAIN)\n'),
	('int ui_svc_bluetooth_audio(uint8_t seq);\n',
	 'int ui_svc_bluetooth_audio(uint8_t seq);\n'
	 '#define UI_BTFN_VOL_UP\t200\t// a speaker-mic button function past the keyassign table: the mic volume up or down\n'
	 '#define UI_BTFN_VOL_DOWN\t201\n'
	 'void ui_svc_bluetooth_audio_poll(bool receiving);\t// from the UI task each pass: keeps the mic audio as the settings say\n'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK int ui_svc_bluetooth_audio(uint8_t seq) { (void)seq; return -1; }',
	 'WEAK int ui_svc_bluetooth_audio(uint8_t seq) { (void)seq; return -1; }\nWEAK void ui_svc_bluetooth_audio_poll(bool receiving) { (void)receiving; }'),
])
edit('core/ui/ui_svc_storage.c', [
	('\t\tuint8_t n = (uint8_t)(id - UI_SET_BT_KEY_FIRST);\n\t\tsettings_read(&st);\n\t\treturn keyassign_bt_fn((st.bt_keys[n / 2u] >> (4u * (n & 1u))) & 15u);\n\t}\n',
	 '\t\tuint8_t n = (uint8_t)(id - UI_SET_BT_KEY_FIRST);\n\t\tsettings_read(&st);\n'
	 '\t\tuint8_t nib = (st.bt_keys[n / 2u] >> (4u * (n & 1u))) & 15u;\n'
	 '\t\tif ((st.bt_keyx >> n) & 1u) {\n\t\t\treturn nib == 1 ? UI_BTFN_VOL_UP : nib == 2 ? UI_BTFN_VOL_DOWN : (int32_t)KEYFN_DEFAULT;\n\t\t}\n'
	 '\t\treturn keyassign_bt_fn(nib);\n\t}\n'
	 '\tcase UI_SET_BT_AUDIO: {\n\t\tuint8_t m = settings_bt_audio() & 3u;\n\t\treturn m <= 2 ? m : 0;\n\t}\n'
	 '\tcase UI_SET_BT_VOLUME: {\n\t\tuint8_t v = settings_bt_audio();\n\t\treturn (v & 128u) ? (v >> 2) & 31u : 25;\n\t}\n'),
	('\t\tuint8_t n = (uint8_t)(id - UI_SET_BT_KEY_FIRST), idx = value > 0 && value < KEYFN_COUNT ?\n\t\t\tkeyassign_bt_index((uint8_t)value) : 0, sh = (uint8_t)(4u * (n & 1u));\n'
	 '\t\tif (value != 0 && idx == 0) {\n\t\t\treturn false;\t// a function a mic button can\'t run\n\t\t}\n'
	 '\t\tst = settings_begin();\n'
	 '\t\tst->bt_keys[n / 2u] = (uint8_t)((st->bt_keys[n / 2u] & ~(15u << sh)) | (idx << sh));\n'
	 '\t\tsettings_end(hal_millis());\n\t\treturn true;\n\t}\n',
	 '\t\tuint8_t n = (uint8_t)(id - UI_SET_BT_KEY_FIRST), sh = (uint8_t)(4u * (n & 1u)), ext = 0, idx;\n'
	 '\t\tif (value == UI_BTFN_VOL_UP || value == UI_BTFN_VOL_DOWN) {\n\t\t\text = 1;\n\t\t\tidx = value == UI_BTFN_VOL_UP ? 1 : 2;\n'
	 '\t\t} else {\n\t\t\tidx = value > 0 && value < KEYFN_COUNT ? keyassign_bt_index((uint8_t)value) : 0;\n\t\t}\n'
	 '\t\tif (value != 0 && idx == 0) {\n\t\t\treturn false;\t// a function a mic button can\'t run\n\t\t}\n'
	 '\t\tst = settings_begin();\n'
	 '\t\tst->bt_keys[n / 2u] = (uint8_t)((st->bt_keys[n / 2u] & ~(15u << sh)) | (idx << sh));\n'
	 '\t\tst->bt_keyx = (uint8_t)((st->bt_keyx & ~(1u << n)) | ((unsigned)ext << n));\n'
	 '\t\tsettings_end(hal_millis());\n\t\treturn true;\n\t}\n'
	 '\tcase UI_SET_BT_AUDIO: {\n\t\tuint8_t v = settings_bt_audio();\n'
	 '\t\tsettings_set_bt_audio((uint8_t)((v & ~3u) | (value >= 0 && value <= 2 ? (unsigned)value : 0u)), hal_millis());\n\t\treturn true;\n\t}\n'
	 '\tcase UI_SET_BT_VOLUME: {\n\t\tuint8_t v = settings_bt_audio();\n\t\tunsigned vol = value < 0 ? 0u : value > 31 ? 31u : (unsigned)value;\n'
	 '\t\tsettings_set_bt_audio((uint8_t)((v & 3u) | (vol << 2) | 128u), hal_millis());\n\t\treturn true;\n\t}\n'),
	('uint8_t ui_svc_bluetooth_key(void)\n{',
	 '// A mic button that steps the mic volume (2 of 31 a press): no settings_t copy, this runs under the UI task\'s deepest chain\n'
	 'static void bt_volume_step(int d)\n{\n\tuint8_t v = settings_bt_audio();\n\tint vol = (v & 128u) ? (v >> 2) & 31 : 25;\n'
	 '\tvol = vol + d < 0 ? 0 : vol + d > 31 ? 31 : vol + d;\n'
	 '\tsettings_set_bt_audio((uint8_t)((v & 3u) | ((unsigned)vol << 2) | 128u), hal_millis());\n}\n\n'
	 'void ui_svc_bluetooth_audio_poll(bool receiving)\n{\n'
	 '\tstatic uint32_t next;\n\tstatic uint8_t cfg;\n\tuint32_t now = hal_millis();\n'
	 '\tif ((int32_t)(now - next) >= 0) {\n\t\tnext = now + 250u;\n\t\tcfg = settings_bt_audio();\n\t}\n'
	 '\tatmodule_stream_policy((uint8_t)(cfg & 3u), (cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u, receiving);\n}\n\n'
	 'uint8_t ui_svc_bluetooth_key(void)\n{'),
	('\treturn keyassign_action((uint8_t)ui_svc_setting_get((uint8_t)(UI_SET_BT_KEY_FIRST + code - 1u)));\n',
	 '\tint32_t fn = ui_svc_setting_get((uint8_t)(UI_SET_BT_KEY_FIRST + code - 1u));\n'
	 '\tif (fn == UI_BTFN_VOL_UP || fn == UI_BTFN_VOL_DOWN) {\n\t\tbt_volume_step(fn == UI_BTFN_VOL_UP ? 2 : -2);\n\t\treturn ACT_NONE;\n\t}\n'
	 '\treturn keyassign_action((uint8_t)fn);\n'),
])
edit('core/ui/ui.c', [
	('\t\tnow = hal_millis();\n\t\ts = radio_view_serial();\n',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n\t\tui_svc_bluetooth_audio_poll(view.state == RS_RX);\n#endif\n\t\tnow = hal_millis();\n\t\ts = radio_view_serial();\n'),
])
edit('core/ui/ui_menus.c', [
	('KEYFN_MONITOR_TOGGLE, KEYFN_SCAN_SKIP };', 'KEYFN_MONITOR_TOGGLE, KEYFN_SCAN_SKIP, UI_BTFN_VOL_UP, UI_BTFN_VOL_DOWN };'),
	('TRN(KEYFN_VALUE_SCAN_SKIP, "Scan skip") };\n// Settings > Bluetooth.',
	 'TRN(KEYFN_VALUE_SCAN_SKIP, "Scan skip"),\n\tTRN(BT_FN_VOL_UP, "Mic volume up"), TRN(BT_FN_VOL_DOWN, "Mic volume down") };\n'
	 'static const int16_t v_btaudio[] = { 0, 1, 2 };\n'
	 'static const tr_id_t n_btaudio[] = { TRN(BT_AUDIO_MODE_OFF, "Off"), TRN(BT_AUDIO_MODE_RX, "On receive"), TRN(BT_AUDIO_MODE_ALWAYS, "Always on") };\n'
	 '// Settings > Bluetooth.'),
	('\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n};',
	 '\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n'
	 '\tLIST(TRN(SET_ROW_BT_MIC_AUDIO, "Mic audio"), "speaker mic headset sound receive hiss", UI_SET_BT_AUDIO, v_btaudio, n_btaudio),\n'
	 '\tNUMBER(TRN(SET_ROW_BT_MIC_VOLUME, "Mic volume"), "speaker mic headset loudness gain", UI_SET_BT_VOLUME, 0, 31, 1, NULL),\n};'),
	('(s->id == UI_SET_HOST_PORT || (s->id >= UI_SET_BT_KEY_FIRST && s->id <= UI_SET_BT_KEY_LAST))) ||',
	 '(s->id == UI_SET_HOST_PORT || s->id == UI_SET_BT_AUDIO || (s->id >= UI_SET_BT_KEY_FIRST && s->id <= UI_SET_BT_KEY_LAST))) ||\n'
	 '\t    (s->type == ST_NUMBER && s->id == UI_SET_BT_VOLUME) ||'),
])

# ---- mic volume frames and a shorter receive tail ----
# With a call audio link up the mic turns B1 and B2 into its own volume keys: B1 sends C:FN3=P, C:FN3=R, C:VP*, B2 sends
# C:FN2=P, C:FN2=R, C:VM* (no =SHORT), seen on hardware. The two frames count as a short press of B1 and B2, so what they are
# assigned to runs in that mode too.
edit('drivers/bt/atmodule/atmodule.c', [
	('\t} else if (strcmp(t, "C:SOS*") == 0) {\n\t\tkey_push(s, 8);\n\t}\n',
	 '\t} else if (strcmp(t, "C:SOS*") == 0) {\n\t\tkey_push(s, 8);\n\t} else if (strcmp(t, "C:VP*") == 0) {\n\t\tkey_push(s, 1);\n'
	 '\t} else if (strcmp(t, "C:VM*") == 0) {\n\t\tkey_push(s, 3);\n\t}\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('#define POL_TAIL_MS 1500u', '#define POL_TAIL_MS 1u\t// the audio link closes as soon as the radio stops receiving'),
])


# ---- two more probe rows: read back the speaker and mic gain the module holds (the module refuses a speaker gain above 31) ----
edit('drivers/bt/atmodule/atmodule.h', [
	('#define ATMODULE_AUDIO_SEQS 16', '#define ATMODULE_AUDIO_SEQS 18'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('"AT+SPKGAIN=5", "AT+SPKGAIN=15", "AT+SPKGAIN=31",\n', '"AT+SPKGAIN=5", "AT+SPKGAIN=15", "AT+SPKGAIN=31", "AT+SPKGAIN?", "AT+MICGAIN?",\n'),
	('{ 13, 0xff }, { 14, 0xff },\t// mic off, speaker off, audio off, speaker gain 5, 15, 31\n',
	 '{ 13, 0xff }, { 14, 0xff },\t// mic off, speaker off, audio off, speaker gain 5, 15, 31\n\t{ 15, 0xff }, { 16, 0xff },\t// ask speaker gain, ask mic gain\n'),
])
edit('core/ui/ui_menus.c', [
	('{ TRN(BT_AUDIO_SPKG_31, "Speaker gain 31"), "SPKGAIN=31" },\n};',
	 '{ TRN(BT_AUDIO_SPKG_31, "Speaker gain 31"), "SPKGAIN=31" },\n'
	 '\t{ TRN(BT_AUDIO_SPK_ASK, "Ask speaker gain"), "SPKGAIN?" }, { TRN(BT_AUDIO_MIC_ASK, "Ask mic gain"), "MICGAIN?" },\n};'),
])


# ---- a longer raw log: the module's last 8 lines (was 3) on the Devices and Audio test screens ----
edit('drivers/bt/atmodule/atmodule.h', [
	('\tchar raw[3][33];\t// the last lines the module sent (not DATA, not accessory events), shown on screen',
	 '\tchar raw[8][33];\t// the last lines the module sent (not DATA, not accessory events), shown on screen'),
	('void atmodule_stream_peer(char *out, size_t len);',
	 'void atmodule_stream_peer(char *out, size_t len);\nbool atmodule_stream_peer_present(void);\t// a device is connected (the module reported +CONN and no +DISC since)'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('\ts->raw_at = (uint8_t)((s->raw_at + 1u) % 3u);\n\tif (s->raw_count < 3) {',
	 '\ts->raw_at = (uint8_t)((s->raw_at + 1u) % 8u);\n\tif (s->raw_count < 8) {'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('state.raw[(state.raw_at + 3u - 1u - newest_first) % 3u]', 'state.raw[(state.raw_at + 8u - 1u - newest_first) % 8u]'),
	('void atmodule_stream_log(uint8_t newest_first, char *out, size_t len)',
	 'bool atmodule_stream_peer_present(void)\n{\n\treturn bound && state.peer[0] != 0;\n}\n\nvoid atmodule_stream_log(uint8_t newest_first, char *out, size_t len)'),
])
edit('core/ui/ui_svc.h', [
	('\tchar log[3][33];\t// newest first, "" = none', '\tchar log[UI_BT_LOG][33];\t// newest first, "" = none'),
	('#define UI_BT_DEVICES 6\n', '#define UI_BT_DEVICES 6\n#define UI_BT_LOG 8\t// the module lines kept for the screens\n'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tfor (uint8_t i = 0; i < 3; i++) {\n\t\tatmodule_stream_log(i, d->log[i], sizeof d->log[i]);',
	 '\tfor (uint8_t i = 0; i < UI_BT_LOG; i++) {\n\t\tatmodule_stream_log(i, d->log[i], sizeof d->log[i]);'),
])
edit('core/ui/ui_menus.c', [
	('\twhile (n < 3 && btd.log[n][0] != 0)', '\twhile (n < UI_BT_LOG && btd.log[n][0] != 0)'),
])

# ---- Radio speaker: the radio's own speaker amplifier off while a mic is connected and its audio is on ----
# The flag lives in a free bit of w2_extras (bit 2), so the settings record keeps its size
edit('core/settings/settings.h', [
	('void settings_set_bt_audio(uint8_t v, uint32_t now_ms);',
	 'void settings_set_bt_audio(uint8_t v, uint32_t now_ms);\nbool settings_bt_spk_off(void);\t// Bluetooth: the radio\'s speaker off while a mic is connected with its audio on\nvoid settings_set_bt_spk_off(bool off, uint32_t now_ms);'),
])
edit('core/settings/settings.c', [
	('settings_t *settings_begin(void)\n{',
	 'bool settings_bt_spk_off(void)\n{\n\tstorage_quick_lock();\n\tensure();\n\tbool off = (live.w2_extras & 4u) != 0;\n\tstorage_quick_unlock();\n\treturn off;\n}\n\n'
	 'void settings_set_bt_spk_off(bool off, uint32_t now_ms)\n{\n\tsettings_t *st = settings_begin();\n'
	 '\tst->w2_extras = (uint8_t)(off ? (st->w2_extras | 4u) : (st->w2_extras & ~4u));\n\tsettings_end(now_ms);\n}\n\n'
	 'settings_t *settings_begin(void)\n{'),
])
edit('core/ui/ui_svc.h', [
	('\tUI_SET_BT_VOLUME,\t// mic speaker volume 0..31 (the module\'s SPKGAIN)\n',
	 '\tUI_SET_BT_VOLUME,\t// mic speaker volume 0..31 (the module\'s SPKGAIN)\n\tUI_SET_BT_SPK,\t// the radio\'s speaker: 0 Normal, 1 off while a mic is connected with its audio on\n'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tcase UI_SET_BT_VOLUME: {\n\t\tuint8_t v = settings_bt_audio();\n\t\treturn (v & 128u) ? (v >> 2) & 31u : 25;\n\t}\n',
	 '\tcase UI_SET_BT_VOLUME: {\n\t\tuint8_t v = settings_bt_audio();\n\t\treturn (v & 128u) ? (v >> 2) & 31u : 25;\n\t}\n'
	 '\tcase UI_SET_BT_SPK:\n\t\treturn settings_bt_spk_off() ? 1 : 0;\n'),
	('\tcase UI_SET_BT_VOLUME: {\n\t\tuint8_t v = settings_bt_audio();\n\t\tunsigned vol =',
	 '\tcase UI_SET_BT_SPK:\n\t\tsettings_set_bt_spk_off(value == 1, hal_millis());\n\t\treturn true;\n'
	 '\tcase UI_SET_BT_VOLUME: {\n\t\tuint8_t v = settings_bt_audio();\n\t\tunsigned vol ='),
	# the poll: work out the speaker mute at the same 250 ms step as the settings
	('\tstatic uint32_t next;\n\tstatic uint8_t cfg;\n\tuint32_t now = hal_millis();\n\tif ((int32_t)(now - next) >= 0) {\n\t\tnext = now + 250u;\n\t\tcfg = settings_bt_audio();\n\t}\n',
	 '\tstatic uint32_t next;\n\tstatic uint8_t cfg;\n\tstatic bool muted;\n\tuint32_t now = hal_millis();\n\tif ((int32_t)(now - next) >= 0) {\n\t\tnext = now + 250u;\n\t\tcfg = settings_bt_audio();\n'
	 '\t\tbool mute = (cfg & 3u) != 0 && atmodule_stream_peer_present() && settings_bt_spk_off();\n'
	 '\t\tif (mute != muted) {\n\t\t\tmuted = mute;\n\t\t\tradio_speaker_mute(mute);\n\t\t}\n\t}\n'),
])
edit('core/ui/ui_svc.h', [
	('void ui_svc_bluetooth_audio_poll(bool receiving);',
	 'void ui_svc_bluetooth_audio_poll(bool receiving);\nvoid radio_speaker_mute(bool on);\t// the radio\'s speaker amplifier off (a mic plays the audio instead); the board\'s'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void ui_svc_bluetooth_audio_poll(bool receiving) { (void)receiving; }',
	 'WEAK void ui_svc_bluetooth_audio_poll(bool receiving) { (void)receiving; }\nWEAK void radio_speaker_mute(bool on) { (void)on; }'),
])
edit('boards/dm32/radio_dm32.c', [
	('static void amp_pin(void)\n{\n\tbool gate = BOARD_DMR_AMP_GATE && amp_gate_quiet == AMP_GATE_HOLD && amp_users == AMP_PCM;\n',
	 'static volatile bool bt_spk_mute;\t// a Bluetooth mic plays the audio: the speaker amplifier stays off\n\n'
	 'static void amp_pin(void)\n{\n\tbool gate = BOARD_DMR_AMP_GATE && amp_gate_quiet == AMP_GATE_HOLD && amp_users == AMP_PCM;\n\tgate = gate || bt_spk_mute;\n'),
	('static void amp(uint8_t who, bool on)\n{',
	 'void radio_speaker_mute(bool on)\n{\n\tuint32_t s = hrc_irq_save();\n\tbt_spk_mute = on;\n\tamp_pin();\n\thrc_irq_restore(s);\n}\n\nstatic void amp(uint8_t who, bool on)\n{'),
])
edit('core/ui/ui_menus.c', [
	('static const int16_t v_btaudio[] = { 0, 1, 2 };',
	 'static const int16_t v_btspk[] = { 0, 1 };\n'
	 'static const tr_id_t n_btspk[] = { TRN(BT_SPK_NORMAL, "Normal"), TRN(BT_SPK_OFF_WITH_MIC, "Off with mic") };\n'
	 'static const int16_t v_btaudio[] = { 0, 1, 2 };'),
	('\tNUMBER(TRN(SET_ROW_BT_MIC_VOLUME, "Mic volume"), "speaker mic headset loudness gain", UI_SET_BT_VOLUME, 0, 31, 1, NULL),\n};',
	 '\tNUMBER(TRN(SET_ROW_BT_MIC_VOLUME, "Mic volume"), "speaker mic headset loudness gain", UI_SET_BT_VOLUME, 0, 31, 1, NULL),\n'
	 '\tLIST(TRN(SET_ROW_BT_RADIO_SPEAKER, "Radio speaker"), "speaker mute radio amplifier mic headset", UI_SET_BT_SPK, v_btspk, n_btspk),\n};'),
	('s->id == UI_SET_BT_AUDIO || (s->id >= UI_SET_BT_KEY_FIRST', 's->id == UI_SET_BT_AUDIO || s->id == UI_SET_BT_SPK || (s->id >= UI_SET_BT_KEY_FIRST'),
])

# ---- Mic PTT: the speaker mic's PTT button keys the radio (Settings > Bluetooth > Mic PTT, default Off) ----
# Flag: w2_extras bit 3. Keying goes through input_inject_ptt (the same path the web control uses), which lets go by itself
# after INPUT_INJECT_MAX_MS, so one press can never hold the transmitter longer than that. A lost link, a disconnect or
# switching the row off releases it at once (the driver clears its PTT state when the link drops).
edit('drivers/bt/atmodule/atmodule.h', [
	('bool atmodule_stream_peer_present(void);',
	 'bool atmodule_stream_peer_present(void);\nbool atmodule_stream_ptt(void);\t// a device is connected and its PTT button is down'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('bool atmodule_stream_peer_present(void)\n{\n\treturn bound && state.peer[0] != 0;\n}\n',
	 'bool atmodule_stream_peer_present(void)\n{\n\treturn bound && state.peer[0] != 0;\n}\n\nbool atmodule_stream_ptt(void)\n{\n\treturn bound && state.peer[0] != 0 && state.ptt_down;\n}\n'),
])
edit('core/settings/settings.h', [
	('void settings_set_bt_spk_off(bool off, uint32_t now_ms);',
	 'void settings_set_bt_spk_off(bool off, uint32_t now_ms);\nbool settings_bt_ptt(void);\t// Bluetooth: the speaker mic\'s PTT button keys the radio\nvoid settings_set_bt_ptt(bool on, uint32_t now_ms);'),
])
edit('core/settings/settings.c', [
	('settings_t *settings_begin(void)\n{',
	 'bool settings_bt_ptt(void)\n{\n\tstorage_quick_lock();\n\tensure();\n\tbool on = (live.w2_extras & 8u) != 0;\n\tstorage_quick_unlock();\n\treturn on;\n}\n\n'
	 'void settings_set_bt_ptt(bool on, uint32_t now_ms)\n{\n\tsettings_t *st = settings_begin();\n'
	 '\tst->w2_extras = (uint8_t)(on ? (st->w2_extras | 8u) : (st->w2_extras & ~8u));\n\tsettings_end(now_ms);\n}\n\n'
	 'settings_t *settings_begin(void)\n{'),
])
edit('core/ui/ui_svc.h', [
	('\tUI_SET_BT_SPK,\t// the radio\'s speaker: 0 Normal, 1 off while a mic is connected with its audio on\n',
	 '\tUI_SET_BT_SPK,\t// the radio\'s speaker: 0 Normal, 1 off while a mic is connected with its audio on\n\tUI_SET_BT_PTT,\t// the speaker mic\'s PTT button keys the radio: 0 Off, 1 On\n'),
	('void radio_speaker_mute(bool on);',
	 'void radio_accessory_ptt(bool down);\t// key or release the radio for the speaker mic (bounded: it lets go by itself)\nvoid radio_speaker_mute(bool on);'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void radio_speaker_mute(bool on) { (void)on; }',
	 'WEAK void radio_speaker_mute(bool on) { (void)on; }\nWEAK void radio_accessory_ptt(bool down) { (void)down; }'),
])
edit('core/ui/ui_svc_radio.c', [
	('#include "input/input.h"',
	 '#include "input/input.h"\n\nvoid radio_accessory_ptt(bool down)\n{\n\t(void)input_inject_ptt(down, 0);\n}\n'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tcase UI_SET_BT_SPK:\n\t\treturn settings_bt_spk_off() ? 1 : 0;\n',
	 '\tcase UI_SET_BT_SPK:\n\t\treturn settings_bt_spk_off() ? 1 : 0;\n\tcase UI_SET_BT_PTT:\n\t\treturn settings_bt_ptt() ? 1 : 0;\n'),
	('\tcase UI_SET_BT_SPK:\n\t\tsettings_set_bt_spk_off(value == 1, hal_millis());\n\t\treturn true;\n',
	 '\tcase UI_SET_BT_SPK:\n\t\tsettings_set_bt_spk_off(value == 1, hal_millis());\n\t\treturn true;\n\tcase UI_SET_BT_PTT:\n\t\tsettings_set_bt_ptt(value == 1, hal_millis());\n\t\treturn true;\n'),
	('\tstatic bool muted;\n\tuint32_t now = hal_millis();\n',
	 '\tstatic bool muted, ptt_en, keyed;\n\tuint32_t now = hal_millis();\n'),
	('\t\tbool mute = (cfg & 3u) != 0 && atmodule_stream_peer_present() && settings_bt_spk_off();\n',
	 '\t\tptt_en = settings_bt_ptt();\n\t\tbool mute = (cfg & 3u) != 0 && atmodule_stream_peer_present() && settings_bt_spk_off();\n'),
	('\tatmodule_stream_policy((uint8_t)(cfg & 3u),',
	 '\tbool want = ptt_en && atmodule_stream_ptt();\n\tif (want != keyed) {\t// a press keys the radio, a release, a lost link or switching the row off lets go\n\t\tkeyed = want;\n\t\tradio_accessory_ptt(want);\n\t}\n\tatmodule_stream_policy((uint8_t)(cfg & 3u),'),
])
edit('core/ui/ui_menus.c', [
	('static const int16_t v_btaudio[] = { 0, 1, 2 };',
	 'static const int16_t v_btptt[] = { 0, 1 };\n'
	 'static const tr_id_t n_btptt[] = { TRN(BT_PTT_OFF, "Off"), TRN(BT_PTT_ON, "On") };\n'
	 'static const int16_t v_btaudio[] = { 0, 1, 2 };'),
	('UI_SET_BT_SPK, v_btspk, n_btspk),\n};',
	 'UI_SET_BT_SPK, v_btspk, n_btspk),\n\tLIST(TRN(SET_ROW_BT_MIC_PTT, "Mic PTT"), "ptt transmit key speaker mic headset", UI_SET_BT_PTT, v_btptt, n_btptt),\n};'),
	('s->id == UI_SET_BT_SPK || (s->id >= UI_SET_BT_KEY_FIRST', 's->id == UI_SET_BT_SPK || s->id == UI_SET_BT_PTT || (s->id >= UI_SET_BT_KEY_FIRST'),
])

# ---- Mic PTT hold limit 60 s (the mic lets go by itself; every other injected hold stays at 10 s) ----
edit('core/input/input.h', [
	('#define INPUT_INJECT_GAP_MS	40u',
	 '#define INPUT_PTT_ACCESSORY_MS	60000u	// longest hold input_inject_ptt accepts (a Bluetooth mic\'s PTT); the other callers stay at INPUT_INJECT_MAX_MS\n#define INPUT_INJECT_GAP_MS	40u'),
])
edit('core/input/input_task.c', [
	('\tif (action == ACT_PTT) {\n\t\treturn input_inject_ptt(true, hold_ms);\n\t}',
	 '\tif (action == ACT_PTT) {\n\t\treturn input_inject_ptt(true, hold_ms > INPUT_INJECT_MAX_MS ? INPUT_INJECT_MAX_MS : hold_ms);\n\t}'),
	('\tif (max_ms == 0 || max_ms > INPUT_INJECT_MAX_MS) {\n\t\tmax_ms = INPUT_INJECT_MAX_MS;\n\t}\n\ttaskENTER_CRITICAL();\n\tif (down) {',
	 '\tif (max_ms == 0) {\n\t\tmax_ms = INPUT_INJECT_MAX_MS;\n\t} else if (max_ms > INPUT_PTT_ACCESSORY_MS) {\n\t\tmax_ms = INPUT_PTT_ACCESSORY_MS;\n\t}\n\ttaskENTER_CRITICAL();\n\tif (down) {'),
])
edit('core/ui/ui_svc_radio.c', [
	('\t(void)input_inject_ptt(down, 0);', '\t(void)input_inject_ptt(down, INPUT_PTT_ACCESSORY_MS);'),
])

# ---- Bluetooth mic voice into transmit (bench result: pin 0x52 high routes the mic's voice, with the audio link open) ----
# While the mic's PTT keys the radio and the module's audio link is open, pin 0x52 goes high; it is low at every other time. In
# On receive mode the key press also opens the audio link, which closes again a moment after the release
edit('drivers/bt/atmodule/atmodule.h', [
	('bool atmodule_stream_ptt(void);',
	 'bool atmodule_stream_ptt(void);\nbool atmodule_stream_audio_open(void);\t// the audio link has been opened and not closed since'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('bool atmodule_stream_ptt(void)\n{\n\treturn bound && state.peer[0] != 0 && state.ptt_down;\n}\n',
	 'bool atmodule_stream_ptt(void)\n{\n\treturn bound && state.peer[0] != 0 && state.ptt_down;\n}\n\nbool atmodule_stream_audio_open(void)\n{\n\treturn bound && state.peer[0] != 0 && pol_on;\n}\n'),
])
edit('core/ui/ui_svc.h', [
	('void radio_bt_mic_source_placeholder(void);', ''),
]) if False else None
edit('core/ui/ui_svc.h', [
	('void radio_accessory_ptt(bool down);',
	 'void radio_bt_mic_select(bool bt);\t// the transmit audio comes from the Bluetooth mic (true) or the radio\'s own mic; the board\'s\nvoid radio_accessory_ptt(bool down);'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void radio_accessory_ptt(bool down) { (void)down; }',
	 'WEAK void radio_accessory_ptt(bool down) { (void)down; }\nWEAK void radio_bt_mic_select(bool bt) { (void)bt; }'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tstatic bool muted, ptt_en, keyed;\n',
	 '\tstatic bool muted, ptt_en, keyed, bt_mic;\n'),
	('\t\tradio_accessory_ptt(want);\n\t}\n',
	 '\t\tradio_accessory_ptt(want);\n\t}\n'
	 '\tbool src = keyed && atmodule_stream_audio_open();\t// the Bluetooth mic feeds the transmitter only with its audio link open\n'
	 '\tif (src != bt_mic) {\n\t\tbt_mic = src;\n\t\tradio_bt_mic_select(src);\n\t}\n'),
	('(cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u, receiving);',
	 '(cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u, receiving || keyed);'),
])
edit('boards/dm32/radio_dm32.c', [
	('void radio_speaker_mute(bool on)\n{',
	 '// Pin 0x52 high takes the transmit audio from the Bluetooth module\'s mic output instead of the radio\'s own mic (bench result\n'
	 '// on the DM-36). The stock firmware starts it low, and so does board_io_init\n'
	 'void radio_bt_mic_select(bool bt)\n{\n\thrc_pin_write(0x52, bt);\n}\n\nvoid radio_speaker_mute(bool on)\n{'),
])

# ---- Pin 0x52 only while the radio is really transmitting (after the talk permit tone, which the Bluetooth mic must hear) ----
# The UI asks for the Bluetooth mic while the mic's PTT is held with its audio link open; the board applies it from the moment
# the transmitter is keyed (the talk permit tone plays before that) until the radio leaves transmit
edit('boards/dm32/radio_dm32.c', [
	('static bool transmitting;\n',
	 'static bool transmitting;\nstatic volatile bool bt_mic_want;\t// a Bluetooth mic should feed the transmitter (pin 0x52), once the radio transmits\nstatic void bt_mic_pin(void);\n'),
	('\thrc_dac_b_power(true);\n\ttransmitting = true;\n',
	 '\thrc_dac_b_power(true);\n\ttransmitting = true;\n\tbt_mic_pin();\n'),
	('\ttransmitting = false;\n\tring_play();\n',
	 '\ttransmitting = false;\n\tbt_mic_pin();\n\tring_play();\n'),
	('\ttransmitting = false;\n\trx_gate();\n\tspeaker_source();\n\treturn true;\n',
	 '\ttransmitting = false;\n\tbt_mic_pin();\n\trx_gate();\n\tspeaker_source();\n\treturn true;\n'),
	('void radio_bt_mic_select(bool bt)\n{\n\thrc_pin_write(0x52, bt);\n}\n',
	 'static void bt_mic_pin(void)\n{\n\thrc_pin_write(0x52, bt_mic_want && transmitting);\n}\n\n'
	 'void radio_bt_mic_select(bool bt)\n{\n\tbt_mic_want = bt;\n\tbt_mic_pin();\n}\n'),
])

# ---- Mic switch delay and a quiet mic speaker while you talk ----
# Pin 0x52 (and the mic speaker's silence) waits this long after the transmitter keys, so the whole talk permit tone gets
# through (the Bluetooth link adds delay of its own). While the Bluetooth mic feeds the transmitter its speaker gain is 0, so
# its speaker doesn't hiss while you talk; the volume comes back when the transmission ends.
# Stored in settings_t's unused reserved_pin[0]: 0 = the default 300 ms, n = (n - 1) * 50 ms
edit('core/settings/settings.h', [
	('\tuint8_t reserved_pin[2];',
	 '\tuint8_t bt_mic_delay;\t// Settings > Bluetooth > Mic switch delay: 0 = the default 300 ms, n = (n - 1) * 50 ms\n\tuint8_t reserved_pin;'),
	('void settings_set_bt_ptt(bool on, uint32_t now_ms);',
	 'void settings_set_bt_ptt(bool on, uint32_t now_ms);\nuint16_t settings_bt_mic_delay(void);\t// Bluetooth: ms after the transmitter keys before the speaker mic takes over\nvoid settings_set_bt_mic_delay(uint16_t ms, uint32_t now_ms);'),
])
edit('core/settings/settings.c', [
	('settings_t *settings_begin(void)\n{',
	 'uint16_t settings_bt_mic_delay(void)\n{\n\tstorage_quick_lock();\n\tensure();\n\tuint8_t v = live.bt_mic_delay;\n\tstorage_quick_unlock();\n\treturn v == 0 || v > 41 ? 300u : (uint16_t)((v - 1u) * 50u);\n}\n\n'
	 'void settings_set_bt_mic_delay(uint16_t ms, uint32_t now_ms)\n{\n\tsettings_t *st = settings_begin();\n'
	 '\tst->bt_mic_delay = (uint8_t)((ms > 2000u ? 2000u : ms) / 50u + 1u);\n\tsettings_end(now_ms);\n}\n\n'
	 'settings_t *settings_begin(void)\n{'),
])
edit('core/ui/ui_svc.h', [
	('\tUI_SET_BT_PTT,\t// the speaker mic\'s PTT button keys the radio: 0 Off, 1 On\n',
	 '\tUI_SET_BT_PTT,\t// the speaker mic\'s PTT button keys the radio: 0 Off, 1 On\n\tUI_SET_BT_MICDELAY,\t// ms after the transmitter keys before the speaker mic takes over\n'),
	('void radio_bt_mic_select(bool bt);',
	 'int32_t radio_tx_age_ms(void);\t// ms since the transmitter keyed, -1 when it is not keyed; the board\'s\nvoid radio_bt_mic_select(bool bt);'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void radio_bt_mic_select(bool bt) { (void)bt; }',
	 'WEAK void radio_bt_mic_select(bool bt) { (void)bt; }\nWEAK int32_t radio_tx_age_ms(void) { return -1; }'),
])
edit('boards/dm32/radio_dm32.c', [
	('static volatile bool bt_mic_want;',
	 'static uint32_t tx_start_ms;\t// when the transmitter keyed\nstatic volatile bool bt_mic_want;'),
	('\ttransmitting = true;\n\tbt_mic_pin();\n',
	 '\ttransmitting = true;\n\ttx_start_ms = hal_millis();\n\tbt_mic_pin();\n'),
	('void radio_bt_mic_select(bool bt)\n{',
	 'int32_t radio_tx_age_ms(void)\n{\n\treturn transmitting ? (int32_t)(hal_millis() - tx_start_ms) : -1;\n}\n\nvoid radio_bt_mic_select(bool bt)\n{'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tcase UI_SET_BT_PTT:\n\t\treturn settings_bt_ptt() ? 1 : 0;\n',
	 '\tcase UI_SET_BT_PTT:\n\t\treturn settings_bt_ptt() ? 1 : 0;\n\tcase UI_SET_BT_MICDELAY:\n\t\treturn settings_bt_mic_delay();\n'),
	('\tcase UI_SET_BT_PTT:\n\t\tsettings_set_bt_ptt(value == 1, hal_millis());\n\t\treturn true;\n',
	 '\tcase UI_SET_BT_PTT:\n\t\tsettings_set_bt_ptt(value == 1, hal_millis());\n\t\treturn true;\n\tcase UI_SET_BT_MICDELAY:\n\t\tsettings_set_bt_mic_delay((uint16_t)(value < 0 ? 0 : value), hal_millis());\n\t\treturn true;\n'),
	('\tstatic bool muted, ptt_en, keyed, bt_mic;\n', '\tstatic bool muted, ptt_en, keyed, bt_mic;\n\tstatic uint16_t mic_delay = 300;\n'),
	('\t\tptt_en = settings_bt_ptt();\n', '\t\tptt_en = settings_bt_ptt();\n\t\tmic_delay = settings_bt_mic_delay();\n'),
	('\tbool src = keyed && atmodule_stream_audio_open();',
	 '\tint32_t age = keyed ? radio_tx_age_ms() : -1;\n\tbool src = age >= (int32_t)mic_delay && atmodule_stream_audio_open();'),
	('(cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u, receiving || keyed);',
	 'src ? 0 : (cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u, receiving || keyed);'),
])
edit('core/ui/ui_menus.c', [
	('static const int16_t v_btaudio[] = { 0, 1, 2 };',
	 'static const int16_t v_btdelay[] = { 0, 100, 200, 300, 400, 500, 750, 1000 };\n'
	 'static const tr_id_t n_btdelay[] = { TRN(BT_DELAY_0, "0 ms"), TRN(BT_DELAY_100, "100 ms"), TRN(BT_DELAY_200, "200 ms"), TRN(BT_DELAY_300, "300 ms"),\n'
	 '\tTRN(BT_DELAY_400, "400 ms"), TRN(BT_DELAY_500, "500 ms"), TRN(BT_DELAY_750, "750 ms"), TRN(BT_DELAY_1000, "1000 ms") };\n'
	 'static const int16_t v_btaudio[] = { 0, 1, 2 };'),
	('UI_SET_BT_PTT, v_btptt, n_btptt),\n};',
	 'UI_SET_BT_PTT, v_btptt, n_btptt),\n\tLIST(TRN(SET_ROW_BT_MIC_DELAY, "Mic switch delay"), "mic switch delay talk permit tone bluetooth speaker", UI_SET_BT_MICDELAY, v_btdelay, n_btdelay),\n};'),
	('s->id == UI_SET_BT_PTT || (s->id >= UI_SET_BT_KEY_FIRST', 's->id == UI_SET_BT_PTT || s->id == UI_SET_BT_MICDELAY || (s->id >= UI_SET_BT_KEY_FIRST'),
])

# ---- The mic speaker is silent unless a tone or a call plays ----
# The volume's bit 7 says "quiet": the policy then turns the module's speaker off (AT+SPKEN=0), which removes its hiss; it
# turns it on again (AT+SPKEN=1) for a call or the talk permit tone. The UI keeps it on for 2 s after the radio's last sound,
# so the call end tone is heard, and quiet while the speaker mic feeds the transmitter.
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('static volatile uint8_t pol_mode, pol_vol, pol_rx;\nstatic uint8_t pol_step, pol_vol_done = 0xff;',
	 'static volatile uint8_t pol_mode, pol_vol, pol_rx;\nstatic uint8_t pol_step, pol_vol_done = 0xff, pol_spk = 0xff;'),
	('\tpol_vol = volume > 31 ? 31 : volume;',
	 '\tpol_vol = (uint8_t)((volume & 128u) | (volume & 31u));\t// bit 7: the speaker stays off'),
	('\t\tpol_vol_done = 0xff;\n\t\treturn;',
	 '\t\tpol_vol_done = 0xff;\n\t\tpol_spk = 0xff;\n\t\treturn;'),
	('\t} else if (pol_step == 2) {\n\t\tc = "AT+SPKEN=1";\n\t} else if (pol_vol_done != vol) {\n\t\tsnprintf(cmd, sizeof cmd, "AT+SPKGAIN=%u", (unsigned)vol);',
	 '\t} else if (pol_spk != ((vol & 128u) ? 0u : 1u)) {\n\t\tc = (vol & 128u) ? "AT+SPKEN=0" : "AT+SPKEN=1";\n\t} else if (pol_vol_done != (vol & 31u)) {\n\t\tsnprintf(cmd, sizeof cmd, "AT+SPKGAIN=%u", (unsigned)(vol & 31u));'),
	('\t} else if (strncmp(c, "AT+SPKGAIN=", 11) == 0) {\n\t\tpol_vol_done = vol;\n\t} else if (pol_step < 3) {',
	 '\t} else if (strncmp(c, "AT+SPKGAIN=", 11) == 0) {\n\t\tpol_vol_done = vol & 31u;\n\t} else if (strncmp(c, "AT+SPKEN=", 9) == 0) {\n\t\tpol_spk = c[9] == \'1\' ? 1u : 0u;\n\t} else if (pol_step < 2) {'),
])
edit('core/ui/ui_svc_storage.c', [
	('src ? 0 : (cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u, receiving || keyed);',
	 '(uint8_t)(((cfg & 128u) ? (uint8_t)((cfg >> 2) & 31u) : 25u) | (quiet ? 128u : 0u)), receiving || keyed);'),
	('\tif (src != bt_mic) {\n\t\tbt_mic = src;\n\t\tradio_bt_mic_select(src);\n\t}\n',
	 '\tif (src != bt_mic) {\n\t\tbt_mic = src;\n\t\tradio_bt_mic_select(src);\n\t}\n'
	 '\tbool quiet = src;\t// silent only while the speaker mic feeds the transmitter: tones and calls at other times are heard\n'),
])

# ---- On receive: open the speaker mic's audio first, then key, so the talk permit tone is heard ----
# In On receive the audio link is closed until a press. The press now opens it, and the radio keys 250 ms after it is open
# (3 s at most), so the tone plays into an open link.
edit('core/ui/ui_svc_storage.c', [
	('\tbool want = ptt_en && atmodule_stream_ptt();\n',
	 '\tstatic uint32_t press_at, open_at;\n'
	 '\tbool pressed = ptt_en && atmodule_stream_ptt();\n'
	 '\tbool open = atmodule_stream_audio_open();\n'
	 '\topen_at = !open ? 0u : open_at != 0u ? open_at : (now | 1u);\n'
	 '\tpress_at = !pressed ? 0u : press_at != 0u ? press_at : (now | 1u);\n'
	 '\t// On receive the link opens at the press: the radio keys once it has been open for 250 ms (3 s at most)\n'
	 '\tbool want = pressed && ((cfg & 3u) != 1u || (open_at != 0u && (int32_t)(now - open_at) >= 250) || (int32_t)(now - press_at) >= 3000);\n'),
	('| (quiet ? 128u : 0u)), receiving || keyed);', '| (quiet ? 128u : 0u)), receiving || pressed);'),
])

# ---- The speaker mic's Emergency button works like a Motorola's ----
# Hold it 250 ms: the radio's emergency starts (tone, alarm, then the hot mic: the speaker mic's voice is sent for the hot mic
# time) and the screen says EMERGENCY ACTIVE. A short press while it is active cancels it and clears the screen.
edit('drivers/bt/atmodule/atmodule.h', [
	('\tbool ptt_down, adata_frame;', '\tbool ptt_down, sos_down, adata_frame;'),
	('bool atmodule_stream_ptt(void);', 'bool atmodule_stream_ptt(void);\nbool atmodule_stream_sos(void);\t// the speaker mic\'s Emergency button is held down'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('s->ptt_down = s->adata_frame = false;', 's->ptt_down = s->sos_down = s->adata_frame = false;'),
	('\tif (strcmp(t, "C:SOS=SHORT") == 0) {\n\t\tkey_push(s, 7);',
	 '\tif (strcmp(t, "C:SP*") == 0) {\n\t\ts->sos_down = true;\n\t} else if (strcmp(t, "C:SR*") == 0) {\n\t\ts->sos_down = false;\n\t} else if (strcmp(t, "C:SOS=SHORT") == 0) {\n\t\tkey_push(s, 7);'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('bool atmodule_stream_audio_open(void)\n{',
	 'bool atmodule_stream_sos(void)\n{\n\treturn bound && state.peer[0] != 0 && state.sos_down;\n}\n\nbool atmodule_stream_audio_open(void)\n{'),
])
edit('core/ui/ui_svc.h', [
	('void ui_svc_bluetooth_audio_poll(bool receiving);',
	 'void ui_svc_bluetooth_audio_poll(bool receiving);\nuint8_t ui_svc_bluetooth_sos(void);\t// the speaker mic\'s Emergency button: 1 held 250 ms, 2 a short press, else 0 (once each)\nbool ui_svc_emergency_hot_mic(void);\t// the emergency call is keyed by itself'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK uint8_t ui_svc_bluetooth_key(void) { return 0; }',
	 'WEAK uint8_t ui_svc_bluetooth_key(void) { return 0; }\nWEAK uint8_t ui_svc_bluetooth_sos(void) { return 0; }\nWEAK bool ui_svc_emergency_hot_mic(void) { return false; }'),
])
edit('core/ui/ui_svc_emergency.c', [
	('void ui_svc_emergency_dismiss(void)',
	 'bool ui_svc_emergency_hot_mic(void)\n{\n\treturn dmr_emergency_state() == DMR_EMERGENCY_HOT_MIC;\n}\n\nvoid ui_svc_emergency_dismiss(void)'),
])
edit('core/ui/ui_svc_storage.c', [
	('void ui_svc_bluetooth_audio_poll(bool receiving)\n{',
	 'static volatile uint8_t sos_ev;\n\nuint8_t ui_svc_bluetooth_sos(void)\n{\n\tuint8_t e = sos_ev;\n\tsos_ev = 0;\n\treturn e;\n}\n\nvoid ui_svc_bluetooth_audio_poll(bool receiving)\n{'),
	('\tstatic uint32_t press_at, open_at;\n',
	 '\tstatic uint32_t press_at, open_at, sos_at;\n\tstatic bool sos_was, sos_fired;\n'
	 '\tbool sos = atmodule_stream_sos();\n'
	 '\tif (sos && !sos_was) {\n\t\tsos_at = now;\n\t\tsos_fired = false;\n\t}\n'
	 '\tif (sos && !sos_fired && (int32_t)(now - sos_at) >= 250) {\t// held: start the emergency\n\t\tsos_fired = true;\n\t\tsos_ev = 1;\n\t}\n'
	 '\tif (!sos && sos_was && !sos_fired) {\t// a short press\n\t\tsos_ev = 2;\n\t}\n'
	 '\tsos_was = sos;\n'),
	('\tint32_t age = keyed ? radio_tx_age_ms() : -1;\n',
	 '\tbool hot = ui_svc_emergency_hot_mic();\t// the emergency call keys itself: the speaker mic carries its voice\n'
	 '\tint32_t age = keyed || hot ? radio_tx_age_ms() : -1;\n'),
	('receiving || pressed);', 'receiving || pressed || sos || ui_svc_emergency_active());'),
])
edit('core/ui/ui_app.c', [
	('bool ui_app_bt_key(input_event_t *ev)\n{\n',
	 'bool ui_app_bt_key(input_event_t *ev)\n{\n'
	 '\tstatic bool mic_started, was_active, own_screen;\t// the speaker mic started the emergency: it shows the screen\n'
	 '\tuint8_t sos = ui_svc_bluetooth_sos();\n'
	 '\tif (sos == 1 && !ui_svc_emergency_active()) {\t// the Emergency button held: even with the keys locked\n'
	 '\t\tif (ui_svc_emergency(true)) {\n\t\t\tmic_started = true;\n\t\t} else {\n'
	 '\t\t\tui_toast(TR(EMERG_WHY_NEEDS_DMR_AND_ID, "Emergency needs a DMR channel and ID"));\n\t\t}\n'
	 '\t} else if (sos == 2 && ui_svc_emergency_active()) {\t// a short press ends it\n'
	 '\t\t(void)ui_svc_emergency(false);\n\t\tui_toast(TR(EMERG_TOAST_CANCELED, "Emergency canceled"));\n\t}\n'
	 '\tbool active = ui_svc_emergency_active();\n'
	 '\tif (active && !was_active && mic_started && stack[sp].scr != SCR_EMERGENCY) {\t// the screen says so\n'
	 '\t\temerg_id = 0;\n\t\tstrcpy(emerg_name, TR(EMERG_STATE_ACTIVE, "ACTIVE"));\n\t\tui_push(SCR_EMERGENCY, 0);\n\t\town_screen = true;\n'
	 '\t} else if (!active && was_active) {\n\t\tif (own_screen && stack[sp].scr == SCR_EMERGENCY) {\n\t\t\tui_pop();\n\t\t}\n\t\town_screen = false;\n\t\tmic_started = false;\n\t}\n'
	 '\twas_active = active;\n'),
])
edit('core/ui/ui_svc.h', [
	('UI_BEEP_BATTERY_LOW, UI_BEEP_CALL_ALERT } ui_beep_t;', 'UI_BEEP_BATTERY_LOW, UI_BEEP_CALL_ALERT, UI_BEEP_EMERGENCY } ui_beep_t;'),
])
edit('core/ui/ui_svc_radio.c', [
	('[UI_BEEP_CALL_ALERT] = BEEP_CALL_ALERT,', '[UI_BEEP_CALL_ALERT] = BEEP_CALL_ALERT, [UI_BEEP_EMERGENCY] = BEEP_EMERGENCY,'),
])
edit('core/ui/ui_app.c', [
	('\t\tif (ui_svc_emergency(true)) {\n\t\t\tmic_started = true;\n',
	 '\t\tif (ui_svc_emergency(true)) {\n\t\t\tmic_started = true;\n\t\t\tui_svc_beep(UI_BEEP_EMERGENCY);\t// the activation tone: the radio plays it for emergencies it hears, not its own\n'),
])
edit('core/ui/ui_screens.c', [
	('\tif (name != NULL && name[0] && y + L->small->h <= L->hint_y) {\n\t\tsb_init(&b, buf, sizeof buf);\n\t\tsb_str(&b, "ID ");',
	 '\tif (name != NULL && name[0] && id != 0 && y + L->small->h <= L->hint_y) {\n\t\tsb_init(&b, buf, sizeof buf);\n\t\tsb_str(&b, "ID ");'),
])

# ---- Settings > Bluetooth in folders ----
# Bluetooth: Host port, Bluetooth status, Devices, Accessory battery, then three folders. The folders are groups placed
# after Advanced (the Settings list stops before them, as it does before Zone scan speed) that these rows open.
edit('core/ui/ui_menus.c', [
	('SA_BT_KEY, SA_BT_EVENTS, SA_BT_BATT, SA_BT_DEVICES, SA_BT_AUDIO };',
	 'SA_BT_KEY, SA_BT_EVENTS, SA_BT_BATT, SA_BT_DEVICES, SA_BT_AUDIO, SA_BT_BUTTONS, SA_BT_SETTINGS, SA_BT_TESTING };'),
	('\tACTION(TRN(SET_ROW_BT_LAST_BUTTON, "Last button"), "accessory speaker mic ptt key code", SA_BT_KEY),\n'
	 '\tACTION(TRN(SET_ROW_BT_BUTTON_EVENTS, "Button events"), "accessory speaker mic count", SA_BT_EVENTS),\n'
	 '\tACTION(TRN(SET_ROW_BT_ACCESSORY_BATTERY, "Accessory battery"), "accessory speaker mic charge", SA_BT_BATT),\n',
	 '\tACTION(TRN(SET_ROW_BT_ACCESSORY_BATTERY, "Accessory battery"), "accessory speaker mic charge", SA_BT_BATT),\n'
	 '\tACTION(TRN(SET_ROW_BT_BUTTONS, "Accessory buttons"), "speaker mic button programmable emergency", SA_BT_BUTTONS),\n'
	 '\tACTION(TRN(SET_ROW_BT_SETTINGS, "Accessory settings"), "speaker mic audio volume gain ptt", SA_BT_SETTINGS),\n'
	 '\tACTION(TRN(SET_ROW_BT_TESTING, "Testing"), "speaker mic last button events audio test", SA_BT_TESTING),\n};\n'
	 '// Settings > Bluetooth > Accessory buttons\nstatic const set_item_t s_bt_buttons[] = {\n'),
	('\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n',
	 '};\n// Settings > Bluetooth > Accessory settings\nstatic const set_item_t s_bt_settings[] = {\n'),
	('UI_SET_BT_MICDELAY, v_btdelay, n_btdelay),\n};\n#endif',
	 'UI_SET_BT_MICDELAY, v_btdelay, n_btdelay),\n};\n'
	 '// Settings > Bluetooth > Testing: for troubleshooting while the Bluetooth build is finished\nstatic const set_item_t s_bt_testing[] = {\n'
	 '\tACTION(TRN(SET_ROW_BT_LAST_BUTTON, "Last button"), "accessory speaker mic ptt key code", SA_BT_KEY),\n'
	 '\tACTION(TRN(SET_ROW_BT_BUTTON_EVENTS, "Button events"), "accessory speaker mic count", SA_BT_EVENTS),\n'
	 '\tACTION(TRN(SET_ROW_BT_AUDIO_TEST, "Audio test"), "speaker mic headset sound microphone", SA_BT_AUDIO),\n};\n#endif'),
	('#define GROUPS	(sizeof groups / sizeof groups[0])\n',
	 '#define GROUPS	(sizeof groups / sizeof groups[0])\n'
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n#define BT_SUBS	3u\t// the Bluetooth folders, before Zone scan speed\n#else\n#define BT_SUBS	0u\n#endif\n'),
	('\tGROUP(TRN(TOOLS_ROW_ZONE_SCAN_SPEED, "Zone scan speed"), s_zone_scan),\n',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '\tGROUP(TRN(SET_ROW_BT_BUTTONS, "Accessory buttons"), s_bt_buttons),\n'
	 '\tGROUP(TRN(SET_ROW_BT_SETTINGS, "Accessory settings"), s_bt_settings),\n'
	 '\tGROUP(TRN(SET_ROW_BT_TESTING, "Testing"), s_bt_testing),\n#endif\n'
	 '\tGROUP(TRN(TOOLS_ROW_ZONE_SCAN_SPEED, "Zone scan speed"), s_zone_scan),\n'),
	('static uint16_t settings_count(void) { return GROUPS - 1u; }',
	 'static uint16_t settings_count(void) { return GROUPS - 1u - BT_SUBS; }'),
	('s->id == SA_BT_BATT || s->id == SA_BT_DEVICES || s->id == SA_BT_AUDIO)))\n\t\treturn board.bt_module == NULL;',
	 's->id == SA_BT_BATT || s->id == SA_BT_DEVICES || s->id == SA_BT_AUDIO || s->id == SA_BT_BUTTONS ||\n\t\t\t\t      s->id == SA_BT_SETTINGS || s->id == SA_BT_TESTING)))\n\t\treturn board.bt_module == NULL;'),
	('\t\tcase SA_BT_AUDIO: ui_push(SCR_BT_AUDIO, 0); break;\n',
	 '\t\tcase SA_BT_AUDIO: ui_push(SCR_BT_AUDIO, 0); break;\n'
	 '\t\tcase SA_BT_BUTTONS: ui_push(SCR_GROUP, GROUPS - 1u - BT_SUBS); break;\n'
	 '\t\tcase SA_BT_SETTINGS: ui_push(SCR_GROUP, GROUPS - BT_SUBS); break;\n'
	 '\t\tcase SA_BT_TESTING: ui_push(SCR_GROUP, GROUPS - BT_SUBS + 1u); break;\n'),
])

# ---- the radio's own sounds reach a speaker mic set to "on receive" ----
edit('core/radio/beep.h', [
	('bool beep_busy(void);\n',
	 'bool beep_busy(void);\n// The pattern last asked for (a beep_t, or a voice); meaningful while beep_busy\nuint8_t beep_current(void);\n'),
])
edit('core/radio/beep.c', [
	('bool beep_streaming(void)\n{',
	 'uint8_t beep_current(void)\n{\n\treturn LOAD(req_pattern);\n}\n\nbool beep_streaming(void)\n{'),
])
edit('core/ui/ui_svc.h', [
	('bool ui_svc_emergency_hot_mic(void);\t// the emergency call is keyed by itself',
	 'bool ui_svc_emergency_hot_mic(void);\t// the emergency call is keyed by itself\n'
	 'uint32_t ui_svc_bluetooth_wake(void);\t// the longest wait (ms) before a sound of the radio: a speaker mic on "on receive" opens its audio link first (0: none)\n'
	 'void ui_svc_voice_flush(bool link_ready);\t// a spoken name that waited for the audio link starts once the link has been open a moment (or after 3 s)'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void radio_speaker_mute(bool on) { (void)on; }',
	 'WEAK void radio_speaker_mute(bool on) { (void)on; }\nWEAK uint32_t ui_svc_bluetooth_wake(void) { return 0; }\nWEAK void ui_svc_voice_flush(bool link_ready) { (void)link_ready; }'),
])
edit('core/ui/ui_svc_storage.c', [
	('#include "radio/ref_trim.h"\n',
	 '#include "radio/ref_trim.h"\n#include "radio/beep.h"\n'),
	('static volatile uint8_t sos_ev;\n',
	 'static volatile uint8_t sos_ev;\n'
	 'static uint32_t wake_until, sound_until;\n\n'
	 '// A tone or a spoken name of the radio itself (not a call, not a key beep) is on or about to be\n'
	 'static bool own_sound(void)\n{\n'
	 '#if CONFIG_BEEP\n\treturn beep_busy() && beep_current() != BEEP_KEY;\n#else\n\treturn false;\n#endif\n}\n\n'
	 'uint32_t ui_svc_bluetooth_wake(void)\n{\n'
	 '\tif ((settings_bt_audio() & 3u) != 1u || !atmodule_stream_peer_present() || atmodule_stream_audio_open()) {\n\t\treturn 0;\n\t}\n'
	 '\twake_until = hal_millis() + 3500u;\t// the link opens now; the sound follows once it is open\n\treturn 3000u;\n}\n'),
	('\tbool quiet = src;',
	 '\tui_svc_voice_flush(open_at != 0u && (int32_t)(now - open_at) >= 100);\n'
	 '\tif (own_sound() || (int32_t)(now - wake_until) < 0) {\t// the radio\'s tones and voice reach the mic on "on receive" too\n'
	 '\t\tsound_until = now + 300u;\n\t}\n'
	 '\tbool snd = (int32_t)(now - sound_until) < 0;\n'
	 '\tbool quiet = src;'),
	('| (quiet ? 128u : 0u)), receiving || pressed || sos || ui_svc_emergency_active());',
	 '| (quiet ? 128u : 0u)), receiving || pressed || sos || ui_svc_emergency_active() || snd);'),
])

print('bluetooth audio test applied')
