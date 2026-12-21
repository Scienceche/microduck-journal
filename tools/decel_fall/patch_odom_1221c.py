#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): bb_odom.py integrate() —— 时间断开两侧的帧不相减; 打滑帧 / 超限帧改成插值。
证据 (odom_outlier.py, 12-20 第三版):
  • 00:23:20.417 前后两帧 wall 差 192 s, 仍被当成相邻帧相减, 凭空多出一步 74.5 mm; 00:44:31.516 隔了 93.5 s, 两脚各算 +85.6 / +117.4 mm
    (两脚差 200 mm 就是它)。分段函数 segments() 认得这个断口, 但位移已经加进轨迹里了。
  • 00:19:34.282 一帧 61.5 mm (策略 stand, 帧间隔 1 ms): 被搬动 / 起跳之类, 不是踩住不放时的位移。
  • 打滑帧 (两脚差 > 8 mm/帧) 原来照样取两脚平均记进轨迹 —— 两个结果互相矛盾时平均值没有意义。
备份: bb_odom.py.bak-1221-gaps
用法: python decel_fall\patch_odom_1221c.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW_INTEGRATE = '''def integrate(c, zrel, h, body_low, t_reg):
    """逐帧位移积分。c[T,2,3] 脚上的刚性点 (踝中心; trunk 在原点、世界轴), zrel[T,2] 脚最低点离地高度, h[T] 躯干高度,
    body_low[T] 全机最低点不在脚上, t_reg[T] 规整时间 (间隔超过 GAP_MIN 的两帧不相减)。
    返回 …, stepf[T,2,2] 每只脚各自算的增量 (不可用的帧为 0, 能不能用看 ok)。"""
    T = len(h)
    touch = zrel <= TOUCH
    ok = np.zeros((T, 2), dtype=bool)            # 这一帧可以拿这只脚算“上一帧→这一帧”的位移: 连续三帧触地
    for k in range(2, T):
        ok[k] = touch[k - 2] & touch[k - 1] & touch[k]
    step = np.zeros((T, 2))
    stepf = np.zeros((T, 2, 2))
    flag = np.zeros(T, dtype=np.int64)
    ncom = np.zeros(T, dtype=np.int64)
    incons = np.full(T, np.nan)
    good = np.zeros(T, dtype=bool)               # 这一帧的增量可信: 有可用支撑, 且不是打滑 / 超限 (插值只从这些帧取值)
    newseg = np.zeros(T, dtype=bool)
    newseg[0] = True
    newseg[1:] = np.diff(t_reg) > GAP_MIN
    for k in range(T):
        if not np.isfinite(h[k]):
            flag[k] |= F_NOIMU
            continue
        if body_low[k]:
            flag[k] |= F_BODY
        if touch[k].sum() == 0 and not body_low[k]:
            flag[k] |= F_NONE
        if newseg[k] or not np.isfinite(h[k - 1]) or np.any(~np.isfinite(c[k])) or np.any(~np.isfinite(c[k - 1])):
            flag[k] |= F_NEWSEG | F_SWITCH
            continue
        com = np.where(ok[k])[0]
        if len(com) == 0:
            flag[k] |= F_SWITCH
            continue
        ncom[k] = len(com)
        flag[k] |= F_SUP2 if len(com) == 2 else F_SUP1
        d = c[k, com, :2] - c[k - 1, com, :2]
        stepf[k, com] = -d
        if len(com) == 2:
            e = float(np.linalg.norm(d[0] - d[1]))
            incons[k] = e
            if e > SLIP_EPS:
                flag[k] |= F_SLIP
        step[k] = -d.mean(axis=0)
        if abs(h[k] - h[k - 1]) > TERR_EPS:
            flag[k] |= F_TERR
        if np.linalg.norm(step[k]) > MAX_STEP:   # 一帧里躯干相对踩住的脚挪不了这么远: 被搬动 / 起跳 / 缺帧
            flag[k] |= F_SWITCH | F_TERR
        good[k] = (flag[k] & (F_SLIP | F_SWITCH)) == 0
    # 换脚 / 腾空 / 打滑 / 超限帧: 用同一段内前后最近的可信增量 (各找 5 帧, 不跨时间断口) 插值
    for k in np.where((flag & F_SWITCH) != 0)[0]:
        if flag[k] & F_NEWSEG:
            continue
        a = next((j for j in range(k - 1, max(-1, k - 6), -1) if good[j]), None)
        b = next((j for j in range(k + 1, min(T, k + 6)) if good[j]), None)
        if a is not None and b is not None:
            step[k] = 0.5 * (step[a] + step[b])
            flag[k] |= F_INTERP
    xy = np.cumsum(step, axis=0)
    return touch, ok, step, xy, flag, ncom, incons, stepf, good


'''
PAIRS = [
    ("TERR_EPS = 0.015       # m/帧: 有可用支撑脚时躯干高度一帧跳过它, 记“地面不平 / 判定异常”\n",
     "TERR_EPS = 0.015       # m/帧: 有可用支撑脚时躯干高度一帧跳过它, 记“地面不平 / 判定异常”\n"
     "MAX_STEP = 0.030       # m/帧: 躯干相对踩住的脚一帧挪过它 (= 1.5 m/s) 不当真: 被搬动 / 起跳 / 缺帧, 改用插值\n"),
    ("    touch, okf, step, xy, flag, ncom, incons, stepf = integrate(c_, zrel, h, body_low)\n",
     "    touch, okf, step, xy, flag, ncom, incons, stepf, good = integrate(c_, zrel, h, body_low, t_reg)\n"),
    ("                        step=step, stepf=stepf, fwd=fwd, lat=lat, flag=flag, ncom=ncom, incons=incons, touch=touch, okf=okf, zrel=zrel, body_low=body_low,\n",
     "                        step=step, stepf=stepf, fwd=fwd, lat=lat, flag=flag, ncom=ncom, incons=incons, touch=touch, okf=okf, good=good, zrel=zrel, body_low=body_low,\n"),
    ('    lines.append("      前进量是下界: 支撑脚若向后打滑 (踩不住), 鸭子实际走得比里程计远; 只有支撑脚被带着向前滑 (被推 / 下坡) 才会高估。")\n',
     '    lines.append("      前进量是下界: 支撑脚若向后打滑 (踩不住), 鸭子实际走得比里程计远; 只有支撑脚被带着向前滑 (被推 / 下坡) 才会高估。")\n'
     '    lines.append("      时间断开 (帧间隔 >%.1f s) 两侧不相减; 打滑帧 / 单帧超 %.0f mm 的帧不取值, 用同段前后可信帧插值 (INTERP 标记)。" % (GAP_MIN, 1000 * MAX_STEP))\n'),
    # 文档里对应的一条
    ("  • 没有可用支撑脚的帧 (腾空、换脚没有双脚支撑期) 位移未知: 用前后最近两个有效增量插值, 打 SWITCH 标记。\n",
     "  • 没有可用支撑脚的帧 (腾空、换脚没有双脚支撑期)、两脚结果矛盾 >8 mm/帧 的打滑帧、单帧 >30 mm 的超限帧 (被搬动 / 起跳):\n"
     "    位移不取值, 用同一段内前后最近两个可信增量插值, 打 SWITCH / SLIP / INTERP 标记。时间断开 (>0.5 s) 两侧的帧不相减 (NEWSEG)。\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_odom.py"
    s = p.read_text(encoding="utf-8")
    if "def integrate(c, zrel, h, body_low, t_reg):" in s and all(new in s for _, new in PAIRS):
        print("bb_odom.py: 已经打过, 跳过")
        return 0
    assert "stepf[k, com] = -d\n" in s, "先打 patch_odom_1221b.py (刚性点)"
    bak = HERE / "bb_odom.py.bak-1221-gaps"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    i0 = s.index("def integrate(c, zrel, h, body_low):")
    i1 = s.index("def segments(t_reg, flag):")
    assert 0 < i0 < i1 and s.count("def integrate(") == 1 and s.count("def segments(") == 1
    s = s[:i0] + NEW_INTEGRATE + s[i1:]
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")
    print("bb_odom.py: integrate() 整体替换 + %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
