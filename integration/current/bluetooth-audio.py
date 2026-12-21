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
print('bluetooth audio test applied')
