#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""给真机交接状态池补"出生高度" (2026-12-14, GPU 约 2 GB, N=120): 该姿态下最低的脚正好触地时, 躯干 (根) 离地多高。

为什么: 交接那一拍鸭子是站在支撑脚上的, 高度由那条腿的姿态决定 (迈步姿态比站立 HOME 蹲得更低)。
  set_handover_state 之前一律放在 0.11–0.12 m: 姿态蹲得低 → 脚离地 1–2 cm, 一出生就掉下来砸一下; 腿伸得直 → 脚插进地里被弹出来。
  这两种都是真机交接时没有的冲击。所以对池里每条姿态, 用仿真正运动学算出"最低的脚 = 地面"的根高度, 写进条目的 "z"。
校核: 同样的算法算 HOME 姿态, 应当落在现有站立出生高度 0.11–0.12 m 附近 (对不上说明 site 不在脚底, 按差值修正)。
只改 handover_states.json 里的 "z" 键 (改前备份); 可重复执行。
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

POOL = Path(r"E:\duck_work\handover_states.json")
RL = Path(r"E:\duck_work\microduck_rl")
for p in (r"E:\duck_work\bam", str(RL / "src"), str(RL / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)
import torch  # noqa: E402
import mjlab_microduck.tasks  # noqa: F401,E402
from mjlab.envs.manager_based_rl_env import ManagerBasedRlEnv  # noqa: E402
from mjlab_microduck.tasks import make_microduck_standup_env_cfg  # noqa: E402
from mjlab_microduck.tasks.backlash import make_backlash_variant  # noqa: E402
from mjlab_microduck.robot.microduck_constants import MICRODUCK_BACKLASH_ROBOT_CFG  # noqa: E402

Z0 = 0.30
STAND_Z = (0.11, 0.12)


def pct(x):
    q = torch.quantile(x.float().reshape(-1), torch.tensor([0.0, 0.05, 0.5, 0.95, 1.0], device=x.device)).tolist()
    return "min %.4f p5 %.4f p50 %.4f p95 %.4f max %.4f" % tuple(q)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    dev = "cuda:0"
    pool = json.loads(POOL.read_text(encoding="utf-8"))
    n = len(pool)
    cfg = make_backlash_variant(make_microduck_standup_env_cfg(), MICRODUCK_BACKLASH_ROBOT_CFG)
    cfg.scene.num_envs = n
    cfg.seed = 0
    env = ManagerBasedRlEnv(cfg=cfg, device=dev)
    robot = env.scene["robot"]
    servo_ids = [i for i, nm in enumerate(robot.joint_names) if not n0m(nm)]
    assert len(servo_ids) == 14, servo_ids
    cols = torch.tensor([7 + j for j in servo_ids], device=dev)
    snames = list(robot.site_names)
    foot_ids = [snames.index("left_foot"), snames.index("right_foot")]
    origins = env.scene.env_origins[:, 2]
    home = robot.data.default_joint_pos[0, servo_ids].to(torch.float32)

    def root_z_for(jt):
        """jt: (n, 14) 关节角 (servo 序)。把每个 env 放在 Z0 处做一次正运动学, 返回"最低的脚触地"的根高度。"""
        env.sim.data.qpos[:, 0:2] = 0.0
        env.sim.data.qpos[:, 2] = Z0 + origins
        env.sim.data.qpos[:, 3:7] = torch.tensor([1.0, 0.0, 0.0, 0.0], device=dev)
        env.sim.data.qpos[:, cols] = jt.to(torch.float32)
        env.sim.data.qvel[:] = 0.0
        env.sim.forward()
        env.scene.update(dt=env.physics_dt)
        feet = robot.data.site_pos_w[:, foot_ids, 2] - origins.unsqueeze(1)
        return Z0 - feet.min(1).values, feet

    z_home, feet_home = root_z_for(home.unsqueeze(0).expand(n, -1))
    print("HOME 姿态: 左 / 右脚 site 离地 %.4f / %.4f m → 触地根高 %s (现有站立出生高度 %.2f–%.2f)" % (
        feet_home[0, 0].item(), feet_home[0, 1].item(), z_home[0].item(), STAND_Z[0], STAND_Z[1]), flush=True)
    # site 若不在脚底, HOME 的触地根高会偏离现有出生高度; 以现有出生高度的中点为准做修正 (脚底 = site 下方 fix 米)
    fix = 0.5 * (STAND_Z[0] + STAND_Z[1]) - z_home[0].item()
    print("修正量 (HOME 触地根高 → 现有出生高度中点): %+.4f m" % fix, flush=True)
    assert abs(fix) < 0.02, "HOME 姿态的触地根高与现有站立出生高度差太多 (%+.3f m), 脚 site 或关节序不对" % fix
    jt = torch.tensor([e["joints"] for e in pool], device=dev)
    z, feet = root_z_for(jt)
    print("池里 120 条姿态的触地根高: %s" % pct(z + fix), flush=True)
    print("触地时另一只脚离地: %s" % pct((feet.max(1).values - feet.min(1).values)), flush=True)
    fell = torch.tensor([e["fell"] for e in pool], device=dev)
    print("  摔的条目根高 %s; 没摔的 %s" % (pct(z[fell] + fix), pct(z[~fell] + fix)), flush=True)
    bak = POOL.with_name(POOL.name + ".bak-z-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(POOL, bak)
    for i, e in enumerate(pool):
        e["z"] = round(float(z[i].item() + fix), 4)
    POOL.write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8")
    back = json.loads(POOL.read_text(encoding="utf-8"))
    assert len(back) == n and all("z" in e for e in back)
    assert all(abs(back[i]["z"] - round(float(z[i].item() + fix), 4)) < 1e-9 for i in range(n))
    print("已写回 %d 条的 z (备份 %s), 回读校验通过" % (n, bak.name), flush=True)


def n0m(nm):
    return str(nm).startswith("passive_")


if __name__ == "__main__":
    main()
