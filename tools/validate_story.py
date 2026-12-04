# -*- coding: utf-8 -*-
"""
剧本校验器 —— 打包前抓坏引用

检查：
  1. 分块覆盖完整、不重叠，总数等于 nodeCount
  2. bg / cg / sp 的图片下标都在 IMG 范围内
  3. 所有跳转（j / cj / 选项 / 章节起点）都落在 [0, nodeCount)
  4. 从入口出发全图可达
  5. 节点类型与表达式字段齐全

用法: python tools/validate_story.py <项目根目录>
"""
import io
import json
import os
import re
import sys

VALID_TYPES = {'s', 'o', 'e', 'j', 'cj', 'set', 'as', 'f', 'sf'}


def main(proj):
    story_dir = os.path.join(proj, 'src', 'common', 'story')
    index = json.load(io.open(os.path.join(story_dir, 'index.txt'), encoding='utf-8'))

    assets_js = io.open(os.path.join(proj, 'src', 'common', 'assets.js'), encoding='utf-8').read()
    img_count = len(re.findall(r'"/common/img/', assets_js))
    img_paths = re.findall(r'"(/common/img/[^"]+)"', assets_js)

    errors, warns = [], []
    total = index['nodeCount']
    chunks = index['chunks']
    nodes = [None] * total

    expect = 0
    for c in sorted(chunks, key=lambda x: x['start']):
        if c['start'] != expect:
            errors.append('分块不连续: %s start=%d 期望 %d' % (c['file'], c['start'], expect))
        p = os.path.join(proj, 'src', 'common',
                         c['file'].replace('/common/', '').replace('/', os.sep))
        if not os.path.isfile(p):
            errors.append('缺分块文件: ' + p)
            continue
        part = json.load(io.open(p, encoding='utf-8'))
        if len(part) != c['count']:
            errors.append('%s 实际 %d 条，索引写 %d 条' % (c['file'], len(part), c['count']))
        for i, n in enumerate(part):
            nodes[c['start'] + i] = n
        expect = c['start'] + c['count']
    if expect != total:
        errors.append('分块合计 %d，nodeCount %d' % (expect, total))
    if any(n is None for n in nodes):
        errors.append('存在空节点槽位')

    for i, n in enumerate(nodes):
        if n is None:
            continue
        t = n.get('t')
        if t not in VALID_TYPES:
            errors.append('#%d 未知节点类型 %s' % (i, t))
        for key in ('bg', 'cg', 'sp'):
            if key in n and not isinstance(n[key], int):
                errors.append('#%d %s 不是整数: %s' % (i, key, n[key]))
            if key in n and not (-2 <= n[key] < img_count):
                errors.append('#%d %s 下标越界: %s' % (i, key, n[key]))
        if t in ('j', 'cj') and not isinstance(n.get('j'), int):
            errors.append('#%d %s 缺跳转目标' % (i, t))
        if isinstance(n.get('j'), int) and not (0 <= n['j'] < total):
            errors.append('#%d 跳转越界: %s' % (i, n['j']))
        if t == 'cj' and not (n.get('e') or n.get('v')):
            errors.append('#%d cj 缺条件' % i)
        if t == 'set' and (not n.get('v') or 'e' not in n):
            errors.append('#%d set 字段不全: %s' % (i, n))
        if t == 'o':
            if not n.get('o'):
                errors.append('#%d 选项为空' % i)
            for o in n.get('o', []):
                if not (0 <= o.get('j', -1) < total):
                    errors.append('#%d 选项跳转越界: %s' % (i, o))
        if t == 's' and not n.get('x'):
            errors.append('#%d 空台词' % i)

    for ch in index['chapters']:
        if not (0 <= ch['start'] < total):
            errors.append('章节 %s 起始越界: %s' % (ch['id'], ch['start']))

    # 全图可达
    seen = set()
    stack = [index.get('entry', 0)]
    while stack:
        i = stack.pop()
        if i in seen or not (0 <= i < total):
            continue
        seen.add(i)
        n = nodes[i]
        if n is None:
            continue
        t = n['t']
        if t == 'j':
            nxt = [n['j']]
        elif t == 'cj':
            nxt = [n['j'], i + 1]
        elif t == 'o':
            nxt = [o['j'] for o in n.get('o', [])]
        elif t == 'e':
            nxt = []
        else:
            nxt = [i + 1]
        for k in nxt:
            if 0 <= k < total:
                stack.append(k)
    unreachable = [i for i in range(total) if i not in seen]
    # 分支编译会留下一些永远走不到的 j/e 兜底节点，这是正常的；
    # 但台词/选项走不到就是剧本真的断了。
    bad_unreachable = [i for i in unreachable
                       if nodes[i] and nodes[i].get('t') in ('s', 'o')]
    if bad_unreachable:
        errors.append('有 %d 个台词/选项节点不可达，例如 %s'
                      % (len(bad_unreachable), bad_unreachable[:10]))
    elif unreachable:
        warns.append('结构性不可达节点 %d 个（j/e 兜底，可忽略）' % len(unreachable))

    # 图片文件是否都生成了
    missing_img = []
    for p in img_paths:
        f = os.path.join(proj, 'src', p.replace('/common/', 'common/').replace('/', os.sep))
        if not os.path.isfile(f):
            missing_img.append(p)
    if missing_img:
        errors.append('缺 %d 张图片文件，例如 %s' % (len(missing_img), missing_img[:3]))

    kinds = {}
    for n in nodes:
        if n:
            kinds[n['t']] = kinds.get(n['t'], 0) + 1

    print('节点      : %d' % total)
    print('分块      : %d' % len(chunks))
    print('章节      : %d' % len(index['chapters']))
    print('图片表    : %d 张' % img_count)
    print('节点类型  : %s' % kinds)
    print('可达      : %d / %d' % (len(seen), total))
    print('结局节点  : %d' % kinds.get('e', 0))
    for w in warns[:10]:
        print('  警告: ' + w)
    if errors:
        print('\n✖ 校验失败 %d 项:' % len(errors))
        for e in errors[:30]:
            print('   ' + e)
        return 1
    print('\n✔ 校验通过')
    return 0


if __name__ == '__main__':
    sys.exit(main(os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')))
