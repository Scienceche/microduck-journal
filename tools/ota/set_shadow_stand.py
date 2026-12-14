#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""在鸭子上把 /etc/robot/feetech-ft5/robotd.toml 的 shadow_stand 切到指定候选 (2026-12-15; 由 set_shadow_run16.py 的 12-03 版参数化而来)。

用法 (在鸭子上): python3 set_shadow_stand.py --sha <候选 policy.onnx 的 sha256, 64 位十六进制>
                 [--toml /etc/robot/feetech-ft5/robotd.toml] [--models-root /opt/robot/feetech-ft5-r5/models]
本地自测:         python set_shadow_stand.py --sha <64hex> --toml <临时 toml> --models-root <临时目录> --no-model-check
改完之后 (PC 端编排脚本 shadow_stand.py 会做): config_guard.py --refresh 刷新金标 → 重启 robotd → journal 里核对 shadow policy loaded 那一行。

安全设计 (逐条沿用 set_shadow_run16.py, 防 robotd.toml 的 0xFF 历史损坏):
  1. 前置断言: sha 是 64 位十六进制; 候选 ONNX 在盘且实算 sha256 == 期望值 (--no-model-check 只给本地自测用);
     原始 toml 无 0xFF、LF 行尾、存在 ["policy"] 段、段内恰有 1 行 "shadow_stand"。
  2. 内存构造确定性目标内容 (仅替换 "shadow_stand" 这一行, 不做任何查找替换之外的改动)。
  3. 写 .new 临时文件 (fsync) 并逐字节比对。
  4. 备份原文件 (校验备份哈希 == 原文件哈希) → os.replace 原子替换 → 目录 fsync → 读回逐字节比对。
  5. tomllib 双重解析: 除 shadow_stand 外 [policy] 其余所有键值逐一等于原文件, 且整文件其余段不变。
任何一步失败立刻中止 (断言)。只有第 4 步 os.replace 之后读回比对失败才可能留下不一致 —— 那时会抛错并已留备份。
最后一行输出 JSON: {"ok": true, "backup": ..., "old": ..., "new": ..., "toml_sha256": ...} 供 PC 端解析。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import tomllib


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sha", required=True, help="候选 policy.onnx 的 sha256 (64 位十六进制)")
    ap.add_argument("--toml", default="/etc/robot/feetech-ft5/robotd.toml")
    ap.add_argument("--models-root", default="/opt/robot/feetech-ft5-r5/models")
    ap.add_argument("--no-model-check", action="store_true", help="不核对候选文件 (只给本地自测用)")
    a = ap.parse_args()
    sha = a.sha.strip().lower()
    assert re.fullmatch(r"[0-9a-f]{64}", sha), "sha 不是 64 位十六进制: %r" % a.sha[:80]
    TOML = a.toml
    CANDIDATE = "%s/%s/policy.onnx" % (a.models_root.rstrip("/"), sha)
    NEW_LINE = '"shadow_stand" = "%s"' % CANDIDATE
    if not a.no_model_check:
        assert os.path.isfile(CANDIDATE), "候选 ONNX 不存在: %s" % CANDIDATE
        cand_sha = hashlib.sha256(open(CANDIDATE, "rb").read()).hexdigest()
        assert cand_sha == sha, "候选 ONNX 实算哈希不符: %s" % cand_sha
        # 哈希链: 目录里的 manifest / runtime 也必须是这个 sha (守则 §2)
        d = os.path.dirname(CANDIDATE)
        man = json.load(open(os.path.join(d, "manifest.json"), encoding="utf-8"))
        run = json.load(open(os.path.join(d, "deployment-runtime.json"), encoding="utf-8"))
        assert man.get("onnx_sha256") == run.get("model_sha256") == sha, "候选包哈希链不自洽"
        assert man.get("slot") == "stand", "候选包不是 stand 槽: %r" % man.get("slot")

    orig_bytes = open(TOML, "rb").read()
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()

    assert b"\xff" not in orig_bytes, "原始文件里有 0xFF 字节, 中止"
    text = orig_bytes.decode("utf-8")
    assert "\r" not in text, "该文件应为 LF 行尾, 现在混入了 CR, 中止"

    lines = text.split("\n")
    policy_start = None
    for i, ln in enumerate(lines):
        if ln.strip() == '["policy"]':
            policy_start = i
            break
    assert policy_start is not None, '找不到 ["policy"] 段头'
    policy_end = len(lines)
    for i in range(policy_start + 1, len(lines)):
        if re.match(r"^\s*\[", lines[i]):
            policy_end = i
            break

    shadow_idxs = [i for i in range(policy_start + 1, policy_end) if re.match(r'^\s*"shadow_stand"\s*=', lines[i])]
    assert len(shadow_idxs) == 1, '["policy"] 段内 shadow_stand 行数不是 1: %s' % shadow_idxs
    idx = shadow_idxs[0]
    old_line = lines[idx]
    indent = re.match(r'^(\s*)"shadow_stand"\s*=', old_line).group(1)
    if old_line == indent + NEW_LINE:
        print(json.dumps({"ok": True, "changed": False, "old": old_line, "new": old_line, "toml_sha256": orig_sha}))
        return 0

    expected_lines = lines[:idx] + [indent + NEW_LINE] + lines[idx + 1:]
    expected = "\n".join(expected_lines).encode("utf-8")
    assert b"\xff" not in expected
    assert expected.count(b"shadow_stand") == 1

    NEW = TOML + ".new"
    with open(NEW, "wb") as f:
        f.write(expected)
        f.flush()
        os.fsync(f.fileno())   # rename 前不 fsync 在掉电时可能留 0xFF 擦除态(2026-12-07)
    back = open(NEW, "rb").read()
    assert back == expected, "临时文件写坏, 中止"

    ts = time.strftime("%Y%m%d-%H%M%S")
    BAK = "%s.bak-shadow-%s-%s" % (TOML, sha[:12], ts)
    shutil.copy2(TOML, BAK)
    bak_sha = hashlib.sha256(open(BAK, "rb").read()).hexdigest()
    assert bak_sha == orig_sha, "备份与原文件哈希不一致, 中止"

    os.replace(NEW, TOML)
    if os.name == "posix":
        _dfd = os.open(os.path.dirname(os.path.abspath(TOML)), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(_dfd)   # 目录项也要落盘, rename 才真正抗掉电(2026-12-07)
        finally:
            os.close(_dfd)
    final_bytes = open(TOML, "rb").read()
    final_sha = hashlib.sha256(final_bytes).hexdigest()
    assert final_bytes == expected, "替换后读回与期望内容不等! 备份在 " + BAK
    assert b"\xff" not in final_bytes

    before_all = tomllib.loads(text)
    with open(TOML, "rb") as f:
        after_all = tomllib.load(f)

    assert set(after_all) == set(before_all), "顶层段变化"
    for sec in before_all:
        if sec != "policy":
            assert after_all[sec] == before_all[sec], "段 %s 意外变化" % sec
    before_p, after_p = before_all["policy"], after_all["policy"]
    assert after_p["shadow_stand"] == CANDIDATE
    assert set(after_p) == set(before_p), "[policy] 键集合变化"
    for k in before_p:
        if k != "shadow_stand":
            assert after_p[k] == before_p[k], "键 %s 意外变化" % k

    print("OK 替换第 %d 行:" % (idx + 1))
    print("   旧: %s" % old_line)
    print("   新: %s" % (indent + NEW_LINE))
    print("OK 备份: %s (sha256 %s)" % (BAK, orig_sha[:16]))
    print("OK 原文件 sha256 %s -> 新文件 sha256 %s" % (orig_sha[:16], final_sha[:16]))
    print("OK tomllib 复核: 仅 shadow_stand 变更, 其余所有段与键逐一相同, 0xFF=0")
    print(json.dumps({"ok": True, "changed": True, "backup": BAK, "old": old_line, "new": indent + NEW_LINE,
                      "toml_sha256": final_sha, "line": idx + 1}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
