#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): bb_odom.py 第二版 → 第三版。
改了什么 / 为什么 (证据都在 12-15 01:11:08 那段, odom_feet.py 的逐帧表):
  (1) “脚上的点”从“脚底低点加权重心”换成踝关节中心 (刚体上的点)。第二版的参考点随脚的俯仰在脚底面上滑动:
      脚俯仰 1°, 重心就挪约 8 mm, 可脚是踩住不动的 —— 假位移。实测同一帧合并增量 −20 mm, 两只脚按踝各算只有 −1.7 / +9.4 mm。
      单元 (patch_units_1221.py) 修好之后, 这成了里程计里最大的一项噪声。
  (2) npz 多存 stepf: 每只脚各自算出的增量, 诊断脚本不用再自己近似一遍。
  (3) 行走段诊断里“策略停发” (<0.2°/帧, 实测 0.0–0.1%, 腿明明没动也报不出来) 换成“双脚都在地面 5 mm 内的帧”。
备份: bb_odom.py.bak-1221-rigid (基于已打过 units 补丁的版本)
用法: python decel_fall\patch_odom_1221b.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [
    # 文档
    ("""  • 接触点取“脚底低点加权重心”: 脚底凸包顶点按离最低点的高度做指数权重 (TAU = 1.5 mm) 求重心。
    平放时四角权重相近 → 重心在脚底中部; 绕脚尖翻时脚尖两角权重压倒性 → 重心在脚尖; 过渡是连续的。
    (第一版用“最低顶点”: 脚一翻转最低顶点在四个角之间跳, 一跳半个脚长 —— 行走段里 ±1.5 m/s 的离群点全是它。)
""",
     """  • “脚上的点”取踝关节中心 (跟脚刚性连接的点), 不取脚底面上的点 (第三版, 2026-12-21):
      第一版取“最低顶点”: 脚一翻转最低顶点在四个角之间跳, 一跳半个脚长 —— 行走段里 ±1.5 m/s 的离群点全是它;
      第二版取“脚底低点加权重心”: 参考点随脚的俯仰在脚底面上滑动 —— 脚只要俯仰 1°, 重心就挪约 8 mm,
        可脚是踩住不动的, 这 8 mm 是假的 (实测同一帧合并增量 −20 mm, 两只脚按踝各算只有 −1.7 / +9.4 mm)。
      踝是刚体上的点: 脚平放踩住时它在世界里不动。绕脚尖 / 脚跟翻转时踝沿弧线动, 水平误差 = 臂长 × (1 − cos φ):
      脚尖离踝 34 mm、脚跟 20 mm → 翻 20° 误差 2 mm, 翻 40° 误差 8 mm, 比重心法小一个量级。
  • 前进量是**下界**: 支撑脚若向后打滑 (踩不住), 鸭子实际走得比里程计远; 只有支撑脚被带着向前滑 (被推 / 下坡) 才会高估。
"""),
    # 常量
    ("TOUCH = 0.001          # m: 脚最低点离全机最低点不超过它算触地\nTAU = 0.0015           # m: 脚底低点权重的高度尺度\n",
     "TOUCH = 0.001          # m: 脚最低点离全机最低点不超过它算触地\nGROUND = 0.005         # m: 两只脚最低点都在这个高度以内算“双脚着地” (行走段诊断用)\n"),
    # integrate
    ('    """逐帧位移积分。c[T,2,3] 接触点 (trunk 在原点、世界轴), zrel[T,2] 脚最低点离地高度, h[T] 躯干高度, body_low[T] 全机最低点不在脚上。"""',
     '    """逐帧位移积分。c[T,2,3] 脚上的刚性点 (踝中心; trunk 在原点、世界轴), zrel[T,2] 脚最低点离地高度, h[T] 躯干高度, body_low[T] 全机最低点不在脚上。\n    返回 …, stepf[T,2,2] 每只脚各自算的增量 (不可用的帧为 0, 能不能用看 ok)。"""'),
    ("    step = np.zeros((T, 2))\n    flag = np.zeros(T, dtype=np.int64)\n",
     "    step = np.zeros((T, 2))\n    stepf = np.zeros((T, 2, 2))\n    flag = np.zeros(T, dtype=np.int64)\n"),
    ("        step[k] = -d.mean(axis=0)\n", "        step[k] = -d.mean(axis=0)\n        stepf[k, com] = -d\n"),
    ("    return touch, ok, step, xy, flag, ncom, incons\n", "    return touch, ok, step, xy, flag, ncom, incons, stepf\n"),
    ("    touch, okf, step, xy, flag, ncom, incons = integrate(c_, zrel, h, body_low)\n",
     "    touch, okf, step, xy, flag, ncom, incons, stepf = integrate(c_, zrel, h, body_low)\n"),
    # FK 循环
    ("""            zmin = float(v[:, 2].min())
            zrel[i, j] = zmin - r["low"][2]
            w = np.exp(-(v[:, 2] - zmin) / TAU)
            c_[i, j] = (v * w[:, None]).sum(axis=0) / w.sum()
""",
     """            zrel[i, j] = float(v[:, 2].min()) - r["low"][2]            # 这只脚最低点离地高度, 只用来判触地
        for j, bid in enumerate(ankle_bid):
            c_[i, j] = r["xpos"][bid]                                     # 踝关节中心 (刚体上的点), 世界轴、trunk 在原点
"""),
    ("    foot_body = {sk.cbody[sk.cg.index(g)] for g in sk.foot_g}\n",
     "    foot_body = {sk.cbody[sk.cg.index(g)] for g in sk.foot_g}\n"
     "    ankle_bid = [sk.cbody[sk.cg.index(g)] for g in sk.foot_g]         # 脚所在的 body = 踝 ( ankle_left / ankle_right )\n"
     "    assert all(sk.body_names[b] == n for b, n in zip(ankle_bid, fkr.FOOT_BODIES)), \"脚所在 body 不是踝: %s\" % [sk.body_names[b] for b in ankle_bid]\n"),
    # 汇总文字
    ('    lines.append("口径: 估计不是真值, 会漂; 路程不受航向漂移影响, 位移向量受; 漂移等级与不确定半径为先验规则, 待 ArUco 动捕校准。")\n',
     '    lines.append("口径: 估计不是真值, 会漂; 路程不受航向漂移影响, 位移向量受; 漂移等级与不确定半径为先验规则, 待 ArUco 动捕校准。")\n'
     '    lines.append("      前进量是下界: 支撑脚若向后打滑 (踩不住), 鸭子实际走得比里程计远; 只有支撑脚被带着向前滑 (被推 / 下坡) 才会高估。")\n'),
    ('    lines.append("阈值: 触地 %.1f mm (连续 3 帧), 低点权重尺度 %.1f mm, 打滑 %.0f mm/帧, 高度跳变 %.0f mm/帧, 分段间隔 %.1f s, 先验漂移 %.0f%% 路程" % (\n'
     '        1000 * TOUCH, 1000 * TAU, 1000 * SLIP_EPS, 1000 * TERR_EPS, GAP_MIN, 100 * PRIOR_RATE))\n',
     '    lines.append("阈值: 触地 %.1f mm (连续 3 帧), 打滑 %.0f mm/帧, 高度跳变 %.0f mm/帧, 分段间隔 %.1f s, 先验漂移 %.0f%% 路程; 脚上的点 = 踝中心 (刚体点)" % (\n'
     '        1000 * TOUCH, 1000 * SLIP_EPS, 1000 * TERR_EPS, GAP_MIN, 100 * PRIOR_RATE))\n'),
    ("        lines.append(\"      在迈步 (有脚离地 >5 mm) 的帧 %4.1f%%   膝跟不上 (目标-实际 >10°) 的帧 %4.1f%%   策略停发 (关节目标不变) 的帧 %4.1f%%   最低电压 %.2f V\" % (\n"
     "            100 * float(swing.mean()), 100 * float(stepping.mean()), 100 * float(((flag[k] & F_FROZEN) != 0).mean()), float(np.nanmin(vmin[k]))))\n",
     "        bothdown = (zrel[k] <= GROUND).all(axis=1)                    # 两只脚最低点都在 5 mm 内: 双脚着地 / 拖步\n"
     "        lines.append(\"      在迈步 (有脚离地 >5 mm) 的帧 %4.1f%%   双脚都在地面 5 mm 内的帧 %4.1f%%   膝跟不上 (目标-实际 >10°) 的帧 %4.1f%%   最低电压 %.2f V\" % (\n"
     "            100 * float(swing.mean()), 100 * float(bothdown.mean()), 100 * float(stepping.mean()), float(np.nanmin(vmin[k]))))\n"),
    # npz
    ("                        step=step, fwd=fwd, lat=lat, flag=flag, ncom=ncom, incons=incons, touch=touch, okf=okf, zrel=zrel, body_low=body_low,\n",
     "                        step=step, stepf=stepf, fwd=fwd, lat=lat, flag=flag, ncom=ncom, incons=incons, touch=touch, okf=okf, zrel=zrel, body_low=body_low,\n"),
    ("meta=np.array(json.dumps(dict(model=str(sk.path), sha=sk.sha, touch=TOUCH, tau=TAU, slip_eps=SLIP_EPS, terr_eps=TERR_EPS,\n",
     "meta=np.array(json.dumps(dict(model=str(sk.path), sha=sk.sha, touch=TOUCH, slip_eps=SLIP_EPS, terr_eps=TERR_EPS,\n"),
    # 图
    ("    cat = np.full(len(k), 4, dtype=np.int8)                      # 0 双脚 1 单脚 2 打滑 3 插值 4 无支撑 / 触身 5 停发\n",
     "    cat = np.full(len(k), 4, dtype=np.int8)                      # 0 双脚 1 单脚 2 打滑 3 插值 4 无支撑 / 触身\n"),
    ("    cat[((flag[k] & F_FROZEN) != 0) & (ncom[k] > 0)] = 5\n", ""),
    ("    cmap = ListedColormap([\"#08306b\", \"#6baed6\", \"#d62728\", \"#ff9896\", \"#bbbbbb\", \"#41ab5d\"])\n",
     "    cmap = ListedColormap([\"#08306b\", \"#6baed6\", \"#d62728\", \"#ff9896\", \"#bbbbbb\"])\n"),
    ("    ax2.imshow(cat[None, :], aspect = \"auto\", cmap = cmap, vmin = 0, vmax = 5, interpolation = \"nearest\",\n",
     "    ax2.imshow(cat[None, :], aspect = \"auto\", cmap = cmap, vmin = 0, vmax = 4, interpolation = \"nearest\",\n"),
    ("    ax2.set_title(\"支撑时间线: 深蓝 双脚可算, 浅蓝 单脚, 红 打滑, 粉 插值, 灰 无支撑/触身, 绿 策略停发\", fontsize = 8.5)\n",
     "    ax2.set_title(\"支撑时间线: 深蓝 双脚可算, 浅蓝 单脚, 红 打滑, 粉 插值, 灰 无支撑/触身\", fontsize = 8.5)\n"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = HERE / "bb_odom.py"
    s = p.read_text(encoding="utf-8")
    if all(new in s for _, new in PAIRS):
        print("bb_odom.py: 已经打过, 跳过")
        return 0
    assert "np.degrees(fkr.euler_zyx" in s, "先打 patch_units_1221.py (角度单位)"
    bak = HERE / "bb_odom.py.bak-1221-rigid"
    if not bak.exists():
        shutil.copy2(p, bak)
        assert bak.exists(), "备份没写成"
    for old, new in PAIRS:
        n = s.count(old)
        assert n == 1, "待替换文本出现 %d 次 (应为 1): %r" % (n, old[:70])
        s = s.replace(old, new)
    assert "TAU" not in s, "还有 TAU 没清干净"
    p.write_text(s, encoding="utf-8")
    print("bb_odom.py: 已替换 %d 处, 备份 %s" % (len(PAIRS), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
