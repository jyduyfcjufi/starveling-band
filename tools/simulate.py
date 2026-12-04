# -*- coding: utf-8 -*-
"""
剧情流程模拟器

用 Python 复刻 src/pages/game/game.ux 的 step()/advance() 语义，在真实剧本上跑
多条路线，确认不会卡死、不会越界、所有选项都能走到、结局都能到达。

用法: python tools/simulate.py <项目根目录>
"""
import io
import json
import os
import random
import re
import sys

GUARD = 40000
KEYWORDS = {'and', 'or', 'not', 'True', 'False', 'None'}


def load(proj):
    story_dir = os.path.join(proj, 'src', 'common', 'story')
    index = json.load(io.open(os.path.join(story_dir, 'index.txt'), encoding='utf-8'))
    nodes = []
    for c in sorted(index['chunks'], key=lambda x: x['start']):
        p = os.path.join(proj, 'src', 'common',
                         c['file'].replace('/common/', '').replace('/', os.sep))
        nodes += json.load(io.open(p, encoding='utf-8'))
    return index, nodes


def js_truth(v):
    if isinstance(v, str):
        return len(v) > 0
    return bool(v)


def eval_raw(expr, flags):
    s = str(expr or '')
    s = s.replace('&&', ' and ').replace('||', ' or ')
    s = re.sub(r'!(?!=)', ' not ', s)

    def repl(m):
        name = m.group(0)
        if name in KEYWORDS:
            return name
        return "fl(%r)" % name

    s = re.sub(r'[A-Za-z_\u4e00-\u9fa5][\w\u4e00-\u9fa5]*', repl, s)
    try:
        return eval(s, {'__builtins__': {}}, {'fl': lambda n: flags.get(n, 0)})
    except Exception:
        return 0


def eval_expr(expr, flags):
    return js_truth(eval_raw(expr, flags))


def play(nodes, index, picker, label):
    chapters = index['chapters']

    def chap_of(p):
        cur = 0
        for i, c in enumerate(chapters):
            if p >= c['start']:
                cur = i
        return cur

    pc, flags = 0, {}
    taps = 0
    choices = []
    visited = []
    guard = 0
    while guard < GUARD:
        guard += 1
        if not (0 <= pc < len(nodes)):
            return dict(label=label, end='越界(%d)' % pc, ok=False, taps=taps,
                        choices=choices, visited=visited, flags=flags)
        ci = chap_of(pc)
        if not visited or visited[-1] != ci:
            visited.append(ci)
        n = nodes[pc]
        t = n['t']
        if t == 's':
            taps += 1
            pc += 1
        elif t == 'set':
            flags[n['v']] = eval_raw(n['e'], flags)
            pc += 1
        elif t == 'f':
            flags[n['v']] = flags.get(n['v'], 0) + n['n']
            pc += 1
        elif t == 'sf':
            flags[n['v']] = n['n']
            pc += 1
        elif t == 'j':
            pc = n['j']
        elif t == 'cj':
            ok = eval_expr(n['e'], flags) if 'e' in n else False
            pc = n['j'] if ok else pc + 1
        elif t == 'as':
            pc += 1
        elif t == 'o':
            opts = n['o']
            if not opts:
                return dict(label=label, end='空选项', ok=False, taps=taps,
                            choices=choices, visited=visited, flags=flags)
            idx = picker(n, opts, nodes)
            choices.append(opts[idx]['x'])
            pc = opts[idx]['j']
        elif t == 'e':
            return dict(label=label, end=n['x'] or '（无标题结局）', ok=True, taps=taps,
                        choices=choices, visited=visited, flags=flags)
        else:
            return dict(label=label, end='未知节点 ' + t, ok=False, taps=taps,
                        choices=choices, visited=visited, flags=flags)
    return dict(label=label, end='超过 %d 步（疑似死循环）' % GUARD, ok=False, taps=taps,
                choices=choices, visited=visited, flags=flags)


def chapter_ids(index, visited):
    ids = []
    for i in visited:
        ch = index['chapters'][i]
        if not ids or ids[-1] != ch['id']:
            ids.append(ch['id'])
    return ids


def main(proj):
    index, nodes = load(proj)
    choices_total = sum(1 for n in nodes if n['t'] == 'o')

    def first(n, opts, nodes): return 0
    def last(n, opts, nodes): return len(opts) - 1

    def prefer(want):
        def picker(n, opts, nodes):
            for i, o in enumerate(opts):
                if o['x'] == want:
                    return i
            return 0
        return picker

    runs = [('全选第一项', first), ('全选最后一项', last),
            ('追随闯将', prefer('追随闯将，加入闯军。')),
            ('杀入王府', prefer('杀入王府，诛灭豚妖。'))]

    rng = random.Random(20261129)
    for k in range(24):
        def rnd(n, opts, nodes, _r=rng): return _r.randrange(len(opts))
        runs.append(('随机 #%d' % (k + 1), rnd))

    print('总节点 %d，章节 %d，选项点 %d\n' % (len(nodes), len(index['chapters']), choices_total))
    allok = True
    ends = {}
    covered = set()
    for label, pk in runs:
        r = play(nodes, index, pk, label)
        if not r['ok']:
            allok = False
            print('✖ %-10s %s' % (label, r['end']))
            continue
        for c in r['choices']:
            covered.add(c)
        ends[r['end']] = ends.get(r['end'], 0) + 1
        ids = chapter_ids(index, r['visited'])
        print('✔ %-10s 台词 %5d  %s' % (label, r['taps'], ' → '.join(ids[-4:])))

    print('\n到达的结局:')
    for k, v in sorted(ends.items(), key=lambda x: -x[1]):
        print('  %-16s %d 次' % (k or '（无标题）', v))
    if len(ends) < 2:
        allok = False
        print('  ⚠ 结局少于 2 个，分支可能没生效')

    print('\n选项覆盖: %d / %d 个选项文本' % (len(covered), len({o['x'] for n in nodes if n['t'] == 'o' for o in n['o']})))
    if not allok:
        print('\n✖ 模拟未全部通过')
        return 1
    print('\n✔ 模拟通过')
    return 0


if __name__ == '__main__':
    sys.exit(main(os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')))
