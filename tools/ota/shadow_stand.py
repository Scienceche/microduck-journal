#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""影子模式编排 (PC 端, 2026-12-15 01:30 写; **set / restore / upload 还没在机上跑过**, 鸭子在线后先 check)。

为什么要影子: 换 stand 槽要过用户 11-26 定的门禁 (ota/ota_gate.py): 候选先以影子模式在鸭子上跑 ≥30 分钟、期间真实摔倒 ≥10 次
  (标定台录制器开着, 四种姿势各录到 ≥1 次), 用真实倒地帧回放 (replay_falls.py) 出报告, 再由用户现场输 Token → ota_deploy.py --slot stand。
  影子模式 = robotd 同时加载候选 stand 网络, 只推理不下发 ("shadow policy loaded: inferred alongside, never commanded")。
  接管之后: python ota/ota_deploy.py <包目录> --slot stand --expect-task StandUp --gate-verdict <verdict.json>  (ota_gate.py 的 CANDIDATE_SHA 要先改成候选)

    python shadow_stand.py check                                    只读: 鸭子在不在、stand / shadow_stand 现在指向谁、影子报告、本机有哪些候选包
    python shadow_stand.py upload --sha <64位>                      只把本机 pkg_build\models\<sha> 传到鸭子 models\<sha> (暂存区 → 哈希复核 → 原子移入); 不改配置、不重启
    python shadow_stand.py set --sha <64位> --i-have-user-go-ahead  (必要时先 upload) → 改 robotd.toml 的 shadow_stand 一行 (先备份) → 刷新金标 → 重启 robotd → 核对
    python shadow_stand.py status                                   影子报告 (连读两次) + journal 里 shadow policy loaded 原行
    python shadow_stand.py restore --i-have-user-go-ahead           把 shadow_stand 换回在役件 38342156… (= set --sha 38342156…)

守则 (AGENTS §2 / §6):
  - set / restore 会重启 robotd —— 重启那一刻舵机卸力。脚本先查 policy_enabled, 策略在驱动就拒绝;
    **鸭子必须是坐着 / 趴着 / 有人扶着的状态, 周围清空, 用户在场。** 电压 (仪表盘口径 = 15 舵机平均) < 7.8 V 拒绝。
  - 每一步都核对: 本地包哈希链 (manifest = runtime = 文件实算 = 目录名, 槽位 = stand); 鸭子上暂存区实算哈希;
    toml 改后只动 shadow_stand 一行 (鸭子端 set_shadow_stand.py 用 tomllib 复核, 本机自测 ota/test_set_shadow_stand.py);
    金标 == 现行 toml; journal 原行带对的 sha256; 影子报告的 sha256 == 候选; deploy_verify.py 全 PASS; 总线 15 舵机。
  - 回退: python shadow_stand.py restore --i-have-user-go-ahead   (鸭子端备份 robotd.toml.bak-shadow-<sha前12位>-<时间戳>)
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

KEY = r"C:\Users\c1349\.ssh\id_ed25519_duck"
HOST = "root@192.168.31.96"
SSH = ["ssh", "-i", KEY, "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", HOST]
SCP = ["scp", "-i", KEY, "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new"]
MODELS_ROOT = "/opt/robot/feetech-ft5-r5/models"
STAGING_ROOT = "/opt/robot/feetech-ft5-r5/.staging"
LOCAL_MODELS = Path(r"E:\duck_work\pkg_build\models")
TOML = "/etc/robot/feetech-ft5/robotd.toml"
GUARD = "/opt/duck/ota/config_guard.py"
HELPER_REMOTE = "/opt/duck/ota/ota_helper.py"
HELPER_LOCAL = Path(r"E:\duck_work\ota\ota_helper.py")
SWITCH_LOCAL = Path(r"E:\duck_work\ota\set_shadow_stand.py")
SWITCH_REMOTE = "/tmp/set_shadow_stand.py"
IN_SERVICE = "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
# 鸭子端小脚本走 ssh 标准输入 (按字节, 不经 shell 转义): 调 robotd 的 unix socket
IPC = (b"import socket, json, sys\n"
       b"s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(6); s.connect('/run/robotd.sock')\n"
       b"s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':sys.argv[1]})+'\\n').encode())\n"
       b"print(json.dumps(json.loads(s.makefile().readline())['result']))\n")
BUS = (b"import socket, json\n"
       b"s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(6); s.connect('/run/robotd.sock')\n"
       b"s.sendall((json.dumps({'jsonrpc':'2.0','id':1,'method':'robot.busStatus'})+'\\n').encode())\n"
       b"d = json.loads(s.makefile().readline())['result']\n"
       b"js = (d.get('native') or {}).get('joints') or []\n"
       b"vs = [j.get('volts') for j in js if j.get('volts')]\n"
       b"print(json.dumps({'servos': len(js), 'avg': round(sum(vs)/len(vs), 2) if vs else None, 'min': round(min(vs), 2) if vs else None,"
       b" 'mode': d.get('mode'), 'phase': d.get('phase'), 'policy_enabled': d.get('policy_enabled')}))\n")


def duck(cmd, timeout=60):
    r = subprocess.run(SSH + [cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def say(ok, what, detail=""):
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", what, (" — " + detail) if detail else ""))
    return ok


def pystdin(script, arg=None, timeout=30):
    """在鸭子上跑一段 python (脚本走标准输入)。返回 (rc, 最后一行 stdout, stderr)。"""
    try:
        r = subprocess.run(SSH + (["python3 - " + arg] if arg else ["python3 -"]), input=script, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "", "ssh 超时"
    out = r.stdout.decode("utf-8", "replace").strip()
    return r.returncode, (out.splitlines()[-1] if out else ""), r.stderr.decode("utf-8", "replace").strip()


def bus():
    rc, out, err = pystdin(BUS)
    try:
        return json.loads(out)
    except Exception as e:
        return {"error": "%s / %s / %s" % (str(e)[:50], out[:80], err[-120:])}


def ipc(method, timeout=30):
    rc, out, err = pystdin(IPC, arg=method, timeout=timeout)
    try:
        return json.loads(out)
    except Exception as e:
        return {"error": "%s / rc=%s / %s / %s" % (str(e)[:50], rc, out[:80], err[-120:])}


def helper(sub, timeout=60, **kw):
    args = ""
    for k, v in kw.items():
        if v is not None:
            args += " --%s '%s'" % (k.replace("_", "-"), v)
    rc, out, err = duck("python3 %s %s%s" % (HELPER_REMOTE, sub, args), timeout=timeout)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except Exception:
        return {"ok": False, "error": "rc=%s %s" % (rc, (err or out)[-150:])}


def remote_sha(path):
    rc, out, _ = duck("sha256sum %s 2>/dev/null | cut -d' ' -f1" % path)
    return out if rc == 0 and HEX64.match(out or "") else None


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def local_pkg(sha):
    """本机候选包 + 哈希链自检。返回 dict 或 None。"""
    d = LOCAL_MODELS / sha
    if not (d.is_dir() and HEX64.match(sha)):
        return None
    try:
        m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        r = json.loads((d / "deployment-runtime.json").read_text(encoding="utf-8"))
        c = json.loads((d / "deployment-contract.json").read_text(encoding="utf-8"))
    except Exception as e:
        return dict(dir=d, ok=False, name="?", task="?", why="读不出 JSON: %s" % str(e)[:60])
    f = sha256_file(d / "policy.onnx") if (d / "policy.onnx").is_file() else None
    why = []
    if not (m.get("onnx_sha256") == r.get("model_sha256") == f == sha):
        why.append("哈希链")
    if not (m.get("task") and m.get("task") == c.get("task")):
        why.append("task")
    if m.get("slot") != "stand":
        why.append("slot=%r" % m.get("slot"))
    return dict(dir=d, ok=not why, name=m.get("name"), task=m.get("task"), why="、".join(why))


def local_stand_pkgs():
    out = []
    for d in sorted(LOCAL_MODELS.iterdir()):
        if d.is_dir() and HEX64.match(d.name) and (d / "manifest.json").is_file():
            p = local_pkg(d.name)
            if p:
                out.append((d.name, p))
    return out


def current_slots():
    """鸭子 toml [policy] 里 walk / stand / shadow_stand 指向的 sha (没有该键 = None)。"""
    rc, out, err = duck("grep -n -E '^\"(walk|stand|shadow_stand)\"' %s" % TOML, timeout=20)
    res, lines = {}, []
    for ln in out.splitlines():
        lines.append(ln)
        m = re.match(r'^(\d+):"(\w+)"\s*=\s*".*?/([0-9a-f]{64})/policy\.onnx"', ln)
        if m:
            res[m.group(2)] = m.group(3)
        else:
            m2 = re.match(r'^(\d+):"(\w+)"', ln)
            if m2:
                res[m2.group(2)] = None
    return (rc == 0), res, lines


def shadow_report():
    r1 = ipc("robot.shadowReport")
    time.sleep(2)
    r2 = ipc("robot.shadowReport")
    return r1, r2


def show_report(r1, r2):
    keys = ("active", "sha256", "running_secs", "falls", "inferred", "invalid", "rate_hz", "missed", "rss", "elapsed_ms_mean")
    for name, r in (("第 1 次", r1), ("第 2 次", r2)):
        if r is None:      # 2026-12-15 22:55 实测: 影子没启动时 robot.shadowReport 返回 null (shadow_stand 与 stand 同包时的预期行为), 之前没判空直接崩
            print("      影子报告 %s: null —— 影子没在跑 (当前 shadow_stand 与 stand 是同一个包, 预期行为)" % name)
        elif "error" in r:
            print("      影子报告 %s: 读不到 — %s" % (name, r["error"][:160]))
        else:
            brief = {k: (str(v)[:16] if k == "sha256" else v) for k, v in r.items() if k in keys}
            print("      影子报告 %s: %s%s" % (name, json.dumps(brief, ensure_ascii=False), "" if brief else " " + json.dumps(r, ensure_ascii=False)[:300]))


def upload(sha):
    """本机包 → 鸭子 models/<sha> (已存在就只做哈希复核)。返回 bool。"""
    target_dir = "%s/%s" % (MODELS_ROOT, sha)
    stage_dir = "%s/%s" % (STAGING_ROOT, sha)
    ok = True
    rc, out, _ = duck("test -d %s" % target_dir)
    if rc == 0:
        sv = helper("stage-verify", dir=target_dir, timeout=60)
        return say(sv.get("ok") is True and str(sv.get("sha", "")) == sha, "鸭子models/ 已有该包 (鸭子端实算哈希复核)", str(sv.get("sha", ""))[:12] or str(sv)[:120])
    # helper 自举 (与 ota_deploy.py 相同: sha 不一致就上传并回读校验)
    if HELPER_LOCAL.is_file():
        rc, out, _ = duck("sha256sum %s 2>/dev/null | cut -d' ' -f1" % HELPER_REMOTE)
        if out != sha256_file(HELPER_LOCAL):
            duck("mkdir -p /opt/duck/ota && test -f %s && cp -p %s %s.bak-$(date +%%Y%%m%%d-%%H%%M%%S) || true" % (HELPER_REMOTE, HELPER_REMOTE, HELPER_REMOTE))
            r2 = subprocess.run(SCP + [str(HELPER_LOCAL), "%s:%s" % (HOST, HELPER_REMOTE)], capture_output=True, timeout=120)
            rc, out, _ = duck("sha256sum %s | cut -d' ' -f1" % HELPER_REMOTE)
            ok &= say(r2.returncode == 0 and out == sha256_file(HELPER_LOCAL), "上传 / 更新 ota_helper.py (回读校验)", out[:12])
            if not ok:
                return False
    pkg = LOCAL_MODELS / sha
    duck("rm -rf %s && mkdir -p %s" % (stage_dir, stage_dir))
    tar_path = Path(tempfile.gettempdir()) / ("shadow_%s.tar.gz" % sha[:12])
    with tarfile.open(tar_path, "w:gz") as tf:
        tf.add(str(pkg), arcname=".")
    r2 = subprocess.run(SCP + [str(tar_path), "%s:%s/pkg.tar.gz" % (HOST, stage_dir)], capture_output=True, text=True, timeout=300)
    tar_path.unlink(missing_ok=True)
    if not say(r2.returncode == 0, "上传 tar 包到暂存区", (r2.stderr or "")[-120:]):
        duck("rm -rf %s" % stage_dir)
        return False
    rc, out, err = duck("tar -xzf %s/pkg.tar.gz -C %s && rm -f %s/pkg.tar.gz" % (stage_dir, stage_dir, stage_dir), timeout=60)
    if not say(rc == 0, "解包到暂存区", err[-120:]):
        duck("rm -rf %s" % stage_dir)
        return False
    sv = helper("stage-verify", dir=stage_dir, timeout=60)
    if not say(sv.get("ok") is True and str(sv.get("sha", "")) == sha, "暂存区二次哈希校验 (鸭子端实算)", str(sv.get("sha", ""))[:12] or str(sv)[:120]):
        duck("rm -rf %s" % stage_dir)
        return False
    rc, out, err = duck("mv %s %s" % (stage_dir, target_dir), timeout=30)
    ok &= say(rc == 0, "原子移入 models/ (同文件系统 rename)", err[-100:])
    if rc == 0:
        sv = helper("stage-verify", dir=target_dir, timeout=60)
        ok &= say(sv.get("ok") is True and str(sv.get("sha", "")) == sha, "models/<sha> 落地后复核", str(sv.get("sha", ""))[:12])
    return ok


def precheck():
    ok = True
    rc, out, err = duck("hostname; uptime -s; systemctl is-active robotd", timeout=20)
    if rc != 0:
        say(False, "鸭子连不上 (ping 看 TTL, 不看退出码)", (out + err)[:80])
        return False
    p = out.split()
    print("      鸭子 %s; 开机于 %s %s; robotd %s" % (p[0], p[1], p[2], p[3] if len(p) > 3 else "?"))
    b = bus()
    print("      busStatus: %s" % json.dumps(b, ensure_ascii=False))
    ok &= say(b.get("policy_enabled") is False, "策略没有在驱动 (重启会卸力)", str(b.get("policy_enabled")))
    ok &= say(b.get("avg") is not None and b.get("avg") >= 7.8, "电压 ≥ 7.8 V (仪表盘口径)", str(b.get("avg")))
    return ok


def cmd_check(a):
    rc, out, err = duck("hostname; uptime -s; systemctl is-active robotd", timeout=20)
    if rc != 0:
        say(False, "鸭子连不上 (ping 看 TTL, 不看退出码)", (out + err)[:80])
        print("\n本机候选 stand 包 (pkg_build\\models):")
        rc, have = 0, []
        for s, p in local_stand_pkgs():
            print("   %s  %-22s 哈希链 %s  任务 %s" % (s[:16], p["name"], "自洽" if p["ok"] else "不对: " + p["why"], p["task"]))
        return 1
    p = out.split()
    print("      鸭子 %s; 开机于 %s %s; robotd %s" % (p[0], p[1], p[2], p[3] if len(p) > 3 else "?"))
    got, slots, lines = current_slots()
    for ln in lines:
        print("      toml 第 %s" % ln.replace("/opt/robot/feetech-ft5-r5/models/", "…/models/", 1))
    b = bus()
    print("      busStatus: %s" % json.dumps(b, ensure_ascii=False))
    r1, r2 = shadow_report()
    show_report(r1, r2)
    rc, out, _ = duck("journalctl -u robotd -b --no-pager -o cat 2>/dev/null | grep -a 'shadow policy loaded' | tail -n 1", timeout=40)
    print("      journal 里 shadow policy loaded (本次开机最后一行): %s" % (out[:400] or "(没有)"))
    rc, out, _ = duck("ls -1 %s" % MODELS_ROOT, timeout=20)
    on_duck = set(out.split())
    print("\n本机候选 stand 包 (pkg_build\\models):")
    for s, pk in local_stand_pkgs():
        tag = "在役" if s == IN_SERVICE else ("影子中" if slots.get("shadow_stand") == s else "候选")
        print("   %s  %s  %-30s 哈希链 %s  鸭子上%s  %s" % (
            s[:16], tag, pk["name"], "自洽" if pk["ok"] else "不对: " + pk["why"], "有" if s in on_duck else "没有", pk["task"]))
    return 0


def cmd_status(a):
    rc, out, err = duck("hostname", timeout=20)
    if rc != 0:
        print("鸭子连不上。")
        return 1
    r1, r2 = shadow_report()
    show_report(r1, r2)
    rc, out, _ = duck("journalctl -u robotd -b --no-pager -o cat 2>/dev/null | grep -a 'shadow policy loaded' | tail -n 1", timeout=40)
    print("journal 里 shadow policy loaded (本次开机最后一行): %s" % (out[:500] or "(没有)"))
    print("busStatus: %s" % json.dumps(bus(), ensure_ascii=False))
    return 0


def cmd_set(a, restore=False):
    if not a.i_have_user_go_ahead:
        print("没有 --i-have-user-go-ahead: 不动。先 check, 等用户点头。")
        return 2
    sha = (IN_SERVICE if restore else a.sha).strip().lower()
    p = local_pkg(sha)
    if p is None or not p["ok"]:
        print("本机没有这个候选包, 或哈希链 / 槽位不对: %s (%s)" % (sha[:12], (p or {}).get("why", "没有目录")))
        return 1
    print("==== 影子%s: %s (%s) ====" % ("还原" if restore else "切换", p["name"], sha[:12]))
    if not precheck():
        print("前置检查没过, 不动。")
        return 1
    if not upload(sha):
        print("包没传好, 不动。")
        return 1
    got, slots, lines = current_slots()
    cur = slots.get("shadow_stand")
    j = {"ok": True, "changed": False}
    if cur == sha:
        print("      shadow_stand 已经指向这个候选, 只做核对 (不改 toml、不重启)")
    else:
        r2 = subprocess.run(SCP + [str(SWITCH_LOCAL), "%s:%s" % (HOST, SWITCH_REMOTE)], capture_output=True, text=True, timeout=120)
        if not say(r2.returncode == 0, "上传 set_shadow_stand.py 到鸭子 /tmp", (r2.stderr or "")[-120:]):
            return 1
        rc, out, err = duck("python3 -m py_compile %s && sha256sum %s | cut -d' ' -f1" % (SWITCH_REMOTE, SWITCH_REMOTE), timeout=30)
        if not say(rc == 0 and out == sha256_file(SWITCH_LOCAL), "鸭子端脚本编译通过且哈希 = 本机", "%s / %s" % (out[:12], sha256_file(SWITCH_LOCAL)[:12])):
            return 1
        rc, out, err = duck("python3 %s --sha %s" % (SWITCH_REMOTE, sha), timeout=40)
        j = {}
        try:
            j = json.loads(out.strip().splitlines()[-1])
        except Exception:
            pass
        for ln in out.splitlines()[:-1]:
            print("      " + ln.replace("/opt/robot/feetech-ft5-r5/models/", "…/models/"))
        if not say(rc == 0 and j.get("ok") is True, "改 robotd.toml 的 shadow_stand 一行 (鸭子端脚本, 先备份、原子替换、tomllib 复核)",
                   (err.strip().splitlines()[-1][:160] if rc != 0 else "")):
            print("!! 鸭子端脚本失败。os.replace 之前失败 = toml 没动; 之后失败 = 看上面的备份路径。")
            return 1
        if j.get("backup"):
            print("      toml 备份: %s" % j["backup"])
        cur = sha
    ok = True
    rc, out, err = duck("python3 %s --refresh 2>&1 | tail -n 4; sha256sum %s %s.golden | cut -d' ' -f1" % (GUARD, TOML, TOML), timeout=40)
    hs = [l for l in out.splitlines() if HEX64.match(l.strip() or "")]
    for l in out.splitlines():
        if not HEX64.match(l.strip() or "") and l.strip():
            print("      [config_guard] %s" % l.replace("[config_guard] ", "")[:160])
    ok &= say(len(hs) == 2 and hs[0] == hs[1], "金标已刷新 (robotd.toml.golden == 现行 toml)", " / ".join(h[:12] for h in hs) or out[-160:])
    if cur != sha or j.get("changed", True):
        ok &= restart_and_verify(sha)
    else:
        ok &= verify_alive(sha)
    print("\n回退: python shadow_stand.py restore --i-have-user-go-ahead")
    return 0 if ok else 1


def verify_alive(sha):
    ok = True
    got, slots, _ = current_slots()
    ok &= say(slots.get("shadow_stand") == sha, "toml 里 shadow_stand 指向候选", str(slots.get("shadow_stand"))[:12])
    rc, out, _ = duck("journalctl -u robotd -b --no-pager -o cat 2>/dev/null | grep -a 'shadow policy loaded' | tail -n 1", timeout=40)
    print("      journal 原行: %s" % (out[:400] or "(没有 shadow policy loaded 这一行)"))
    ok &= say(("sha256=%s" % sha) in out, "journal 里 shadow policy loaded 带对的 sha256")
    r1, r2 = shadow_report()
    show_report(r1, r2)
    ok &= say(str(r1.get("sha256", "")) == sha, "影子报告的 sha256 == 候选", str(r1.get("sha256"))[:12])
    r = subprocess.run([sys.executable, r"E:\duck_work\deploy_verify.py", sha], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    last = (r.stdout or "").strip().splitlines()[-1:] or ["(无输出)"]
    ok &= say(r.returncode == 0, "deploy_verify.py <sha>", last[0][:160] + ("" if r.returncode == 0 else " " + (r.stderr or "")[-160:]))
    b = bus()
    ok &= say(b.get("servos") == 15, "总线 15 舵机在线", json.dumps(b, ensure_ascii=False))
    return ok


def restart_and_verify(sha):
    t0 = time.strftime("%Y-%m-%d %H:%M:%S")
    rc, out, err = duck("systemctl restart robotd; sleep 4; systemctl is-active robotd", timeout=120)
    ok = say(out.endswith("active"), "robotd 重启后 active", (out[:60] + err[:80]).strip())
    for _ in range(10):                      # 影子报告要等 robotd 起来才有
        r = ipc("robot.shadowReport")
        if "error" not in r:
            break
        time.sleep(3)
    ok &= verify_alive(sha)
    rc, out, _ = duck("journalctl -u robotd --since '%s' --no-pager -o cat 2>/dev/null | grep -a 'policy loaded' | tail -n 3 | cut -c1-240" % t0, timeout=40)
    print("      重启后 journal 里 policy loaded (最后 3 行):")
    for ln in out.splitlines():
        print("         " + ln)
    return ok


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("check").set_defaults(fn=cmd_check)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    for name in ("upload", "set"):
        p = sub.add_parser(name)
        p.add_argument("--sha", required=True)
        if name == "set":
            p.add_argument("--i-have-user-go-ahead", action="store_true")
    rp = sub.add_parser("restore")
    rp.add_argument("--i-have-user-go-ahead", action="store_true")
    a = ap.parse_args()
    if a.cmd is None:
        print(__doc__)
        return 2
    if a.cmd == "set":
        return cmd_set(a)
    if a.cmd == "restore":
        return cmd_set(a, restore=True)
    if a.cmd == "upload":
        sha = a.sha.strip().lower()
        p = local_pkg(sha)
        if p is None or not p["ok"]:
            print("本机没有这个候选包, 或哈希链 / 槽位不对: %s" % sha[:12])
            return 1
        rc, out, err = duck("echo ok", timeout=20)
        if rc != 0:
            print("鸭子连不上。")
            return 1
        return 0 if upload(sha) else 1
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
