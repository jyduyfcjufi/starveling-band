# -*- coding: utf-8 -*-
"""
离线 UI 预览：不开模拟器，直接用 PIL 拼出 212×520 的几张关键界面。

不是像素级还原（Vela 的排版引擎和 PIL 不同），只用来检查：
  * 标题画的构图与文字位置
  * 正文区/说话人/继续提示有没有出安全区
  * 跑道屏圆角会切掉哪些内容

用法: python tools/preview_ui.py [项目根目录]
产物: preview/preview-1.png … preview-4.png + preview/sheet.png
"""
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 212, 520
RADIUS = 96
FONT = '/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc'
FONT_B = '/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc'
BG = (16, 12, 10)
PANEL = (12, 9, 7)
INK = (241, 230, 212)
GOLD = (216, 176, 106)
RED = (143, 47, 39)
MUTED = (154, 139, 125)


def font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_B if bold else FONT, size, index=0)
    except Exception:
        return ImageFont.load_default()


def mask_canvas():
    im = Image.new('RGB', (W, H), (0, 0, 0))
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1],
                                          radius=RADIUS, fill=255)
    return im, mask


def fit(im, w, h):
    im = im.convert('RGB')
    s = max(float(w) / im.width, float(h) / im.height)
    im = im.resize((int(im.width * s + 0.5), int(im.height * s + 0.5)), Image.LANCZOS)
    l = (im.width - w) // 2
    t = int((im.height - h) * 0.42)
    t = max(0, min(im.height - h, t))
    return im.crop((l, t, l + w, t + h))


def compose(common, manifest, proj):
    by_kind = {'bg': [], 'sp': [], 'cg': []}
    for m in manifest:
        by_kind[m['kind']].append(m)
    bg = Image.open(os.path.join(common, by_kind['bg'][0]['out'].replace('/common/', '')))
    sp_path = None
    for m in by_kind['sp']:
        if '满穗' in m['src'] or 'sui' in m['src']:
            sp_path = m['out']
            break
    sp_path = sp_path or by_kind['sp'][0]['out']
    sp = Image.open(os.path.join(common, sp_path.replace('/common/', ''))).convert('RGBA')
    # CG 预览挑一组有多张差分的，顺便验证长组名和差分栏
    cglist_path = os.path.join(common, 'cglist.js')
    cg_groups = json.loads(io.open(cglist_path, encoding='utf-8').read()
                           .split('export const CGG =', 1)[1])
    cg_group = next((g for g in cg_groups if len(g['im']) >= 3), cg_groups[0])
    cg_item = next(m for m in manifest if m['i'] == cg_group['im'][0])
    cg = Image.open(os.path.join(common, cg_item['out'].replace('/common/', '')))

    # 1 标题页
    a = Image.open(os.path.join(common, 'home.png')).convert('RGB')
    d = ImageDraw.Draw(a)
    d.rectangle([0, 300, W, H], fill=(16, 11, 9))
    d.text((22, 306), '尚无存档 · 从序章开始', font=font(10), fill=MUTED)
    for i, label in enumerate(['开始阅读', '继续阅读']):
        y = 326 + i * 40
        if i == 1:
            break
        d.rounded_rectangle([22, y, 190, y + 32], radius=16, fill=RED)
        d.text((78, y + 8), label, font=font(13), fill=INK)
    for i, label in enumerate(['存档', '章节', 'CG', '设置', '关于']):
        x = 22 + i * 34
        d.rounded_rectangle([x, 372, x + 30, 400], radius=15, fill=(42, 29, 23))
        d.text((x + 4, 379), label, font=font(9), fill=INK)
    d.rounded_rectangle([22, 408, 190, 438], radius=15, fill=(29, 21, 18))
    d.text((92, 416), '退出', font=font(12), fill=INK)

    # 2 正文
    b = fit(bg, W, H).convert('RGBA')
    b.alpha_composite(sp, (0, 60))
    d = ImageDraw.Draw(b)
    d.rectangle([0, 300, W, H], fill=(12, 9, 7))
    d.rounded_rectangle([40, 30, 172, 52], radius=11, fill=(0, 0, 0))
    d.text((52, 34), '良-第二章', font=font(10), fill=(232, 217, 198))
    d.text((124, 35), '35%', font=font(9), fill=MUTED)
    d.rounded_rectangle([24, 280, 78, 302], radius=7, fill=(14, 10, 8))
    d.text((32, 283), '满穗', font=font(12, True), fill=GOLD)
    lines = ['良爷，前面就是洛阳了。', '城门口的兵在查路引，', '我们得想个说法。']
    for i, line in enumerate(lines):
        d.text((22, 312 + i * 20), line, font=font(14), fill=INK)
    d.text((186, 492), '▼', font=font(10), fill=GOLD)

    # 3 阅读菜单
    c = Image.new('RGB', (W, H), (16, 12, 10))
    d = ImageDraw.Draw(c)
    d.text((70, 24), '阅读菜单', font=font(16, True), fill=GOLD)
    d.text((56, 48), '良-第二章 · 35%', font=font(9), fill=MUTED)
    items = ['继续阅读', '保存进度', '读取存档', '自动播放：关', '快进：关',
             '下一章 / 快退', '章节 / CG', '设置 / 主页']
    for i, label in enumerate(items):
        y = 70 + i * 39
        fill = RED if i == 0 else (42, 30, 24)
        d.rounded_rectangle([18, y, 194, y + 32], radius=16, fill=fill)
        f = font(12)
        tw = d.textlength(label, font=f)
        d.text(((W - tw) / 2, y + 9), label, font=f, fill=INK)
    d.rounded_rectangle([18, 396, 194, 428], radius=16, fill=(29, 21, 18))
    d.text((91, 405), '退出', font=font(12), fill=INK)

    # 4 CG
    e = fit(cg, W, H)
    d = ImageDraw.Draw(e)
    d.rounded_rectangle([30, 32, 182, 56], radius=12, fill=(0, 0, 0))
    d.text((40, 36), '良 · 剧情 CG', font=font(10), fill=INK)
    d.text((150, 37), '3/8', font=font(9), fill=MUTED)
    d.rounded_rectangle([36, 470, 176, 504], radius=17, fill=(0, 0, 0))
    d.text((88, 480), '关闭', font=font(11), fill=INK)

    out = []
    for im in (a, b.convert('RGB'), c, e):
        canvas, mask = mask_canvas()
        canvas.paste(im, (0, 0), mask)
        out.append(canvas)
    return out


def main(proj):
    common = os.path.join(proj, 'src', 'common')
    manifest = json.load(io.open(os.path.join(proj, 'tools', 'assets_manifest.json'),
                                 encoding='utf-8'))
    shots = compose(common, manifest, proj)
    outdir = os.path.join(proj, 'preview')
    os.makedirs(outdir, exist_ok=True)
    for i, im in enumerate(shots):
        im.save(os.path.join(outdir, 'preview-%d.png' % (i + 1)))
    sheet = Image.new('RGB', (W * 4 + 30, H + 20), (28, 24, 22))
    for i, im in enumerate(shots):
        sheet.paste(im, (6 + i * (W + 6), 10))
    sheet.save(os.path.join(outdir, 'sheet.png'))
    print('已生成 %s（4 屏 + sheet.png）' % outdir)


if __name__ == '__main__':
    main(os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.'))
