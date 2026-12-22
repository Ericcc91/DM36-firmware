#!/usr/bin/env python3
"""Voice announcement: the radio says the zone and the channel when you change them (Settings > Sound > Voice prompts).

The words are short speech clips (8 kHz, 4-bit ADPCM, made by voice_gen.py with the open-source espeak-ng engine) kept in
program flash and played by the beep engine, so they come out of the radio speaker and, with the speaker mic's audio on,
the speaker mic's speaker. A zone change says "Zone n"; a channel change in zone 1 says the channel's name for the names
listed in voice_gen.py. Nothing is said while scanning or transmitting, or when the setting is off.
Run after bluetooth-audio.py (it uses the settings fields and the menu rows that script left).
"""
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
here = Path(__file__).resolve().parent


def edit(rel, pairs):
	p = root / rel
	s = p.read_text()
	for old, new in pairs:
		if s.count(old) != 1:
			sys.exit(f'{rel}: expected one match, found {s.count(old)} for {old[:70]!r}')
		s = s.replace(old, new, 1)
	p.write_text(s)


# ---- the clips, and the build option ----
shutil.copyfile(here / 'voice_clips.inc', root / 'core/radio/voice_clips.inc')
edit('core/config.h', [
	('#ifndef CONFIG_W2_STYLE_STANDARD\n',
	 '// Voice announcement: speech clips for the zone and channel names (core/radio/voice_clips.inc, beep.c)\n'
	 '#ifndef CONFIG_VOICE\n#define CONFIG_VOICE			0\n#endif\n'
	 '#if CONFIG_VOICE && !CONFIG_BEEP\n#error "CONFIG_VOICE needs CONFIG_BEEP"\n#endif\n'
	 '#ifndef CONFIG_W2_STYLE_STANDARD\n'),
])
edit('config/features.mk', [
	('FEATURES += W2_STYLES W2_STYLE_STANDARD\n',
	 'FEATURES += W2_STYLES W2_STYLE_STANDARD\n# Voice announcement of the zone and channel (a board turns it on)\nCONFIG_VOICE ?= n\nFEATURES += VOICE\n'),
])
edit('boards/dm36/config.mk', [
	('CONFIG_W2_STYLES ?= y\n', 'CONFIG_W2_STYLES ?= y\n# Voice announcement of the zone and channel\nCONFIG_VOICE ?= y\n'),
])

# ---- the beep engine plays the clips ----
edit('core/radio/beep.h', [
	('#if CONFIG_CW\n// Only local PCM. A zero-length message',
	 '#if CONFIG_VOICE\n'
	 '// Say speech clips (ids from voice_clips.inc, up to 4) at level 1..100: the same stream and the same route as a beep\n'
	 'void beep_voice(const uint8_t *ids, uint8_t n, uint8_t level, bool shared);\n'
	 '// The clips for a channel name (case ignored; 0 clips for a name nobody recorded) and for "zone n" (n from 1)\n'
	 'uint8_t beep_voice_channel(const char *name, uint8_t *ids);\n'
	 'uint8_t beep_voice_zone(uint16_t number, uint8_t *ids);\n'
	 '#endif\n'
	 '#if CONFIG_CW\n// Only local PCM. A zero-length message'),
])
edit('core/radio/beep.c', [
	('#include "radio/beep.h"\n', '#include "radio/beep.h"\n#include <ctype.h>\n'),
	('// Handed from the radio task to the audio side\nstatic uint8_t req_pattern;',
	 '#if CONFIG_VOICE\n'
	 '#include "voice_clips.inc"\n'
	 '#define BEEP_VOICE ((beep_t)(BEEP_COUNT + 2u))\n'
	 '#define VOICE_IDS	4u\n'
	 '#define VOICE_GAP	480u	// 60 ms between words\n'
	 '#define VC_COUNT	(sizeof vc_table / sizeof vc_table[0])\n'
	 'static uint8_t vo_req[2][VOICE_IDS], vo_req_n[2], vo_slot, vo_next;\n'
	 '// The clips being played (audio side): the word, where it is, the decoder\'s state\n'
	 'static struct {\n\tuint8_t ids[VOICE_IDS], n, i;\n\tconst uint8_t *data;\n\tuint16_t cnt, pos, gap;\n\tint32_t pred, idx, amp;\n} vo;\n'
	 '// IMA ADPCM\n'
	 'static const int16_t vo_step[89] = {\n'
	 '\t7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,\n'
	 '\t107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796,\n'
	 '\t876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871,\n'
	 '\t5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,\n'
	 '\t27086, 29794, 32767 };\n'
	 'static const int8_t vo_adj[8] = { -1, -1, -1, -1, 2, 4, 6, 8 };\n\n'
	 'static void voice_start(int32_t amp)\n{\n'
	 '\tuint8_t slot = vo_slot;\n\tmemcpy(vo.ids, vo_req[slot], VOICE_IDS);\n\tvo.n = vo_req_n[slot];\n\tvo.i = 0;\n\tvo.cnt = vo.pos = vo.gap = 0;\n'
	 '\tvo.amp = amp > 32767 ? 32767 : amp;\n}\n\n'
	 '// The next sample of the words (level applied): false when they are done\n'
	 'static bool voice_next(int32_t *v)\n{\n'
	 '\tfor (;;) {\n'
	 '\t\tif (vo.gap != 0) {\n\t\t\tvo.gap--;\n\t\t\t*v = 0;\n\t\t\treturn true;\n\t\t}\n'
	 '\t\tif (vo.cnt == 0 || vo.pos >= vo.cnt) {\n'
	 '\t\t\tbool had = vo.cnt != 0;\n\t\t\tvo.cnt = 0;\n'
	 '\t\t\tif (vo.i >= vo.n) {\n\t\t\t\treturn false;\n\t\t\t}\n'
	 '\t\t\tif (had) {\n\t\t\t\tvo.gap = VOICE_GAP;\n\t\t\t\tcontinue;\n\t\t\t}\n'
	 '\t\t\tuint8_t id = vo.ids[vo.i++];\n'
	 '\t\t\tif (id >= VC_COUNT) {\n\t\t\t\tcontinue;\n\t\t\t}\n'
	 '\t\t\tvo.cnt = vc_table[id].samples;\n\t\t\tvo.data = vc_table[id].data;\n\t\t\tvo.pred = vc_table[id].first;\n\t\t\tvo.idx = 0;\n\t\t\tvo.pos = 0;\n'
	 '\t\t}\n'
	 '\t\tif (vo.pos != 0) {\n'
	 '\t\t\tunsigned k = vo.pos - 1u;\n'
	 '\t\t\tint32_t code = (vo.data[k >> 1] >> ((k & 1u) ? 4 : 0)) & 15;\n'
	 '\t\t\tint32_t step = vo_step[vo.idx];\n'
	 '\t\t\tint32_t d = step >> 3;\n'
	 '\t\t\td += (code & 4) ? step : 0;\n\t\t\td += (code & 2) ? step >> 1 : 0;\n\t\t\td += (code & 1) ? step >> 2 : 0;\n'
	 '\t\t\tvo.pred += (code & 8) ? -d : d;\n'
	 '\t\t\tvo.pred = vo.pred > 32767 ? 32767 : vo.pred < -32768 ? -32768 : vo.pred;\n'
	 '\t\t\tvo.idx += vo_adj[code & 7];\n'
	 '\t\t\tvo.idx = vo.idx < 0 ? 0 : vo.idx > 88 ? 88 : vo.idx;\n'
	 '\t\t}\n'
	 '\t\tvo.pos++;\n'
	 '\t\t*v = (vo.pred * vo.amp) >> 15;\n'
	 '\t\treturn true;\n\t}\n}\n'
	 '#endif\n\n'
	 '// Handed from the radio task to the audio side\nstatic uint8_t req_pattern;'),
	('\tbool custom = CONFIG_SIG_TONES && b == BEEP_CUSTOM;\n#if CONFIG_CW\n\tcustom = custom || b == BEEP_MORSE;\n#endif\n',
	 '\tbool custom = CONFIG_SIG_TONES && b == BEEP_CUSTOM;\n#if CONFIG_CW\n\tcustom = custom || b == BEEP_MORSE;\n#endif\n'
	 '#if CONFIG_VOICE\n\tcustom = custom || b == BEEP_VOICE;\n#endif\n'),
	('void beep_service(bool shared, uint32_t now_ms)\n{',
	 '#if CONFIG_VOICE\n'
	 'void beep_voice(const uint8_t *ids, uint8_t n, uint8_t level, bool shared)\n{\n'
	 '\tif (ids == NULL || n == 0 || n > VOICE_IDS) {\n\t\treturn;\n\t}\n'
	 '\tuint8_t slot = vo_next;\n\tvo_next ^= 1u;\n'
	 '\tmemset(vo_req[slot], 0xFF, VOICE_IDS);\n\tmemcpy(vo_req[slot], ids, n);\n\tvo_req_n[slot] = n;\n'
	 '\tvo_slot = slot;\n\tbeep_play(BEEP_VOICE, level, shared);\n}\n\n'
	 'uint8_t beep_voice_channel(const char *name, uint8_t *ids)\n{\n'
	 '\tif (name == NULL) {\n\t\treturn 0;\n\t}\n'
	 '\tfor (unsigned c = 0; c < sizeof vc_channels / sizeof vc_channels[0]; c++) {\n'
	 '\t\tconst char *a = name, *b = vc_channels[c].name;\n'
	 '\t\twhile (*a != 0 && *b != 0 && tolower((unsigned char)*a) == tolower((unsigned char)*b)) {\n\t\t\ta++;\n\t\t\tb++;\n\t\t}\n'
	 '\t\tif (*a != 0 || *b != 0) {\n\t\t\tcontinue;\n\t\t}\n'
	 '\t\tuint8_t n = 0;\n'
	 '\t\twhile (n < 3 && vc_channels[c].clips[n] != 0xFF) {\n\t\t\tids[n] = vc_channels[c].clips[n];\n\t\t\tn++;\n\t\t}\n'
	 '\t\treturn n;\n\t}\n\treturn 0;\n}\n\n'
	 'uint8_t beep_voice_zone(uint16_t number, uint8_t *ids)\n{\n'
	 '\tif (number < 1 || number > 16) {\n\t\treturn 0;\n\t}\n'
	 '\tids[0] = VC_ZONE;\n\tids[1] = (uint8_t)(VC_N1 + number - 1u);\n\treturn 2;\n}\n'
	 '#endif\n\n'
	 'void beep_service(bool shared, uint32_t now_ms)\n{'),
	('#if CONFIG_SIG_TONES\n\t\tif (cb_pattern == BEEP_CUSTOM) {',
	 '#if CONFIG_VOICE\n\t\tif (cb_pattern == BEEP_VOICE) {\n\t\t\tvoice_start((int32_t)req_level * AMP_PER_LEVEL * 2);\n\t\t\tsegs = NULL;\n\t\t\tcount = 0;\n\t\t} else\n#endif\n'
	 '#if CONFIG_SIG_TONES\n\t\tif (cb_pattern == BEEP_CUSTOM) {'),
	('\t\tif (!beep_gen_next(&cb_gen, &v)) {\n\t\t\tcb_active = false;\n\t\t\treturn true;\t// the rest of this block is left as it was\n\t\t}\n',
	 '#if CONFIG_VOICE\n\t\tif (cb_pattern == BEEP_VOICE) {\n\t\t\tif (!voice_next(&v)) {\n\t\t\t\tcb_active = false;\n\t\t\t\treturn true;\n\t\t\t}\n\t\t} else\n#endif\n'
	 '\t\tif (!beep_gen_next(&cb_gen, &v)) {\n\t\t\tcb_active = false;\n\t\t\treturn true;\t// the rest of this block is left as it was\n\t\t}\n'),
	('\t    cb_pattern != BEEP_MORSE &&\n#endif\n\t    !beep_gen_more(&cb_gen)) {',
	 '\t    cb_pattern != BEEP_MORSE &&\n#endif\n#if CONFIG_VOICE\n\t    cb_pattern != BEEP_VOICE &&\n#endif\n\t    !beep_gen_more(&cb_gen)) {'),
])

# ---- the radio task: a request that carries the clip ids ----
edit('core/radio/radio.h', [
	('void radio_req_beep_after(uint8_t beep, uint32_t delay_ms);',
	 'void radio_req_beep_after(uint8_t beep, uint32_t delay_ms);\n'
	 '// Speech clips (radio/beep.h beep_voice): up to four ids, one per byte, 0xFF in the unused bytes (CONFIG_VOICE)\n'
	 '#define RADIO_VOICE_REQ	0x7F\nvoid radio_req_voice(uint32_t packed);'),
])
edit('core/radio/radio_task.c', [
	('void radio_req_beep_after(uint8_t b, uint32_t delay_ms) { post_pair(RREQ_BEEP, b, delay_ms, 0); }',
	 'void radio_req_beep_after(uint8_t b, uint32_t delay_ms) { post_pair(RREQ_BEEP, b, delay_ms, 0); }\n'
	 'void radio_req_voice(uint32_t packed) { post_pair(RREQ_BEEP, RADIO_VOICE_REQ, packed, 0); }'),
])
edit('core/radio/radio_sm.c', [
	('// --- Signaling tones (sigtone.h, docs/spec/radio-features.md 4.3) ---',
	 '#if CONFIG_BEEP && CONFIG_VOICE\n'
	 '// The clips a voice request names (radio_req_voice)\n'
	 'static void voice_say(const radio_sm_t *sm, uint32_t packed)\n{\n'
	 '\tuint8_t ids[4], n = 0;\n'
	 '\twhile (n < 4 && ((packed >> (8u * n)) & 0xFFu) != 0xFFu) {\n\t\tids[n] = (uint8_t)(packed >> (8u * n));\n\t\tn++;\n\t}\n'
	 '\tbeep_voice(ids, n, beep_level_now(sm), beep_shared_now());\n}\n#endif\n\n'
	 '// --- Signaling tones (sigtone.h, docs/spec/radio-features.md 4.3) ---'),
	('\tcase RREQ_BEEP:\n\t\tif (req->arg == BEEP_KEY && !sm->set.key_beep) {',
	 '\tcase RREQ_BEEP:\n#if CONFIG_BEEP && CONFIG_VOICE\n\t\tif (req->arg == RADIO_VOICE_REQ) {\n\t\t\tvoice_say(sm, req->arg2);\n\t\t\tbreak;\n\t\t}\n#endif\n'
	 '\t\tif (req->arg == BEEP_KEY && !sm->set.key_beep) {'),
])

# ---- the UI: say the zone and channel when they change ----
edit('core/ui/ui_svc.h', [
	('void ui_svc_beep(uint8_t beep);',
	 'void ui_svc_beep(uint8_t beep);\n'
	 '// Say the zone (zone > 0: "zone n") and then the channel (a name with a recording; NULL for none). CONFIG_VOICE\n'
	 'void ui_svc_voice_say(const char *channel, uint16_t zone);'),
])
edit('core/ui/ui_svc_stub.c', [
	('WEAK void ui_svc_beep(uint8_t beep) { (void)beep; }',
	 'WEAK void ui_svc_beep(uint8_t beep) { (void)beep; }\nWEAK void ui_svc_voice_say(const char *channel, uint16_t zone) { (void)channel; (void)zone; }'),
])
edit('core/ui/ui_svc_radio.c', [
	('#include "radio/beep.h"\n', '#include "radio/beep.h"\n#include "hal_time.h"\n'),
	('#if CONFIG_VOICE_NEVER\n', '#if CONFIG_VOICE_NEVER\n') if False else
	('#if CONFIG_BEEP\nvoid ui_svc_beep(uint8_t beep)',
	 '#if CONFIG_BEEP && CONFIG_VOICE\n'
	 'static uint32_t vo_packed, vo_due;\nstatic bool vo_wait;\n\n'
	 'void ui_svc_voice_say(const char *channel, uint16_t zone)\n{\n'
	 '\tuint8_t ids[4], n = 0, w[3];\n'
	 '\tif (zone != 0) {\n\t\tn = beep_voice_zone(zone, ids);\n\t}\n'
	 '\tuint8_t c = beep_voice_channel(channel, w);\n'
	 '\tfor (uint8_t k = 0; k < c && n < 4; k++) {\n\t\tids[n++] = w[k];\n\t}\n'
	 '\tif (n == 0) {\n\t\treturn;\n\t}\n'
	 '\tuint32_t packed = 0xFFFFFFFFu;\n'
	 '\tfor (uint8_t k = 0; k < n; k++) {\n\t\tpacked = (packed & ~(0xFFu << (8u * k))) | ((uint32_t)ids[k] << (8u * k));\n\t}\n'
	 '\tuint32_t wait = ui_svc_bluetooth_wake();\n'
	 '\tif (wait != 0) {\t// a speaker mic on "on receive": its audio link opens first, the name follows\n'
	 '\t\tvo_packed = packed;\n\t\tvo_due = hal_millis() + wait;\n\t\tvo_wait = true;\n\t\treturn;\n\t}\n'
	 '\tvo_wait = false;\n\tradio_req_voice(packed);\n}\n\n'
	 'void ui_svc_voice_flush(bool link_ready)\n{\n\tif (vo_wait && (link_ready || (int32_t)(hal_millis() - vo_due) >= 0)) {\n\t\tvo_wait = false;\n\t\tradio_req_voice(vo_packed);\n\t}\n}\n#endif\n\n'
	 '#if CONFIG_BEEP\nvoid ui_svc_beep(uint8_t beep)'),
])
edit('core/ui/ui_app.c', [
	('bool ui_app_tick(const radio_view_t *v, uint32_t now_ms)\n{',
	 '#if CONFIG_VOICE\n'
	 '// Voice announcement: a zone or channel change the user made says the zone ("zone n") and, in zone 1, the channel\'s\n'
	 '// name. Nothing at power-up (the first view with a zone), while scanning or transmitting\n'
	 'static void voice_watch(const radio_view_t *v)\n{\n'
	 '\tstatic bool seeded;\n\tstatic uint16_t zone, pos;\n'
	 '\tif (v->zone_size == 0 || (seeded && v->zone_index == zone && v->zone_pos == pos)) {\n\t\treturn;\n\t}\n'
	 '\tbool was = seeded, zone_changed = v->zone_index != zone;\n'
	 '\tseeded = true;\n\tzone = v->zone_index;\n\tpos = v->zone_pos;\n'
	 '\tif (!was || v->scan != 0 || v->state == RS_TX || ui_svc_setting_get(UI_SET_VOICE_PROMPTS) == 0) {\n\t\treturn;\n\t}\n'
	 '\tui_svc_voice_say(zone == 0 ? v->ch.name : NULL, zone_changed ? (uint16_t)(zone + 1u) : 0);\n}\n#endif\n\n'
	 'bool ui_app_tick(const radio_view_t *v, uint32_t now_ms)\n{'),
	('\tnow = now_ms;\n\tui_st.now_ms = now_ms;\n',
	 '\tnow = now_ms;\n\tui_st.now_ms = now_ms;\n#if CONFIG_VOICE\n\tvoice_watch(v);\n#endif\n'),
])

# ---- the setting: Settings > Sound > Voice prompts ----
edit('core/settings/settings.h', [
	('\tuint8_t reserved_pin;', '\tuint8_t voice_on;\t// Settings > Sound > Voice prompts: 1 on'),
	('uint16_t settings_bt_mic_delay(void);',
	 'bool settings_voice(void);\nvoid settings_set_voice(bool on, uint32_t now_ms);\nuint16_t settings_bt_mic_delay(void);'),
])
edit('core/settings/settings.c', [
	('uint16_t settings_bt_mic_delay(void)\n{',
	 'bool settings_voice(void)\n{\n\tstorage_quick_lock();\n\tensure();\n\tbool on = live.voice_on == 1;\n\tstorage_quick_unlock();\n\treturn on;\n}\n\n'
	 'void settings_set_voice(bool on, uint32_t now_ms)\n{\n\tsettings_t *st = settings_begin();\n\tst->voice_on = on ? 1 : 0;\n\tsettings_end(now_ms);\n}\n\n'
	 'uint16_t settings_bt_mic_delay(void)\n{'),
])
edit('core/ui/ui_svc_storage.c', [
	('\tcase UI_SET_BT_MICDELAY:\n\t\treturn settings_bt_mic_delay();\n',
	 '\tcase UI_SET_BT_MICDELAY:\n\t\treturn settings_bt_mic_delay();\n\tcase UI_SET_VOICE_PROMPTS:\n\t\treturn settings_voice() ? 1 : 0;\n'),
	('\tcase UI_SET_BT_MICDELAY:\n\t\tsettings_set_bt_mic_delay((uint16_t)(value < 0 ? 0 : value), hal_millis());\n\t\treturn true;\n',
	 '\tcase UI_SET_BT_MICDELAY:\n\t\tsettings_set_bt_mic_delay((uint16_t)(value < 0 ? 0 : value), hal_millis());\n\t\treturn true;\n'
	 '\tcase UI_SET_VOICE_PROMPTS:\n\t\tsettings_set_voice(value != 0, hal_millis());\n\t\treturn true;\n'),
])
edit('core/ui/ui_menus.c', [
	('\tcase UI_SET_VOICE_PROMPTS:\n\t\treturn TR(WHY_VOICE_PROMPTS_NOT_IN_BUILD, "Voice prompts: not in this build");',
	 '\tcase UI_SET_VOICE_PROMPTS:\n\t\treturn CONFIG_VOICE ? NULL : TR(WHY_VOICE_PROMPTS_NOT_IN_BUILD, "Voice prompts: not in this build");'),
])
print('voice announcement applied')
