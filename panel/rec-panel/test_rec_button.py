#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""rec_button_v4.py 的本机功能测试 (2026-12-25; 没有 arecord / aplay, 用假数据流喂 reader)。全部有判据, 不过就抛错。
  1. dc_track 与逐样本递推一致; 有直流台阶时输出没有块边界台阶 (旧算法有);
  2. reader 吃一段合成录音 → wav / 统计; 录完自动起降噪 → .clean.wav + report;
  3. state() 可序列化, 带 prep / last.enh;
  4. HTTP: 页面、/api/list (c 标记)、回放别名 lastclean 的两种结果、非法文件名、/api/rec 失败路径 (本机没有 i2cget / arecord);
  5. 没有 numpy 时的旧算法路径仍能录。"""
import io
import json
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "scripts"))
import rec_button_v4 as rb  # noqa: E402

SR = rb.SR


def get(port, path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=10) as r:
        return r.read()


def post(port, path):
    with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method="POST", data=b""), timeout=10) as r:
        return r.status, r.read().decode()


def post(port, path):
    with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method="POST", data=b""), timeout=10) as r:
        return r.status, r.read().decode()


class FakeProc:
    def __init__(self, raw):
        self.stdout = io.BytesIO(raw)
        self.stderr = io.BytesIO(b"")
        self.returncode = None

    def send_signal(self, sig):
        pass

    def communicate(self, timeout=None):
        self.returncode = 0
        return (None, b"")

    def kill(self):
        pass


def synth(sec=4.0, seed=5):
    """合成原始 int16 立体声: 直流约 +1000 并带慢漂移; 左 (J2) 噪声 RMS 400 + 尖脉冲 + 2055 Hz 单音, 右 (J9) 噪声 RMS 150;
    两边一样的“说话” (谐波串, 有声段约 -20 dBFS)。→ 右边信噪比高, 降噪应选 J9。"""
    rng = np.random.default_rng(seed)
    n = int(sec * SR)
    t = np.arange(n) / SR
    clean = np.zeros(n)
    for hz, a in ((120, 1.0), (240, 0.7), (360, 0.5), (480, 0.35), (600, 0.55), (840, 0.3), (1200, 0.2), (2400, 0.08)):
        clean += a * np.sin(2 * np.pi * hz * t + hz)
    env = np.zeros(n)
    for a, b in ((0.8, 1.8), (2.4, 3.4)):
        ia, ib = int(a * SR), int(b * SR)
        env[ia:ib] = np.hanning(ib - ia)
    clean *= env
    clean *= 32768 * 10 ** (-20 / 20) / np.sqrt(np.mean(clean[env > 0.5] ** 2))
    L = rng.normal(0, 400, n) + np.sin(2 * np.pi * 2055.0 * t) * 32768 * 10 ** (-52 / 20) * 1.414
    idx = rng.choice(np.arange(1000, n - 1000), 400, replace=False)
    L[idx] -= 2500.0
    R = rng.normal(0, 150, n)
    dcL = 1000.0 + 120.0 * np.sin(2 * np.pi * 0.7 * t)
    dcR = 950.0 + 40.0 * np.sin(2 * np.pi * 0.4 * t + 1.0)
    x = np.stack([dcL + L + clean, dcR + R + clean], axis=1)
    return np.clip(np.rint(x), -32768, 32767).astype("<i2")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    assert rb.NP and rb.ve is not None, "本机测试需要 numpy 和 voice_enh"
    tmp = Path(tempfile.mkdtemp(prefix="rec_v4_"))
    rb.REC_DIR = str(tmp)
    # ---- 1. dc_track ----
    rng = np.random.default_rng(3)
    x = rng.normal(1000, 400, (rb.FRAMES, 2)) + np.array([500.0, -300.0])
    x[2000:] += 800.0                                                  # 块中间来一个 800 码的直流台阶
    d0 = x[:480].mean(axis=0)
    d = rb.dc_track(x, d0)
    ref = np.empty_like(x)
    s = d0.copy()
    for k in range(len(x)):
        s = s + rb._A * (x[k] - s)
        ref[k] = s
    e1 = float(np.abs(d - ref).max())
    print("1. dc_track 与逐样本递推最大偏差 %.2e 码" % e1)
    assert e1 < 1e-6, e1
    # 块边界台阶: “直流慢漂移 ±120 码 (+1 码白噪声)”, 在每个 100 ms 边界两侧各取 1 ms 求均值, 看跳变。
    # (信号里不放单音: 1 ms 窗里单音的平均值本身就随相位变几十码, 量不出直流台阶。)
    n = 2 * SR
    tt = np.arange(n) / SR
    drift = 1000.0 + 120.0 * np.sin(2 * np.pi * 0.7 * tt)
    x1 = np.stack([drift, drift], axis=1) + rng.normal(0, 1.0, (n, 2))
    y1 = x1 - rb.dc_track(x1, x1[:480].mean(axis=0))
    nb = n // rb.FRAMES
    k = 48                                                         # 1 ms

    def jumps(sig):
        b = sig.reshape(nb, rb.FRAMES, 2)
        return float(np.abs(b[1:, :k].mean(axis=1) - b[:-1, -k:].mean(axis=1)).max())

    blocks = x1.reshape(nb, rb.FRAMES, 2)
    j_new, j_old = jumps(y1), jumps((blocks - blocks.mean(axis=1)[:, None, :]).reshape(-1, 2))   # 旧算法: 各块减自己的块均值
    print("   直流慢漂移 ±120 码: 100 ms 块边界的跳变 新算法 %.2f 码 / 旧算法 (减块均值) %.1f 码" % (j_new, j_old))
    assert j_new < 2.0 and j_old > 30.0, (j_new, j_old)
    # 分块处理 (状态跨块带过去) 与整段一次算完全一样 —— 块与块的衔接处没有任何人为东西
    ac = 60.0 * np.sin(2 * np.pi * 49.6 * tt) + 2000.0 * np.sin(2 * np.pi * 2055.0 * tt)
    x3 = np.stack([drift + ac, drift + ac], axis=1)
    whole = rb.dc_track(x3, x3[:480].mean(axis=0))
    parts, d0 = [], x3[:480].mean(axis=0)
    for s in range(0, n, rb.FRAMES):
        d = rb.dc_track(x3[s:s + rb.FRAMES], d0)
        d0 = d[-1]
        parts.append(d)
    e3 = float(np.abs(np.concatenate(parts) - whole).max())
    print("   分块处理 vs 整段处理: 直流估计最大差 %.2e 码" % e3)
    assert e3 < 1e-8, e3
    x2 = x1[:SR].copy()
    x2[int(1.05 * SR):] += 800.0                                   # 800 码的直流阶跃: 跟踪器要在一个时间常数内跟上
    y2 = x2 - rb.dc_track(x2, x2[:480].mean(axis=0))
    tail = y2[-4800:].mean(axis=0)
    print("   800 码直流阶跃后 0.25 s, 残余直流 %.1f 码" % float(np.abs(tail).max()))
    assert float(np.abs(tail).max()) < 10.0, tail
    # ---- 2. reader + 自动降噪 ----
    data = synth(4.0)
    path = str(tmp / "mic_rec_120000.wav")
    t0 = time.time()
    rb.reader(FakeProc(data.tobytes()), path)
    last = rb.S["last"]
    print("2. reader 用时 %.2f s; 统计: %s" % (time.time() - t0, {k: last[k] for k in ("name", "sec", "peak", "rms", "verdict")}))
    assert last["verdict"] == "sig" and last["sec"] == 4.0
    with wave.open(path, "rb") as w:
        nraw, ch = w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(nraw), dtype="<i2").reshape(-1, ch)
    assert nraw == len(data) and ch == 2
    off = a[SR:].astype(np.float64).mean(axis=0)                       # 直流台阶之后那段的均值应≈0
    print("   去直流后 wav 的均值 (左/右): %.1f / %.1f 码 (原始直流约 +1000 / +950)" % tuple(off))
    assert np.abs(off).max() < 15.0, off
    for _ in range(400):
        st = rb.S["enh"].get("mic_rec_120000.wav", {}).get("state")
        if st and st != "run":
            break
        time.sleep(0.05)
    rep = rb.S["enh"]["mic_rec_120000.wav"]
    print("   降噪结果: %s" % {k: rep.get(k) for k in ("state", "ch", "snr_before_db", "snr_after_db", "noise_before_dbfs", "noise_after_dbfs", "tones", "took")})
    assert rep["state"] == "done", rep
    assert rep["ch"] == "J9", rep["ch"]
    assert rep["snr_after_db"] - rep["snr_before_db"] > 10.0
    clean = tmp / "mic_rec_120000.clean.wav"
    assert clean.is_file()
    with wave.open(str(clean), "rb") as w:
        nc, cc = w.getnframes(), w.getnchannels()
        c = np.frombuffer(w.readframes(nc), dtype="<i2").reshape(-1, cc)
    assert nc == nraw and cc == 2 and c[:, 0].tolist() == c[:, 1].tolist()
    print("   .clean.wav: %d 帧, 双声道同内容, 峰值 %d" % (nc, int(np.abs(c).max())))
    # ---- 3. state ----
    st = rb.state()
    js = json.dumps(st)
    assert st["prep"] is False and st["last"]["enh"]["state"] == "done" and st["last"]["name"] == "mic_rec_120000.wav"
    print("3. state() 可序列化 (%d 字节), last.enh.state=%s" % (len(js), st["last"]["enh"]["state"]))
    # ---- 4. HTTP ----
    srv = ThreadingHTTPServer(("127.0.0.1", 0), rb.H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = get(port, "/").decode("utf-8")
    assert "回放（已降噪）" in page and "原始（对比）" in page and "id=raw" in page and "lastclean" in page
    lst = json.loads(get(port, "/api/list").decode("utf-8"))
    assert len(lst) == 1 and lst[0]["n"] == "mic_rec_120000.wav" and lst[0]["c"] is True, lst
    print("4. 页面 %d 字节; /api/list = %s" % (len(page), lst))
    rb.S["file"] = path
    print("   POST /api/play/lastclean →", post(port, "/api/play/lastclean"), "| err =", rb.S["err"])
    assert rb.S["err"] is None or rb.S["err"].startswith("回放失败：aplay 起不来")   # 本机没有 aplay
    post(port, "/api/play/nope.wav")
    assert (rb.S["err"] or "").startswith("回放失败：不认识的文件名"), rb.S["err"]
    rb.S["err"] = None
    rb.S["file"] = str(tmp / "mic_rec_999999.wav")                     # 还没有 .clean.wav 的录音
    post(port, "/api/play/lastclean")
    assert (rb.S["err"] or "").startswith("回放失败：降噪版还没生成"), rb.S["err"]
    def _boom():
        raise RuntimeError("本机没有 i2cget (测试替身)")

    rb.route_on = _boom                                              # 本机不去真调 bash / mic_route.sh
    post(port, "/api/rec")                                           # 失败路径: 应当报“录音失败”而不是卡在“正在打开咪头”
    for _ in range(100):
        if rb.S["err"] or rb.S["proc"] is not None:
            break
        time.sleep(0.05)
    print("   POST /api/rec 失败路径: prep=%s proc=%s err=%s" % (rb.S["prep"], rb.S["proc"], rb.S["err"]))
    assert rb.S["prep"] is False and rb.S["proc"] is None and (rb.S["err"] or "").startswith("录音失败"), (rb.S["prep"], rb.S["proc"], rb.S["err"])
    srv.shutdown()
    srv.server_close()
    # ---- 5. 没有 numpy: 旧算法 ----
    rb.NP = False
    rb.S.update(last=None, proc=None, err=None)
    rb.S["enh"].clear()
    path5 = str(tmp / "mic_rec_120001.wav")
    rb.reader(FakeProc(data.tobytes()), path5)
    time.sleep(0.3)
    assert rb.S["last"]["verdict"] in ("sig", "flat") and rb.S["last"]["sec"] == 4.0 and not (tmp / "mic_rec_120001.clean.wav").exists()
    print("5. 无 numpy 路径: 统计 %s, 不起降噪" % rb.S["last"]["verdict"])
    rb.NP = True
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
