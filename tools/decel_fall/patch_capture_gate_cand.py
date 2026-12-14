#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁(2026-12-14 run17n): decel_capture_gate.py 加候选策略入口。

改动: --stand-onnx <path>  stand 槽换成本地导出的候选 ONNX(默认仍是 in-service 部署包)
      --v0s "0.2,0.3,0.4,0.5"  CAP 组交接速度可配(默认不变, 保住旧基线口径)
      结果 json 多记 stand_onnx 字段; TAG 带候选文件名。
不改任何评测逻辑(分组/判定/噪声模型原样), 所以在役件重跑的数字可与旧基线逐组对比。
守则: 落盘 .py 执行; 每处替换 assert 恰好 1 次; 备份; 打完 grep 复核。
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

TARGET = Path(r"E:\duck_work\microduck_rl\scripts\decel_capture_gate.py")

EDITS = [
    # (旧, 新, 说明)
    (
        "OUT_DIR = hg.OUT_DIR\nWATCH_S, DRIVE_S = 4.0, 2.5\nV_STOP = 0.05\n",
        "OUT_DIR = hg.OUT_DIR\nWATCH_S, DRIVE_S = 4.0, 2.5\nV_STOP = 0.05\n"
        "STAND_ONNX = None                  # --stand-onnx: 候选 stand 策略 ONNX(None = 在役部署包 hg.STAND)\n"
        "V0S = [0.2, 0.3, 0.4]              # --v0s: CAP 组交接速度 m/s\n",
        "全局开关",
    ),
    (
        "    speeds = [0.2, 0.3, 0.4]\n",
        "    speeds = list(V0S)\n",
        "速度列表可配",
    ),
    (
        '        "standslot": WrappedNet(hg.Net(dg.DualOnnxMLP(str(hg.STAND), dev), home_stand, home_env, dev), N),\n',
        '        "standslot": WrappedNet(hg.Net(dg.DualOnnxMLP(STAND_ONNX or str(hg.STAND), dev), home_stand, home_env, dev), N),\n',
        "stand 槽可换候选",
    ),
    (
        "def main():\n    ap = argparse.ArgumentParser()\n",
        "def main():\n    global STAND_ONNX, V0S\n    ap = argparse.ArgumentParser()\n",
        "global 声明",
    ),
    (
        '    ap.add_argument("--prop-frac", type=float, default=0.0, help="关节速度成比例误差: v*(1+F·randn)")\n',
        '    ap.add_argument("--prop-frac", type=float, default=0.0, help="关节速度成比例误差: v*(1+F·randn)")\n'
        '    ap.add_argument("--stand-onnx", default=None, help="候选 stand 策略 ONNX(export_cand.py 导出); 默认=在役部署包")\n'
        '    ap.add_argument("--v0s", default="0.2,0.3,0.4", help="CAP 组交接速度 m/s, 逗号分隔")\n',
        "新增两个命令行参数",
    ),
    (
        "               ou_tau=a.ou_tau, prop=a.prop_frac)\n",
        "               ou_tau=a.ou_tau, prop=a.prop_frac)\n"
        "    STAND_ONNX = str(Path(a.stand_onnx).resolve()) if a.stand_onnx else None\n"
        "    V0S = [float(v) for v in a.v0s.split(\",\")]\n",
        "参数落到全局",
    ),
    (
        '        "zl" if a.zero_last else "carry", a.ou_tau, a.prop_frac)\n',
        '        "zl" if a.zero_last else "carry", a.ou_tau, a.prop_frac)\n'
        '    if STAND_ONNX:\n'
        '        TAG += "_" + Path(STAND_ONNX).stem\n',
        "TAG 带候选名",
    ),
    (
        "        json.dumps(dict(seed=seed, n_per=n_per, model_mass_g=828.0, noise_filter=dict(OPT), results=res),\n",
        "        json.dumps(dict(seed=seed, n_per=n_per, model_mass_g=828.0, noise_filter=dict(OPT),\n"
        "                         stand_onnx=STAND_ONNX, results=res),\n",
        "json 记录候选路径",
    ),
]


def main():
    raw = TARGET.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    assert "STAND_ONNX" not in text, "补丁已打过, 拒绝重复"

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = TARGET.with_suffix(TARGET.suffix + ".bak-cand-" + stamp)
    shutil.copy2(TARGET, backup)
    assert backup.read_bytes() == raw, "备份失败"

    new = text
    for old, rep, what in EDITS:
        n = new.count(old)
        assert n == 1, "锚点应恰好 1 次 [%s], 实际 %d 次" % (what, n)
        new = new.replace(old, rep)
        assert new.count(rep) >= 1 and new != text, "替换未发生 [%s]" % what
    for needle in ('ap.add_argument("--stand-onnx"', 'ap.add_argument("--v0s"',
                   "STAND_ONNX or str(hg.STAND)", "speeds = list(V0S)",
                   "stand_onnx=STAND_ONNX", "global STAND_ONNX, V0S"):
        assert new.count(needle) == 1, "新代码应恰好 1 次: %r → %d" % (needle, new.count(needle))
    # 评测逻辑未被触碰: 判定函数/分组结构/噪声模型关键行原样
    for keep in ("fell = dg.fell_metric(th, dt)", 'for pol in ("standslot", "comp0"):',
                 "groups.append(dict(kind=\"cap\", net=pol, v0=v0, dv=0.0, switch=False))",
                 "self.ou[ids] = rho * self.ou[ids]"):
        assert new.count(keep) == text.count(keep) >= 1, "评测逻辑行被动到了: %r" % keep

    out = new.replace("\n", "\r\n") if crlf else new
    TARGET.write_bytes(out.encode("utf-8"))
    print("已打补丁:", TARGET, "(%d 处)" % len(EDITS))
    print("备份    :", backup)


if __name__ == "__main__":
    sys.exit(main())
