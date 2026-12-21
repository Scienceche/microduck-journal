#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 回放页真实浏览器实拍发现的两处渲染缺陷。
为什么 (证据: fk_replay_page_side_end.png 实拍): (1) 底部“视角”一行 4 个按钮被挤成一字一行的竖排 —— #views 是 flex 容器,
      按钮没写 flex:0 0 auto, 被长标题 (meta) 压缩 (守则 §3 记过的“flex 挤压塌陷”同类事故);
      (2) 曲线图里“间断 86 s”标注与图例“红线: 当前帧”重叠, 靠右边缘的“间断 3 s”被裁掉。
改法: 按钮和“视角：”不收缩不换行, 标题可换行可收缩; 间断标注挪到曲线下方、靠右时画在线的左侧。
备份: bb_fk_view.py.bak-1221-css
用法: python decel_fall\patch_fk_view_1221e.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    ("#views{height:30px;margin-top:4px;display:flex;gap:8px;align-items:center}",
     "#views{min-height:30px;margin-top:4px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}\n"
     "#views > span:first-child{flex:0 0 auto;white-space:nowrap}"),
    ("#views button{height:26px;font-size:12px}",
     "#views button{height:26px;font-size:12px;flex:0 0 auto;white-space:nowrap;padding:0 10px}"),
    ("#meta{font-size:12px;color:#5a5f69}",
     "#meta{font-size:12px;color:#5a5f69;flex:1 1 420px;min-width:0}"),
    ("    g2.fillText(\"间断 \" + F[i].gap.toFixed(0) + \" s\", Math.min(x + 4, CW - 80), 30); g2.setLineDash([4,4]); } }",
     "    g2.fillText(\"间断 \" + F[i].gap.toFixed(0) + \" s\", x > CW - 110 ? x - 74 : x + 4, CH - 36); g2.setLineDash([4,4]); } }"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_fk_view.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_fk_view.py: 已经打过, 跳过")
        return 0
    bak = HERE / "bb_fk_view.py.bak-1221-css"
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
