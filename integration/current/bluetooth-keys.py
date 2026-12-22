#!/usr/bin/env python3
"""Bluetooth accessory keys: assign a radio function to each speaker-mic button (Settings > Bluetooth).

The mic's programmable buttons B1, B2, B3 (they send function keys FN3, FN2, FN1) and its emergency button each have
a short and a long press: eight slots, nothing assigned by default. A press that arrives from the mic runs the
function assigned to it, as if the radio's own key had been pressed. PTT and the volume rocker are not assignable here.
Emergency is not offered as a function: a button on a mic is too easy to press by accident.

 - settings_t grows by four bytes (eight 4-bit slots), 468 -> 472: still two settings pages
 - keyassign_bt_fn()/keyassign_bt_index(): the 15 functions a slot can hold, as an append-only table of 4-bit indexes
 - the driver queues the button events (FN short/long, SOS short/long) and the UI polls them (ui_svc_bluetooth_key)
 - the UI sends the assigned action with ui_app_key(), flagged injected (the PIN screen ignores it), and not while the
   keys are locked (except Key lock itself)
Run after bt_menu.py, bt_devices.py and bt_buttons.py.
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


# ---- settings: four bytes, still two pages ----
edit('core/settings/settings.h', [
	('\tuint8_t w2_reserved[2];\n} settings_t;',
	 '\tuint8_t w2_reserved[2];\n'
	 '\t// Speaker-mic button functions (Settings > Bluetooth): B1, B2, B3, Emergency, each short then long, a 4-bit\n'
	 '\t// keyassign_bt_fn() index per slot (low nibble first), 0 = Nothing. Appended: an older record reads 0\n'
	 '\tuint8_t bt_keys[4];\n} settings_t;'),
])
edit('core/settings/settings.c', [('sizeof(settings_t) == 468', 'sizeof(settings_t) == 472')])
# the full and P25 trees assert the size in the host test; the lean tree has no such line
st = root / 'tests/host/settingsTest.c'
if 'CHECK(sizeof(settings_t) == 468);' in st.read_text():
	edit('tests/host/settingsTest.c', [('CHECK(sizeof(settings_t) == 468);', 'CHECK(sizeof(settings_t) == 472);')])
edit('docs/spec/settings-store.md', [('(2 now, 468 bytes)', '(2 now, 472 bytes)')])

# ---- the function table ----
edit('core/input/keyassign.h', [
	('uint8_t keyassign_action(uint8_t fn);\n',
	 'uint8_t keyassign_action(uint8_t fn);\n'
	 '// A speaker-mic button slot (settings_t.bt_keys) holds a 4-bit index into a fixed, append-only table of the functions\n'
	 '// a key that is pressed and not held can run; 0 = Nothing. Index 0 for a function the table does not have\n'
	 'uint8_t keyassign_bt_fn(uint8_t index);\n'
	 'uint8_t keyassign_bt_index(uint8_t fn);\n'),
])
edit('core/input/keyassign.c', [
	('uint8_t keyassign_action(uint8_t fn)\n{\n\treturn fn < KEYFN_COUNT ? fn_action[fn] : (uint8_t)ACT_NONE;\n}\n',
	 'uint8_t keyassign_action(uint8_t fn)\n{\n\treturn fn < KEYFN_COUNT ? fn_action[fn] : (uint8_t)ACT_NONE;\n}\n'
	 '\n'
	 'static const uint8_t bt_fns[15] = {\n'
	 '\tKEYFN_ZONE_UP, KEYFN_ZONE_DOWN, KEYFN_TALK_TARGET, KEYFN_POWER, KEYFN_SCAN, KEYFN_KEY_LOCK, KEYFN_HOME_ZONE,\n'
	 '\tKEYFN_VFO_TOGGLE, KEYFN_COPY_VFO, KEYFN_CALL_BACK, KEYFN_TALK_LABEL, KEYFN_AB, KEYFN_DUAL_WATCH,\n'
	 '\tKEYFN_MONITOR_TOGGLE, KEYFN_SCAN_SKIP,\n'
	 '};\n'
	 '\n'
	 'uint8_t keyassign_bt_fn(uint8_t index)\n{\n\treturn index >= 1 && index <= sizeof bt_fns ? bt_fns[index - 1] : (uint8_t)KEYFN_DEFAULT;\n}\n'
	 '\n'
	 'uint8_t keyassign_bt_index(uint8_t fn)\n{\n'
	 '\tfor (uint8_t i = 0; i < sizeof bt_fns; i++) {\n'
	 '\t\tif (bt_fns[i] == fn) {\n\t\t\treturn (uint8_t)(i + 1);\n\t\t}\n\t}\n'
	 '\treturn 0;\n}\n'),
])

# ---- driver: a queue of button events ----
edit('drivers/bt/atmodule/atmodule.h', [
	('#define ATMODULE_ADATA_MAX 16u',
	 '#define ATMODULE_KEYQ 8u\t// button events waiting for the UI (one fewer is kept)\n#define ATMODULE_ADATA_MAX 16u'),
	('\tbool ptt_down, adata_frame;\n',
	 '\tbool ptt_down, adata_frame;\n'
	 '\tuint8_t keyq[ATMODULE_KEYQ];\t// button events for the UI: 1 + 2 * slot + long (slots B1, B2, B3, Emergency)\n'
	 '\tvolatile uint8_t keyq_head, keyq_tail;\t// the driver adds at head, the UI takes at tail\n'),
	('void atmodule_stream_accessory_text(char *out, size_t len);',
	 'uint8_t atmodule_key_pop(atmodule_t *s);\t// the next queued button event, 0 = none\n'
	 'uint8_t atmodule_stream_accessory_key(void);\nvoid atmodule_stream_accessory_text(char *out, size_t len);'),
])
edit('drivers/bt/atmodule/atmodule.c', [
	('\ts->ptt_down = s->adata_frame = false;\t// a lost link is a released button\n',
	 '\ts->ptt_down = s->adata_frame = false;\t// a lost link is a released button\n\ts->keyq_head = s->keyq_tail = 0;\t// and its presses are not run later\n'),
	('// What the speaker mic sends (seen on hardware)',
	 '// A programmable or emergency button press for the UI, 1 + 2 * slot + long. A full queue drops the newest\n'
	 'static void key_push(atmodule_t *s, uint8_t code)\n{\n'
	 '\tuint8_t next = (uint8_t)((s->keyq_head + 1u) % ATMODULE_KEYQ);\n'
	 '\tif (next != s->keyq_tail) {\n\t\ts->keyq[s->keyq_head] = code;\n\t\ts->keyq_head = next;\n\t}\n}\n'
	 '\n'
	 'uint8_t atmodule_key_pop(atmodule_t *s)\n{\n'
	 '\tif (s->keyq_tail == s->keyq_head) {\n\t\treturn 0;\n\t}\n'
	 '\tuint8_t code = s->keyq[s->keyq_tail];\n'
	 '\ts->keyq_tail = (uint8_t)((s->keyq_tail + 1u) % ATMODULE_KEYQ);\n\treturn code;\n}\n'
	 '\n'
	 '// What the speaker mic sends (seen on hardware)'),
	('static void adata_event(atmodule_t *s, const char *t)\n{\n',
	 'static void adata_event(atmodule_t *s, const char *t)\n{\n'
	 '\tif (strcmp(t, "C:SOS=SHORT") == 0) {\n\t\tkey_push(s, 7);\n'
	 '\t} else if (strcmp(t, "C:SOS*") == 0) {\n\t\tkey_push(s, 8);\n\t}\n'),
	('\t\t\tsnprintf(s->acc, sizeof s->acc, "FN%c %s", t[4], what);\n',
	 '\t\t\tsnprintf(s->acc, sizeof s->acc, "FN%c %s", t[4], what);\n'
	 '\t\t\t// B1, B2 and B3 send FN3, FN2 and FN1\n'
	 '\t\t\tint slot = t[4] == \'3\' ? 0 : t[4] == \'2\' ? 1 : t[4] == \'1\' ? 2 : -1;\n'
	 '\t\t\tif (slot >= 0 && (v[0] == \'S\' || v[0] == \'L\')) {\n'
	 '\t\t\t\tkey_push(s, (uint8_t)(1 + 2 * slot + (v[0] == \'L\')));\n\t\t\t}\n'),
])
edit('drivers/bt/atmodule/atmodule_stream.c', [
	('void atmodule_stream_accessory_text(char *out, size_t len)\n',
	 'uint8_t atmodule_stream_accessory_key(void)\n{\n\treturn bound ? atmodule_key_pop(&state) : 0;\n}\n\n'
	 'void atmodule_stream_accessory_text(char *out, size_t len)\n'),
])

# ---- the UI service ----
edit('core/ui/ui_svc.h', [
	('\tUI_SET_COUNT\n} ui_setting_t;',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '\tUI_SET_BT_KEY_FIRST,\t// speaker-mic buttons: B1 short, B1 long, B2.., B3.., Emergency short, long (a KEYFN_* value)\n'
	 '\tUI_SET_BT_KEY_LAST = UI_SET_BT_KEY_FIRST + 7,\n'
	 '#endif\n'
	 '\tUI_SET_COUNT\n} ui_setting_t;'),
	('void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a);\n',
	 'void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a);\n'
	 '// The input action assigned to the next speaker-mic button press (Settings > Bluetooth), ACT_NONE for none waiting or\n'
	 '// nothing assigned\n'
	 'uint8_t ui_svc_bluetooth_key(void);\n'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a)',
	 'WEAK uint8_t ui_svc_bluetooth_key(void) { return 0; }\nWEAK void ui_svc_bluetooth_accessory(ui_bt_accessory_t *a)'),
])
BT_GET = '''#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK
	case UI_SET_BT_KEY_FIRST: case UI_SET_BT_KEY_FIRST + 1: case UI_SET_BT_KEY_FIRST + 2:
	case UI_SET_BT_KEY_FIRST + 3: case UI_SET_BT_KEY_FIRST + 4: case UI_SET_BT_KEY_FIRST + 5:
	case UI_SET_BT_KEY_FIRST + 6: case UI_SET_BT_KEY_FIRST + 7: {
		uint8_t n = (uint8_t)(id - UI_SET_BT_KEY_FIRST);
		settings_read(&st);
		return keyassign_bt_fn((st.bt_keys[n / 2u] >> (4u * (n & 1u))) & 15u);
	}
#endif
'''
BT_SET = '''#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK
	case UI_SET_BT_KEY_FIRST: case UI_SET_BT_KEY_FIRST + 1: case UI_SET_BT_KEY_FIRST + 2:
	case UI_SET_BT_KEY_FIRST + 3: case UI_SET_BT_KEY_FIRST + 4: case UI_SET_BT_KEY_FIRST + 5:
	case UI_SET_BT_KEY_FIRST + 6: case UI_SET_BT_KEY_FIRST + 7: {
		uint8_t n = (uint8_t)(id - UI_SET_BT_KEY_FIRST), idx = value > 0 && value < KEYFN_COUNT ?
			keyassign_bt_index((uint8_t)value) : 0, sh = (uint8_t)(4u * (n & 1u));
		if (value != 0 && idx == 0) {
			return false;	// a function a mic button can't run
		}
		st = settings_begin();
		st->bt_keys[n / 2u] = (uint8_t)((st->bt_keys[n / 2u] & ~(15u << sh)) | (idx << sh));
		settings_end(hal_millis());
		return true;
	}
#endif
'''
edit('core/ui/ui_svc_storage.c', [
	('#if CONFIG_W2_STYLES\n\tcase UI_SET_W2_STYLE:\n\t\tsettings_read(&st);',
	 BT_GET + '#if CONFIG_W2_STYLES\n\tcase UI_SET_W2_STYLE:\n\t\tsettings_read(&st);'),
	('#if CONFIG_W2_STYLES\n\tcase UI_SET_W2_STYLE:\n\t\tst = settings_begin();',
	 BT_SET + '#if CONFIG_W2_STYLES\n\tcase UI_SET_W2_STYLE:\n\t\tst = settings_begin();'),
	('void ui_svc_bluetooth_devices(ui_bt_devices_t *d)\n{\n',
	 'uint8_t ui_svc_bluetooth_key(void)\n{\n'
	 '\tuint8_t code = atmodule_stream_accessory_key();\n'
	 '\tif (code == 0 || code > 8) {\n\t\treturn ACT_NONE;\n\t}\n'
	 '\treturn keyassign_action((uint8_t)ui_svc_setting_get((uint8_t)(UI_SET_BT_KEY_FIRST + code - 1u)));\n}\n\n'
	 'void ui_svc_bluetooth_devices(ui_bt_devices_t *d)\n{\n'),
])

# ---- the UI: run what a button was assigned ----
# The UI task sends the key itself (as it does the radio's own keys): ui_app_key from inside ui_app_tick would put the
# tick's frame under the key's deepest call chain, and the stack check refuses that
edit('core/ui/ui_app.c', [
	('static bool emergency_key(const input_event_t *ev)\n',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '// The next speaker-mic button press as a key event, from what Settings > Bluetooth assigned it. A locked radio takes\n'
	 '// only Key lock\n'
	 'bool ui_app_bt_key(input_event_t *ev)\n{\n'
	 '\tuint8_t action = ui_svc_bluetooth_key();\n'
	 '\tif (action == ACT_NONE || (ui_st.locked && action != ACT_LOCK)) {\n\t\treturn false;\n\t}\n'
	 '\tev->action = action;\n\tev->gesture = GESTURE_PRESS;\n\tev->value = 0;\n\tev->injected = true;\n\treturn true;\n}\n#endif\n\n'
	 'static bool emergency_key(const input_event_t *ev)\n'),
])
edit('core/ui/ui_app.h', [
	('void ui_app_key(const input_event_t *ev);\n',
	 'void ui_app_key(const input_event_t *ev);\n'
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 'bool ui_app_bt_key(input_event_t *ev);\t// a speaker-mic button press to send to ui_app_key, if one is waiting\n#endif\n'),
])
edit('core/ui/ui.c', [
	('\t\tnow = hal_millis();\n\t\ts = radio_view_serial();\n\t\t// The graph takes',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '\t\tif (ui_app_bt_key(&ev)) {\t// a speaker-mic button\n'
	 '\t\t\tset_backlight(ui_app_brightness());\n\t\t\tui_app_key(&ev);\n\t\t\tdirty = true;\n\t\t}\n#endif\n'
	 '\t\tnow = hal_millis();\n\t\ts = radio_view_serial();\n\t\t// The graph takes'),
])

# ---- the menu ----
edit('core/ui/ui_menus.c', [
	('#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n// Settings > Bluetooth. The accessory rows only fill in while the module is on (Host port = Bluetooth)\n',
	 '#if CONFIG_BT_MODULE_TRANSPORT && CONFIG_HOSTLINK\n'
	 '// What a speaker-mic button can run (keyassign_bt_fn): a key that is pressed, not held down\n'
	 'static const int16_t v_btfn[] = { KEYFN_DEFAULT, KEYFN_ZONE_UP, KEYFN_ZONE_DOWN, KEYFN_TALK_TARGET, KEYFN_POWER,\n'
	 '\t\t\t\t  KEYFN_SCAN, KEYFN_KEY_LOCK, KEYFN_HOME_ZONE,\n'
	 '#if CONFIG_VFO_FM || CONFIG_VFO_DMR\n\t\t\t\t  KEYFN_VFO_TOGGLE, KEYFN_COPY_VFO,\n#endif\n'
	 '#if CONFIG_DMR\n\t\t\t\t  KEYFN_CALL_BACK, KEYFN_TALK_LABEL,\n#endif\n'
	 '#if CONFIG_DUAL_WATCH\n\t\t\t\t  KEYFN_AB, KEYFN_DUAL_WATCH,\n#endif\n'
	 '\t\t\t\t  KEYFN_MONITOR_TOGGLE, KEYFN_SCAN_SKIP };\n'
	 'static const tr_id_t n_btfn[] = { TRN(KEYFN_VALUE_NOTHING, "Nothing"), TRN(KEYFN_VALUE_NEXT_ZONE, "Next zone"),\n'
	 '\tTRN(KEYFN_VALUE_PREV_ZONE, "Prev zone"), TRN(KEYFN_VALUE_TALK_TARGET, "Talk target"),\n'
	 '\tTRN(KEYFN_VALUE_POWER_LEVEL, "Power level"), TRN(WORD_SCAN, "Scan"), TRN(WORD_KEY_LOCK, "Key lock"),\n'
	 '\tTRN(KEYFN_VALUE_HOME_ZONE, "Home zone"),\n'
	 '#if CONFIG_VFO_FM || CONFIG_VFO_DMR\n\tTRN(KEYFN_VALUE_VFO_CHANNEL, "VFO/Channel"), TRN(KEYFN_VALUE_COPY_TO_VFO, "Copy to VFO"),\n#endif\n'
	 '#if CONFIG_DMR\n\tTRN(KEYFN_VALUE_CALL_BACK, "Call back"), TRN(KEYFN_VALUE_TG_NAME_NUMBER, "TG name / number"),\n#endif\n'
	 '#if CONFIG_DUAL_WATCH\n\tTRX(KEYFN_VALUE_A_B, "A/B"), TRN(WORD_DUAL_WATCH, "Dual watch"),\n#endif\n'
	 '\tTRN(KEYFN_VALUE_MONITOR_TOGGLE, "Monitor toggle"), TRN(KEYFN_VALUE_SCAN_SKIP, "Scan skip") };\n'
	 '// Settings > Bluetooth. The accessory rows only fill in while the module is on (Host port = Bluetooth)\n'),
	('\tACTION(TRN(SET_ROW_BT_ACCESSORY_BATTERY, "Accessory battery"), "accessory speaker mic charge", SA_BT_BATT),\n};',
	 '\tACTION(TRN(SET_ROW_BT_ACCESSORY_BATTERY, "Accessory battery"), "accessory speaker mic charge", SA_BT_BATT),\n'
	 '\tLIST(TRN(SET_ROW_BT_B1_PRESS, "B1 press"), "speaker mic button programmable", UI_SET_BT_KEY_FIRST, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_B1_HOLD, "B1 hold"), "speaker mic button programmable long", UI_SET_BT_KEY_FIRST + 1, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_B2_PRESS, "B2 press"), "speaker mic button programmable", UI_SET_BT_KEY_FIRST + 2, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_B2_HOLD, "B2 hold"), "speaker mic button programmable long", UI_SET_BT_KEY_FIRST + 3, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_B3_PRESS, "B3 press"), "speaker mic button programmable", UI_SET_BT_KEY_FIRST + 4, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_B3_HOLD, "B3 hold"), "speaker mic button programmable long", UI_SET_BT_KEY_FIRST + 5, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_SOS_PRESS, "Emergency press"), "speaker mic button sos", UI_SET_BT_KEY_FIRST + 6, v_btfn, n_btfn),\n'
	 '\tLIST(TRN(SET_ROW_BT_SOS_HOLD, "Emergency hold"), "speaker mic button sos long", UI_SET_BT_KEY_FIRST + 7, v_btfn, n_btfn),\n};'),
	('\tif ((s->type == ST_LIST && s->id == UI_SET_HOST_PORT) ||\n',
	 '\tif ((s->type == ST_LIST && (s->id == UI_SET_HOST_PORT || (s->id >= UI_SET_BT_KEY_FIRST && s->id <= UI_SET_BT_KEY_LAST))) ||\n'),
])
print('bluetooth accessory keys applied')
