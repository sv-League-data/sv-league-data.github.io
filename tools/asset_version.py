#!/usr/bin/env python3
"""全ページの style.css と compare/app.js の読み込みに、中身から作った版番号（?v=…）を付ける。
中身が変わるとURLも変わるので、端末に残った古いCSSで新しいページが崩れるのを防ぐ。
style.css か compare/app.js を直したら python3 tools/asset_version.py を実行する（何度実行しても同じ結果。match_build.py の最後からも毎回呼ばれる）。
"""
import glob
import hashlib
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ver(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()[:8]


def build():
    css, cmp_js = ver('style.css'), ver('compare/app.js')
    n = 0
    for f in glob.glob(os.path.join(ROOT, '**', '*.html'), recursive=True):
        with open(f, encoding='utf-8', newline='') as h:
            t = h.read()
        t2 = re.sub(r'(<link rel="stylesheet" href="(?:\.\./)?style\.css)(?:\?v=\w+)?"', r'\g<1>?v=%s"' % css, t)
        t2 = re.sub(r'(<script src="compare/app\.js)(?:\?v=\w+)?"', r'\g<1>?v=%s"' % cmp_js, t2)
        if t2 != t:
            with open(f, 'w', encoding='utf-8', newline='') as h:
                h.write(t2)
            n += 1
    return n


if __name__ == '__main__':
    print('asset version: %d pages' % build())
