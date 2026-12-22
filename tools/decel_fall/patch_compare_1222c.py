#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-22, 幂等): mocap_compare.py 的平滑从“窗口平均”换成“窗口内局部直线拟合” (smooth_lin)。
为什么: 丢帧边缘的窗口只有一边有样本。对匀速运动的轨迹, 单边平均会整体滞后 / 超前“半个窗口 × 速度”
      (自测: 0.2 m/s、窗口 0.3 s → 偏 12–15 mm), 插过丢帧段就成了假的减速 + 加速 (速度曲线 0.18 → 0.26, 真值 0.20)。
      直线拟合在单边窗口下对匀速趋势无偏。
备份: mocap_compare.py.bak-1222-smooth
用法: python decel_fall\patch_compare_1222c.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "mocap_compare.py"

OLD_FN = '''def moving_mean(t, x, win):
    """按时间窗口做滑动平均 (样本不等间隔也行)。win <= 0 原样返回。"""
    if win <= 0 or len(t) < 3:
        return x.copy()
    out = np.empty_like(x)
    j0 = 0
    j1 = 0
    for i in range(len(t)):
        while t[i] - t[j0] > win / 2:
            j0 += 1
        while j1 + 1 < len(t) and t[j1 + 1] - t[i] <= win / 2:
            j1 += 1
        out[i] = x[j0:j1 + 1].mean(axis=0)          # 只对时间平均 (漏了 axis=0 会把 x、y 也平均成一个数 —— 自测第一轮查出来的)
    return out
'''

NEW_FN = '''def smooth_lin(t, x, win):
    """按时间窗口做局部直线拟合, 取拟合值在 t[i] 处的值 (样本不等间隔、窗口偏在一边都行)。win <= 0 原样返回。
    为什么不是窗口平均: 丢帧边缘的窗口只有一边有样本, 对匀速运动的轨迹单边平均会整体滞后 / 超前“半个窗口 × 速度”
    (自测: 0.2 m/s、窗口 0.3 s → 偏 12–15 mm), 插过丢帧段就成了假的减速 + 加速。窗口里不足 3 个样本就原样返回。"""
    if win <= 0 or len(t) < 3:
        return x.copy()
    out = np.array(x, dtype=np.float64, copy=True)
    j0 = j1 = 0
    for i in range(len(t)):
        while t[i] - t[j0] > win / 2:
            j0 += 1
        while j1 + 1 < len(t) and t[j1 + 1] - t[i] <= win / 2:
            j1 += 1
        tw = t[j0:j1 + 1]
        if len(tw) < 3:
            continue
        tc = tw - tw.mean()
        den = float(tc @ tc)
        if den <= 0.0:
            continue
        xs = x[j0:j1 + 1].astype(np.float64)
        b = (tc @ (xs - xs.mean(axis=0))) / den              # 斜率 (每个通道一个)
        out[i] = xs.mean(axis=0) - b * (tw.mean() - t[i])     # 窗口平均时刻的拟合值, 按斜率推回到 t[i]
    return out
'''


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    s = TARGET.read_text(encoding="utf-8")
    b = TARGET.with_name(TARGET.name + ".bak-1222-smooth")
    if "def smooth_lin(" in s:
        print("mocap_compare.py: 已经打过, 跳过")
        return 0
    assert s.count(OLD_FN) == 1, "旧的 moving_mean 函数体找不到 (被改过?)"
    assert s.count("moving_mean(") == 5, "moving_mean 的引用数不是 5: %d" % s.count("moving_mean(")
    if not b.exists():
        shutil.copy2(TARGET, b)
        assert b.exists(), "备份没写成"
    s = s.replace(OLD_FN, NEW_FN).replace("moving_mean(", "smooth_lin(")
    TARGET.write_text(s, encoding="utf-8")
    print("mocap_compare.py: 平滑函数换成 smooth_lin (4 处调用一并改名); 备份:", b.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
