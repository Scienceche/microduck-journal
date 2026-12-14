#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""走线模型补 828g 质量(2026-12-14, 用户批准"改模型重训")。

背景: 11-22 电池整改(2S软包→NP-F550 108g, 整机 828g)的补丁 patch_battery_mass.py
只打了 robot_allcollisions.xml 与 robot_groundcontact_backlash.xml(起身线);
走路线(VelStand, 在役 walk 槽)用的 robot_allcollisions_backlash.xml 漏改,
实测仍是官方 737.2g / trunk_base 199.2g(probe_mass.py)。

做法: 不自己算——把起身线已验证的 trunk_base inertial 行**逐字节照抄**过来
(两份已改文件里该行完全相同: 质量 0.199224→0.29, 惯量×0.29/0.199224=1.4557,
重心位置同步挪到电池安装处)。只动这一行, 换行风格原样保留。
守则: 幂等拒绝 → 锚点唯一断言 → 备份 → 落盘 → 读回复核(行级 diff=1 行)
      → mujoco 实际加载称重(整机 828.0±0.5g, trunk 290.0)。
用法: microduck_rl/.venv/Scripts/python.exe patch_walk_xml_828g.py
"""
import re
import shutil
import time
from pathlib import Path

XML_DIR = Path(r"E:\duck_work\microduck_rl\src\mjlab_microduck\robot\microduck")
SRC = XML_DIR / "robot_allcollisions_backlash.xml"       # 走线, 待改
REF = XML_DIR / "robot_groundcontact_backlash.xml"       # 起身线, 已改(样板)

raw = SRC.read_bytes().decode("utf-8")
ref = REF.read_bytes().decode("utf-8")

TRUNK_RE = re.compile(r'(<body name="trunk_base"[^>]*>.*?<inertial )([^>]*)(/>)', re.S)


def trunk_line(text, name):
    ms = list(TRUNK_RE.finditer(text))
    assert len(ms) == 1, "%s: trunk_base inertial 锚点数=%d, 应为 1" % (name, len(ms))
    return ms[0]


ref_m = trunk_line(ref, REF.name)
REF_INERTIAL = ref_m.group(2)
assert 'mass="0.29"' in REF_INERTIAL, "样板文件不是 828g 版: " + REF_INERTIAL

src_m = trunk_line(raw, SRC.name)
OLD_INERTIAL = src_m.group(2)
assert OLD_INERTIAL != REF_INERTIAL, "已是 828g 版, 拒绝重复打"
assert 'mass="0.199224"' in OLD_INERTIAL, "走线 trunk_base 质量不是预期的官方值: " + OLD_INERTIAL

# 这一行在整份文件里必须只出现一次(防止别的 body 恰好同数值被误伤)
assert raw.count("<inertial " + OLD_INERTIAL + "/>") == 1, "旧 inertial 行不唯一"

new = raw[: src_m.start(2)] + REF_INERTIAL + raw[src_m.end(2) :]

# 行级校验: 必须恰好 1 行不同
ol, nl = raw.split("\n"), new.split("\n")
assert len(ol) == len(nl), "行数变了"
diff_idx = [i for i, (a, b) in enumerate(zip(ol, nl)) if a != b]
assert len(diff_idx) == 1, "改动行数=%d, 应为 1" % len(diff_idx)

ts = time.strftime("%Y%m%d-%H%M%S")
bak = str(SRC) + ".bak-828g-" + ts
shutil.copy2(SRC, bak)
SRC.write_bytes(new.encode("utf-8"))

# ── 读回复核(不信内存里的字符串) ──────────────────────────────────────────
back = SRC.read_bytes().decode("utf-8")
bm = trunk_line(back, SRC.name)
assert bm.group(2) == REF_INERTIAL, "落盘后 trunk inertial 与样板不一致"
assert back.count("<inertial " + OLD_INERTIAL + "/>") == 0
print("备份:", bak)
print("改动: 第 %d 行(1-based)" % (diff_idx[0] + 1))
print("  旧:", OLD_INERTIAL.strip())
print("  新:", REF_INERTIAL.strip())

# ── mujoco 实际加载称重 ───────────────────────────────────────────────────
import mujoco  # noqa: E402

mj = mujoco.MjModel.from_xml_path(str(SRC))
tot = float(mj.body_mass.sum()) * 1000
tr = float(mj.body_mass[mujoco.mj_name2id(mj, mujoco.mjtObj.mjOBJ_BODY, "trunk_base")]) * 1000
assert abs(tot - 828.0) < 0.5, "整机质量 %.1fg, 不是 828g" % tot
assert abs(tr - 290.0) < 0.1, "trunk_base %.1fg, 不是 290g" % tr
print("OK 走线模型: 整机 %.1fg, trunk_base %.1fg, njnt=%d nbody=%d" % (tot, tr, mj.njnt, mj.nbody))
