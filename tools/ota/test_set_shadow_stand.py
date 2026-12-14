#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""set_shadow_stand.py 的本机自测 (2026-12-15; 鸭子离线时唯一能做的验证)。只在临时目录里造文件, 不碰任何真实配置。

覆盖: ① 正常切换 (只动 shadow_stand 一行, 其余字节不变; 备份哈希 == 原文件; 末行 JSON 可解析)
      ② 重复执行同一目标 → changed=False, 文件不变  ③ 换回旧目标 → 回到原内容
      ④ CR 行尾 → 中止且文件不变  ⑤ 没有 shadow_stand 行 → 中止  ⑥ 两行 shadow_stand → 中止
      ⑦ sha 不是 64 位十六进制 → 中止  ⑧ 含 0xFF 字节 → 中止且文件不变
      (原脚本的设计是"全文件 shadow_stand 恰好出现 1 次", 比"只改 [policy] 段内那一行"更严; 第一版自测故意在别的段放同名键, 被这条断言正确拦下 ——
       真机 toml 当初是 add_shadow_stand.py 在"全文没有这个键"的前提下插入的, 满足这条。自测按真机的不变量来, 不放宽脚本。)
用法: python test_set_shadow_stand.py"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE / "set_shadow_stand.py"
A = "a" * 64
B = "b" * 64
BASE = '\n'.join([
    '["robot"]',
    '"custom_only" = true',
    '',
    '["policy"]',
    '"custom_only" = true',
    '"walk" = "/opt/robot/feetech-ft5-r5/models/f8015443d9b8bec36f9073f4ea46631d69d77405a1c98f88a473fff160c6459b/policy.onnx"',
    '"stand" = "/opt/robot/feetech-ft5-r5/models/38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba/policy.onnx"',
    '"shadow_stand" = "/opt/robot/feetech-ft5-r5/models/38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba/policy.onnx"',
    '"action_scale" = 0.6',
    '',
    '["safety"]',
    '"limp_fall" = false',
    '',
])
NEWLINE_A = '"shadow_stand" = "/opt/robot/feetech-ft5-r5/models/%s/policy.onnx"' % A


def run(toml, sha, extra=()):
    r = subprocess.run([sys.executable, str(S), "--sha", sha, "--toml", str(toml), "--models-root", "/opt/robot/feetech-ft5-r5/models",
                        "--no-model-check", *extra], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout, r.stderr


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ok = True

    def check(name, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print("[%s] %s%s" % ("PASS" if cond else "FAIL", name, (" — " + detail) if detail else ""))

    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "robotd.toml"
        # ① 正常切换
        t.write_bytes(BASE.encode("utf-8"))
        h0 = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, A)
        check("① 切换 rc=0", rc == 0, err[-200:])
        exp = BASE.replace(
            '"shadow_stand" = "/opt/robot/feetech-ft5-r5/models/38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba/policy.onnx"',
            NEWLINE_A, 1)
        check("① 内容 = 只换了 [policy] 段里那一行", t.read_bytes() == exp.encode("utf-8"))
        if rc != 0:
            print("① 切换失败, 后面的项不测: %s" % err.strip().splitlines()[-1][:200])
            return 1
        j = json.loads(out.strip().splitlines()[-1])
        check("① 末行 JSON ok/changed", j.get("ok") is True and j.get("changed") is True and j.get("line") == 8, out.strip().splitlines()[-1][:160])
        bak = Path(j["backup"])
        check("① 备份存在且哈希 == 原文件", bak.is_file() and hashlib.sha256(bak.read_bytes()).hexdigest() == h0, bak.name)
        check("① 没留下 .new 临时文件", not (Path(td) / "robotd.toml.new").exists())
        # ② 重复执行
        h1 = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, A)
        j2 = json.loads(out.strip().splitlines()[-1])
        check("② 重复执行: rc=0, changed=False, 文件不变", rc == 0 and j2.get("changed") is False and hashlib.sha256(t.read_bytes()).hexdigest() == h1)
        # ③ 换回旧目标 = 回到原内容
        old_sha = "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba"
        rc, out, err = run(t, old_sha)
        check("③ 换回原候选: 内容回到最初", rc == 0 and t.read_bytes() == BASE.encode("utf-8"), err[-200:])
        # ④ CR 行尾
        t.write_bytes(BASE.replace("\n", "\r\n").encode("utf-8"))
        h = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, A)
        check("④ CR 行尾: 中止且文件不变", rc != 0 and "CR" in err and hashlib.sha256(t.read_bytes()).hexdigest() == h, err.strip().splitlines()[-1][:120])
        # ⑤ 没有 shadow_stand 行
        t.write_bytes(BASE.replace('"shadow_stand" = "/opt/robot', '"xshadow_stand" = "/opt/robot', 1).encode("utf-8"))
        h = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, A)
        check("⑤ 段内没有 shadow_stand 行: 中止且文件不变", rc != 0 and "shadow_stand 行数" in err and hashlib.sha256(t.read_bytes()).hexdigest() == h,
              err.strip().splitlines()[-1][:120])
        # ⑥ 两行
        dup = BASE.replace(NEWLINE_A.replace(A, "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba") + "\n",
                           NEWLINE_A.replace(A, "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba") + "\n" + NEWLINE_A + "\n", 1)
        t.write_bytes(dup.encode("utf-8"))
        h = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, B)
        check("⑥ 两行 shadow_stand: 中止且文件不变", rc != 0 and "行数不是 1" in err and hashlib.sha256(t.read_bytes()).hexdigest() == h)
        # ⑦ sha 格式
        t.write_bytes(BASE.encode("utf-8"))
        h = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, "xyz")
        check("⑦ sha 格式不对: 中止且文件不变", rc != 0 and "64 位十六进制" in err and hashlib.sha256(t.read_bytes()).hexdigest() == h)
        # ⑧ 0xFF 损坏件
        t.write_bytes((BASE + "\n").encode("utf-8") + b"\xff\xff")
        h = hashlib.sha256(t.read_bytes()).hexdigest()
        rc, out, err = run(t, A)
        check("⑧ 含 0xFF: 中止且文件不变", rc != 0 and "0xFF" in err and hashlib.sha256(t.read_bytes()).hexdigest() == h)
    print("\n%s" % ("全部通过" if ok else "有失败项"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
