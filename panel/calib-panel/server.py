#!/usr/bin/env python3
"""duck-calib — 舵机标定台 (robotd commissioning 桥接) · :8085

复刻老 duck_panel 的标定页，全部总线操作改走 robotd 的 /run/robotd.sock
JSON-RPC（robot.busStatus / robot.busCommand / robot.relax），不再直接开 UART，
因此与 robotd 无总线竞争。模式切换调 /opt/robot/feetech-ft5-r5/service.sh
enable|disable（与官方控制台同一入口）。仅依赖 Python3 标准库。
"""
import json
import threading
import time
from collections import deque
import re
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SOCKET = "/run/robotd.sock"
SERVICE_SH = "/opt/robot/feetech-ft5-r5/service.sh"
ROOT = Path(__file__).resolve().parent
POSES = ROOT / "poses"
POSES.mkdir(exist_ok=True)
OFFICIAL_QUAT = [0.70710678, 0.0, 0.70710678, 0.0]
NAME_RE = re.compile(r"^[\w\-\u4e00-\u9fff]{1,24}$")

# 与 console/service_control.py 相同的超时预算：动作时长 + 15s。
CENTER_EXTRA = 120


def rpc(method, params=None, timeout=20.0):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(SOCKET)
        req = {"jsonrpc": "2.0", "id": 1, "method": method}
        if params is not None:
            req["params"] = params
        s.sendall((json.dumps(req) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
        line = buf.decode(errors="replace").strip()
        if not line:
            raise RuntimeError("robotd 关闭了连接")
        reply = json.loads(line)
        if reply.get("error"):
            raise RuntimeError(reply["error"].get("message", str(reply["error"])))
        return reply.get("result")
    finally:
        s.close()


def bus_timeout(command):
    if command.get("action") == "center":
        return CENTER_EXTRA + command.get("duration_ms", 2000) / 1000.0 * 15
    return 15 + command.get("duration_ms", 0) / 1000.0


def run_service_sh(mode):
    """service.sh disable → 标定模式；enable → 运动模式。可能耗时 ~30s。"""
    proc = subprocess.run(
        ["/bin/bash", SERVICE_SH, "disable" if mode == "commissioning" else "enable"],
        capture_output=True, text=True, timeout=120,
    )
    tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-15:])
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "output": tail}


# ---- 运动姿态采集 v3(2026-11-21): 环形缓冲 + 事后抓拍 ----
# 问题姿态发生时人还没点按钮 → 后台永远滚录最近 RING_SECONDS 秒,
# 按钮把 [前 pre 秒 + 后 post 秒] 落盘。面向运动模式。
MOTION_DIR = POSES / "motion"
MOTION_DIR.mkdir(parents=True, exist_ok=True)
RING_HZ = 25.0
RING_SECONDS = 120  # 2026-11-21 v4: 用户要求可回溯更长问题场景
RING = deque(maxlen=int(RING_HZ * RING_SECONDS))
# 关节顺序 = 固件 JOINT_IDS (duck-control/src/model.rs): 左腿 / 颈头嘴 / 右腿。
# robot.state 的 joints/targets/velocities 都按这个顺序按位置索引。
JOINT_IDS = (20, 21, 22, 23, 24, 30, 31, 32, 33, 34, 10, 11, 12, 13, 14)
_REC = {"running": False, "name": None, "target": 0, "got": 0, "done": True,
        "error": None, "last_file": None}
_ring_lock = threading.Lock()


# ---- 2026-11-24 阶段4: 采样源改为订阅 robot.state ----
# 最新一帧 (到达时间, 帧内容)。订阅线程只写, 采集线程只读。
_STATE = {"ts": 0.0, "frame": None}
_state_lock = threading.Lock()
RAW_POS = {}      # 关节序号 -> position_raw, 由 busStatus 低频补充(订阅流里没有原始值)


def _state_subscriber():
    """订阅 robot.state @50Hz, 缓存最新帧。断线自动重连(2s 退避)。"""
    import socket as _sk
    req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "robot.subscribe",
                      "params": {"hz": 50}}) + "\n"
    while True:
        try:
            s = _sk.socket(_sk.AF_UNIX, _sk.SOCK_STREAM)
            s.settimeout(3.0)
            s.connect("/run/robotd.sock")
            s.sendall(req.encode())
            for line in s.makefile("rb"):
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("method") != "robot.state" or not isinstance(msg.get("params"), dict):
                    continue
                with _state_lock:
                    _STATE["ts"] = time.time()
                    _STATE["frame"] = msg["params"]
        except Exception:
            time.sleep(2.0)


def _raw_pos_refresher():
    """订阅流里没有 position_raw; 用 1Hz 的 busStatus 补一份映射(校零比对用)。"""
    while True:
        try:
            status = rpc("robot.busStatus", timeout=4.0) or {}
            servos = ((status.get("last_sample") or {}).get("servos")) or []
            if not servos:
                servos = (status.get("native") or {}).get("joints") or []
            m = {str(s["id"]): s.get("position_raw") for s in servos
                 if s.get("position_raw") is not None}
            if m:
                RAW_POS.clear()
                RAW_POS.update(m)
        except Exception:
            pass
        time.sleep(1.0)


def _sample_now():
    """取最新一帧, 组成采集记录。没有新帧(流断了)返回 None。"""
    with _state_lock:
        frame = _STATE["frame"]
    if not frame:
        return None
    safety = frame.get("safety") or {}
    g = safety.get("gravity")
    # 关节向量在流里是按位置索引的, 顺序即 JOINT_IDS。长度不是 15 说明这一帧不完整,
    # 宁可整帧丢弃也不能悄悄截断(截断后的关节角会错位到别的关节上)。
    j = frame.get("joints") or []
    if len(j) != len(JOINT_IDS):
        return None
    def _vec(key, nd):
        v = frame.get(key) or []
        return [round(float(x), nd) for x in v] if len(v) == len(JOINT_IDS) else None
    return {
        "joint_ids": list(JOINT_IDS),
        "joints": _vec("joints", 5),
        "targets": _vec("targets", 5),
        "velocities": _vec("velocities", 4),
        "gravity": [round(float(x), 4) for x in g] if isinstance(g, list) and len(g) == 3 else None,
        "fallen": bool(safety.get("fallen")),
        "policy": frame.get("policy"),
        "joints_raw": [RAW_POS.get(str(i)) for i in JOINT_IDS],
        "loop": {"hz": (frame.get("loop") or {}).get("hz"),
                 "missed": (frame.get("loop") or {}).get("missed")},
    }


def _ring_loop():
    import time as _t
    _ring_loop._last_ts = None
    period = 1.0 / RING_HZ
    next_t = _t.monotonic()
    while True:
        try:
            with _state_lock:
                fresh = _STATE["ts"]
            if fresh != _ring_loop._last_ts:
                _ring_loop._last_ts = fresh
                snap = _sample_now()
                if snap:
                    with _ring_lock:
                        RING.append((fresh, snap))
        except Exception:
            pass
        next_t += period
        sleep = next_t - _t.monotonic()
        _t.sleep(sleep if sleep > 0.002 else 0.002)
        if sleep < -1.0:
            next_t = _t.monotonic()  # 掉太多就重置节拍


def _grab_thread(name, pre, post):
    import time as _t
    try:
        cut = _t.time() - pre
        with _ring_lock:
            # 2026-11-26: 存盘帧写完整快照(_sample_now() 的全部字段:
            # gravity/fallen/policy/joint_ids/... 此前被手工剥成 {"t","joints"},
            # 推倒会话的姿态字段全没进盘, 回放不可用)。t 重算为相对时刻。
            samples = []
            for ts, snap in RING:
                if ts < cut:
                    continue
                frame = dict(snap) if isinstance(snap, dict) else {"joints": snap}
                frame["t"] = round(ts - cut, 3)
                samples.append(frame)
        _REC["got"] = len(samples)
        t_end = _t.time() + post
        last = None
        while _t.time() < t_end:
            with _state_lock:
                fresh = _STATE["ts"]
            if fresh == last:
                _t.sleep(0.004)
                continue
            last = fresh
            snap = _sample_now()
            if snap:
                # 2026-11-26: 补录段帧同样写完整快照
                frame = dict(snap) if isinstance(snap, dict) else {"joints": snap}
                frame["t"] = round(fresh - cut, 3)
                samples.append(frame)
                _REC["got"] = len(samples)
            _t.sleep(1.0 / RING_HZ)
        doc = {"name": name, "type": "motion", "hz": RING_HZ,
               "pre_s": pre, "post_s": post, "created": _t.strftime("%m-%d %H:%M"),
               "samples": samples}
        fn = MOTION_DIR / (name + ".json")
        fn.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        _REC["last_file"] = str(fn)
    except Exception as exc:
        _REC["error"] = str(exc)[-200:]
    finally:
        _REC["running"] = False
        _REC["done"] = True


def start_record(name, pre, post):
    if _REC["running"]:
        return {"error": "上次抓拍还在写: %s" % _REC["name"]}
    _REC.update({"running": True, "name": name, "target": int((pre + post) * RING_HZ),
                 "got": 0, "done": False, "error": None, "last_file": None})
    threading.Thread(target=_grab_thread, args=(name, pre, post),
                     daemon=True).start()
    return {"started": name, "pre": pre, "post": post}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "duck-calib/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.address_string(), fmt % args))

    # ---- 基础 ----
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        path = ROOT / name
        if not path.is_file():
            self._json({"error": "not found"}, 404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode())
        except Exception:
            return {}

    # ---- GET ----
    def do_GET(self):
        p = self.path.split("?")[0]
        try:
            if p in ("/", "/index.html"):
                self._file("index.html", "text/html; charset=utf-8")
            elif p == "/cal_ref4.png":
                self._file("cal_ref4.png", "image/png")
            elif p == "/api/status":
                self._json(rpc("robot.busStatus", timeout=8.0) or {})
            elif p == "/api/cal":
                try:
                    self._json(rpc("robot.busCommand",
                                   {"action": "calibration-status"}, timeout=8.0) or {})
                except Exception:
                    # 运动模式不发布 bus_calibration：退回直读标定 TOML（只读展示，
                    # 写入仍一律经 robotd capture）。
                    import tomllib
                    with open("/etc/robot/feetech-ft5/hd1910-calibration.toml", "rb") as f:
                        cal = tomllib.load(f)
                    self._json({"calibration": cal, "source": "file"})
            elif p == "/api/poses":
                items = []
                for f in sorted(POSES.glob("*.json")):
                    try:
                        items.append(json.loads(f.read_text(encoding="utf-8")))
                    except Exception:
                        pass
                motions = []
                for f in sorted(MOTION_DIR.glob("*.json")):
                    try:
                        m = json.loads(f.read_text(encoding="utf-8"))
                        motions.append({"name": m.get("name", f.stem),
                                        "created": m.get("created", ""),
                                        "samples": len(m.get("samples", [])),
                                        "hz": m.get("hz"),
                                        "pre_s": m.get("pre_s"), "post_s": m.get("post_s")})
                    except Exception:
                        pass
                self._json({"poses": items, "motions": motions})
            elif p == "/api/pose/record":
                with _ring_lock:
                    ring_s = round(len(RING) / RING_HZ, 1)
                self._json({k: _REC[k] for k in
                            ("running", "name", "target", "got", "done",
                             "error", "last_file")} | {"ring_s": ring_s,
                                                       "ring_max_s": RING_SECONDS})
            elif p == "/api/health":
                self._json({"ok": True})
            else:
                self._json({"error": "not found"}, 404)
        except Exception as exc:
            self._json({"error": str(exc)}, 200)

    # ---- POST ----
    def do_POST(self):
        p = self.path.split("?")[0]
        data = self._body()
        try:
            if p == "/api/bus":
                action = data.get("action")
                if action == "relax":
                    result = rpc("robot.relax", {}, timeout=25.0)
                elif action == "verify-imu":
                    result = rpc("robot.busCommand", data, timeout=25.0)
                else:
                    result = rpc("robot.busCommand", data, timeout=bus_timeout(data))
                self._json(result if result is not None else {"ok": True})
            elif p == "/api/mode":
                target = data.get("target")
                if target not in ("commissioning", "motion"):
                    self._json({"error": "target 必须是 commissioning 或 motion"})
                else:
                    self._json(run_service_sh(target))
            elif p == "/api/golden_refresh":
                # 2026-12-13 用户要求: 校零保存后一键刷新 config_guard 金标,
                # 防掉电自愈时把新校零回滚成金标里的旧零位。固定参数跑官方脚本, 无用户输入。
                import subprocess as _sp
                r = _sp.run(
                    ["/usr/bin/python3", "/opt/duck/ota/config_guard.py", "--refresh"],
                    capture_output=True, text=True, timeout=30)
                self._json({"rc": r.returncode,
                            "out": (r.stdout + r.stderr).strip()[-1500:]})
            elif p == "/api/poses":
                name = str(data.get("name", "")).strip()
                if not NAME_RE.match(name):
                    self._json({"error": "姿态名只能用中文/字母/数字/_/-，≤24 字"})
                    return
                status = rpc("robot.busStatus", timeout=8.0) or {}
                servos = ((status.get("last_sample") or {}).get("servos")) or []
                if not servos:
                    self._json({"error": "没有实时关节反馈，无法保存姿态"})
                    return
                pose = {
                    "name": name,
                    "created": __import__("time").strftime("%m-%d %H:%M"),
                    "joints": {str(s["id"]): s["position_raw"] for s in servos},
                }
                (POSES / (name + ".json")).write_text(
                    json.dumps(pose, ensure_ascii=False, indent=1), encoding="utf-8")
                self._json({"saved": name})
            elif p == "/api/pose/apply":
                name = str(data.get("name", "")).strip()
                path = POSES / (name + ".json")
                if not NAME_RE.match(name) or not path.is_file():
                    self._json({"error": "姿态不存在"})
                    return
                pose = json.loads(path.read_text(encoding="utf-8"))
                status = rpc("robot.busStatus", timeout=8.0) or {}
                if status.get("mode") != "commissioning":
                    self._json({"error": "回放姿态需要先进入标定模式"})
                    return
                done, errors = [], []
                for sid, raw in sorted(pose["joints"].items(), key=lambda kv: int(kv[0])):
                    try:
                        rpc("robot.busCommand",
                            {"action": "move", "id": int(sid), "position": int(raw),
                             "duration_ms": 1200}, timeout=bus_timeout(
                                {"action": "move", "duration_ms": 1200}))
                        done.append(int(sid))
                    except Exception as exc:
                        errors.append({"id": int(sid), "error": str(exc)})
                        break  # 一个关节失败即停，避免后续关节带病动作
                self._json({"applied": done, "errors": errors})
            elif p == "/api/pose/record":
                name = str(data.get("name", "")).strip()
                pre = float(data.get("pre", 10))
                post = float(data.get("post", 3))
                if not NAME_RE.match(name):
                    self._json({"error": "采集名只能用中文/字母/数字/_/-，≤24 字"})
                    return
                if not (1.0 <= pre <= RING_SECONDS) or not (0.0 <= post <= 30.0):
                    self._json({"error": "前置 1-%d 秒 / 后补 0-30 秒" % RING_SECONDS})
                    return
                self._json(start_record(name, pre, post))
            elif p == "/api/pose/delete":
                name = str(data.get("name", "")).strip()
                mpath = MOTION_DIR / (name + ".json")
                if NAME_RE.match(name) and mpath.is_file():
                    mpath.unlink()
                    self._json({"deleted": name + " (motion)"})
                    return
                path = POSES / (name + ".json")
                if NAME_RE.match(name) and path.is_file():
                    path.unlink()
                    self._json({"deleted": name})
                else:
                    self._json({"error": "姿态不存在"})
            else:
                self._json({"error": "not found"}, 404)
        except Exception as exc:
            self._json({"error": str(exc)}, 200)


if __name__ == "__main__":
    addr = ("0.0.0.0", 8085)
    print(f"duck-calib listening on http://{addr[0]}:{addr[1]}", flush=True)
    threading.Thread(target=_state_subscriber, daemon=True).start()
    threading.Thread(target=_raw_pos_refresher, daemon=True).start()
    threading.Thread(target=_ring_loop, daemon=True).start()
    ThreadingHTTPServer(addr, Handler).serve_forever()
