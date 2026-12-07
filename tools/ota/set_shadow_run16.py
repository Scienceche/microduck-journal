#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在鸭子上把 /etc/robot/feetech-ft5/robotd.toml 的 shadow_stand 切换到 run16@750 (38342156…)。

安全设计(沿用 add_shadow_stand.py, 防 0xFF 历史损坏):
  1. 原始文件断言: 无 0xFF、LF 行尾、存在 ["policy"] 段、恰有 1 行 "shadow_stand"、
     且候选 ONNX 在盘且实算 sha256 == 期望值。
  2. 内存构造确定性目标内容(仅替换 "shadow_stand" 这一行)。
  3. 写 .new 临时文件并逐字节比对。
  4. 备份原文件(校验备份哈希 == 原文件哈希) -> os.replace 原子替换 -> 读回逐字节比对。
  5. tomllib 双重解析: 除 shadow_stand 外 [policy] 其余所有键值逐一等于原文件, 且整文件其余段不变。
任何一步失败立刻中止, 原文件不动。
"""
import hashlib
import os
import re
import shutil
import time
import tomllib

TOML = "/etc/robot/feetech-ft5/robotd.toml"
NEW_SHA = "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba"
CANDIDATE = "/opt/robot/feetech-ft5-r5/models/%s/policy.onnx" % NEW_SHA
NEW_LINE = '"shadow_stand" = "%s"' % CANDIDATE

assert os.path.isfile(CANDIDATE), "候选 ONNX 不存在: %s" % CANDIDATE
cand_sha = hashlib.sha256(open(CANDIDATE, "rb").read()).hexdigest()
assert cand_sha == NEW_SHA, "候选 ONNX 实算哈希不符: %s" % cand_sha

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

shadow_idxs = [
    i for i in range(policy_start + 1, policy_end)
    if re.match(r'^\s*"shadow_stand"\s*=', lines[i])
]
assert len(shadow_idxs) == 1, '["policy"] 段内 shadow_stand 行数不是 1: %s' % shadow_idxs
idx = shadow_idxs[0]
old_line = lines[idx]
indent = re.match(r'^(\s*)"shadow_stand"\s*=', old_line).group(1)
assert old_line != indent + NEW_LINE, "shadow_stand 已经是目标值, 无需重复修改"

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
BAK = "%s.bak-shadow-run16-%s" % (TOML, ts)
shutil.copy2(TOML, BAK)
bak_sha = hashlib.sha256(open(BAK, "rb").read()).hexdigest()
assert bak_sha == orig_sha, "备份与原文件哈希不一致, 中止"

os.replace(NEW, TOML)
_dfd = os.open(os.path.dirname(TOML), os.O_RDONLY | os.O_DIRECTORY)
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
