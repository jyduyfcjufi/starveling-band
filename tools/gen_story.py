# -*- coding: utf-8 -*-
"""
饿殍：明末千里行 · 手环版 —— 剧本编译器

把 Utage（Starveling.xls）导出的章节 CSV 编译成阅读引擎认识的分块节点：
  * 37 个 sheet -> 一条连续节点流 + 章节表
  * Selection / If / ElseIf / Else / Param / Jump 展开成跳转
  * Bg / BgEvent / Character 的视觉状态挂到下一句台词上
  * 说话人、立绘表情、CG 标签换成资源下标

用法:
    python tools/gen_story.py <extracted_dir> <project_dir>

产物:
    src/common/story/index.txt      章节表 + 分块表
    src/common/story/chunk-XXX.txt  128 节点一块
    src/common/assets.js            IMG 数组
    src/common/cglist.js            CG 鉴赏分组
    tools/assets_manifest.json      图片源文件 -> 输出文件
"""
import csv
import glob
import json
import os
import re
import sys

CHUNK = 128

# 结局 sheet：不在章节选择里露出，玩到才算
ENDING_SHEETS = {
    '死亡结局': '结局 · 半途而死',
    '狼杀': '结局 · 狼杀',
    '报应': '结局 · 报应',
    '无言': '结局 · 无言',
    '快逃': '结局 · 快逃',
    '不见': '结局 · 不见',
    '饿殍': '结局 · 饿殍',
    '真结局-同生': '真结局 · 同生',
    '真结局-共死': '真结局 · 共死',
}
TRUE_ENDINGS = {'真结局-同生', '真结局-共死'}

# 说话人显示名（主角是第一人称，原作不显示名字）
NAME_DISPLAY = {'良': '', '穗': '满穗'}
# 立绘别名（说话人标签 -> 立绘目录）
SPRITE_ALIAS = {'穗': '满穗', '“大哥”': '闯王'}

# ---------------------------------------------------------------- CG 鉴赏分组
# 原作的 CG 有两类：
#   * 穗篇：每章是一段连续 CG 序列（cp0~cp7），整章一组；
#   * 良篇：文件名本身就是场景号（cg4-1a/b/c 是同一场景的差分），
#     按「章节 + 场景」拆组，结局 CG 按结局名拆组。
# 之前按 event/liang 整个目录分组，84 张挤在一组里，翻差分像翻剧本；
# 这里按场景拆开，和 GalGod 的 CG 鉴赏一致：一组 = 一个场景 + 它的差分。
SUI_CHAPTER = {
    'cp0': '序章', 'cp1': '第一章', 'cp2': '第二章', 'cp3': '第三章',
    'cp4': '第四章', 'cp5': '第五章', 'cp6': '第六章', 'cp7': '第七章',
}
CN_NUM = {
    '2': '二', '3': '三', '4': '四', '5': '五', '6': '六', '7': '七',
    '8': '八', '9': '九', '10': '十', '11': '十一', '12': '十二',
    '13': '十三', '14': '十四', '15': '十五',
}
# 良篇场景名：按画面内容取，和 GalGod 的「林曦 · 教室」一样一眼能认出来
LIANG_SCENE = {
    'cg2-1': '刀', 'cg2-2': '夜',
    'cg4-1': '灯影', 'cg4-2': '奔马', 'cg4-3': '林间',
    'cg7': '泡澡',
    'cg9-1': '尸坑', 'cg9-2': '夜杀',
    'cg10-1': '笛声', 'cg10-2': '院落',
    'cg11-1': '影戏', 'cg12-1': '长街', 'cg13-1': '饭食',
    'cg14-1': '斗笠', 'cg14-2': '夜话', 'cg15-1': '雪',
}
ENDING_CG = {
    '2': ('结局', '狼杀'),
    '3': ('结局', '报应'),
    '4': ('结局', '无言'),
    '5': ('结局', '快逃'),
    '6': ('结局', '不见'),
    '7': ('结局', '饿殍'),
    '8': ('真结局', '同生'),
    '9': ('真结局', '共死'),
}


def cg_group_key(rel):
    """返回 (分组 key, 显示名)。同一 key 的图片互为差分。"""
    parts = rel.split('/')
    if len(parts) >= 4 and parts[0] == 'event' and parts[1] == 'sui':
        cp = parts[2]
        return 'sui_' + cp, '穗 · ' + SUI_CHAPTER.get(cp, cp)
    if len(parts) >= 2 and parts[0] == 'event' and parts[1] == 'liang':
        base = os.path.splitext(parts[-1])[0]
        if base in ('1', '2', '3'):
            return 'liang_old', '良 · 旧事'
        m = re.match(r'cg-end(\d+)', base)
        if m:
            n = m.group(1)
            kind, name = ENDING_CG.get(n, ('结局', n))
            return 'end' + n, kind + ' · ' + name
        m = re.match(r'cg(\d+)-(\d+)([a-z]?)$', base)
        if m:
            ch, sc = m.group(1), m.group(2)
            key = 'cg%s-%s' % (ch, sc)
            if ch == '7':
                # cg7-1 ~ cg7-6 是同一张泡澡图的六种表情，不是六个场景
                key = 'cg7'
            scene = LIANG_SCENE.get(key, '场景 ' + sc)
            return key, '良 · 第%s章 · %s' % (CN_NUM.get(ch, ch), scene)
        m = re.match(r'cg(\d+)$', base)
        if m:
            ch = m.group(1)
            return 'cg' + ch, '良 · 第%s章' % CN_NUM.get(ch, ch)
        m = re.match(r'm(\d+)-', base)
        if m:
            ch = m.group(1)
            return 'm' + ch, '良 · 第%s章 · 回忆' % CN_NUM.get(ch, ch)
        if base.startswith('m-end-c'):
            return 'm_end_c', '结局 · 终幕'
        m = re.match(r'm-end(\d+)-', base)
        if m:
            n = m.group(1)
            if n in ('6', '7'):
                return 'm_end6', '结局 · 饿殍 · 尾声'
            if n == '5':
                return 'm_end5', '结局 · 快逃 · 尾声'
            return 'm_end' + n, '结局 · 尾声'
    return 'other', '其他'

TAG_RE = re.compile(r'<[^>]{1,40}>')
WS_RE = re.compile(r'[ \t]+')


def clean(text):
    t = TAG_RE.sub('', text or '')
    t = t.replace('\r', '').replace('\u00a0', ' ')
    t = WS_RE.sub(' ', t)
    return t.strip('\n').strip()


def norm_cond(s):
    s = (s or '').strip()
    s = re.sub(r'\bTRUE\b', '1', s)
    s = re.sub(r'\bFALSE\b', '0', s)
    return s


class Compiler:
    def __init__(self, extracted, proj):
        self.extracted = extracted
        self.proj = proj
        self.nodes = []
        self.labels = {}
        self.ifstack = []
        self.cur_bg = None
        self.cur_cg = None
        self.cur_sp = None
        self.cur_black = None
        self.stage = []          # [(name, idx)] 在场立绘
        self.chapters = []
        self.img_index = {}
        self.img_list = []
        self.img_kind = {}
        self.seen_marks = []
        self.missing = []
        self.warnings = []
        self.cur_sheet = ''

        self.textures = os.path.join(extracted, 'textures')
        self.map = json.load(open(os.path.join(extracted, 'image_map.json'),
                                  encoding='utf-8'))
        self.tex_map = self.map.get('texture', {})
        self.char_map = self.map.get('character', {})

        self.chars = {}
        for key, info in self.char_map.items():
            if '/' not in key:
                continue
            name, expr = key.split('/', 1)
            self.chars.setdefault(name, {})[expr] = info['png']

    # ------------------------------------------------------------ 图片
    def image(self, rel, kind):
        if rel not in self.img_index:
            self.img_index[rel] = len(self.img_list)
            self.img_list.append(rel)
            self.img_kind[len(self.img_list) - 1] = kind
        return self.img_index[rel]

    def bg_index(self, tag):
        info = self.tex_map.get(tag)
        if not info:
            self.missing.append('Bg:' + tag)
            return None
        return self.image(info['png'], 'cg' if info.get('type') == 'Event' else 'bg')

    def cg_index(self, tag):
        info = self.tex_map.get(tag)
        if not info:
            self.missing.append('BgEvent:' + tag)
            return None
        return self.image(info['png'], 'cg')

    def sprite_index(self, name, expr):
        table = self.chars.get(SPRITE_ALIAS.get(name, name))
        if not table:
            return None
        rel = table.get(expr) or table.get('通常') or table.get('')
        return self.image(rel, 'sp') if rel else None

    # ------------------------------------------------------------ 节点
    def emit(self, node):
        self.nodes.append(node)
        return len(self.nodes) - 1

    def mark(self, label):
        if label in self.labels:
            self.warnings.append('重复标签 %s' % label)
            return
        self.labels[label] = len(self.nodes)

    def flush_state(self):
        st = {}
        if self.cur_bg is not None:
            st['bg'] = self.cur_bg
            self.cur_bg = None
        if self.cur_cg is not None:
            st['cg'] = self.cur_cg
            self.cur_cg = None
        if self.cur_sp is not None:
            st['sp'] = self.cur_sp
            self.cur_sp = None
        if self.cur_black is not None:
            st['blk'] = 1 if self.cur_black else 0
            self.cur_black = None
        return st

    def visible(self, node):
        node.update(self.flush_state())
        if node.get('cg', -2) >= 0 and node['cg'] not in self.seen_marks:
            self.seen_marks.append(node['cg'])
        return self.emit(node)

    def say(self, name, text, big=False):
        text = clean(text)
        if not text:
            return None
        node = {'t': 's', 'n': name or '', 'x': text}
        if big:
            node['big'] = 1
        return self.visible(node)

    # ------------------------------------------------------------ 主流程
    def run(self):
        files = sorted(glob.glob(os.path.join(self.extracted, 'text', 'csv', '*.csv')))
        if not files:
            sys.exit('找不到 CSV：%s' % os.path.join(self.extracted, 'text', 'csv'))
        for path in files:
            self.compile_sheet(path)
        self.resolve()
        self.write_output()

    def compile_sheet(self, path):
        base = os.path.basename(path)
        sheet = re.sub(r'^\d+_', '', os.path.splitext(base)[0])
        self.cur_sheet = sheet
        self.mark(sheet)
        self.chapters.append({
            'id': sheet,
            'title': sheet,
            'start': len(self.nodes),
            'hide': 1 if sheet in ENDING_SHEETS else 0,
        })
        rows = list(csv.reader(open(path, encoding='utf-8-sig', newline='')))
        i = 0
        while i < len(rows):
            row = rows[i]
            i += 1
            if len(row) < 14:
                continue
            cmd = row[1].strip()
            if cmd == 'Command':
                continue
            arg1, arg2 = row[2].strip(), row[3].strip()
            sc = row[13]

            if cmd.startswith('*'):
                self.mark(cmd[1:])
                continue

            if not cmd:
                if not arg1 and not clean(sc):
                    continue
                if arg1 and arg2:
                    if arg2 == '<Off>':
                        self.stage = [s for s in self.stage if s[0] != arg1]
                        self.cur_sp = self.stage[-1][1] if self.stage else -1
                    else:
                        idx = self.sprite_index(arg1, arg2)
                        if idx is not None:
                            self.stage = [s for s in self.stage if s[0] != arg1]
                            self.stage.append((arg1, idx))
                            self.cur_sp = idx
                name = NAME_DISPLAY.get(arg1, arg1)
                self.say(name, sc)
                continue

            # ---------------- 控制流
            if cmd == 'Jump':
                self.emit({'t': 'j', 'l': arg1.lstrip('*')})
                continue
            if cmd == 'If':
                self.open_if(norm_cond(arg1))
                continue
            if cmd == 'ElseIf':
                self.elif_branch(norm_cond(arg1))
                continue
            if cmd == 'Else':
                self.else_branch()
                continue
            if cmd == 'EndIf':
                self.end_if()
                continue
            if cmd == 'Param':
                self.param(arg1)
                continue
            if cmd == 'Selection':
                j = i - 1
                opts = []
                while j < len(rows) and len(rows[j]) > 13 and rows[j][1].strip() == 'Selection':
                    label = rows[j][2].strip().lstrip('*')
                    text = clean(rows[j][13])
                    # Utage 的 Selection 可以带一个 Param：选中这一项时先执行它。
                    # 第十四章的 fav_2 就藏在这里，漏掉会让真结局永远走不到。
                    param = rows[j][4].strip()
                    if text:
                        opts.append({'x': text, 'l': label, 'p': param})
                    j += 1
                i = j
                if opts:
                    self.visible({'t': 'o', 'o': opts})
                    for opt in opts:
                        p = opt.pop('p', '')
                        label = opt.pop('l', '')
                        start = len(self.nodes)
                        if p:
                            self.param(p)          # 选中先执行 Param
                        self.emit({'t': 'j', 'l': label})
                        opt['j'] = start
                continue
            if cmd in ('Thread', 'WaitThread', 'EndThread'):
                # 线程体只有镜头缓动，跳过；后面的 Jump 会接管流程
                continue
            if cmd == 'EndScenario':
                self.emit({'t': 'e', 'x': ENDING_SHEETS.get(sheet, ''),
                           'te': 1 if sheet in TRUE_ENDINGS else 0})
                continue
            if cmd == 'AutoSave':
                self.emit({'t': 'as'})
                continue
            if cmd == 'ScreenText':
                self.say('', row[9], big=True)
                continue

            # ---------------- 画面
            if cmd == 'Bg':
                if arg1:
                    idx = self.bg_index(arg1)
                    if idx is not None:
                        self.cur_bg = idx
                continue
            if cmd == 'BgOff':
                self.cur_bg = -1
                continue
            if cmd == 'BgEvent':
                if arg1:
                    idx = self.cg_index(arg1)
                    if idx is not None:
                        self.cur_cg = idx
                continue
            if cmd == 'BgEventOff':
                self.cur_cg = -1
                continue
            if cmd == 'CharacterOff':
                self.stage = []
                self.cur_sp = -1
                continue
            if cmd == 'FadeOut':
                if arg1 in ('black', 'red', 'white'):
                    self.cur_black = True
                continue
            if cmd == 'FadeIn':
                self.cur_black = False
                continue
            # UnlockPlotMap / SetChapterName / ChapterAnimation / 音频 / 特效 …
            continue

        # 每章末尾补终止节点：所有分支都 Jump 时它不可达，只是兜底。
        # Utage 的 sheet 末尾 = 剧情结束，所以这里绝不能落进下一章。
        self.emit({'t': 'e', 'x': ENDING_SHEETS.get(sheet, '剧终'),
                   'te': 1 if sheet in TRUE_ENDINGS else 0})

    # ------------------------------------------------------------ 分支
    def open_if(self, cond):
        cj = self.emit({'t': 'cj', 'e': cond, 'j': -1})
        skip = self.emit({'t': 'j', 'j': -1})
        self.ifstack.append({'cj': cj, 'skip': skip, 'ends': []})
        self.nodes[cj]['j'] = len(self.nodes)

    def elif_branch(self, cond):
        frame = self.ifstack[-1]
        frame['ends'].append(self.emit({'t': 'j', 'j': -1}))
        self.nodes[frame['skip']]['j'] = len(self.nodes)
        cj = self.emit({'t': 'cj', 'e': cond, 'j': -1})
        skip = self.emit({'t': 'j', 'j': -1})
        frame['cj'], frame['skip'] = cj, skip
        self.nodes[cj]['j'] = len(self.nodes)

    def else_branch(self):
        frame = self.ifstack[-1]
        frame['ends'].append(self.emit({'t': 'j', 'j': -1}))
        self.nodes[frame['skip']]['j'] = len(self.nodes)
        frame['skip'] = None

    def end_if(self):
        if not self.ifstack:
            return
        frame = self.ifstack.pop()
        end = len(self.nodes)
        if frame['skip'] is not None:
            self.nodes[frame['skip']]['j'] = end
        for idx in frame['ends']:
            self.nodes[idx]['j'] = end

    def param(self, expr):
        expr = (expr or '').strip()
        m = re.match(r'^([A-Za-z_\u4e00-\u9fa5][\w\u4e00-\u9fa5]*)\s*(\+=|-=|=)\s*(.*)$', expr)
        if not m:
            self.warnings.append('无法解析 Param: ' + expr)
            return
        var, op, rhs = m.group(1), m.group(2), m.group(3).strip()
        if op == '+=':
            e = var + '+' + (rhs or '1')
        elif op == '-=':
            e = var + '-' + (rhs or '1')
        else:
            e = rhs
        self.emit({'t': 'set', 'v': var, 'e': norm_cond(e)})

    # ------------------------------------------------------------ 收尾
    def resolve(self):
        for node in self.nodes:
            if isinstance(node.get('l'), str):
                key = node.pop('l')
                if key not in self.labels:
                    self.warnings.append('跳转到不存在的标签: ' + key)
                    node['j'] = len(self.nodes) - 1
                else:
                    node['j'] = self.labels[key]
            if node.get('t') == 'o':
                for opt in node['o']:
                    key = opt.pop('l', None)
                    if key is None:
                        continue
                    if key not in self.labels:
                        self.warnings.append('选项跳转到不存在的标签: ' + key)
                        opt['j'] = len(self.nodes) - 1
                    else:
                        opt['j'] = self.labels[key]

    def write_output(self):
        story_dir = os.path.join(self.proj, 'src', 'common', 'story')
        os.makedirs(story_dir, exist_ok=True)
        for old in glob.glob(os.path.join(story_dir, 'chunk-*.txt')):
            os.remove(old)
        chunks = []
        for start in range(0, len(self.nodes), CHUNK):
            part = self.nodes[start:start + CHUNK]
            name = 'chunk-%03d.txt' % (start // CHUNK)
            with open(os.path.join(story_dir, name), 'w', encoding='utf-8') as f:
                json.dump(part, f, ensure_ascii=False, separators=(',', ':'))
            chunks.append({'file': '/common/story/' + name,
                           'start': start, 'count': len(part)})

        index = {
            'ver': 2,
            'title': '饿殍：明末千里行',
            'nodeCount': len(self.nodes),
            'chunkSize': CHUNK,
            'entry': 0,
            'chapters': self.chapters,
            'chunks': chunks,
        }
        with open(os.path.join(story_dir, 'index.txt'), 'w', encoding='utf-8') as f:
            json.dump(index, f, ensure_ascii=False, separators=(',', ':'))

        manifest = []
        prefix = {'bg': 'b', 'sp': 's', 'cg': 'c'}
        for idx, rel in enumerate(self.img_list):
            kind = self.img_kind[idx]
            manifest.append({
                'i': idx,
                'kind': kind,
                'src': rel,
                'out': '/common/img/%s/%03d.png' % (prefix[kind], idx),
            })
        json.dump(manifest, open(os.path.join(self.proj, 'tools', 'assets_manifest.json'),
                                 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

        assets_js = 'export const IMG = ' + json.dumps(
            [m['out'] for m in manifest], ensure_ascii=False, separators=(',', ':')) + '\n'
        open(os.path.join(self.proj, 'src', 'common', 'assets.js'), 'w',
             encoding='utf-8').write(assets_js)

        groups = self.cg_groups()
        cglist_js = 'export const CGG = ' + json.dumps(
            groups, ensure_ascii=False, separators=(',', ':')) + '\n'
        open(os.path.join(self.proj, 'src', 'common', 'cglist.js'), 'w',
             encoding='utf-8').write(cglist_js)

        print('节点 %d / 分块 %d / 章节 %d / 图片 %d' %
              (len(self.nodes), len(chunks), len(self.chapters), len(self.img_list)))
        if self.missing:
            uniq = sorted(set(self.missing))
            print('!! 缺图标签 %d 个: %s' % (len(uniq), '、'.join(uniq[:20])))
        for w in self.warnings[:20]:
            print('!! ' + w)
        if len(self.warnings) > 20:
            print('!! …共 %d 条警告' % len(self.warnings))
        print('CG 分组 %d 组' % len(groups))

    def cg_groups(self):
        groups = {}
        order = []
        seen = set(self.seen_marks)
        # 用完整的 img_list（而不是只看 seen_marks）：像 M12-2 这种
        # 只闪一下、后面立刻接下一张的过渡图，也要留在组里当差分，
        # 否则鉴赏页会少一张。
        for idx, rel in enumerate(self.img_list):
            if self.img_kind[idx] != 'cg':
                continue
            key, name = cg_group_key(rel)
            if key not in groups:
                groups[key] = {'u': idx, 'n': name, 'im': [],
                               'th': '/common/img/t/g%d.png' % len(order)}
                order.append(key)
            # u 用组里第一张真正在剧情里出现过的图，兼容按 u 解锁的旧逻辑
            if idx in seen and groups[key]['u'] not in seen:
                groups[key]['u'] = idx
            groups[key]['im'].append(idx)
        return [groups[k] for k in order]


def main():
    if len(sys.argv) < 3:
        sys.exit('用法: python tools/gen_story.py <extracted_dir> <project_dir>')
    c = Compiler(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]))
    c.run()


if __name__ == '__main__':
    main()
