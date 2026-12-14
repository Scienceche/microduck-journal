#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""会话抽头 (2026-12-14 23:05 写; 在鸭子上跑; 只订阅 robot.state, 不发任何控制指令, 不碰黑匣子服务):
把全速率 (hz=0 = 每个控制拍一帧) 的 robot.state 帧按黑匣子 v5 的帧格式**连续**落盘 ——
每 CHUNK_S 秒一个文件 /root/blackbox/tap/ev_<时间>_<毫秒>_tap-<会话名>.json.gz ({"meta":…, "frames":[…], "journal":[]}), 不删旧文件。

为什么要它: 黑匣子只在摔 / 欠压时落盘 (没摔的松杆不记), 且鸭子趴着时每十几秒一个 stuck 小事件会把 50 个文件的上限占满、挤掉真事件;
"停稳再交"标定要的恰恰是没摔的那几十次松杆。帧格式与黑匣子 v5 相同 (q / tg / q15 / tg15 / d = loop_diag(f) …),
d 直接调黑匣子模块的函数, 所以 decel_fall 里的分析脚本拿到就能用。
同一拍重复推送 (流卡住时) 的去重: 有 loop.ticks 用它 (新固件), 没有用 t_ns (现役 843362f8 的帧里没有 loop.ticks)。
用法 (鸭子): nohup python3 /opt/duck/blackbox/release_tap.py <会话名> > /root/blackbox/tap.log 2>&1 &
停止: pkill -f release_tap.py  (收到 SIGTERM 后把缓冲里不足一片的帧也落盘; 2 s 内不退就 pkill -9)
"""
import gzip
import hashlib
import json
import shutil
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, "/opt/duck/blackbox")
import duck_blackbox as bb  # noqa: E402  (只借它的订阅 / tilt_from_gravity / loop_diag / bus_volts, 不跑 record)

OUT = Path("/root/blackbox/tap")
CHUNK_S = 30.0
JOINT_N = bb.JOINT_N
SESSION = sys.argv[1] if len(sys.argv) > 1 else "untitled"
STOP = {"now": False}


def on_term(signum, frame):
    STOP["now"] = True


def stamp():
    return time.strftime("%H:%M:%S")


def free_mb():
    return shutil.disk_usage(str(OUT.parent)).free >> 20


def frame_like_blackbox(f, v_min):
    """与 duck_blackbox.py v5 的 ring.append({...}) 同一组键 (那边是事实来源, 改那边要同步这里);
    多一个 tn = robot.state 顶帧的 t_ns (现役固件下用它认同一拍)。"""
    safety = f.get("safety") or {}
    g = safety.get("gravity")
    tilt = bb.tilt_from_gravity(g)
    movement = f.get("move") or {}
    pol = f.get("policy")
    pol_state = pol.get("state") if isinstance(pol, dict) else pol
    joints = f.get("joints") or []
    tg_all = f.get("targets") or []
    ok3 = isinstance(g, (list, tuple)) and len(g) == 3
    num = lambda xs, n: [round(x, 4) for x in xs[:n] if isinstance(x, (int, float))][:n]  # noqa: E731
    return {
        "wall": time.time(), "phase": movement.get("phase"), "mode": movement.get("mode"),
        "policy": str(pol_state),
        "gx": round(g[0], 3) if ok3 else None,
        "gy": round(g[1], 3) if ok3 else None,
        "tilt": round(tilt, 1) if tilt is not None else None,
        "imu_ok": tilt is not None,
        "fallen": bool(safety.get("fallen")),
        "q": num(joints, JOINT_N),
        "tg": num(tg_all, JOINT_N),
        "V_min": v_min,
        "q15": num(joints, 15),
        "tg15": num(tg_all, 15),
        "d": bb.loop_diag(f),
        "tn": f.get("t_ns"),
    }


def main():
    assert hasattr(bb, "loop_diag"), "黑匣子还不是 v4 以后 (没有 loop_diag), 先打 v4 补丁"
    OUT.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    bb_md5 = hashlib.md5(Path(bb.__file__).read_bytes()).hexdigest()
    buf, gaps = [], []
    key_used, v_min, last_poll, last_id, t0 = "none", None, 0.0, None, None
    n_in, n_dup = 0, 0
    print("[tap %s] %s 会话=%s 连续落盘 → %s  每 %.0f s 一片  黑匣子 md5 %s" % (
        stamp(), SESSION, SESSION, OUT, CHUNK_S, bb_md5[:8]), flush=True)

    def flush(reason):
        nonlocal buf, t0
        if not buf:
            return
        if free_mb() < bb.MIN_FREE_MB:
            print("[tap %s] 磁盘空间不足, 丢掉 %d 帧" % (stamp(), len(buf)), flush=True)
            buf, t0 = [], None
            return
        dur = buf[-1]["wall"] - buf[0]["wall"]
        meta = {"type": "tap", "session": SESSION, "reason": reason,
                "t_start_wall": buf[0]["wall"], "t_end_wall": buf[-1]["wall"], "n": len(buf),
                "hz": round((len(buf) - 1) / dur, 1) if dur > 0 else None,
                "gaps": gaps[-20:], "dup_dropped": n_dup, "dedupe_key": key_used,
                "blackbox_md5": bb_md5, "chunk_s": CHUNK_S,
                "note": "全速率连续记录; 帧格式同黑匣子 v5; 摔率 / 倾角等口径见 decel_fall/release_real.py"}
        path = OUT / ("ev_%s_%03d_tap-%s.json.gz" % (
            time.strftime("%Y%m%d-%H%M%S"), int(time.time() * 1000) % 1000, SESSION))
        tmp = path.with_name(path.name + ".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump({"meta": meta, "frames": buf, "journal": []}, fh,
                      ensure_ascii=False, separators=(",", ":"))
        tmp.replace(path)          # 先写临时名再改名: 拉取时不会读到半截文件
        print("[tap %s] 落盘 %s  %d 帧 / %.1f s = %s Hz  流中断 %d  同拍丢弃 %d  去重键 %s" % (
            stamp(), path.name, len(buf), dur, meta["hz"], len(gaps), n_dup, key_used), flush=True)
        buf, t0 = [], None

    for f in bb.state_frames():
        if STOP["now"]:
            break
        if f is None:                          # 流中断 (黑匣子的订阅生成器已退避 2 s 并重连)
            gaps.append(time.time())
            print("[tap %s] robot.state 流中断, 已重连" % stamp(), flush=True)
            continue
        lp = f.get("loop") or {}
        ident = lp.get("ticks") if lp.get("ticks") is not None else f.get("t_ns")
        if ident is not None:
            if key_used == "none":
                key_used = "loop.ticks" if lp.get("ticks") is not None else "t_ns"
            if ident == last_id:
                n_dup += 1
                continue
            last_id = ident
        n_in += 1
        now = time.monotonic()
        if now - last_poll >= bb.VOLT_POLL_S:  # 1 Hz 最低舵机电压 (诊断口, 不产生总线事务)
            last_poll = now
            v_min = bb.bus_volts()
        if t0 is None:
            t0 = time.time()
        buf.append(frame_like_blackbox(f, v_min))
        if time.time() - t0 >= CHUNK_S:
            flush("chunk")
    flush("stop")
    print("[tap %s] 已停止, 共收到 %d 帧" % (stamp(), n_in), flush=True)


if __name__ == "__main__":
    main()
