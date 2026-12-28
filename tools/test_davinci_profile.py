#!/usr/bin/env python3
"""Minimal Phase 1A tests for the DAVINCI machine/ADT profile.

Run: python3 tools/test_davinci_profile.py
"""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adt  # noqa: E402
import mkadt  # noqa: E402

SEED = bytes(range(64))

# SHA-256 of the default SWEET ADT with SEED and no optional /product node.
# These are the pre-DAVINCI baseline values and must not change.
SWEET_BASELINE = {
    'sweet': '439e9ef56b04aac6ad21df2cc594d77c44be6816aa2ffc0f1a224b4174627e3b',
    'sweet-qemu': '2c1aa8786563a84393b4790b8733fab583cf98be953e043f5cc22c79d4322a22',
    'sweet-highmem': 'b6b26abe2e98ce1109bda72421e2ea346116bd82ea473b69e937f3a25462d163',
}


def node_at(root, *names):
    n = root
    for name in names:
        matches = [c for c in n.children if c.name == name]
        if len(matches) != 1:
            raise AssertionError(f'expected one {name!r} under {n.name!r}, got {len(matches)}')
        n = matches[0]
    return n


def prop(node, name):
    for n, _flags, value in node.props:
        if n == name:
            return value
    raise AssertionError(f'{node.name!r} has no property {name!r}')


def u32(value):
    return int.from_bytes(value, 'little')


def u64s(value):
    assert len(value) % 8 == 0, len(value)
    return [int.from_bytes(value[i:i + 8], 'little') for i in range(0, len(value), 8)]


def cstr(value):
    return value.rstrip(b'\0').decode()


def patch_section(patch_name, target):
    patch_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'xnu', 'patches')
    with open(os.path.join(patch_dir, patch_name)) as f:
        lines = f.read().splitlines()
    sections = []
    current = []
    for line in lines:
        if line.startswith('--- ') and current:
            sections.append(current)
            current = []
        current.append(line)
    if current:
        sections.append(current)
    for section in sections:
        if f'+++ b/{target}' in section:
            return section
    raise AssertionError(f'{patch_name} has no section for {target}')


def added_lines(section):
    return [line[1:] for line in section if line.startswith('+') and not line.startswith('+++')]


def workflow_text():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        '..', '.github', 'workflows', 'xnu.yml')
    with open(path) as f:
        return f.read()


def workflow_steps(text):
    steps_text = text.split('    steps:\n', 1)[1]
    return [block for block in re.split(r'(?m)^      - ', steps_text) if block.strip()]


def workflow_step(steps, needle):
    matches = [step for step in steps if needle in step]
    if len(matches) != 1:
        raise AssertionError(f'expected one workflow step containing {needle!r}, got {len(matches)}')
    return matches[0]


class DavinciProfileTests(unittest.TestCase):
    def setUp(self):
        # Keep the test independent of the local Apple D22AP tree.
        self._orig_product = mkadt.d22ap_product
        mkadt.d22ap_product = lambda path=None: None

    def tearDown(self):
        mkadt.d22ap_product = self._orig_product

    def build(self, machine='sweet', **kwargs):
        blob = adt.serialize(mkadt.build(seed=SEED, machine=machine, **kwargs))
        return adt.parse(blob)[0], blob

    def test_sweet_default_output_unchanged(self):
        for name, kwargs in [
            ('sweet', {}),
            ('sweet-qemu', {'qemu': True}),
            ('sweet-highmem', {'highmem': True}),
        ]:
            root, blob = self.build(**kwargs)
            self.assertEqual(hashlib.sha256(blob).hexdigest(), SWEET_BASELINE[name], name)
            self.assertIn('xiaomi,sweet', [x.decode() for x in prop(root, 'compatible').split(b'\0') if x])
        # The default profile still carries the SWEET-specific nodes.
        root, _ = self.build()
        self.assertTrue(any(c.name == 'sweet-fbcon' for c in root.children))
        self.assertTrue(any(c.name == 'sweet-ufs' for c in root.children))
        self.assertEqual(len(node_at(root, 'cpus').children), 8)

    def test_davinci_phase1a_structure(self):
        root, _ = self.build(machine='davinci')
        compat = [x.decode() for x in prop(root, 'compatible').split(b'\0') if x]
        self.assertIn('xiaomi,davinci', compat)
        self.assertIn('qcom,sdmmagpie', compat)
        self.assertIn('iPhone10,3', compat)  # iOS 16.7.16 userland identity preserved

        chosen = node_at(root, 'chosen')
        self.assertEqual(u64s(prop(chosen, 'dram-base')), [0xb0000000])
        self.assertEqual(u64s(prop(chosen, 'dram-size')), [0x4ff00000])
        self.assertEqual(cstr(prop(chosen, 'davinci,memory-handoff')),
                         'provisional-live-fdt; abl-unverified')
        self.assertEqual(u64s(prop(chosen, 'davinci,dram-banks')),
                         [0x80000000, 0x80000000, 0x100000000, 0xfcc00000])
        self.assertEqual(u32(prop(chosen, 'embedded-panic-log-size')), mkadt.PANIC_LOG_SIZE)

        cpus = node_at(root, 'cpus')
        self.assertEqual(len(cpus.children), 1)
        cpu0 = cpus.children[0]
        self.assertEqual(cpu0.name, 'cpu0')
        self.assertEqual(cstr(prop(cpu0, 'compatible')), 'arm,armv8')
        self.assertEqual(u32(prop(cpu0, 'reg')), 0)
        self.assertEqual(cstr(prop(cpu0, 'state')), 'running')
        self.assertEqual(u32(prop(cpu0, 'timebase-frequency')), 19200000)
        self.assertEqual(u32(prop(cpu0, 'l2-cache-size')), 0x20000)
        self.assertEqual(u32(prop(cpu0, 'l3-cache-size')), 0x100000)

        arm_io = node_at(root, 'arm-io')
        self.assertEqual([c.name for c in arm_io.children], ['gic'])
        gic = arm_io.children[0]
        self.assertEqual(cstr(prop(gic, 'compatible')), 'arm,gic-v3')
        self.assertEqual(u32(prop(gic, 'virtual-timer-intid')), 19)
        self.assertEqual(u64s(prop(gic, 'reg')),
                         [0x16a00000, 0x10000, 0x16a60000, 0x100000])

        pram = node_at(root, 'pram')
        self.assertEqual(u64s(prop(pram, 'reg')), [0xfff00000, 0x100000])

        names = [c.name for c in root.children]
        for forbidden in ('sweet-fbcon', 'sweet-ufs', 'disp0', 'buttons'):
            self.assertNotIn(forbidden, names)

    def test_davinci_highmem_uses_upper_live_fdt_bank(self):
        root, _ = self.build(machine='davinci', highmem=True)
        chosen = node_at(root, 'chosen')
        self.assertEqual(u64s(prop(chosen, 'dram-base')), [0x100000000])
        self.assertEqual(u64s(prop(chosen, 'dram-size')), [0xfcb00000])
        pram = node_at(root, 'pram')
        self.assertEqual(u64s(prop(pram, 'reg')), [0x1fcb00000, 0x100000])

    def test_davinci_rejects_qemu(self):
        with self.assertRaises(ValueError):
            mkadt.build(seed=SEED, machine='davinci', qemu=True)

    def test_davinci_cli_selector(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'davinci.adt')
            proc = subprocess.run(
                [sys.executable, mkadt.__file__, out, '--machine', 'davinci'],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out, 'rb') as f:
                root, _ = adt.parse(f.read())
            compat = [x.decode() for x in prop(root, 'compatible').split(b'\0') if x]
            self.assertIn('xiaomi,davinci', compat)
            self.assertEqual(len(node_at(root, 'cpus').children), 1)

    def test_xnu_patch_declares_davinci_profile(self):
        patch = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             '..', 'xnu', 'patches', '0082-davinci-machine-profile.patch')
        with open(patch) as f:
            text = f.read()
        for needle in (
            'MACHINE_FLAGS_ARM64_DAVINCI',
            'ARM64_BOARD_CONFIG_DAVINCI',
            'DAVINCI_VTIMER_INTID      19',
            'config/MASTER.arm64.davinci',
        ):
            self.assertIn(needle, text)
        filesys = [line for line in text.splitlines() if line.startswith('+#  FILESYS_BASE =')]
        self.assertTrue(filesys)
        self.assertNotIn('sweet_hfs', filesys[0])
        self.assertNotIn('mockfs', filesys[0])

    def test_davinci_does_not_compile_unguarded_sweet_sample_dependency(self):
        conf = '\n'.join(added_lines(patch_section(
            '0054-sweet-process-sampler.patch', 'bsd/conf/files')))
        self.assertIn('bsd/dev/sweet_sample.c', conf)

        sampler = '\n'.join(added_lines(patch_section(
            '0054-sweet-process-sampler.patch', 'bsd/dev/sweet_sample.c')))
        guard = '#if defined(ARM64_BOARD_CONFIG_SWEET)'
        end = '#endif /* ARM64_BOARD_CONFIG_SWEET */'
        self.assertIn('sweet_sample_task(', sampler)
        self.assertIn(guard, sampler)
        self.assertIn(end, sampler)
        self.assertLess(sampler.index(guard), sampler.index('#include <sys/param.h>'))
        self.assertGreater(sampler.rindex(end), sampler.index('sweet_sample_start(void)'))

        later = '\n'.join(patch_section(
            '0055-sweet-aks-ext-state-sampler-depth.patch', 'bsd/dev/sweet_sample.c'))
        self.assertNotIn('-' + guard, later)
        self.assertNotIn('-' + end, later)

        exception = '\n'.join(patch_section(
            '0054-sweet-process-sampler.patch', 'osfmk/kern/exception.c'))
        self.assertIn('sweet_sample_task(const char *name, int pid, task_t task)', exception)
        self.assertLess(exception.index('sweet_sample_task(const char *name'),
                        exception.index('#endif /* ARM64_BOARD_CONFIG_SWEET */'))

        davinci_make = '\n'.join(added_lines(patch_section(
            '0082-davinci-machine-profile.patch', 'makedefs/MakeInc.def')))
        self.assertIn('MACHINE_FLAGS_ARM64_DAVINCI', davinci_make)
        self.assertNotIn('MACHINE_FLAGS_ARM64_SWEET', davinci_make)

    def test_xnu_workflow_xcode_cache_hit_miss_and_validation(self):
        text = workflow_text()
        steps = workflow_steps(text)
        restore = workflow_step(steps, 'actions/cache/restore@v4')
        cached_validation = workflow_step(steps, 'name: Validate cached Xcode 15.4')
        remove_invalid = workflow_step(steps, 'name: Remove invalid cached Xcode')
        cache_path = workflow_step(steps, 'name: Check cacheable Xcode path')
        upterm = workflow_step(steps, 'owenthereal/action-upterm@v2')
        select = workflow_step(steps, 'name: Select Xcode 15.4 and verify iig')
        save = workflow_step(steps, 'actions/cache/save@v4')

        self.assertIn('XCODE15_APP_PATH: /Applications/Xcode-15.4.0.app', text)
        key_line = next(line for line in text.splitlines() if 'XCODE15_CACHE_KEY:' in line)
        for token in ('macos-26-intel', '15.4.0', '15F31d', 'DriverKit-286'):
            self.assertIn(token, key_line)

        self.assertIn('continue-on-error: true', restore)
        self.assertIn('path: ${{ env.XCODE15_APP_PATH }}', restore)
        self.assertIn('key: ${{ env.XCODE15_CACHE_KEY }}', restore)

        self.assertIn("if: ${{ steps.xcode_cache_restore.outputs.cache-hit == 'true' }}",
                      cached_validation)
        self.assertIn('continue-on-error: true', cached_validation)
        self.assertIn('XCODE15_DEVELOPER_DIR: ${{ env.XCODE15_APP_PATH }}/Contents/Developer',
                      cached_validation)
        self.assertIn('run: bash tools/select-xcode15.sh', cached_validation)

        self.assertIn("steps.xcode_cache_restore.outcome == 'failure'", remove_invalid)
        self.assertIn("steps.cached_xcode_validation.outcome == 'failure'", remove_invalid)
        self.assertIn('sudo rm -rf "$XCODE15_APP_PATH"', remove_invalid)

        self.assertIn('cacheable=true', cache_path)
        self.assertIn('::warning::', cache_path)

        valid_hit = ("(steps.xcode_cache_restore.outputs.cache-hit == 'true' && "
                     "steps.cached_xcode_validation.outcome == 'success')")
        self.assertIn("inputs.interactive_xcode15_setup == true", upterm)
        self.assertIn(f'!{valid_hit}', upterm)
        self.assertIn('limit-access-to-actor: true', upterm)
        self.assertIn('wait-timeout-minutes: 15', upterm)
        self.assertNotIn('secrets.', upterm)

        self.assertIn(f'if: ${{{{ !{valid_hit} }}}}', select)
        self.assertIn('run: bash tools/select-xcode15.sh', select)

        self.assertIn('continue-on-error: true', save)
        self.assertIn("steps.xcode_cache_path.outputs.cacheable == 'true'", save)
        self.assertIn(f'!{valid_hit}', save)
        self.assertIn('path: ${{ env.XCODE15_APP_PATH }}', save)
        self.assertIn('key: ${{ env.XCODE15_CACHE_KEY }}', save)
        self.assertNotIn('XCODES_USERNAME', save)
        self.assertNotIn('XCODES_PASSWORD', save)
        self.assertNotIn('keychain', save.lower())
        self.assertNotIn('ssh', save.lower())

        order = [
            'name: Restore cached Xcode 15.4',
            'name: Validate cached Xcode 15.4',
            'name: Remove invalid cached Xcode',
            'name: Interactive Xcode provisioning',
            'name: Select Xcode 15.4 and verify iig',
            'name: Save Xcode 15.4 cache',
            'name: Build',
        ]
        positions = [text.index(marker) for marker in order]
        self.assertEqual(positions, sorted(positions))

    def test_xnu_workflow_xcode_cache_size_and_validation_ordering(self):
        steps = workflow_steps(workflow_text())
        size_step = workflow_step(steps, 'name: Measure Xcode 15.4.app size')
        self.assertIn('du -sh "$XCODE15_APP_PATH"', size_step)
        self.assertIn('du -sk "$XCODE15_APP_PATH"', size_step)
        self.assertIn('10 * 1024 * 1024', size_step)
        self.assertIn('over_10g=true', size_step)
        self.assertIn('::warning::', size_step)

        script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'select-xcode15.sh')
        with open(script_path) as f:
            script = f.read()
        iig_check = script.index('if [[ "$IIG_VERSIONS" != "$EXPECTED_IIG_VERSION" ]]')
        self.assertLess(iig_check, script.index('sudo xcode-select -s "$DEV_DIR"'))
        self.assertLess(iig_check, script.index('if [[ -n "${GITHUB_ENV:-}" ]]'))
        self.assertIn('xcrun --sdk macosx --show-sdk-path', script)
        self.assertIn('xcrun --find clang', script)

    def test_xnu_workflow_preserves_sweet_and_inputs(self):
        text = workflow_text()
        self.assertIn('runs-on: macos-26-intel', text)
        self.assertIn("MACHINE_CONFIG: ${{ inputs.machine_config || 'SWEET' }}", text)
        self.assertRegex(text, r'machine_config:\n\s+description:.*\n\s+default: SWEET')
        for name in ('macos_version', 'kernel_config', 'machine_config',
                     'install_xcode15', 'interactive_xcode15_setup', 'keep_going'):
            self.assertIn(f'      {name}:', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
