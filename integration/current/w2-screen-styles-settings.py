#!/usr/bin/env python3
"""RadioWorks screen styles, the part of the port that must fit every build variant (full, lean, dmr-fm).

settings_t's tail and the storage switch differ between variants (D-STAR fields come and go), so these edits anchor on
lines every variant has instead of being a diff. Run by tools/build_current.py with the patched tree as the argument,
after w2-screen-styles.patch. The RadioWorks parts are MIT, see core/ui/ui_w2_styles.c.
"""
import sys
from pathlib import Path

tree = Path(sys.argv[1])


def edit(rel, fn):
	p = tree / rel
	s = p.read_text()
	t = fn(s)
	p.write_text(t)


def once(s, old, new):
	if s.count(old) != 1:
		sys.exit(f'w2-screen-styles-settings: expected exactly one match for {old!r}, found {s.count(old)}')
	return s.replace(old, new, 1)


def settings_h(s):
	return once(s, '} settings_t;', '''	// W2WFP screen styles (RadioWorks, MIT; CONFIG_W2_STYLES). Appended: an older record reads 0 = Standard, Bright/Dark
	// as the theme byte says, no extras
	uint8_t w2_style;		// 0 Standard, 1 Tactical, 2 Modern (UI_W2_STYLE_*)
	uint8_t w2_extras;		// bit 0 Modern's LAST line, 1 its protocol line
	uint8_t w2_reserved[2];
} settings_t;''')


def storage(s):
	s = once(s, '\tcase UI_SET_THEME:\n\t\tsettings_read(&st);\n\t\treturn settings_theme(&st);\n',
	'''#if CONFIG_W2_STYLES
	case UI_SET_W2_STYLE:
		settings_read(&st);
		return st.w2_style <= 2 ? st.w2_style : 0;	// UI_W2_STYLE_STANDARD, TACTICAL, MODERN
#endif
	case UI_SET_THEME:
		settings_read(&st);
#if CONFIG_W2_STYLES
		return settings_theme(&st) == 1 ? 1 : 0;	// Bright (UI_THEME_LIGHT) or Dark (UI_THEME_DARK) mode only
#else
		return settings_theme(&st);
#endif
''')
	s = once(s, '#if CONFIG_DMR_TALKER_ALIAS\n\tcase UI_SET_ALIAS_FORMAT:\n\t\tif (value < 0',
	'''#if CONFIG_W2_STYLES
	case UI_SET_W2_STYLE:
		st = settings_begin();
		st->w2_style = (uint8_t)(value >= 0 && value <= 2 ? value : 0);
		settings_end(hal_millis());
		return true;
#endif
#if CONFIG_DMR_TALKER_ALIAS
	case UI_SET_ALIAS_FORMAT:
		if (value < 0''')
	return s + '''
#if CONFIG_W2_STYLES
uint8_t ui_svc_w2_style_extras(void)
{
	settings_t st;
	settings_read(&st);
	return st.w2_extras;
}
#endif
'''


def test(s):
	# only some variants pin the size in the test
	return s.replace('CHECK(sizeof(settings_t) == 464);', 'CHECK(sizeof(settings_t) == 468);')


edit('core/settings/settings.h', settings_h)
edit('core/ui/ui_svc_storage.c', storage)
edit('tests/host/settingsTest.c', test)
