# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 lyra XE1POC
import importlib.util
import io
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location('build_current', Path(__file__).parents[1] / 'tools/build_current.py')
build_current = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_current)


class BuildTreeGuards(unittest.TestCase):
    def test_high_band_gain_default_and_opt_out(self):
        cases = (([], True), (['--weak-uhf-rx'], True), (['--no-weak-uhf-rx'], False))
        for options, enabled in cases:
            args = ['build_current.py', '--board', 'dm36', *options]
            with self.subTest(options=options), patch('sys.argv', args), \
                    patch.object(build_current, 'check_monitor_cw'), \
                    patch.object(build_current, 'prepare'), \
                    patch.object(build_current, 'out', side_effect=['eeb1b0ef', '1796523680']), \
                    patch.object(build_current, 'run') as run:
                build_current.main()
                applied = [call.args[3] for call in run.call_args_list
                           if call.args[:3] == ('git', 'apply', '--binary')]
                self.assertEqual(applied.count(build_current.PATCH_DIR / 'weak-uhf-rx.patch'), int(enabled))

    def test_refuses_nonempty_directory_without_initializing_git(self):
        with TemporaryDirectory() as directory:
            tree = Path(directory)
            existing = tree / 'backup.txt'
            existing.write_text('keep this file', encoding='utf-8')
            with patch.object(build_current, 'run') as run:
                run.side_effect = AssertionError('Git ran in a nonempty directory')
                with self.assertRaisesRegex(SystemExit, 'not empty'):
                    build_current.prepare(tree)
                run.assert_not_called()
            self.assertEqual(existing.read_text(encoding='utf-8'), 'keep this file')
            self.assertFalse((tree / '.git').exists())


class StandardReceiveTools(unittest.TestCase):
    def build_command(self, *arguments, dstar=True):
        with patch('sys.argv', ['build_current.py', '--board', 'dm36', *arguments]), \
                patch.object(build_current, 'check_monitor_cw'), \
                patch.object(build_current, 'prepare') as prepare, \
                patch.object(build_current, 'out', side_effect=['eeb1b0ef', '1796523680']), \
                patch.object(build_current, 'run') as run:
            build_current.main()
        *patches, w2_patch, w2_settings, bt_script, bt_tests, bt_dev_script, bt_dev_tests, bt_btn_script, bt_btn_tests, bt_key_script, bt_key_tests, bt_audio_script, bt_audio_tests, bt_hf_script, bt_hf_tests, voice_script, voice_tests, sync_catalogs, make = [call.args for call in run.call_args_list]
        expected = ('weak-uhf-rx.patch', 'ui-bubble-palettes.patch', 'startup-cat.patch',
                    'tier3-control-replies.patch', 'night-shift-green.patch', 'ui-bubble-channels.patch',
                    'ui-bubble-light-pink.patch',
                    'ysf-wiresx-reply.patch', 'ysf-wiresx-soft-rx.patch', 'update-cat.patch')
        if '--p25-phase2' in arguments:
            expected = ('p25-phase2.patch', 'p25-phase2-rx-acquisition.patch', 'p25-phase2-follow-clock.patch',
                        'p25-phase2-sync-fade.patch', 'p25-phase2-display-test.patch') + expected + ('p25-sync-entry.patch',)
        expected += ('m17-rx-recovery.patch', 'p25-simulcast.patch')
        if '--p25-phase2' in arguments:
            expected += ('p25-phase2-rx-tracking.patch',)
        expected += ('tier3-group-dialing-and-fm-release.patch', 'fd6818-dcs-turnoff.patch', 'dcs-qualified-release.patch', 'p25-adp.patch', 'capacity-plus.patch', 'rx-scan-squelch.patch', 'air-grid-dtmf.patch', 'easy-controls.patch')
        expected += ('dm36-digital-voice.patch',
                     'dm36-alias-ui-full.patch' if prepare.call_args.args[1] else 'dm36-alias-ui-lean.patch')
        expected += ('my-radio-digital-identity.patch',
                     'my-radio-digital-identity-dstar.patch' if dstar else 'my-radio-digital-identity-nodstar.patch')
        expected += ('dm36-nxdn-order-full.patch' if dstar else 'dm36-nxdn-order-lean.patch',
                     'dm36-nxdn-selector.patch', 'wiresx-status-confirmation.patch', 'ysf-wiresx-directory.patch',
                     'ysf-wiresx-reply-diagnostics.patch', 'dm36-ysf-budget.patch')
        if '--extended-fm' in arguments:
            expected += ('extended-fm.patch',)
        phase2 = '--p25-phase2' in arguments
        self.assertEqual(prepare.call_args.kwargs['data_rx'], phase2)
        if phase2:
            expected += ('data-rx.patch',)
        self.assertEqual(patches, [('git', 'apply', '--binary', build_current.PATCH_DIR / name)
                                   for name in expected])
        # RadioWorks screen styles: the patch, then the settings/storage edits that fit every variant
        self.assertEqual(w2_patch, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'w2-screen-styles.patch'))
        self.assertEqual(w2_settings[:2], ('python3', build_current.PATCH_DIR / 'w2-screen-styles-settings.py'))
        # Settings > Bluetooth (the DM36 accessory button monitor): its script, then its host tests
        self.assertEqual(bt_script[:2], ('python3', build_current.PATCH_DIR / 'bluetooth-menu.py'))
        self.assertEqual(bt_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'bluetooth-menu-tests.patch'))
        self.assertEqual(bt_dev_script[:2], ('python3', build_current.PATCH_DIR / 'bluetooth-devices.py'))
        self.assertEqual(bt_dev_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'bluetooth-devices-tests.patch'))
        self.assertEqual(bt_btn_script[:2], ('python3', build_current.PATCH_DIR / 'bluetooth-buttons.py'))
        self.assertEqual(bt_btn_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'bluetooth-buttons-tests.patch'))
        self.assertEqual(bt_key_script[:2], ('python3', build_current.PATCH_DIR / 'bluetooth-keys.py'))
        self.assertEqual(bt_key_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'bluetooth-keys-tests.patch'))
        self.assertEqual(bt_audio_script[:2], ('python3', build_current.PATCH_DIR / 'bluetooth-audio.py'))
        self.assertEqual(bt_audio_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'bluetooth-audio-tests.patch'))
        self.assertEqual(bt_hf_script[:2], ('python3', build_current.PATCH_DIR / 'bluetooth-hf.py'))
        self.assertEqual(bt_hf_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'bluetooth-hf-tests.patch'))
        self.assertEqual(voice_script[:2], ('python3', build_current.PATCH_DIR / 'voice-prompts.py'))
        self.assertEqual(voice_tests, ('git', 'apply', '--binary', build_current.PATCH_DIR / 'voice-prompts-tests.patch'))
        self.assertEqual(sync_catalogs[0], 'python3')
        self.assertEqual(sync_catalogs[1].name, 'i18n.py')
        self.assertEqual(sync_catalogs[2], '--sync')
        self.assertEqual(make[0], 'make')
        return run.call_args.args, prepare.call_args.args

    def test_extended_fm_uses_distinct_output(self):
        command, _ = self.build_command('--extended-fm', dstar=True)
        self.assertIn('BUILD=build/dm36-ext-fm', command)
        self.assertIn('GITVERSION=eeb1b0ef-xfm', command)

    def test_every_standard_preset_has_frequency_scan_and_morse(self):
        for variant in build_current.RELEASE_VARIANTS:
            with self.subTest(variant=variant):
                command, prepare = self.build_command('--variant', variant, dstar=variant == 'full')
                self.assertIn('RFOUNDRY_PRESET=' + variant, command)
                self.assertIn('CONFIG_MONITOR_SCAN=y', command)
                self.assertIn('CONFIG_CW=y', command)
                self.assertIn('CONFIG_SATELLITE_TLE=n', command)
                self.assertEqual(prepare[1], variant == 'full')

    def test_my_radio_menu_with_dstar_disabled(self):
        command, prepare = self.build_command('--no-dstar', dstar=False)
        self.assertIn('CONFIG_DSTAR=n', command)
        self.assertFalse(prepare[1])

    def test_phase2_keeps_the_simulcast_filter_and_omits_m17_buffers(self):
        command, _ = self.build_command('--p25-phase2')
        self.assertIn('CONFIG_P25=y', command)
        self.assertIn('CONFIG_P25_TRUNK=y', command)
        self.assertIn('CONFIG_M17=n', command)

    def test_explicit_opt_outs_are_independent(self):
        for module, config, other in (
                ('monitor-scan', 'MONITOR_SCAN', 'CW'), ('cw', 'CW', 'MONITOR_SCAN')):
            with self.subTest(module=module):
                command, _ = self.build_command('--without', module)
                self.assertIn('RFOUNDRY_PRESET=custom', command)
                self.assertIn('CONFIG_' + config + '=n', command)
                self.assertIn('CONFIG_' + other + '=y', command)
        command, _ = self.build_command('--without', 'monitor-scan', '--without', 'cw')
        self.assertIn('CONFIG_MONITOR_SCAN=n', command)
        self.assertIn('CONFIG_CW=n', command)

    def test_existing_explicit_with_options_remain_compatible(self):
        command, _ = self.build_command('--with', 'monitor-scan', '--with', 'cw')
        self.assertIn('CONFIG_MONITOR_SCAN=y', command)
        self.assertIn('CONFIG_CW=y', command)

    def test_conflicting_options_fail_before_preparing_a_tree(self):
        with patch('sys.argv', ['build_current.py', '--with', 'cw', '--without', 'cw']), \
                patch.object(build_current, 'prepare') as prepare, \
                redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                build_current.main()
        self.assertEqual(error.exception.code, 2)
        prepare.assert_not_called()


if __name__ == '__main__':
    unittest.main()
