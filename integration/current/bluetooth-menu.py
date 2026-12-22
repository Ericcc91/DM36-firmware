#!/usr/bin/env python3
"""Settings > Bluetooth: Host port and status (moved from Connections) plus the accessory button monitor.

The module's +PTTKEY:<n> and +PTTBATT:<n> lines were counted and dropped; the last of each is now kept and shown.
Nothing here keys the transmitter or touches audio: this is the capture stage (observe the real codes first).
Run from the patched tree root; every anchor must match exactly once or the script stops.
"""
import re, sys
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


# --- driver: keep the last button code and the accessory battery
edit('drivers/bt/atmodule/atmodule.h', [
	('\tbool powered, pending, version_seen, discard;\n',
	 '\tbool powered, pending, version_seen, discard;\n\tint16_t last_key, battery;\t// last +PTTKEY: and +PTTBATT: values, -1 = none since the module started\n'),
	('size_t atmodule_write(atmodule_t *s, const uint8_t *buf, size_t len);\n',
	 'size_t atmodule_write(atmodule_t *s, const uint8_t *buf, size_t len);\n'
	 '// The accessory status the module has reported (key code, battery percent, events so far); -1 = none\n'
	 'void atmodule_stream_accessory(int16_t *key, int16_t *battery, uint32_t *events);\n'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('\tmemset(s, 0, sizeof(*s));\n\ts->module = module;\n',
	 '\tmemset(s, 0, sizeof(*s));\n\ts->last_key = s->battery = -1;\n\ts->module = module;\n'),
	('\tclear(s);\n\ts->errors = s->module->errors();',
	 '\tclear(s);\n\ts->last_key = s->battery = -1;\n\ts->errors = s->module->errors();'),
	('\t} else if (strncmp(l, "+PTTKEY:", 8) == 0 || strncmp(l, "+PTTBATT:", 9) == 0) {\n\t\ts->counts.ptt++; // Accessory events never reach the host or any RF input path.\n',
	 '\t} else if (strncmp(l, "+PTTKEY:", 8) == 0 || strncmp(l, "+PTTBATT:", 9) == 0) {\n'
	 '\t\ts->counts.ptt++; // Accessory events never reach the host or any RF input path.\n'
	 '\t\tconst char *v = l + (l[4] == \'K\' ? 8 : 9);\n'
	 '\t\tint n = 0, digits = 0;\n'
	 '\t\twhile (*v >= \'0\' && *v <= \'9\' && digits < 4) {\n\t\t\tn = n * 10 + (*v++ - \'0\');\n\t\t\tdigits++;\n\t\t}\n'
	 '\t\tif (digits > 0) {\n'
	 '\t\t\tif (l[4] == \'K\')\n\t\t\t\ts->last_key = (int16_t)n;\n'
	 '\t\t\telse\n\t\t\t\ts->battery = (int16_t)(n <= 100 ? n : -1);\n'
	 '\t\t}\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('atmodule_state_t atmodule_stream_state(void)\n{\n\treturn reported_state;\n}\n',
	 'atmodule_state_t atmodule_stream_state(void)\n{\n\treturn reported_state;\n}\n\n'
	 'void atmodule_stream_accessory(int16_t *key, int16_t *battery, uint32_t *events)\n{\n'
	 '\t// A display snapshot: each field is one aligned load, and a value one event old is fine\n'
	 '\t*key = bound ? state.last_key : -1;\n\t*battery = bound ? state.battery : -1;\n\t*events = bound ? state.counts.ptt : 0;\n}\n'),
])
# --- hostlink
edit('core/hostlink/hostlink.h', [
	('hostlink_bt_state_t hostlink_bluetooth_state(void);\n',
	 'hostlink_bt_state_t hostlink_bluetooth_state(void);\n'
	 '// What an accessory has reported through the module (Settings > Bluetooth); -1 = nothing yet\n'
	 'void hostlink_bluetooth_accessory(int16_t *key, int16_t *battery, uint32_t *events);\n'),
])
edit('core/hostlink/hostlink.c', [
	('bool hostlink_request_port(bool bluetooth)\n',
	 'void hostlink_bluetooth_accessory(int16_t *key, int16_t *battery, uint32_t *events)\n{\n'
	 '\tatmodule_stream_accessory(key, battery, events);\n}\n\nbool hostlink_request_port(bool bluetooth)\n'),
])
# --- ui service
edit('core/ui/ui_svc.h', [
	('ui_bluetooth_state_t ui_svc_bluetooth_state(void);\n',
	 'ui_bluetooth_state_t ui_svc_bluetooth_state(void);\n'
	 '// An accessory\'s last button code and battery percent (-1 = none yet) and its event count (Settings > Bluetooth)\n'
	 'typedef struct {\n\tint16_t key, battery;\n\tuint32_t events;\n} ui_bt_accessory_t;\n'
	 'void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a);\n'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK ui_bluetooth_state_t ui_svc_bluetooth_state(void) { return UI_BT_OFF; }\n',
	 'WEAK ui_bluetooth_state_t ui_svc_bluetooth_state(void) { return UI_BT_OFF; }\n'
	 'WEAK void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a) { a->key = a->battery = -1; a->events = 0; }\n'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tdefault: return UI_BT_OFF;\n\t}\n}\n#endif\n',
	 '\tdefault: return UI_BT_OFF;\n\t}\n}\n\nvoid ui_svc_bluetooth_accessory(ui_bt_accessory_t *a)\n{\n'
	 '\thostlink_bluetooth_accessory(&a->key, &a->battery, &a->events);\n}\n#endif\n'),
])
# --- menus
edit('core/ui/ui_menus.c', [
	('SA_READ_PIN_REMOVE, SA_SAVE_GPS_POS, SA_DSTAR_MESSAGE, SA_BT_STATUS };',
	 'SA_READ_PIN_REMOVE, SA_SAVE_GPS_POS, SA_DSTAR_MESSAGE, SA_BT_STATUS,\n       SA_BT_KEY, SA_BT_EVENTS, SA_BT_BATT };'),
	# move Host port + status out of Connections
	('#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n\tLIST(TRN(SET_LABEL_HOST_PORT, "Host port"), "Bluetooth wireless cable recovery", UI_SET_HOST_PORT,\n'
	 '\t\tv_hostport, n_hostport),\n\tACTION(TRN(SET_ROW_BLUETOOTH_STATUS, "Bluetooth status"), "wireless connection ready fault", SA_BT_STATUS),\n#endif\n#if DATA_IDS',
	 '#if DATA_IDS'),
	('static const set_item_t s_power[] = {',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '// Settings > Bluetooth. The accessory rows only fill in while the module is on (Host port = Bluetooth)\n'
	 'static const set_item_t s_bluetooth[] = {\n'
	 '\tLIST(TRN(SET_LABEL_HOST_PORT, "Host port"), "Bluetooth wireless cable recovery", UI_SET_HOST_PORT,\n\t\tv_hostport, n_hostport),\n'
	 '\tACTION(TRN(SET_ROW_BLUETOOTH_STATUS, "Bluetooth status"), "wireless connection ready fault", SA_BT_STATUS),\n'
	 '\tACTION(TRN(SET_ROW_BT_LAST_BUTTON, "Last button"), "accessory speaker mic ptt key code", SA_BT_KEY),\n'
	 '\tACTION(TRN(SET_ROW_BT_BUTTON_EVENTS, "Button events"), "accessory speaker mic count", SA_BT_EVENTS),\n'
	 '\tACTION(TRN(SET_ROW_BT_ACCESSORY_BATTERY, "Accessory battery"), "accessory speaker mic charge", SA_BT_BATT),\n'
	 '};\n#endif\nstatic const set_item_t s_power[] = {'),
	('\t\tGROUP(TRN(SET_ROW_ADVANCED, "Advanced"), s_advanced),\n',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n\tGROUP(TRN(SET_ROW_BLUETOOTH, "Bluetooth"), s_bluetooth),\n#endif\n'
	 '\t\tGROUP(TRN(SET_ROW_ADVANCED, "Advanced"), s_advanced),\n'),
	# value text
	('static void group_item(uint16_t i, ui_item_t *it)\n{',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '// The accessory rows: "-" until the module has reported something\n'
	 'static void bluetooth_accessory_text(uint8_t id, char *out, size_t len)\n{\n'
	 '\tui_bt_accessory_t a;\n\tui_svc_bluetooth_accessory(&a);\n\tsbuf_t b;\n\tsb_init(&b, out, len);\n'
	 '\tif (id == SA_BT_EVENTS) {\n\t\tsb_u32(&b, a.events, 1);\n\t} else if (id == SA_BT_KEY) {\n'
	 '\t\tif (a.key < 0)\n\t\t\tsb_chr(&b, \'-\');\n\t\telse\n\t\t\tsb_u32(&b, (uint32_t)a.key, 1);\n'
	 '\t} else if (a.battery < 0) {\n\t\tsb_chr(&b, \'-\');\n\t} else {\n\t\tsb_u32(&b, (uint32_t)a.battery, 1);\n\t\tsb_chr(&b, \'%\');\n\t}\n}\n#endif\n\n'
	 'static void group_item(uint16_t i, ui_item_t *it)\n{'),
	('\telse if (s->id == SA_BT_STATUS)\n\t\tstr_copy(it->value, sizeof it->value, bluetooth_status_text());\n',
	 '\telse if (s->id == SA_BT_STATUS)\n\t\tstr_copy(it->value, sizeof it->value, bluetooth_status_text());\n'
	 '\telse if (s->id == SA_BT_KEY || s->id == SA_BT_EVENTS || s->id == SA_BT_BATT)\n\t\tbluetooth_accessory_text((uint8_t)s->id, it->value, sizeof it->value);\n'),
	('\t\tcase SA_BT_STATUS: ui_toast(bluetooth_status_text()); break;\n',
	 '\t\tcase SA_BT_STATUS: ui_toast(bluetooth_status_text()); break;\n'
	 '\t\tcase SA_BT_KEY:\n\t\tcase SA_BT_EVENTS:\n\t\tcase SA_BT_BATT:\n'
	 '\t\t\tif (ui_svc_setting_get(UI_SET_HOST_PORT) == 0) {\n'
	 '\t\t\t\tui_toast(TR(BLUETOOTH_TOAST_NEEDS_PORT, "Host port must be Bluetooth"));\n'
	 '\t\t\t} else {\n\t\t\t\tstatic char txt[16];\t// ui_toast keeps the pointer\n\t\t\t\tbluetooth_accessory_text((uint8_t)s->id, txt, sizeof txt);\n\t\t\t\tui_toast(txt);\n\t\t\t}\n\t\t\tbreak;\n'),
])
edit('core/ui/ui_menus.c', [
	('\t    (s->type == ST_ACTION && s->id == SA_BT_STATUS))\n\t\treturn board.bt_module == NULL;',
	 '\t    (s->type == ST_ACTION && (s->id == SA_BT_STATUS || s->id == SA_BT_KEY || s->id == SA_BT_EVENTS ||\n'
	 '\t\t\t\t      s->id == SA_BT_BATT)))\n\t\treturn board.bt_module == NULL;'),
])
print('bt_menu ok')
