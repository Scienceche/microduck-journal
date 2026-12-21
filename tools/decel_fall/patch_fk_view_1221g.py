#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 方块回放页可以嵌入真实网格动图 (--real <后缀>)。
为什么: 用户问“训练仓库里的 MJCF 模型不行吗” —— 画面已换成真实网格渲染 (bb_fk_render.py); 回放页保留方块版的
      可转视角 + 高度曲线, 再把同目录的真实网格动图嵌进来, 一页看全。动图按相对路径引用, 双击打开页面即可显示
      (先跑 bb_fk_render.py --stem <后缀>)。
备份: bb_fk_view.py.bak-1221-real
用法: python decel_fall\patch_fk_view_1221g.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("#chart{width:960px;height:150px;margin-top:6px}",
     "#chart{width:960px;height:150px;margin-top:6px}\n#real{display:block;width:960px;margin-top:6px;border:1px solid #c9ced6;border-radius:4px;background:#fff}"),
    ('<canvas id="chart" width="960" height="150"></canvas>',
     '<canvas id="chart" width="960" height="150"></canvas>\n<!--REAL-->'),
    ('    ap.add_argument("--no-gif", action="store_true")\n    args = ap.parse_args()',
     '    ap.add_argument("--no-gif", action="store_true")\n'
     '    ap.add_argument("--real", default=None, help="同目录 bb_fk_render.py 的输出后缀; 给了就把真实网格动图 fk_render_<后缀>.gif 嵌进页面")\n'
     '    args = ap.parse_args()'),
    ("        html = HTML_HEAD + json.dumps(data, ensure_ascii=False, separators=(\",\", \":\")) + HTML_TAIL\n",
     "        real = \"\"\n"
     "        if args.real:\n"
     "            real = ('<p class=\"note\" style=\"margin-top:8px\">真实网格渲染（MuJoCo 画训练仓库的 MJCF；事件窗口间断处停 0.9 s）：'\n"
     "                    '<a href=\"fk_render_%s.webp\">fk_render_%s.webp</a></p>'\n"
     "                    '<img id=\"real\" src=\"fk_render_%s.gif\" alt=\"fk_render_%s.gif 不在同目录: 先跑 bb_fk_render.py --stem %s\">'\n"
     "                    % (args.real, args.real, args.real, args.real, args.real))\n"
     "        html = (HTML_HEAD + json.dumps(data, ensure_ascii=False, separators=(\",\", \":\")) + HTML_TAIL).replace(\"<!--REAL-->\", real)\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-real"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_fk_view.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
