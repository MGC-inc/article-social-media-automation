'''お客さんの質問と返事の下書きを並べ、確かめ残しを知らせる。返事は送らない。'''

import re
import sys
import unicodedata
from pathlib import Path

COLUMN = 36
LINE_FORM = '[ ] 確かめること：返事に書く言葉'
USAGE = '使い方: python3 reply_check.py フォルダの名前\n例:     python3 reply_check.py example'
CHECK_LINE = re.compile(r'^[\[［]\s*([xXｘＸ]?)\s*[\]］]\s*(.+?)\s*[:：]\s*(.*)$')
# 「二〇〇」のような漢数字は、空けてある所と数えない。
BLANK = re.compile(r'(?<![一二三四五六七八九〇○◯])[〇○◯]{2}')


class InputError(Exception):
    '''使う人が直せる間違い。'''


def read_text(folder, name):
    path = Path(folder) / name
    try:
        text = path.read_text(encoding='utf-8-sig').strip()
    except FileNotFoundError:
        raise InputError(f'{name} が見つかりません。{folder} の中に作ってください。')
    except UnicodeDecodeError:
        raise InputError(f'{name} の文字を読めません。文字コード UTF-8 で保存し直してください。')
    except OSError:
        raise InputError(f'{name} を開けません。ふつうのファイルか、読む許可があるかを確かめてください。')
    if not text:
        raise InputError(f'{name} が空です。中身を書いてから、もう一度動かしてください。')
    return text


def parse_checks(text):
    '''(確かめたか, 確かめること, 返事に書く言葉) の一覧を返す。'''
    items = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        match = CHECK_LINE.match(line)
        if not match:
            raise InputError(
                f'checks.txt の{number}行目の書き方が違います: {line}\n'
                f'「{LINE_FORM}」の形に直してください。')
        done = bool(match.group(1))
        name = match.group(2)
        word = match.group(3).strip()
        if done and not word:
            raise InputError(
                f'checks.txt の{number}行目に、返事に書く言葉がありません。\n'
                '「：」の右に、確かめた結果を下書きと同じ言葉で書いてください。')
        items.append((done, name, word))
    if not items:
        raise InputError(
            'checks.txt に確かめることがありません。\n'
            f'「{LINE_FORM}」の形で、一つ以上書いてください。')
    return items


def squeeze(text):
    '''空白、改行、全角と半角の違いを気にせず比べられる形にする。'''
    return ''.join(unicodedata.normalize('NFKC', text).split())


def find_problems(items, draft):
    '''送る前に直すこと、確かめることを文章で返す。'''
    body = squeeze(draft)
    problems = []
    for done, name, word in items:
        written = bool(word) and squeeze(word) in body
        if not done:
            message = f'「{name}」を、まだ確かめていません。'
            if written:
                message += f'下書きには、もう「{word}」と書いてあります。'
            if word:
                message += '確かめたら、checks.txt の [ ] を [x] に変えてください。'
            else:
                message += (
                    '確かめたら、checks.txt の「：」の右に結果を書き、'
                    '[ ] を [x] に変えてください。')
            problems.append(message)
        elif not written:
            problems.append(
                f'「{name}」は確かめてありますが、下書きに「{word}」がありません。'
                'draft.txt に書き足すか、checks.txt の言葉を下書きに合わせてください。')
    if BLANK.search(body):
        problems.append(
            '下書きに「〇〇」が残っています。'
            'draft.txt の「〇〇」を、確かめた言葉に書き換えてください。')
    return problems


def char_width(char):
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in 'WF' else 1


def display_width(text):
    return sum(char_width(char) for char in text)


def wrap(text, width):
    '''全角を2文字分と数えて、決めた幅で折り返す。'''
    lines = []
    for paragraph in text.expandtabs(4).splitlines():
        current = ''
        for char in paragraph:
            if current and display_width(current + char) > width:
                lines.append(current)
                current = ''
            current += char
        lines.append(current)
    return lines


def side_by_side(question, draft):
    left = ['お客さんの質問', '-' * COLUMN] + wrap(question, COLUMN)
    right = ['返事の下書き', '-' * COLUMN] + wrap(draft, COLUMN)
    height = max(len(left), len(right))
    left += [''] * (height - len(left))
    right += [''] * (height - len(right))
    rows = []
    for a, b in zip(left, right):
        padding = ' ' * (COLUMN - display_width(a))
        rows.append(f'{a}{padding} | {b}'.rstrip())
    return '\n'.join(rows)


def run(folder):
    if not Path(folder).is_dir():
        raise InputError(
            f'フォルダが見つかりません: {folder}\n'
            '名前と、命令を打っている場所を確かめてください。\n' + USAGE)
    question = read_text(folder, 'question.txt')
    draft = read_text(folder, 'draft.txt')
    items = parse_checks(read_text(folder, 'checks.txt'))

    print(side_by_side(question, draft))
    print()
    print('送る前に確かめること')
    for done, name, word in items:
        mark = '確かめた' if done else 'まだ    '
        shown = word or '（まだ分からない）'
        print(f'  {mark}  {name}：{shown}')
    print()

    problems = find_problems(items, draft)
    if problems:
        print('まだ送らないでください。')
        for problem in problems:
            print(f'- {problem}')
        return 1
    print('確かめ残しはありません。')
    print('質問の答えになっているか、もう一度並べて読んでから、自分の手で送ってください。')
    return 0


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if len(argv) == 1 and argv[0] in ('-h', '--help'):
        print(USAGE)
        return 0
    if len(argv) != 1:
        print('フォルダの名前を一つだけ書いてください。\n' + USAGE, file=sys.stderr)
        return 2
    try:
        return run(argv[0])
    except InputError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
