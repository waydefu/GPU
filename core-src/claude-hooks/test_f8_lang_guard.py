#!/usr/bin/env python3
"""Black-box tests for the f8-lang-guard hook binary (Stop, --batch, --prompt, --compact).

    HOOK=/path/to/f8-lang-guard python3 test_f8_lang_guard.py
Without HOOK it builds f8-lang-guard-rs (cargo) and tests target/release/f8-lang-guard; with no cargo it skips.
"""
import json, os, shutil, subprocess, tempfile, time, unittest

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

    def test_mostly_english_with_some_chinese_blocks(self):
        # was test_mostly_english_with_some_chinese_passes: fewer Han characters than English words now blocks
        self.assertBlocks(self.run_msg(EN + '。好。'))

    def test_escaped_han_counts(self):
        # 2 escaped Han passed when any Han did; now 30 must outnumber the 28 English words (26 must not)
        self.assertPasses(self.run_raw('{"last_assistant_message":"' + EN + ' ' + '\\u4e2d\\u6587' * 15 + '"}'))
        self.assertBlocks(self.run_raw('{"last_assistant_message":"' + EN + ' ' + '\\u4e2d\\u6587' * 13 + '"}'))

    def test_short_english_passes(self):
        self.assertPasses(self.run_msg('No response requested.'))
        self.assertPasses(self.run_msg('Done. Merged #141 and deployed the hooks as asked.'))

    def test_code_quotes_urls_paths_do_not_count(self):
        msg = ('```bash\n' + EN + '\n```\n> ' + EN + '\n'
               'https://example.com/a https://example.com/b `' + EN + '`\n'
               'core-src/x.py foo_bar --flag a.b c-d e/f v1 x2 README.md f8-ship git-hooks/pre-push\n'
               '以上是程式碼與引用，不算回覆內文。')  # v3: own text with Han, else the English quote is classified
        self.assertPasses(self.run_msg(msg))
        self.assertBlocks(self.run_msg(msg + '\n' + EN))

    def test_unclosed_fence_strips_only_its_line(self):
        # was test_unclosed_fence_hides_rest (passed): an unclosed fence no longer hides the rest of the reply
        self.assertBlocks(self.run_msg('```\n' + EN))
        self.assertBlocks(self.run_msg('好的，結果如下：\n```bash\n' + EN + '\n' + EN))
        self.assertPasses(self.run_msg('結果如下，程式碼區塊有關上：\n```\n' + EN + '\n```\n以上。'))

    def test_unpaired_backtick_strips_nothing(self):
        self.assertBlocks(self.run_msg('Run the ` command first. ' + EN))
        self.assertPasses(self.run_msg('結果如下，`' + EN + '` 是原文，已確認無誤。'))

    def test_all_quote_english_reply_blocks(self):
        self.assertBlocks(self.run_msg('> ' + EN + '\n> ' + EN))
        self.assertBlocks(self.run_msg('Summary:\n> ' + EN))
        self.assertPasses(self.run_msg('以下是審查原文，我已確認內容：\n> ' + EN))

    # ---- v3 fixes ----
    def test_subagent_stop_silent(self):
        self.assertPasses(self.run_msg(EN, agent_id='a1b2'))
        self.assertBlocks(self.run_msg(EN, agent_id=''))  # empty or non-string agent_id is not a subagent
        self.assertBlocks(self.run_msg(EN, agent_id=7))

    def test_sentence_ending_words_count(self):
        for msg in ['Merged. Reverted the bad commit. Re-ran the e2e suite. Opened a follow-up issue. Deleted the '
                    'branch. Updated the hand-off doc. Waiting on CI.',
                    'Done. Tests pass. Merged. Deployed. Verified. Cleaned. Pushed. Reviewed. Approved. Closed. '
                    'Archived. Noted. Logged. Synced. Built. Linted. Typed. Shipped. Tagged. Released.',
                    '\n'.join(['Merged.', 'Deployed (done).', '"Verified."', 'Pushed-', 'Shipped.)'] * 3)]:
            with self.subTest(msg=msg[:30]):
                self.assertBlocks(self.run_msg(msg))

    def test_dotted_and_hyphenated_identifiers_still_excluded(self):
        self.assertPasses(self.run_msg(' '.join(['file.py', 'a.b', 'f8-ship', 'follow-up', 'README.md', 'x_y/z.rs',
                                                 'v1.2-rc', 'pre-push.sample'] * 3)))

    def test_traditional_with_sentence_identifiers_passes(self):
        msg = ('這次修正已完成，測試全部通過，沒有部署到現役環境，請主代理決定是否合併與部署。'
               '已合併。CI 通過。 hook Stop batch prompt compact transcript state session agent_id f8-ship.')
        self.assertGreaterEqual(sum('一' <= c <= '鿿' for c in msg), 30)
        self.assertPasses(self.run_msg(msg))

    def test_russian_blocks(self):
        r = self.run_msg('Проверка завершена. Проблем не обнаружено, поэтому изменения можно сразу объединить.')
        self.assertBlocks(r)
        self.assertIn('其他外語', r.stderr.decode())
        self.assertPasses(self.run_msg('使用者引用的俄文詞 Привет 與 Москва 只是範例，這則回覆仍然是繁體中文的說明內容，'
                                       '沒有其他問題，也不需要再修改任何地方。'))

    def test_halfwidth_katakana_blocks(self):
        r = self.run_msg('ﾚﾋﾞｭｰ完了。ﾏｰｼﾞ可能。')  # no full-width kana at all
        self.assertBlocks(r)
        self.assertIn('日文', r.stderr.decode())

    def test_link_targets_do_not_count(self):
        msg = '請看這些連結：' + ' [1](https://example.com/p)' * 8 + ' <https://example.com/q>' * 8
        self.assertPasses(self.run_msg(msg))
        self.assertBlocks(self.run_msg(msg + ' ' + EN))

    def test_surrogate_pair(self):
        self.assertBlocks(self.run_raw('{"last_assistant_message":"\\ud83d\\ude00 ' + EN + '"}'))
        # U+20000 is Han; repeated until the Han characters outnumber the English words
        self.assertPasses(self.run_raw('{"last_assistant_message":"' + '\\ud840\\udc00' * 30 + ' ' + EN + '"}'))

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

    # ---- new classification (Stop) ----
    def test_english_plus_one_han_blocks(self):
        self.assertBlocks(self.run_msg(EN + ' 好'))

    def test_long_english_short_chinese_sentence_blocks(self):
        r = self.run_msg(EN + '. ' + EN + '. 以上是摘要。')
        self.assertBlocks(r)
        self.assertIn('以英文為主', r.stderr.decode())

    def test_japanese_blocks(self):
        r = self.run_msg('レビューは完了しました。問題はありませんので、このままマージできます。')
        self.assertBlocks(r)
        self.assertIn('日文', r.stderr.decode())

    def test_korean_blocks(self):
        r = self.run_msg('검토가 완료되었습니다. 문제가 없으므로 그대로 병합할 수 있습니다.')
        self.assertBlocks(r)
        self.assertIn('韓文', r.stderr.decode())

    def test_simplified_blocks(self):
        r = self.run_msg('这个问题已经修好了，测试都通过，现在可以合并。')
        self.assertBlocks(r)
        self.assertIn('簡體字', r.stderr.decode())

    def test_traditional_with_bare_identifiers_passes(self):
        msg = ('這次修改把 hook 的 Stop mode 與 batch mode 拆開，PostToolBatch 事件會讀 transcript 的尾端，'
               'UserPromptSubmit 事件只在看到 subagent report 時提醒，SessionStart compact 事件一律提醒；'
               'state file 放在 local state 目錄，session id 只接受 safe characters，'
               'cargo build release 已通過，unit tests 全部綠燈，沒有部署，也沒有動到 settings json 或 install script，'
               '接下來由主代理決定要不要合併與部署，若要部署請先跑完整的 parity check 再換掉現役的 binary。')
        self.assertGreater(sum('一' <= c <= '鿿' for c in msg), 3 * 25)
        self.assertPasses(self.run_msg(msg))

    def test_traditional_quoting_two_simplified_passes(self):
        self.assertPasses(self.run_msg('使用者原文寫的是「这」與「们」兩個簡體字，我已改成繁體並重新送出。'))

    def test_traditional_with_middle_dot_long_mark_and_two_kana_passes(self):
        self.assertPasses(self.run_msg('日文的「・」與長音「ー」不算假名；標題裡的「の」和「ナ」只有兩個，這則仍是繁體中文回覆。'))

    def test_short_reply_passes(self):
        self.assertPasses(self.run_msg('好。'))


def entry(kind, content, sidechain=False, **extra):
    if kind == 'assistant' and isinstance(content, str):
        content = [{'type': 'text', 'text': content}]
    d = {'type': kind, 'isSidechain': sidechain, 'message': {'role': kind, 'content': content}}
    d.update(extra)
    return json.dumps(d, ensure_ascii=False)


TOOL_RESULT = [{'type': 'tool_result', 'tool_use_id': 't', 'content': 'ok'}]
TOOL_USE = [{'type': 'tool_use', 'id': 'x', 'name': 'Bash', 'input': {}}]


class Modes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin = hook()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, 'state')
        self.tx = os.path.join(self.tmp.name, 't.jsonl')

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, mode, payload, raw=None):
        env = dict(os.environ, F8_LANG_GUARD_STATE=self.state)
        data = raw if raw is not None else json.dumps(payload, ensure_ascii=False).encode()
        r = subprocess.run([self.bin, mode], input=data, capture_output=True, timeout=10, env=env)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, b'')
        return r.stdout.decode()

    def write(self, *lines, prefix=b''):
        with open(self.tx, 'wb') as f:
            f.write(prefix + ''.join(l + '\n' for l in lines).encode())

    def batch(self, sid='abc-1_X', **extra):
        d = {'session_id': sid, 'transcript_path': self.tx, 'hook_event_name': 'PostToolBatch'}
        d.update(extra)
        return self.call('--batch', d)

    def assertContext(self, out, event):
        lines = out.splitlines()
        self.assertEqual(len(lines), 1, out)
        d = json.loads(lines[0])
        self.assertEqual(d['hookSpecificOutput']['hookEventName'], event)
        self.assertIn('繁體中文', d['hookSpecificOutput']['additionalContext'])

    def test_batch_flags_once_per_text(self):
        self.write(entry('user', '請檢查'), entry('assistant', EN), entry('assistant', TOOL_USE), entry('user', TOOL_RESULT))
        self.assertContext(self.batch(), 'PostToolBatch')
        self.assertEqual(self.batch(), '')  # same transcript again
        self.write(entry('user', '請檢查'), entry('assistant', EN), entry('user', TOOL_RESULT),
                   entry('assistant', EN + ' again'), entry('assistant', TOOL_USE), entry('user', TOOL_RESULT))
        self.assertContext(self.batch(), 'PostToolBatch')  # a new flagged text

    def test_batch_chinese_last_entry_silent(self):
        self.write(entry('assistant', EN), entry('assistant', '好的，我先檢查設定檔再回報結果。'), entry('user', TOOL_RESULT))
        self.assertEqual(self.batch(), '')

    def test_batch_prompt_after_flagged_text_silent(self):
        self.write(entry('assistant', EN), entry('user', '繼續'))
        self.assertEqual(self.batch(), '')

    def test_batch_skips_sidechain(self):
        self.write(entry('assistant', EN), entry('user', 'sub prompt', sidechain=True),
                   entry('assistant', '好的，子代理已完成。', sidechain=True))
        self.assertContext(self.batch(), 'PostToolBatch')
        self.write(entry('assistant', '主會話用繁體中文回覆。'), entry('assistant', EN, sidechain=True))
        self.assertEqual(self.batch(), '')

    def test_batch_big_transcript_tail(self):
        filler = entry('user', TOOL_RESULT) + '\n'
        pad = entry('assistant', '前面的繁體中文回覆。') + '\n' + filler * (2 * 1024 * 1024 // len(filler) + 1)
        self.write(entry('assistant', EN), entry('user', TOOL_RESULT), prefix=pad.encode())
        self.assertGreater(os.path.getsize(self.tx), 2 * 1024 * 1024)
        t = time.monotonic()
        out = self.batch()
        print(f'\n  --batch on {os.path.getsize(self.tx)} B transcript: {1000 * (time.monotonic() - t):.1f} ms', end=' ')
        self.assertContext(out, 'PostToolBatch')

    def test_batch_garbage_and_bad_input(self):
        with open(self.tx, 'wb') as f:
            f.write(os.urandom(300 * 1024))
        self.assertEqual(self.batch(), '')
        self.write(entry('assistant', EN))
        for sid in ['', '../x', 'a/b', 'a b', 'é', '.']:
            self.assertEqual(self.batch(sid), '', sid)
        self.assertEqual(self.call('--batch', None, raw=b'not json'), '')
        self.assertEqual(self.call('--batch', {'session_id': 's', 'transcript_path': '/nonexistent/x'}), '')

    def test_batch_unwritable_state_silent(self):
        self.write(entry('assistant', EN))
        open(self.state, 'w').close()  # a file where the state directory should be
        self.assertEqual(self.batch(), '')

    def test_prompt_markers(self):
        for m in ['<task-notification>', '[Subagent hand-back]', '<agent-message', '<cross-session-message']:
            with self.subTest(m=m):
                self.assertContext(self.call('--prompt', {'prompt': 'x ' + m + ' report'}), 'UserPromptSubmit')
        self.assertEqual(self.call('--prompt', {'prompt': 'please fix the build'}), '')
        self.assertEqual(self.call('--prompt', None, raw=b'{'), '')

    def test_compact(self):
        self.assertContext(self.call('--compact', {'source': 'compact'}), 'SessionStart')
        for payload in [{'source': 'startup'}, {'source': 'resume'}, {}, {'source': 1}]:
            self.assertEqual(self.call('--compact', payload), '', payload)
        self.assertEqual(self.call('--compact', None, raw=b'not json'), '')
        self.assertEqual(self.call('--compact', None, raw=b''), '')

    def test_subagent_input_silent_in_every_mode(self):
        self.write(entry('user', '請檢查'), entry('assistant', EN), entry('user', TOOL_RESULT))
        self.assertEqual(self.batch(agent_id='sub-1'), '')
        self.assertFalse(os.path.exists(self.state))  # no state write: the main agent's record is not consumed
        self.assertContext(self.batch(), 'PostToolBatch')
        self.assertEqual(self.call('--prompt', {'prompt': '<task-notification> x', 'agent_id': 'sub-1'}), '')
        self.assertEqual(self.call('--compact', {'source': 'compact', 'agent_id': 'sub-1'}), '')

    def test_batch_array_prompt_ends_turn(self):
        for prompt in [[{'type': 'text', 'text': '繼續'}], [{'type': 'image', 'source': {}}],
                       [{'type': 'text', 'text': '看圖'}, {'type': 'image', 'source': {}}]]:
            with self.subTest(prompt=prompt):
                self.write(entry('assistant', EN), entry('user', prompt), entry('assistant', TOOL_USE),
                           entry('user', TOOL_RESULT))
                self.assertEqual(self.batch(), '')
        # a block list that carries a tool_result (even with text) is passed over
        self.write(entry('assistant', EN), entry('user', TOOL_RESULT + [{'type': 'text', 'text': 'x'}]))
        self.assertContext(self.batch(), 'PostToolBatch')

    def test_batch_passes_over_is_meta(self):
        self.write(entry('user', '請檢查'), entry('assistant', EN), entry('user', '<local-command-caveat>x', isMeta=True),
                   entry('user', [{'type': 'text', 'text': 'meta'}], isMeta=True), entry('user', TOOL_RESULT))
        self.assertContext(self.batch(), 'PostToolBatch')

    # ---- phrase hints (--prompt) ----
    def hints(self, prompt, **extra):
        """The hint text of one --prompt call ('' when silent); asserts one well-formed JSON line."""
        out = self.call('--prompt', dict({'prompt': prompt}, **extra))
        if out == '':
            return ''
        lines = out.splitlines()
        self.assertEqual(len(lines), 1, out)
        ctx = json.loads(lines[0])['hookSpecificOutput']
        self.assertEqual(ctx['hookEventName'], 'UserPromptSubmit')
        text = ctx['additionalContext']
        self.assertTrue(text.startswith('f8-lang-guard：'), text)
        return text[len('f8-lang-guard：'):]

    # a substring unique to each hint text (18: both the per-turn and the whole-session variant)
    RULE = {1: '「啥」＝', 2: '「所以」＝', 3: '「為啥」＝', 4: '「具體」＝', 5: '「你確定」＝', 6: '「細查」＝',
            7: '「還有什麼」＝', 8: '「沒懂」＝', 9: '「言簡意賅」＝', 10: '「完整列出」＝', 11: '「直接做」＝',
            12: '要白話：', 13: '要狀態：', 14: '使用者已完成他那一步', 15: '使用者授權：', 16: '「…是」＝',
            17: '這項不做：', 18: '全部收工：', 18.5: '收工：清理本輪', 20: '回覆語言：'}

    def rules(self, prompt, **extra):
        """Matched rule numbers in output order."""
        text = self.hints(prompt, **extra)
        found = sorted((text.find(v), int(k)) for k, v in self.RULE.items() if v in text)
        self.assertEqual(text == '', not found, text)
        return [k for _, k in found]

    def test_phrase_each_rule(self):
        for prompt, rule in [('啥意思', 1), ('所以呢', 2), ('為啥', 3), ('具體', 4), ('你確定', 5), ('細查', 6),
                             ('只有這些？', 7), ('沒懂', 8), ('言簡意賅', 9), ('完整列出', 10), ('直接做', 11),
                             ('簡單解釋', 12), ('進度如何', 13), ('已登入', 14), ('已信任', 14), ('綠了就合併', 15),
                             ('建議是', 16), ('先不用', 17), ('收工', 18), ('全部收工', 18), ('中文', 20),
                             ('開了', 14), ('已點開，截', 14), ('記錄後今天收工', 18),
                             ('0不一致是啥意思', 1)]:
            with self.subTest(prompt=prompt):
                self.assertEqual(self.rules(prompt), [rule])
        self.assertTrue(self.hints('全部收工').startswith('全部收工：'))
        self.assertTrue(self.hints('收工').startswith('收工：清理本輪'))

    def test_phrase_near_misses(self):
        self.assertNotIn(14, self.rules('修好了嗎'))
        self.assertNotIn(14, self.rules('壞了'))
        self.assertEqual(self.rules('還有啥'), [7])
        self.assertEqual(self.rules('這個是'), [16])
        self.assertEqual(self.rules('現況是？'), [13, 16])
        self.assertEqual(self.rules('完整確認後簡單說'), [12])  # 簡單說, not rule 10
        # real prompts from the 2026-12-10 calibration that matched the first, looser rules
        for prompt in ['是', '好', '繼續', 'OK', '/compact', '具體' + '說明一下這個方案的細節與數據' * 3,
                       '看用啥寫好c或rust', '有啥比較有趣的', '那如果完整外觀重做呢', '簡單研究別人是怎麼設定的',
                       '簡單整理一下md', '繼續做其他待辦', '動畫還是0.5好了', '還是查一下分支好了', '先不動好了',
                       '已有Chromium', '收工？', '這邊可收工？', '聲明和其他的也都是', '可以啊', '953546', '看一下這個',
                       '整理成表格檔放進 repo都要寫明具體用途']:
            with self.subTest(prompt=prompt):
                self.assertEqual(self.hints(prompt), '')
        self.assertGreater(len('具體' + '說明一下這個方案的細節與數據' * 3), 30)
        self.assertEqual(self.hints('具體', agent_id='sub-1'), '')
        out = self.call('--prompt', {'prompt': '<task-notification>具體</task-notification>'})
        self.assertIn('另一個代理的回報', out)
        self.assertEqual(len(out.splitlines()), 1)

    def test_phrase_negations_do_not_fire(self):
        # pre-merge review of PR #167: a negation or an unfinished state must never get the opposite hint
        cases = {
            15: (['綠了也先不要合', '綠了先別合', '綠燈但不要合', '綠了，不合', '綠了再說，先別合', '綠了要合嗎？', '綠了就合嗎',
                  'CI綠了嗎？要合嗎', '合約是綠色的', '已經綠了也合了', '合併後CI還是綠的'],
                 ['綠就合', '綠了就合', '推上，綠了就合', '綠的都合', '綠了就合併刪除', '綠了就合併同步', '綠就合，簡單回報成果']),
            14: (['快裝好了', '快弄好了', '等一下，快弄好了', '等我裝好了', '還沒裝好了', '應該連好了', '不知道有沒有裝好了',
                  '已開始安裝', '已開始下載', '已安裝失敗', '已裝，但打不開', '已連，但沒反應', '已授權，但還是被擋',
                  '已重開還是一樣', '已點了沒用'],
                 ['已登入', '已點開，截', '已信任']),
            18: (['不要收工', '先別收工', '還不能收工', '收工前先檢查一下'], ['收工', '記錄後今天收工']),
            11: (['不要直接做', '先別直接做', '不用直接做'], ['直接做', '不用問直接做']),
        }
        for rule, (misses, hits) in cases.items():
            for prompt in misses:
                with self.subTest(rule=rule, miss=prompt):
                    self.assertNotIn(rule, self.rules(prompt))
            for prompt in hits:
                with self.subTest(rule=rule, hit=prompt):
                    self.assertIn(rule, self.rules(prompt))
        # second review: rules 11, 14, 15 and 18 match the whole sentence against a fixed shape
        shapes = {
            15: (['誰說綠了就合', '綠了就合是誰說的', '綠了就合太危險', '你綠了就合，太急了', '上次綠了就合結果壞了',
                  '綠了就合的話會怎樣', '綠了就合是哪條規則', '綠了就合怎麼寫', '為什麼綠了就合', '綠了就合了', '#160綠了就合了',
                  '綠的都合了', '綠的都合了剩紅的', '綠了就合併，但等我看完', '綠了就合對吧', '綠了就合可以吧', '綠了就合ㄇ',
                  '綠了就合喔'],
                 ['綠了就合併', '綠就合', '綠了就合', '綠就合，簡單回報成果', '推上，綠了就合', '綠的都合', '綠了就合併刪除',
                  '綠了就合併同步', '#645 綠了就合併', '綠就合，然後刪', 'PR12 綠就合']),
            14: (['已點開，閃退', '已點開，黑屏', '已點開，卡住了', '已點開，錯誤', '已裝，閃退', '已連，斷線', '已連線，又斷了',
                  '已重開，一樣', '已重開，同樣錯誤', '已登入，跳錯誤', '已授權，又跳出來', '已按，無效', '已按了，無效',
                  '已切，失效', '已允許，仍被擋', '已選錯了', '你改好了', '你做好了', '誰改好了', '已開發', '已開會', '已點餐'],
                 ['已點開，截', '已登入', '開了', '已展開，截', '已點開技能目錄，截',
                  '已開新的，你截看看', '已切回，截', '已信任']),
            18: (['誰說收工', '收工先等一下', '收工後再說', '已經收工', '這輪收工評估本機dc下載', '不要收工', '收工前先檢查一下'],
                 ['收工', '記錄後今天收工', '研究完開pr收工', '準備收工交接', '寫個 HANDOFF 再收工', '先收工', '那先收工',
                  '合，然後收工', '全部收工', '做完就收工']),
            11: (['直接做嗎', '直接做？', '不准直接做', '禁止直接做', '勿直接做', '不許直接做', '別再直接做', '直接做太危險',
                  '誰叫你直接做', '你直接做了', '不要直接做'],
                 ['直接做', '不用問，直接做', '好，直接做吧']),
        }
        for rule, (misses, hits) in shapes.items():
            for prompt in misses:
                with self.subTest(rule=rule, shape_miss=prompt):
                    self.assertNotIn(rule, self.rules(prompt))
            for prompt in hits:
                with self.subTest(rule=rule, shape_hit=prompt):
                    self.assertIn(rule, self.rules(prompt))
        # third review: "…好了" is often a suggestion; rule 18 and 11 deferrals and first-person forms
        third = {
            14: (['算了直接重開好了', '乾脆重開好了', '那就重開好了', '直接改好了', '先改好了', '試著重開好了', '改用無線連好了',
                  '我以為裝好了', '以為連好了', '大概裝好了', '似乎裝好了', '理論上裝好了', '照理說裝好了', '再五分鐘就裝好了',
                  '剩一步就弄好了', '差一點就裝好了', '一半裝好了', '部分裝好了', '已點開，先別截', '已關，別截', '已點錯，截'],
                 ['已登入', '已點開，截', '已展開，截', '已開新的，你截看看', '已信任', '開了']),
            18: (['明天再收工', '晚點收工', '等一下再收工', '等等收工', '快收工', '這麼早收工'],
                 ['做完再收工', '寫個 HANDOFF 再收工', '先收工']),
            11: (['我直接做', '那我直接做', '算了我直接做', '當初應該直接做'], ['直接做', '不用問，直接做', '好，直接做吧']),
        }
        for rule, (misses, hits) in third.items():
            for prompt in misses:
                with self.subTest(rule=rule, third_miss=prompt):
                    self.assertNotIn(rule, self.rules(prompt))
            for prompt in hits:
                with self.subTest(rule=rule, third_hit=prompt):
                    self.assertIn(rule, self.rules(prompt))
        self.assertEqual(self.rules('為什麼綠了就合'), [3])
        self.assertTrue(self.hints('收工').startswith('收工：清理本輪'))
        self.assertTrue(self.hints('記錄後今天收工').startswith('收工：清理本輪'))
        for prompt in ['準備收工交接', '寫個 HANDOFF 再收工', '全部收工']:
            with self.subTest(whole_session=prompt):
                self.assertTrue(self.hints(prompt).startswith('全部收工：'))
        self.assertTrue(self.hints('綠就合').startswith('使用者授權：所指的 PR'))
        self.assertTrue(self.hints('已登入').startswith('使用者已完成他那一步：接著做下一步'))
        # user decision 2026-12-10: no 好了 form gives any hint (好了 also ends suggestions)
        for prompt in ['好了', '登好了', '裝好了', '無線偵錯開好了', '手機重開好了', '配對好了', 'WiFi連好了', 'USB偵錯開好了']:
            with self.subTest(no_hint=prompt):
                self.assertEqual(self.hints(prompt), '')

    def test_phrase_two_rules(self):
        self.assertEqual(self.rules('所以具體呢'), [2, 4])
        self.assertEqual(self.rules('  為啥？？ '), [3])  # whitespace and punctuation are ignored

    def test_phrase_never_echoes_prompt(self):
        out = self.call('--prompt', {'prompt': '簡單說XYZ"\\'})
        self.assertNotIn('XYZ', out)
        json.loads(out)

    def test_unknown_argument_silent(self):
        r = subprocess.run([self.bin, '--nope'], input=json.dumps({'last_assistant_message': EN}).encode(),
                           capture_output=True, timeout=10)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b'', b''))


if __name__ == '__main__':
    unittest.main()
