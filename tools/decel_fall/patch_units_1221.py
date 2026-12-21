#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""补丁 (2026-12-21, 幂等): 角度单位统一成“度”。
事故: bb_fk_replay.py 把 roll/pitch/yaw 以弧度存进 fk_frames.npz (CSV 里才乘 DEG), 数组名又没带单位。
      bb_odom.py 拿到后 np.radians() 又转了一次: 12-15 那场鸭子的朝向是 3.1 rad (≈178°), 被当成 3.1°,
      机身前进方向算反 —— “指令前进 +0.3, 里程计前进 −0.1 m/s, 相关 −0.8” 就是这么来的 (其实是 +0.1, 相关为正)。
      我自己看表时也把 +3.1/−3.1 当成了“每帧跳 6.2° 的量化”, 写进了会话小结 —— 是弧度值过 ±π 换符号, 不是量化。
改法: npz 也存度 (与 CSV 一致), meta 里写明 angle_unit; 默认当作弧度的三个读取方 (回放页 / 真实网格渲染 / 渲染自检) 补 np.radians。
备份: <文件>.bak-1221-units
用法: python decel_fall\patch_units_1221.py"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NOTE = "# npz 与 CSV 统一存度 (2026-12-21 之前 npz 存弧度, 里程计把它又转了一次 → 朝向算反)"
PATCHES = {
    "bb_fk_replay.py": [
        ("  fk_frames.npz    逐帧数组: wall, h, roll/pitch/yaw, R, pos_bodies[T,16,3] (世界系, 地面 z=0), foot_low[T,2,3] (世界系),",
         "  fk_frames.npz    逐帧数组: wall, h, roll/pitch/yaw (单位: 度, 与 CSV 一致; 2026-12-21 23:59 之前生成的是弧度), R, pos_bodies[T,16,3] (世界系, 地面 z=0), foot_low[T,2,3] (世界系),"),
        ("DEG = 180.0 / np.pi\n", ""),
        ("        roll[i], pitch[i], yaw[i] = euler_zyx(r[\"R\"])\n",
         "        roll[i], pitch[i], yaw[i] = np.degrees(euler_zyx(r[\"R\"]))      " + NOTE + "\n"),
        ("\"%.3f\" % (roll[i] * DEG), \"%.3f\" % (pitch[i] * DEG), \"%.3f\" % (yaw[i] * DEG)",
         "\"%.3f\" % roll[i], \"%.3f\" % pitch[i], \"%.3f\" % yaw[i]"),
        ("        stance_check=txt, stand_z=STAND_Z,\n",
         "        stance_check=txt, stand_z=STAND_Z, angle_unit=\"deg\",\n"),
        ("            \"角度约定: pitch>0 = 头端朝下, roll>0 = 右侧朝下\",\n",
         "            \"角度约定: pitch>0 = 头端朝下, roll>0 = 右侧朝下; npz 与 CSV 里 roll/pitch/yaw 的单位都是度 (2026-12-21 23:59 之前生成的 npz 是弧度)\",\n"),
    ],
    "bb_fk_view.py": [
        ("    yaw = z[\"yaw\"][i0:i1]\n", "    yaw = np.radians(z[\"yaw\"][i0:i1])          # npz 存的是度\n"),
    ],
    "bb_fk_render.py": [
        ("    yaw = z[\"yaw\"][i0:i1].astype(np.float64)\n", "    yaw = np.radians(z[\"yaw\"][i0:i1].astype(np.float64))      # npz 存的是度\n"),
    ],
    "fk_probe4.py": [
        ("    yaw = z[\"yaw\"][i0:i1].astype(np.float64)\n", "    yaw = np.radians(z[\"yaw\"][i0:i1].astype(np.float64))      # npz 存的是度\n"),
    ],
    "fk_probe5.py": [
        ("    yaw = z[\"yaw\"][i0:i1].astype(np.float64)\n", "    yaw = np.radians(z[\"yaw\"][i0:i1].astype(np.float64))      # npz 存的是度\n"),
    ],
    "fk_render_check.py": [
        ("    ang = -float(z[\"yaw\"][i]) / 2\n", "    ang = -np.radians(float(z[\"yaw\"][i])) / 2      # npz 存的是度\n"),
    ],
    "bb_odom.py": [
        ("        _, _, yaw[i] = fkr.euler_zyx(r[\"R\"])\n",
         "        _, _, yaw[i] = np.degrees(fkr.euler_zyx(r[\"R\"]))      # 存度 (CSV 列名 yaw_deg); 下面的 yaw_un 再转回弧度\n"),
        ("    yaw_un = np.unwrap(np.radians(yaw))\n",
         "    yaw_un = np.unwrap(np.radians(yaw))          # yaw 是度 (2026-12-21 之前这里是弧度又转了一次: 朝向过 ±180° 的那场整个算反)\n"),
        ("                                                       gap_min=GAP_MIN, tick=TICK, prior_rate=PRIOR_RATE, flags=dict(FLAG_NAMES),\n",
         "                                                       gap_min=GAP_MIN, tick=TICK, prior_rate=PRIOR_RATE, flags=dict(FLAG_NAMES), yaw_unit=\"deg\",\n"),
    ],
    "odom_side_probe.py": [
        ("    idx = np.where(ok)[0][:: max(1, int(ok.sum()) / 4000)]\n", "    idx = np.where(ok)[0][:: max(1, int(ok.sum()) // 4000)]\n"),
    ],
}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for name, pairs in PATCHES.items():
        p = HERE / name
        if not p.exists():
            print("%s: 不存在, 跳过" % name)
            continue
        s = p.read_text(encoding="utf-8")
        if all(new in s for _, new in pairs):
            print("%s: 已经打过, 跳过" % name)
            continue
        bak = HERE / (name + ".bak-1221-units")
        if not bak.exists():
            shutil.copy2(p, bak)
            assert bak.exists(), "备份没写成: %s" % bak
        for old, new in pairs:
            n = s.count(old)
            assert n == 1, "%s: 待替换文本出现 %d 次 (应为 1): %r" % (name, n, old[:60])
            s = s.replace(old, new)
        p.write_text(s, encoding="utf-8")
        print("%s: 已替换 %d 处, 备份 %s" % (name, len(pairs), bak.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
