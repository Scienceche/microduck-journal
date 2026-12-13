#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 robotd.toml 追加 [media] 段: 1080p30 + 4Mbps 起步(优化画面)。
守则流程: 备份 -> 内存构造 -> tmp+fsync -> os.replace -> 读回复核 -> config_guard --refresh。
"""
import hashlib
import os
import shutil
import subprocess
import time

TOML = "/etc/robot/feetech-ft5/robotd.toml"
MEDIA = '''["media"]
"quality" = "1080p30"
"bitrate" = 4000000
'''

orig = open(TOML, "rb").read()
assert b"\xff" not in orig
text = orig.decode("utf-8")
assert "[media]" not in text and '"media"' not in text, "已有 media 段, 不追加"

new_text = text.rstrip("\n") + "\n\n" + MEDIA
new = new_text.encode("utf-8")
assert b"\xff" not in new

ts = time.strftime("%Y%m%d-%H%M%S")
bak = TOML + ".bak-media-%s" % ts
shutil.copy2(TOML, bak)
assert open(bak, "rb").read() == orig

tmp = TOML + ".new"
with open(tmp, "wb") as f:
    f.write(new)
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, TOML)
dfd = os.open(os.path.dirname(TOML), os.O_RDONLY | os.O_DIRECTORY)
os.fsync(dfd)
os.close(dfd)

back = open(TOML, "rb").read()
assert back == new, "落盘不符"

# tomllib 复核: media 段可解析且值正确, 其余键不变
import tomllib
cfg = tomllib.loads(back.decode("utf-8"))
media = cfg["media"]
assert media["quality"] == "1080p30" and media["bitrate"] == 4000000
before = tomllib.loads(text)
assert set(cfg) == set(before) | {"media"}, "顶层段意外变化"
for sec in before:
    assert cfg[sec] == before[sec], "段 %s 变化" % sec
print("OK [media] 已追加: 1080p30 / 4Mbps; 备份:", bak)

r = subprocess.run(["python3", "/opt/duck/ota/config_guard.py", "--refresh"],
                   capture_output=True, text=True)
print(r.stdout.strip())
assert "golden 已刷新: /etc/robot/feetech-ft5/robotd.toml.golden" in r.stdout
