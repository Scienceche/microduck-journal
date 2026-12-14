#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针(2026-12-14): 电池整改(11-22: 2S软包→NP-F550 108g, 整机 828g)是否落到了仿真上。

用户问"电池重量变了, 更新到仿真上了吗"。三个数在打架, 不猜, 实测:
  ① XML 静态称重(mujoco 直接加载求和, 与打包脚本同法)
  ② 训练任务实际构建的模型称重 —— 策略真正感受到的是这个:
     走路线 Mjlab-VelStand-Rough-Backlash-MicroDuck(当前 run17a 的任务)
     起身线 Mjlab-StandUp-Flat-Backlash-MicroDuck(run16)
     取 sim.mj_model(带名字的 CPU 版) 逐 body 列质量, 并算 HOME 姿态整机重心。
不修改任何文件。真机基准: 整机 828g, 电池 NP-F550 108g。
"""
import sys
from pathlib import Path

RL = Path(r"E:\duck_work\microduck_rl")
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, str(RL / "src"))

import mujoco  # noqa: E402
import numpy as np  # noqa: E402
import mjlab_microduck.tasks  # noqa: E402,F401  注册任务
from mjlab.envs import ManagerBasedRlEnv  # noqa: E402
from mjlab.tasks.registry import load_env_cfg  # noqa: E402

XML_DIR = RL / "src" / "mjlab_microduck" / "robot" / "microduck"
REAL_TOTAL, REAL_BATT = 828.0, 108.0  # g, 真机基准

print("=" * 78)
print("① XML 静态称重(mujoco 直接加载)")
for p in sorted(XML_DIR.glob("robot_*.xml")):
    mj = mujoco.MjModel.from_xml_path(str(p))
    tot = float(mj.body_mass.sum()) * 1000
    tr = float(mj.body_mass[mujoco.mj_name2id(mj, mujoco.mjtObj.mjOBJ_BODY, "trunk_base")]) * 1000
    print("  %-42s 总 %6.1fg %s  trunk_base %5.1fg"
          % (p.name, tot, "✓828" if abs(tot - REAL_TOTAL) < 2 else "✗非828", tr))

print("=" * 78)
print("② 训练任务实际构建的模型(CPU, 1 env)")
for task in ("Mjlab-VelStand-Rough-Backlash-MicroDuck", "Mjlab-StandUp-Flat-Backlash-MicroDuck"):
    cfg = load_env_cfg(task, play=True)
    cfg.scene.num_envs = 1
    cfg.seed = 0
    env = ManagerBasedRlEnv(cfg=cfg, device="cpu")
    env.reset()
    mjm, mjd = env.sim.mj_model, env.sim.mj_data
    names = [mujoco.mj_id2name(mjm, mujoco.mjtObj.mjOBJ_BODY, i) for i in range(mjm.nbody)]
    mass = np.array(mjm.body_mass)
    tot = float(mass[1:].sum()) * 1000
    print("  任务 %s" % task)
    print("    整机总质量: %.1fg  (真机 %gg, 偏差 %+.0fg)  %s"
          % (tot, REAL_TOTAL, tot - REAL_TOTAL, "✓" if abs(tot - REAL_TOTAL) < 2 else "✗ 与真机不符"))
    order = [i for i in np.argsort(-mass) if mass[i] > 0][:6]
    print("    最重的 6 个 body: " + ", ".join("%s %.1fg" % (names[i], mass[i] * 1000) for i in order))
    hit = [(names[i], mass[i] * 1000) for i in range(mjm.nbody) if names[i] and "batter" in names[i].lower()]
    print("    电池 body: %s  (真机 NP-F550 %gg)" % ([(n, round(m, 1)) for n, m in hit] or "无独立电池 body", REAL_BATT))
    # 逐 body 全量列出(不依赖姿态, 最稳)。注意编译后 body 名带 "robot/" 前缀——
    # 首版探针按 "trunk_base" 查 id 落空返回 -1, 算出的重心是垃圾数, 已废弃重心段。
    print("    逐 body: " + ", ".join("%s %.1f" % (names[i], mass[i] * 1000)
                                     for i in range(1, mjm.nbody) if mass[i] > 0))
    head = sum(mass[i] for i in range(mjm.nbody) if names[i] and any(
        k in names[i].lower() for k in ("neck", "head", "jaw", "yaw_roll", "beak", "mouth")))
    print("    颈头段(名含 neck/head/jaw/yaw_roll/beak/mouth)合计: %.1fg = 整机 %.0f%%"
          % (head * 1000, head / mass[1:].sum() * 100))
print("探针结束(未修改任何文件)")
