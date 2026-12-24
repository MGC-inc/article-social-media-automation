'''道具の動きを確かめる。example フォルダは書き換えて使うものなので、ここでは読まない。'''

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import reply_check

# AIが書いた直後の状態。色は質問から分からないので空けてある。
FILES = {
    'question.txt': '先週買った帽子と同じ色、明日まで取り置きできますか？\n',
    'draft.txt': (
        'ご連絡ありがとうございます。\n'
        '先週お買い上げの帽子は、〇〇ですね。\n'
        '同じ色の在庫がございますので、明日までお取り置きしました。\n'),
    'checks.txt': (
        '# メモの行\n'
        '[ ] どの色か：\n'
        '[ ] まだ在庫があるか：在庫がございます\n'
        '[ ] いつまで取っておけるか：明日まで\n'
        '[ ] 実際によけたか：お取り置きしました\n'),
}


class ReplyCheckTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        for name, text in FILES.items():
            self.write(name, text)

    def write(self, name, text):
        (self.folder / name).write_text(text, encoding='utf-8')

    def read(self, name):
        return (self.folder / name).read_text(encoding='utf-8')

    def check_all(self):
        '''人が全部確かめて、色も書き入れた状態にする。'''
        text = FILES['checks.txt'].replace('どの色か：', 'どの色か：紺色')
        self.write('checks.txt', text.replace('[ ]', '[x]'))
        self.write('draft.txt', FILES['draft.txt'].replace('〇〇', '紺色'))

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = reply_check.main(list(args) or [str(self.folder)])
        return code, out.getvalue(), err.getvalue()

    def test_unchecked_items_stop_the_reply(self):
        code, out, _ = self.call()
        self.assertEqual(code, 1)
        self.assertIn('まだ送らないでください', out)
        self.assertEqual(out.count('まだ確かめていません'), 4)
        self.assertIn('もう「お取り置きしました」と書いてあります', out)

    def test_unknown_color_is_shown_as_unknown(self):
        _, out, _ = self.call()
        self.assertIn('どの色か：（まだ分からない）', out)
        self.assertIn('「：」の右に結果を書き', out)
        self.assertIn('下書きに「〇〇」が残っています', out)

    def test_all_checked(self):
        self.check_all()
        code, out, _ = self.call()
        self.assertEqual(code, 0)
        self.assertIn('確かめ残しはありません', out)
        self.assertIn('自分の手で送ってください', out)

    def test_one_item_left_is_not_enough(self):
        self.check_all()
        text = self.read('checks.txt').replace('[x] まだ在庫', '[ ] まだ在庫')
        self.write('checks.txt', text)
        code, out, _ = self.call()
        self.assertEqual(code, 1)
        self.assertEqual(out.count('まだ確かめていません'), 1)

    def test_blank_left_in_draft_stops_the_reply(self):
        self.check_all()
        self.write('draft.txt', FILES['draft.txt'])
        code, out, _ = self.call()
        self.assertEqual(code, 1)
        self.assertIn('下書きに「紺色」がありません', out)
        self.assertIn('下書きに「〇〇」が残っています', out)

    def test_blank_cannot_be_used_as_the_answer(self):
        problems = reply_check.find_problems([(True, '色', '〇〇')], '帽子は〇〇です')
        self.assertEqual(len(problems), 1)
        self.assertIn('残っています', problems[0])

    def test_kanji_number_is_not_a_blank(self):
        items = [(True, '値段', '二〇〇〇円')]
        self.assertEqual(reply_check.find_problems(items, '二〇〇〇円です'), [])

    def test_checked_fact_missing_from_draft(self):
        self.check_all()
        self.write('draft.txt', 'ご連絡ありがとうございます。ご来店をお待ちしております。')
        code, out, _ = self.call()
        self.assertEqual(code, 1)
        self.assertIn('下書きに「紺色」がありません', out)

    def test_line_break_inside_word_is_ignored(self):
        items = [(True, '期限', '明日まで')]
        self.assertEqual(reply_check.find_problems(items, '明日\nまで取り置きます'), [])

    def test_full_width_marks_are_accepted(self):
        items = reply_check.parse_checks('［ｘ］色：紺色\n［　］在庫: あります')
        self.assertEqual(items, [(True, '色', '紺色'), (False, '在庫', 'あります')])

    def test_question_and_draft_are_aligned(self):
        text = reply_check.side_by_side('あ' * 50, '短い返事')
        rows = text.splitlines()
        self.assertIn('お客さんの質問', rows[0])
        self.assertIn('返事の下書き', rows[0])
        for row in rows:
            left = row.partition(' |')[0]
            self.assertEqual(reply_check.display_width(left), reply_check.COLUMN)

    def test_files_are_not_changed(self):
        self.call()
        for name, text in FILES.items():
            self.assertEqual(self.read(name), text)

    def test_missing_folder(self):
        code, _, err = self.call(str(self.folder / 'nothing'))
        self.assertEqual(code, 2)
        self.assertIn('フォルダが見つかりません', err)
        self.assertIn('使い方', err)

    def test_missing_file(self):
        (self.folder / 'draft.txt').unlink()
        code, _, err = self.call()
        self.assertEqual(code, 2)
        self.assertIn('draft.txt が見つかりません', err)

    def test_empty_file(self):
        self.write('question.txt', '\n')
        code, _, err = self.call()
        self.assertEqual(code, 2)
        self.assertIn('question.txt が空です', err)

    def test_wrong_encoding(self):
        (self.folder / 'draft.txt').write_bytes('こんにちは'.encode('cp932'))
        code, _, err = self.call()
        self.assertEqual(code, 2)
        self.assertIn('UTF-8', err)

    def test_wrong_line_tells_its_number(self):
        self.write('checks.txt', '[ ] 色：紺色\n在庫を見る')
        code, _, err = self.call()
        self.assertEqual(code, 2)
        self.assertIn('2行目', err)
        self.assertIn(reply_check.LINE_FORM, err)

    def test_checked_without_word(self):
        self.write('checks.txt', '[x] 色：')
        code, _, err = self.call()
        self.assertEqual(code, 2)
        self.assertIn('返事に書く言葉がありません', err)

    def test_only_notes_in_checks(self):
        self.write('checks.txt', '# メモだけ')
        code, _, err = self.call()
        self.assertEqual(code, 2)
        self.assertIn('確かめることがありません', err)

    def test_wrong_number_of_arguments(self):
        code, _, err = self.call('a', 'b')
        self.assertEqual(code, 2)
        self.assertIn('一つだけ', err)

    def test_help(self):
        code, out, _ = self.call('--help')
        self.assertEqual(code, 0)
        self.assertIn('使い方', out)


if __name__ == '__main__':
    unittest.main()
