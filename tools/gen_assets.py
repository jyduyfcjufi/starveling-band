# -*- coding: utf-8 -*-
"""
饿殍：明末千里行 · 手环版 —— 美术资源生成器

把提取出来的 1920x1080 原图压成 212x520 手环能承受的尺寸与体积：
  * 只输出 PNG（部分 Vela 固件不支持 JPEG）
  * 调色板量化：不透明图 18 色 / 立绘 64 色（带透明）
  * 输出尺寸与运行时组件 1:1，引擎不做缩放

用法:
    python tools/gen_assets.py [project_dir]

读取 tools/assets_manifest.json（由 gen_story.py 生成），源图默认在
../extracted/textures 下。
"""
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 212, 520
# CG 出 2 屏宽：鉴赏页可以左右拖动，看到比 212 更完整的一截
CG_W = 424
THUMB_W, THUMB_H = 92, 104

BG_COLORS = 28
CG_COLORS = 32
SP_COLORS = 64

SPRITE_MAX_W = 212
SPRITE_MAX_H = 460

HOME_SRC = 'event/liang/cg-end8-2.png'
# 子页面共用的墨色底纹：重模糊 + 压暗，只留一点层次，不抢文字
BACKDROP_SRC = 'bg/山林夜.png'
FONT_BOLD = '/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc'
FONT_LIGHT = '/usr/share/fonts/noto-cjk/NotoSerifCJK-Light.ttc'


def cover(im, w, h, bias_y=0.40, bias_x=0.5):
    sw, sh = im.size
    scale = max(float(w) / sw, float(h) / sh)
    nw, nh = max(w, int(round(sw * scale))), max(h, int(round(sh * scale)))
    im = im.resize((nw, nh), Image.LANCZOS)
    left = int(round((nw - w) * bias_x))
    top = int(round((nh - h) * bias_y))
    left = max(0, min(nw - w, left))
    top = max(0, min(nh - h, top))
    return im.crop((left, top, left + w, top + h))


def crop_subject(im, w, h, cx=0.5):
    """按高度铺满，再把主体中心 cx 对准裁切窗口的中心"""
    sw, sh = im.size
    scale = float(h) / sh
    nw = max(w, int(round(sw * scale)))
    im = im.resize((nw, h), Image.LANCZOS)
    left = int(round(cx * nw - w / 2.0))
    left = max(0, min(nw - w, left))
    return im.crop((left, 0, left + w, h))


def sprite(im, w, h):
    im = im.convert('RGBA')
    scale = min(float(w) / im.width, float(h) / im.height)
    nw, nh = max(1, int(round(im.width * scale))), max(1, int(round(im.height * scale)))
    im = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    canvas.paste(im, ((w - nw) // 2, h - nh), im)
    return canvas


def save_palette(im, path, colors, alpha=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if alpha:
        q = im.convert('RGBA').quantize(colors=colors, method=Image.FASTOCTREE)
    else:
        q = im.convert('RGB').quantize(colors=colors, method=Image.MEDIANCUT,
                                       dither=Image.NONE)
    q.save(path, 'PNG', optimize=True)


def font(path, size):
    try:
        return ImageFont.truetype(path, size, index=0)
    except Exception:
        return ImageFont.load_default()


def make_home(raw_dir, common):
    src = os.path.join(raw_dir, HOME_SRC)
    if not os.path.isfile(src):
        return 0
    art = cover(Image.open(src).convert('RGB'), W, H, bias_y=0.32)
    # 压暗 + 底部渐变，让标题字压得住
    shade = Image.new('L', (1, H))
    for y in range(H):
        t = y / float(H)
        shade.putpixel((0, y), int(40 + 150 * (t ** 1.4)))
    shade = shade.resize((W, H))
    dark = Image.new('RGB', (W, H), (8, 6, 5))
    art = Image.composite(dark, art, shade)

    # 左侧再压一块横向渐变的暗底：书名压在头发上，需要把字托出来，
    # 但右侧人物的脸要留住，所以只压左边 118px
    grad = Image.new('L', (W, 1))
    for x in range(W):
        grad.putpixel((x, 0), int(128 * max(0.0, 1.0 - x / 118.0) ** 0.8))
    art = Image.composite(dark, art, grad.resize((W, H)))

    d = ImageDraw.Draw(art)
    # 竖排书名
    f_big = font(FONT_BOLD, 62)
    f_mid = font(FONT_BOLD, 27)
    f_small = font(FONT_LIGHT, 13)
    d.text((30, 36), '饿', font=f_big, fill=(240, 228, 206))
    d.text((30, 104), '殍', font=f_big, fill=(198, 60, 48))
    d.line([(30, 190), (166, 190)], fill=(150, 42, 34), width=2)
    # 横排标题往下让开她的下巴，落在脖颈/衣领的位置
    d.text((31, 212), '明末千里行', font=f_mid, fill=(232, 218, 194))
    d.text((32, 254), '手 环 版', font=f_small, fill=(176, 154, 126))
    save_palette(art, os.path.join(common, 'home.png'), 48)
    return os.path.getsize(os.path.join(common, 'home.png'))


def make_backdrop(raw_dir, common):
    src = os.path.join(raw_dir, BACKDROP_SRC)
    if not os.path.isfile(src):
        return 0
    art = cover(Image.open(src).convert('RGB'), W, H, bias_y=0.5)
    art = art.filter(ImageFilter.GaussianBlur(7))
    art = Image.blend(art, Image.new('RGB', (W, H), (9, 7, 6)), 0.82)
    # 四周再压暗一圈，中间留一点亮，避免整块死黑
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).ellipse([-60, -90, W + 60, H + 90], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(48))
    art = Image.composite(art, Image.new('RGB', (W, H), (7, 5, 4)), mask)
    path = os.path.join(common, 'backdrop.png')
    save_palette(art, path, 40)
    return os.path.getsize(path)


def make_icon(common):
    side = 192
    im = Image.new('RGB', (side, side), (18, 12, 10))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, side - 1, side - 1], radius=44, fill=(26, 15, 12))
    d.rectangle([18, 18, side - 18, side - 18], outline=(150, 42, 34), width=3)
    f = font(FONT_BOLD, 104)
    box = d.textbbox((0, 0), '殍', font=f)
    d.text(((side - (box[2] - box[0])) / 2 - box[0],
            (side - (box[3] - box[1])) / 2 - box[1] - 6),
           '殍', font=f, fill=(226, 210, 186))
    out = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    mask = Image.new('L', (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, side - 1, side - 1], radius=44, fill=255)
    out.paste(im, (0, 0), mask)
    out.save(os.path.join(common, 'icon.png'), 'PNG', optimize=True)
    return os.path.getsize(os.path.join(common, 'icon.png'))


def main(proj):
    raw_dir = os.path.join(os.path.dirname(proj), 'extracted', 'textures')
    common = os.path.join(proj, 'src', 'common')
    manifest = json.load(io.open(os.path.join(proj, 'tools', 'assets_manifest.json'),
                                 encoding='utf-8'))
    img_root = os.path.join(common, 'img')
    if os.path.isdir(img_root):
        import shutil
        shutil.rmtree(img_root)
    os.makedirs(img_root, exist_ok=True)

    crops = {}
    crops_path = os.path.join(proj, 'tools', 'crops.json')
    if os.path.isfile(crops_path):
        crops = json.load(io.open(crops_path, encoding='utf-8'))

    total = 0
    report = {}
    missing = 0
    for item in manifest:
        src = os.path.join(raw_dir, item['src'].replace('/', os.sep))
        if not os.path.isfile(src):
            print('  !! 缺源图 %s' % src)
            missing += 1
            continue
        dst = os.path.join(common, item['out'].replace('/common/', '').replace('/', os.sep))
        im = Image.open(src)
        kind = item['kind']
        if kind == 'sp':
            im = sprite(im, SPRITE_MAX_W, SPRITE_MAX_H)
            save_palette(im, dst, SP_COLORS, alpha=True)
        else:
            cx = crops.get(item['src'], 0.5)
            out_w = CG_W if kind == 'cg' else W
            im = crop_subject(im.convert('RGB'), out_w, H, cx)
            save_palette(im, dst, CG_COLORS if kind == 'cg' else BG_COLORS, alpha=False)
        n = os.path.getsize(dst)
        total += n
        r = report.setdefault(kind, [0, 0])
        r[0] += 1
        r[1] += n

    # CG 鉴赏缩略图：9 组各一张，避免列表页同时解码 9 张 424×520
    cglist_path = os.path.join(common, 'cglist.js')
    if os.path.isfile(cglist_path):
        js = io.open(cglist_path, encoding='utf-8').read()
        try:
            groups = json.loads(js.split('export const CGG =', 1)[1].strip())
        except Exception:
            groups = []
        by_index = {m['i']: m for m in manifest}
        for gi, g in enumerate(groups):
            imgs = g.get('im') or []
            # 取中间一张：穗-第五章的第 1 张是黑场过渡，用第一张会得到纯黑缩略图
            first = imgs[len(imgs) // 2] if imgs else None
            item = by_index.get(first)
            if not item:
                continue
            src_path = os.path.join(common, item['out'].replace('/common/', '').replace('/', os.sep))
            if not os.path.isfile(src_path):
                continue
            t = cover(Image.open(src_path).convert('RGB'), THUMB_W, THUMB_H, bias_y=0.34)
            tp = os.path.join(common, 'img', 't', 'g%d.png' % gi)
            save_palette(t, tp, 40, alpha=False)
            n = os.path.getsize(tp)
            total += n
            r = report.setdefault('thumb', [0, 0])
            r[0] += 1
            r[1] += n

    total += make_home(raw_dir, common)
    total += make_backdrop(raw_dir, common)
    total += make_icon(common)

    print('图片总量 : %.2f MB' % (total / 1048576.0))
    for k, v in sorted(report.items()):
        print('  %-3s %3d 张  %6.2f MB  均值 %5.1f KB' %
              (k, v[0], v[1] / 1048576.0, v[1] / max(1, v[0]) / 1024.0))
    if missing:
        print('!! 缺源图 %d 张' % missing)
    if total > 18 * 1048576:
        print('!! 超过 18MB 预算，需要继续压色或裁尺寸')
    return total


if __name__ == '__main__':
    proj = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
    main(proj)
