# -*- coding: utf-8 -*-
"""
给每张背景/CG 找「主体中心」，写进 tools/crops.json。

裁 9:22 的竖幅时，居中裁经常把人物切一半。这里用两级判断：
  1. OpenCV Haar 人脸检测（正面 + 侧面），取最大的一张脸
  2. 检测不到脸就退化为「边缘能量最高的一列窗口」

用法（需要装有 opencv 的 Python）:
    /home/arch/eee/.venv/bin/python tools/analyze_crops.py .
产物:
    tools/crops.json   { "event/liang/cg2-1.png": 0.43, ... }  # 主体中心的横向比例
"""
import io
import json
import os
import sys

import cv2
import numpy as np

MANIFEST = 'tools/assets_manifest.json'
OUT = 'tools/crops.json'


def face_center(img, gray):
    h, w = gray.shape
    model = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         'cascades', 'yunet.onnx')
    if not os.path.isfile(model):
        return None
    scale = 960.0 / max(w, h)
    small = cv2.resize(img, (int(w * scale), int(h * scale)))
    det = cv2.FaceDetectorYN_create(model, '', (small.shape[1], small.shape[0]),
                                    0.75, 0.3, 5000)
    det.setInputSize((small.shape[1], small.shape[0]))
    _, faces = det.detect(small)
    best = None
    if faces is not None:
        for f in faces:
            x, y, fw, fh = f[:4]
            score = float(f[-1])
            if score < 0.75 or y > small.shape[0] * 0.70:
                continue
            area = fw * fh
            if best is None or area > best[0]:
                best = (area, x + fw / 2.0, small.shape[1])
    if best:
        return best[1] / best[2]
    return None


def saliency_center(gray, target_ratio):
    h, w = gray.shape
    scale = 220.0 / w
    small = cv2.resize(gray, (220, max(1, int(h * scale))))
    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3)
    energy = cv2.magnitude(gx, gy)
    # 中间稍微加分：构图通常把主体放在中间偏左/右
    col = energy.sum(axis=0).astype(np.float64)
    col = cv2.GaussianBlur(col.reshape(1, -1), (1, 31), 0).ravel()
    win = max(8, int(round(len(col) * target_ratio)))
    acc = np.convolve(col, np.ones(win), mode='valid')
    if len(acc) == 0:
        return 0.5
    i = int(np.argmax(acc))
    return (i + win / 2.0) / len(col)


def main(proj):
    manifest = json.load(io.open(os.path.join(proj, MANIFEST), encoding='utf-8'))
    raw = os.path.join(os.path.dirname(proj), 'extracted', 'textures')
    out = {}
    faces = 0
    for item in manifest:
        if item['kind'] == 'sp':
            continue
        rel = item['src']
        if rel in out:
            continue
        path = os.path.join(raw, rel.replace('/', os.sep))
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        if img is None:
            out[rel] = 0.5
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cx = face_center(img, gray)
        if cx is not None:
            faces += 1
        else:
            # 检不到脸就老实居中：边缘能量会把格子窗、太阳边这种高对比误当主体
            cx = 0.5
        out[rel] = round(float(cx), 4)

    json.dump(out, io.open(os.path.join(proj, OUT), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    vals = list(out.values())
    print('图片 %d 张，人脸命中 %d 张（%.0f%%）' %
          (len(out), faces, 100.0 * faces / max(1, len(out))))
    print('主体中心分位: min %.2f  median %.2f  max %.2f' %
          (min(vals), sorted(vals)[len(vals) // 2], max(vals)))


if __name__ == '__main__':
    main(os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.'))
