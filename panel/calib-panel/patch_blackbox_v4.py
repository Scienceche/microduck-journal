#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁: 黑匣子 v4 —— 环路诊断全量观测 (2026-12-14)。

为什么: 松杆自激振荡的真身数据一个都没记下来。robot.state 帧里本来就有关节速度/电流/陀螺/有效指令/
  控制环统计, 黑匣子只存了 q/tg 的前 14 个(右踝被截), 速度等全丢。策略在真机上到底"看到"什么无从对质。
改动(全部是**新增键**, 老键一个不动, 旧分析脚本按 .get 取键不受影响):
  帧内: q15/tg15(全 15 关节), d = {v 关节速度, cur 电流mA, gyro, quat, cmd 请求指令, eff 有效指令, loop 控制环统计}
  启动: robot.busStatus 里的动作缩放/滤波/电压自适应设置写 runtime_cfg.json + 心跳日志(以前从没记过)
  上游没发布的字段记 None, 不补零(空 ≠ 静止)。
⚠️ 速度/电流是否发布取决于鸭子 robotd.toml 的 [control] publish_velocity_and_load —— 打完补丁看第一帧。
用法: python patch_blackbox_v4.py <duck_blackbox.py 路径>    (在鸭子上跑; 鸭子离线时先在副本上验证)
守则: 落盘 .py 执行; 每处锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

HELPERS = '''def loop_diag(f):
    """(v4, 2026-12-14) 环路诊断全量观测: 关节速度/电流/陀螺/指令/控制环统计。
    键名原样取自 robot.state 顶帧; 上游没发布(旧版本, 或 robotd.toml 关了
    publish_velocity_and_load)时为 None —— 空不等于静止, 不补零。"""
    imu = f.get("imu") or {}
    mv = f.get("move") or {}
    lp = f.get("loop") or {}

    def fl(a, n):
        if not isinstance(a, (list, tuple)):
            return None
        return [round(float(x), 5) for x in a if isinstance(x, (int, float))][:n] or None

    return {
        "v": fl(f.get("velocities"), 15),
        "cur": fl(f.get("currents_ma"), 15),
        "gyro": fl(imu.get("gyro"), 3),
        "quat": fl(imu.get("quat"), 4),
        "cmd": fl(mv.get("requested"), 3),
        "eff": fl(mv.get("applied"), 3),
        "loop": {k: lp.get(k) for k in ("hz", "missed", "inferred", "saturated",
                                        "diff_norm_mean", "elapsed_ms_max") if k in lp} or None,
    }


def bus_status_cfg():
    """(v4) robotd 运行期动作缩放/滤波/电压自适应设置, 来自 robot.busStatus(以前从没记过)。"""
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(3.0)
        s.connect(SOCK)
        s.sendall((json.dumps({"jsonrpc": "2.0", "id": 1,
                               "method": "robot.busStatus"}) + "\\n").encode())
        d = json.loads(s.makefile().readline())["result"]
        s.close()
        keys = ("policy_enabled", "walk_action_scale", "walking_action_scale", "hold_action_scale",
                "head_lowpass", "legs_lowpass", "action_scale", "voltage_scale_mult", "voltage_adapt",
                "nominal_voltage", "active_action_scale", "active_target_filters", "scale_use",
                "model_action_scales", "homed", "fresh_sample")
        return {k: d.get(k) for k in keys}
    except Exception as e:  # 记不下配置不能影响记录
        return {"error": str(e)[:80]}


def record():
'''

EDITS = [
    ("def record():\n", HELPERS, "新增两个辅助函数"),
    ('    print("[blackbox] v3 record: robot.state 订阅 %dHz + %ds 环形缓冲" % (HZ, PRE_S), flush=True)\n',
     '    print("[blackbox] v4 record: robot.state 订阅 %dHz + %ds 环形缓冲 + 环路诊断全量观测(v4)" % (HZ, PRE_S), flush=True)\n',
     "启动日志版本号(重启后 journalctl 可 grep)"),
    ("    first_frame = True\n    for f in state_frames():\n",
     "    first_frame = True\n    cfg_dumped = False\n    for f in state_frames():\n", "一次性配置落盘标志"),
    ('        safety = f.get("safety") or {}\n        g = safety.get("gravity")\n',
     '        if not cfg_dumped:\n'
     '            cfg_dumped = True\n'
     '            cfg = bus_status_cfg()\n'
     '            try:\n'
     '                OUT_DIR.mkdir(parents=True, exist_ok=True)\n'
     '                (OUT_DIR / "runtime_cfg.json").write_text(\n'
     '                    json.dumps({"wall": time.time(), **cfg}, ensure_ascii=False, indent=1), encoding="utf-8")\n'
     '            except OSError:\n'
     '                pass\n'
     '            hb("runtime_cfg: %s" % json.dumps(cfg, ensure_ascii=False))\n'
     '        safety = f.get("safety") or {}\n        g = safety.get("gravity")\n', "启动时记录运行配置"),
    ('            "V_min": v_min,\n        })\n        now = mono()\n',
     '            "V_min": v_min,\n'
     '            # v4 新增(全 15 关节 + 环路诊断): 老键原样保留\n'
     '            "q15": [round(x, 4) for x in joints[:15] if isinstance(x, (int, float))][:15],\n'
     '            "tg15": [round(x, 4) for x in (f.get("targets") or [])[:15]\n'
     '                    if isinstance(x, (int, float))][:15],\n'
     '            "d": loop_diag(f),\n'
     '        })\n        now = mono()\n', "帧内新增键"),
]


def patch(target: Path) -> Path:
    raw = target.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    assert "loop_diag" not in text, "补丁已打过, 拒绝重复"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = target.with_name(target.name + ".bak-v4-" + stamp)
    new = text
    for old, rep, what in EDITS:
        n = new.count(old)
        assert n == 1, "锚点应恰好 1 次 [%s], 实际 %d 次 —— 鸭子上的文件与预期不符, 未做任何修改" % (what, n)
        new = new.replace(old, rep)
    for needle, cnt in (("def loop_diag(f):", 1), ("def bus_status_cfg():", 1), ('"d": loop_diag(f),', 1),
                        ('"q15": [', 1), ('"tg15": [', 1), ("cfg_dumped = True", 1), ("cfg_dumped = False", 1), ("v4 record", 1)):
        assert new.count(needle) == cnt, "新代码出现次数不对: %r → %d (应 %d)" % (needle, new.count(needle), cnt)
    # 老键一个没动
    for keep in ('"wall": time.time(), "phase": movement.get("phase"),', '"q": [round(x, 4) for x in joints[:JOINT_N]',
                 '"tg": [round(x, 4) for x in (f.get("targets") or [])[:JOINT_N]', '"V_min": v_min,'):
        assert new.count(keep) == text.count(keep) >= 1, "老键被动到了: %r" % keep
    shutil.copy2(target, backup)
    assert backup.read_bytes() == raw, "备份失败"
    out = new.replace("\n", "\r\n") if crlf else new
    target.write_bytes(out.encode("utf-8"))
    py_compile.compile(str(target), doraise=True)
    return backup


if __name__ == "__main__":
    tgt = Path(sys.argv[1])
    bk = patch(tgt)
    print("已打补丁:", tgt)
    print("备份    :", bk)
