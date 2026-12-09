#!/usr/bin/env python3
"""Black-box tests for the f8-lang-guard Stop hook binary.

    HOOK=/path/to/f8-lang-guard python3 test_f8_lang_guard.py
Without HOOK it builds f8-lang-guard-rs (cargo) and tests target/release/f8-lang-guard; with no cargo it skips.
"""
import json, os, shutil, subprocess, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CRATE = os.path.join(HERE, 'f8-lang-guard-rs')
EN = ('The independent review blocked one problem which is now fixed and pushed and the review '
      'passed so nothing is deployed yet and you can decide what happens next')


def hook():
    h = os.environ.get('HOOK')
    if h:
        return h
    # rustup's cargo first: on the F8 box Termux's Android cargo precedes it on PATH and fails to link (-llog)
    cargo = os.path.expanduser('~/.cargo/bin/cargo')
    cargo = cargo if os.path.exists(cargo) else shutil.which('cargo')
    if not cargo:
        raise unittest.SkipTest('no HOOK and no cargo')
    env = dict(os.environ, PATH=os.path.dirname(cargo) + os.pathsep + os.environ.get('PATH', ''))  # and its rustc
    subprocess.run([cargo, 'build', '--release', '-q', '--manifest-path', os.path.join(CRATE, 'Cargo.toml')], check=True, env=env)
    return os.path.join(CRATE, 'target', 'release', 'f8-lang-guard')


class LangGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin = hook()

    def run_raw(self, raw):
        return subprocess.run([self.bin], input=raw.encode(), capture_output=True, timeout=10)

    def run_msg(self, msg, **extra):
        d = {'session_id': 's', 'hook_event_name': 'Stop', 'stop_hook_active': False, 'last_assistant_message': msg}
        d.update(extra)
        return self.run_raw(json.dumps(d, ensure_ascii=False))

    def assertBlocks(self, r):
        self.assertEqual(r.returncode, 2, r.stderr.decode())
        self.assertIn('繁體中文', r.stderr.decode())

    def assertPasses(self, r):
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertEqual(r.stderr, b'')

    # red control: the case the hook exists for
    def test_english_reply_blocks(self):
        self.assertBlocks(self.run_msg(EN))

    def test_escaped_json_english_blocks(self):
        self.assertBlocks(self.run_raw(json.dumps({'last_assistant_message': EN + ' é café'})))

    def test_loop_guard(self):
        self.assertPasses(self.run_msg(EN, stop_hook_active=True))

    def test_key_order_and_nested_values(self):
        raw = ('{"tools":[{"a":[1,2.5e3,-4,null,true]},{}],"transcript_path":"/x\\"y",'
               '"last_assistant_message":' + json.dumps(EN) + ',"stop_hook_active":true}')
        self.assertPasses(self.run_raw(raw))
        self.assertBlocks(self.run_raw(raw.replace('true}', 'false}')))

    def test_chinese_reply_passes(self):
        self.assertPasses(self.run_msg('CI 通過：`governance` 綠燈，PR #141 可以合併。要我合併並部署嗎？'))

    def test_mostly_english_with_some_chinese_passes(self):
        self.assertPasses(self.run_msg(EN + '。好。'))

    def test_escaped_han_counts(self):
        self.assertPasses(self.run_raw('{"last_assistant_message":"' + EN + ' \\u4e2d\\u6587"}'))

    def test_short_english_passes(self):
        self.assertPasses(self.run_msg('No response requested.'))
        self.assertPasses(self.run_msg('Done. Merged #141 and deployed the hooks as asked.'))

    def test_code_quotes_urls_paths_do_not_count(self):
        msg = ('```bash\n' + EN + '\n```\n> ' + EN + '\n'
               'https://example.com/a https://example.com/b `' + EN + '`\n'
               'core-src/x.py foo_bar --flag a.b c-d e/f v1 x2 README.md f8-ship git-hooks/pre-push')
        self.assertPasses(self.run_msg(msg))
        self.assertBlocks(self.run_msg(msg + '\n' + EN))

    def test_unclosed_fence_hides_rest(self):
        self.assertPasses(self.run_msg('```\n' + EN))

    def test_surrogate_pair(self):
        self.assertBlocks(self.run_raw('{"last_assistant_message":"\\ud83d\\ude00 ' + EN + '"}'))
        self.assertPasses(self.run_raw('{"last_assistant_message":"\\ud840\\udc00 ' + EN + '"}'))  # U+20000 is Han

    def test_bad_input_lets_reply_through(self):
        for raw in ['', 'not json', '[]', '{', '{"last_assistant_message":', '{"last_assistant_message":"x\\q"}',
                    '{"last_assistant_message":' + json.dumps(EN) + ',}', '{"last_assistant_message":42}',
                    '{"stop_hook_active":false}', '{}', '[' * 5000, '{"a":' + '[' * 300 + ']' * 300 + '}']:
            with self.subTest(raw=raw[:40]):
                self.assertPasses(self.run_raw(raw))

    def test_deep_nesting_does_not_crash(self):
        raw = '{"a":' + '[' * 200000 + ']' * 200000 + ',"last_assistant_message":' + json.dumps(EN) + '}'
        self.assertPasses(self.run_raw(raw))  # past the depth limit the input is unreadable: let it through

    def test_invalid_utf8_lets_reply_through(self):
        r = subprocess.run([self.bin], input=b'{"last_assistant_message":"\xff ' + EN.encode() + b'"}', capture_output=True)
        self.assertPasses(r)


if __name__ == '__main__':
    unittest.main()
