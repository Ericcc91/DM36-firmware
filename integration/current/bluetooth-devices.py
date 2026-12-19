#!/usr/bin/env python3
"""Settings > Bluetooth > Devices: scan for devices, connect, disconnect, and the module's last lines.

The commands are the ones the stock firmware's module driver sends (AT+SCAN=1/2, AT+LESCAN=1/2, AT+CONN=<mac>,
AT+DISC=000000000000). The module's scan-result line is parsed tolerantly (a MAC first or a name first) and the last
lines it sent are shown, so a format that differs is visible on the first scan instead of a silent empty list.
Control commands are fire-and-forget (no OK is awaited, so an unexpected reply cannot end the session) and are only
sent while the module is idle: never into a data session, never inside an AT+DATA frame. Run after bt_menu.py.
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


# ---------------------------------------------------------------- driver
edit('drivers/bt/atmodule/atmodule.h', [
	('typedef struct {\n\tuint32_t malformed,',
	 '#define ATMODULE_DEVICES 6u\n'
	 'typedef struct {\n\tchar mac[13];\t// 12 hex digits\n\tchar name[16];\t// printable ASCII, "" when the module gave none\n} atmodule_device_t;\n\n'
	 'typedef struct {\n\tuint32_t malformed,'),
	('\tint16_t last_key, battery;\t// last +PTTKEY: and +PTTBATT: values, -1 = none since the module started\n',
	 '\tint16_t last_key, battery;\t// last +PTTKEY: and +PTTBATT: values, -1 = none since the module started\n'
	 '\tatmodule_device_t devices[ATMODULE_DEVICES];\t// found by the last scan (+SCAN: lines)\n\tuint8_t device_count;\n'
	 '\tchar peer[24];\t\t// the text after +CONN: (who the module says it connected to), "" = none\n'
	 '\tchar raw[3][33];\t// the last lines the module sent (not DATA, not accessory events), shown on screen\n'
	 '\tuint8_t raw_at, raw_count;\n'
	 '\tchar ctl[40];\t\t// a control command (scan, connect, disconnect) being written; sent only between DATA commands\n'
	 '\tuint8_t ctl_len, ctl_at;\n'),
	('void atmodule_stream_accessory(int16_t *key, int16_t *battery, uint32_t *events);\n',
	 'void atmodule_stream_accessory(int16_t *key, int16_t *battery, uint32_t *events);\n'
	 '// Queue one control command (no CR LF) for the module. False unless it is idle with no other control command pending\n'
	 'bool atmodule_control(atmodule_t *s, const char *cmd);\n'
	 '\n// What the UI task asks of the module (Settings > Bluetooth > Devices); the host task carries it out\n'
	 'typedef enum { ATMODULE_OP_NONE, ATMODULE_OP_SCAN, ATMODULE_OP_SCAN_LE, ATMODULE_OP_CONNECT, ATMODULE_OP_DISCONNECT,\n'
	 '\t       ATMODULE_OP_STOP } atmodule_op_t;\n'
	 'bool atmodule_stream_control(atmodule_op_t op, const char *mac);\t// mac: 12 hex digits (CONNECT only)\n'
	 'uint8_t atmodule_stream_scanning(void);\t// 0 no, 1 classic scan running, 2 BLE scan running\n'
	 'uint8_t atmodule_stream_devices(char (*mac)[13], char (*name)[16], uint8_t max);\n'
	 'void atmodule_stream_peer(char *out, size_t len);\n'
	 'void atmodule_stream_log(uint8_t newest_first, char *out, size_t len);\t// "" when there is no such line\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	# clear(): a flushed UART loses a half-written control command
	('\ts->wire_len = s->wire_at = 0;\n\ts->pending = s->version_seen = s->discard = false;',
	 '\ts->wire_len = s->wire_at = 0;\n\ts->ctl_len = s->ctl_at = 0;\n\ts->pending = s->version_seen = s->discard = false;'),
	('\tclear(s);\n\ts->last_key = s->battery = -1;\n\ts->errors',
	 '\tclear(s);\n\ts->last_key = s->battery = -1;\n\ts->device_count = s->raw_at = s->raw_count = 0;\n\ts->peer[0] = 0;\n\ts->errors'),
	('static void line(atmodule_t *s, uint32_t now)\n{\n\tchar *l = s->line;\n\tconst atmodule_profile_t *p = s->module->profile;\n',
	 '''// The 12 hex digits of a Bluetooth address at the start of a field (":" or "-" between pairs allowed), upper-cased;
// the field ends at a comma. False when it is not exactly that
static bool parse_mac(const char *f, char out[13])
{
	unsigned n = 0;
	for (; *f != 0 && *f != ','; f++) {
		char c = *f;
		if (c == ':' || c == '-' || c == ' ') {
			continue;
		}
		if (c >= 'a' && c <= 'f') {
			c = (char)(c - 'a' + 'A');
		}
		if (!((c >= '0' && c <= '9') || (c >= 'A' && c <= 'F')) || n == 12) {
			return false;
		}
		out[n++] = c;
	}
	out[n] = 0;
	return n == 12;
}

static void copy_name(char *dst, size_t size, const char *src, size_t max)
{
	size_t n = 0;
	for (; src[n] != 0 && src[n] != ',' && n < max && n + 1 < size; n++) {
		dst[n] = src[n] >= 0x20 && src[n] < 0x7f ? src[n] : '?';
	}
	dst[n] = 0;
}

// +SCAN:<mac>[,<name>] or +SCAN:<name>,<mac>; the all-zero address the module uses as a placeholder is no device
static void scan_line(atmodule_t *s, const char *v)
{
	char mac[13], name[16] = "";
	const char *second = strchr(v, ',');
	if (parse_mac(v, mac)) {
		if (second != NULL) {
			copy_name(name, sizeof name, second + 1, sizeof name - 1);
		}
	} else if (second != NULL && parse_mac(second + 1, mac)) {
		copy_name(name, sizeof name, v, sizeof name - 1);
	} else {
		return;
	}
	if (strspn(mac, "0") == 12) {
		return;
	}
	for (uint8_t i = 0; i < s->device_count; i++) {
		if (strcmp(s->devices[i].mac, mac) == 0) {
			if (s->devices[i].name[0] == 0) {
				memcpy(s->devices[i].name, name, sizeof name);
			}
			return;
		}
	}
	if (s->device_count < ATMODULE_DEVICES) {
		memcpy(s->devices[s->device_count].mac, mac, sizeof mac);
		memcpy(s->devices[s->device_count].name, name, sizeof name);
		s->device_count++;
	}
}

static void log_line(atmodule_t *s, const char *l)
{
	snprintf(s->raw[s->raw_at], sizeof s->raw[0], "%s", l);
	s->raw_at = (uint8_t)((s->raw_at + 1u) % 3u);
	if (s->raw_count < 3) {
		s->raw_count++;
	}
}

bool atmodule_control(atmodule_t *s, const char *cmd)
{
	size_t n = strlen(cmd);
	if (s->state != ATMODULE_IDLE || s->ctl_len != 0 || n == 0 || n + 2 > sizeof s->ctl) {
		return false;
	}
	memcpy(s->ctl, cmd, n);
	s->ctl[n] = '\\r';
	s->ctl[n + 1] = '\\n';
	s->ctl_len = (uint8_t)(n + 2);
	s->ctl_at = 0;
	return true;
}

static void line(atmodule_t *s, uint32_t now)
{
	char *l = s->line;
	const atmodule_profile_t *p = s->module->profile;
	if (*l != 0 && strncmp(l, "+DATA", 5) != 0 && strncmp(l, "+PTT", 4) != 0) {
		log_line(s, l);
	}
'''),
	('\t} else if (strncmp(l, "+DISC", 5) == 0) {\n',
	 '\t} else if (strncmp(l, "+SCAN:", 6) == 0 || strncmp(l, "+LESCAN:", 8) == 0) {\n'
	 '\t\tscan_line(s, strchr(l, \':\') + 1);\n'
	 '\t} else if (strncmp(l, "+DISC", 5) == 0) {\n\t\ts->peer[0] = 0;\n'),
	('\t} else if (strncmp(l, "+CONN", 5) == 0 || strncmp(l, "+HOSTDEVICE", 11) == 0) {\n',
	 '\t} else if (strncmp(l, "+CONN", 5) == 0 || strncmp(l, "+HOSTDEVICE", 11) == 0) {\n'
	 '\t\tif (strncmp(l, "+CONN:", 6) == 0) {\n\t\t\tsnprintf(s->peer, sizeof s->peer, "%s", l + 6);\n\t\t}\n'),
	# a DATA command never starts in the middle of a control command; the control command goes out between them
	('\tif (!s->pending && s->state == ATMODULE_CONNECTED && s->tx_len) {',
	 '\tif (!s->pending && s->ctl_len == 0 && s->state == ATMODULE_CONNECTED && s->tx_len) {'),
	('\tif (s->pending && s->wire_at < s->wire_len) {\n\t\ts->wire_at += m->uart->write(',
	 '\tif (!s->pending && s->ctl_len != 0 && (s->state == ATMODULE_IDLE || s->state == ATMODULE_CONNECTED)) {\n'
	 '\t\ts->ctl_at = (uint8_t)(s->ctl_at + m->uart->write((const uint8_t *)s->ctl + s->ctl_at, (size_t)(s->ctl_len - s->ctl_at)));\n'
	 '\t\tif (s->ctl_at == s->ctl_len) {\n\t\t\tdlog("bt ctl %.30s", s->ctl);\n\t\t\ts->ctl_len = s->ctl_at = 0;\n\t\t}\n\t}\n'
	 '\tif (s->pending && s->wire_at < s->wire_len) {\n\t\ts->wire_at += m->uart->write('),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('#include "debuglink/dlog.h"\n', '#include "debuglink/dlog.h"\n#include <stdio.h>\n#include <string.h>\n'),
	('static volatile atmodule_state_t reported_state = ATMODULE_DISABLED;\n',
	 'static volatile atmodule_state_t reported_state = ATMODULE_DISABLED;\n'
	 '// What the UI task asked for (atmodule_stream_control); the host task, which owns the module, carries it out\n'
	 'static volatile uint8_t ctl_op;\nstatic char ctl_mac[13];\n'
	 'static uint8_t scanning;\t\t// 1 classic, 2 BLE\nstatic uint32_t scan_stop_at;\n#define SCAN_MS 12000u\n'),
	('static void service(void)\n{\n\tif (bound) {\n\t\tuint32_t gen = state.generation;\n',
	 '''static bool send_stop(void)
{
	return atmodule_control(&state, scanning == 2 ? "AT+LESCAN=2" : "AT+SCAN=2");
}

// One control step per pass. A scan runs for SCAN_MS and stops itself; connecting stops a running scan first. Nothing
// is sent unless the module is idle (no data session), and a command that finds the slot busy is tried again
static void control(uint32_t now)
{
	uint8_t op = ctl_op;
	if (state.state != ATMODULE_IDLE) {
		ctl_op = 0;
		scanning = 0;
		return;
	}
	if (op == ATMODULE_OP_NONE && scanning != 0 && (int32_t)(now - scan_stop_at) >= 0) {
		op = ATMODULE_OP_STOP;
	}
	char cmd[24];
	switch (op) {
	case ATMODULE_OP_SCAN:
	case ATMODULE_OP_SCAN_LE:
		if (scanning != 0) {
			if (send_stop()) {
				scanning = 0;
			}
			break;
		}
		if (atmodule_control(&state, op == ATMODULE_OP_SCAN ? "AT+SCAN=1" : "AT+LESCAN=1")) {
			state.device_count = 0;
			scanning = op == ATMODULE_OP_SCAN ? 1 : 2;
			scan_stop_at = now + SCAN_MS;
			ctl_op = 0;
		}
		break;
	case ATMODULE_OP_CONNECT:
		if (scanning != 0) {
			if (send_stop()) {
				scanning = 0;
			}
			break;
		}
		snprintf(cmd, sizeof cmd, "AT+CONN=%s", ctl_mac);
		if (atmodule_control(&state, cmd)) {
			ctl_op = 0;
		}
		break;
	case ATMODULE_OP_DISCONNECT:
		if (atmodule_control(&state, "AT+DISC=000000000000")) {	// the stock firmware's all-zero address
			ctl_op = 0;
		}
		break;
	case ATMODULE_OP_STOP:
		if (send_stop()) {
			scanning = 0;
		}
		break;
	default:
		ctl_op = 0;
		break;
	}
}

bool atmodule_stream_control(atmodule_op_t op, const char *mac)
{
	if (!bound || reported_state != ATMODULE_IDLE || ctl_op != ATMODULE_OP_NONE || op == ATMODULE_OP_NONE) {
		return false;
	}
	if (op == ATMODULE_OP_CONNECT) {
		size_t n = 0;
		for (; mac != NULL && mac[n] != 0 && n < 12; n++) {
			ctl_mac[n] = mac[n];
		}
		if (n != 12) {
			return false;
		}
		ctl_mac[12] = 0;
	}
	ctl_op = (uint8_t)op;	// last: the host task acts on it once it is set
	return true;
}

uint8_t atmodule_stream_scanning(void)
{
	return bound ? scanning : 0;
}

uint8_t atmodule_stream_devices(char (*mac)[13], char (*name)[16], uint8_t max)
{
	// A display snapshot: a line the host task is writing right now may show half old, half new for one frame
	uint8_t n = bound ? state.device_count : 0;
	n = n < max ? n : max;
	for (uint8_t i = 0; i < n; i++) {
		memcpy(mac[i], state.devices[i].mac, 13);
		memcpy(name[i], state.devices[i].name, 16);
		mac[i][12] = name[i][15] = 0;
	}
	return n;
}

void atmodule_stream_peer(char *out, size_t len)
{
	size_t n = 0;
	for (; bound && n + 1 < len && n < sizeof state.peer - 1 && state.peer[n] != 0; n++) {
		out[n] = state.peer[n];
	}
	out[n] = 0;
}

void atmodule_stream_log(uint8_t newest_first, char *out, size_t len)
{
	size_t n = 0;
	if (bound && newest_first < state.raw_count) {
		const char *r = state.raw[(state.raw_at + 3u - 1u - newest_first) % 3u];
		for (; n + 1 < len && n < sizeof state.raw[0] - 1 && r[n] != 0; n++) {
			out[n] = r[n];
		}
	}
	out[n] = 0;
}

static void service(void)
{
	if (bound) {
		control(clock_ms());
		uint32_t gen = state.generation;
'''),
	('static bool start(void)\n{\n', 'static bool start(void)\n{\n\tctl_op = 0;\n\tscanning = 0;\n'),
])
# ---------------------------------------------------------------- UI service
edit('core/ui/ui_svc.h', [
	('void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a);\n',
	 'void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a);\n'
	 '// Settings > Bluetooth > Devices: what the module found, who it says it is connected to, its last lines\n'
	 '#define UI_BT_DEVICES 6\n'
	 'typedef struct {\n\tuint8_t scanning;\t// 0 no, 1 classic scan, 2 BLE scan\n\tuint8_t count;\n'
	 '\tchar mac[UI_BT_DEVICES][13];\n\tchar name[UI_BT_DEVICES][16];\n\tchar peer[24];\n\tchar log[3][33];\t// newest first, "" = none\n} ui_bt_devices_t;\n'
	 'void ui_svc_bluetooth_devices(ui_bt_devices_t *d);\n'
	 'typedef enum { UI_BTA_SCAN, UI_BTA_SCAN_LE, UI_BTA_CONNECT, UI_BTA_DISCONNECT } ui_bt_action_t;\n'
	 '// 0 = sent to the module, -1 = Host port is not Bluetooth, -2 = the module is not idle (starting, or a data session)\n'
	 'int ui_svc_bluetooth_action(ui_bt_action_t a, const char *mac);\n'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a) { a->key = a->battery = -1; a->events = 0; }\n',
	 'WEAK void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a) { a->key = a->battery = -1; a->events = 0; }\n'
	 'WEAK void ui_svc_bluetooth_devices(ui_bt_devices_t *d) { memset(d, 0, sizeof *d); }\n'
	 'WEAK int ui_svc_bluetooth_action(ui_bt_action_t a, const char *mac) { (void)a; (void)mac; return -1; }\n'),
])
edit('core/ui/ui_svc_storage.c', [
	('void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a)\n{\n\thostlink_bluetooth_accessory(&a->key, &a->battery, &a->events);\n}\n',
	 'void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a)\n{\n\thostlink_bluetooth_accessory(&a->key, &a->battery, &a->events);\n}\n\n'
	 'void ui_svc_bluetooth_devices(ui_bt_devices_t *d)\n{\n'
	 '\td->scanning = atmodule_stream_scanning();\n'
	 '\td->count = atmodule_stream_devices(d->mac, d->name, UI_BT_DEVICES);\n'
	 '\tatmodule_stream_peer(d->peer, sizeof d->peer);\n'
	 '\tfor (uint8_t i = 0; i < 3; i++) {\n\t\tatmodule_stream_log(i, d->log[i], sizeof d->log[i]);\n\t}\n}\n\n'
	 'int ui_svc_bluetooth_action(ui_bt_action_t a, const char *mac)\n{\n'
	 '\tif (!hostlink_bluetooth_selected()) {\n\t\treturn -1;\n\t}\n'
	 '\tatmodule_op_t op = a == UI_BTA_SCAN ? ATMODULE_OP_SCAN : a == UI_BTA_SCAN_LE ? ATMODULE_OP_SCAN_LE :\n'
	 '\t\t\t   a == UI_BTA_CONNECT ? ATMODULE_OP_CONNECT : ATMODULE_OP_DISCONNECT;\n'
	 '\treturn atmodule_stream_control(op, mac) ? 0 : -2;\n}\n'),
	('#include "hostlink/hostlink.h"\n', '#include "hostlink/hostlink.h"\n#if CONFIG_BT_MODULE_TRANSPORT\n#include "bt/atmodule/atmodule.h"\n#endif\n'),
])
# ---------------------------------------------------------------- menus + screen
edit('core/ui/ui_nav.h', [
	('\tSCR_DATA_SERVICES,\t\t// Settings > Connections > Data services: ARS server, IP gateway (CONFIG_DMR_ARS / _IP_GATEWAY)\n',
	 '\tSCR_DATA_SERVICES,\t\t// Settings > Connections > Data services: ARS server, IP gateway (CONFIG_DMR_ARS / _IP_GATEWAY)\n'
	 '\tSCR_BT_DEVICES,\t\t\t// Settings > Bluetooth > Devices: scan, connect, disconnect (CONFIG_BT_MODULE_TRANSPORT)\n'),
])
edit('core/ui/ui_menus.c', [
	('SA_BT_KEY, SA_BT_EVENTS, SA_BT_BATT };', 'SA_BT_KEY, SA_BT_EVENTS, SA_BT_BATT, SA_BT_DEVICES };'),
	('\tACTION(TRN(SET_ROW_BT_LAST_BUTTON, "Last button"),',
	 '\tACTION(TRN(SET_ROW_BT_DEVICES, "Devices"), "scan pair connect accessory speaker mic headset", SA_BT_DEVICES),\n'
	 '\tACTION(TRN(SET_ROW_BT_LAST_BUTTON, "Last button"),'),
	('(s->id == SA_BT_STATUS || s->id == SA_BT_KEY || s->id == SA_BT_EVENTS ||\n\t\t\t\t      s->id == SA_BT_BATT)))',
	 '(s->id == SA_BT_STATUS || s->id == SA_BT_KEY || s->id == SA_BT_EVENTS ||\n\t\t\t\t      s->id == SA_BT_BATT || s->id == SA_BT_DEVICES)))'),
	('\t\tcase SA_BT_STATUS: ui_toast(bluetooth_status_text()); break;\n',
	 '\t\tcase SA_BT_STATUS: ui_toast(bluetooth_status_text()); break;\n\t\tcase SA_BT_DEVICES: ui_push(SCR_BT_DEVICES, 0); break;\n'),
	('static const ui_scr_def_t lang_screen = {',
	 '''#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK
// ======================= Settings > Bluetooth > Devices: scan, connect, disconnect, the module's last lines =========
// Rows: Scan, Scan BLE, each device found, Disconnect, then the module's last lines (dim; they show what it really sent)

enum { BTD_SCAN, BTD_SCAN_LE, BTD_FIRST_DEVICE };
static ui_bt_devices_t btd;	// one snapshot per pass, read by the rows (static: the UI task's stack has little to spare)

static uint8_t btd_logs(void)
{
	uint8_t n = 0;
	while (n < 3 && btd.log[n][0] != 0)
		n++;
	return n;
}

static uint16_t btd_count(void)
{
	ui_svc_bluetooth_devices(&btd);
	return (uint16_t)(BTD_FIRST_DEVICE + btd.count + 1u + btd_logs());
}

static void btd_item(uint16_t i, ui_item_t *it)
{
	it->label[0] = it->value[0] = 0;
	if (i == BTD_SCAN || i == BTD_SCAN_LE) {
		str_copy(it->label, sizeof it->label, i == BTD_SCAN ? TR(BT_DEV_SCAN, "Scan") : TR(BT_DEV_SCAN_BLE, "Scan BLE"));
		if (btd.scanning == (i == BTD_SCAN ? 1u : 2u))
			str_copy(it->value, sizeof it->value, TR(BT_DEV_SCANNING, "Scanning"));
		return;
	}
	uint16_t dev = (uint16_t)(i - BTD_FIRST_DEVICE);
	if (dev < btd.count) {
		str_copy(it->label, sizeof it->label, btd.name[dev][0] != 0 ? btd.name[dev] : btd.mac[dev]);
		if (btd.name[dev][0] != 0)
			str_copy(it->value, sizeof it->value, btd.mac[dev] + 8);	// the last four digits tell two of a name apart
		return;
	}
	if (dev == btd.count) {
		str_copy(it->label, sizeof it->label, TR(BT_DEV_DISCONNECT, "Disconnect"));
		str_copy(it->value, sizeof it->value, btd.peer[0] != 0 ? btd.peer : "-");
		return;
	}
	str_copy(it->label, sizeof it->label, btd.log[dev - btd.count - 1u]);
	it->flags |= UI_ITEM_DIM;
}

static void btd_select(uint16_t i, bool hold)
{
	(void)hold;
	int r;
	bool scan = false;
	uint16_t dev = (uint16_t)(i - BTD_FIRST_DEVICE);
	if (i == BTD_SCAN || i == BTD_SCAN_LE) {
		r = ui_svc_bluetooth_action(i == BTD_SCAN ? UI_BTA_SCAN : UI_BTA_SCAN_LE, NULL);
		scan = true;
	} else if (i >= BTD_FIRST_DEVICE && dev < btd.count) {
		r = ui_svc_bluetooth_action(UI_BTA_CONNECT, btd.mac[dev]);
	} else if (i >= BTD_FIRST_DEVICE && dev == btd.count) {
		r = ui_svc_bluetooth_action(UI_BTA_DISCONNECT, NULL);
	} else {
		return;	// a log line
	}
	if (r == -1)
		ui_toast(TR(BLUETOOTH_TOAST_NEEDS_PORT, "Host port must be Bluetooth"));
	else if (r == -2)
		ui_toast(TR(BT_DEV_NOT_READY, "Bluetooth not ready"));
	else
		ui_toast(scan ? TR(BT_DEV_SCAN_SENT, "Scanning") : dev < btd.count ? TR(BT_DEV_CONNECT_SENT, "Connecting") :
			 TR(BT_DEV_DISCONNECT_SENT, "Disconnect sent"));
}

static const ui_scr_def_t bt_devices_screen = {
	.name = "bt-devices", .flags = SF_LIST, .prefix = TRN(BT_DEV_TITLE, "Devices"),
	.hint = TRN(HINT_OK_PICK_BACK, "OK pick  Back"),
	.count = btd_count, .item = btd_item, .select = btd_select,
};
#endif

static const ui_scr_def_t lang_screen = {'''),
	('\t[SCR_VOLUME] = &volume_screen, [SCR_LANGUAGE] = &lang_screen,\n',
	 '\t[SCR_VOLUME] = &volume_screen, [SCR_LANGUAGE] = &lang_screen,\n'
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n\t[SCR_BT_DEVICES] = &bt_devices_screen,\n#endif\n'),
])
print('bt_devices ok')
