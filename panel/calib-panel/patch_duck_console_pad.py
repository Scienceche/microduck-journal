#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修复中控台(:8090)仪表盘「手柄」卡片恒显 unknown(2026-12-14)。
根因: get_status() 在 busStatus 的舵机 joints 列表里找 'GameSir' 字符串——
数据源就是错的(手柄走蓝牙/padd, 永远不在舵机总线数据里), 条件永假 → 永远 unknown。
真信号: bluetoothctl devices Connected(实测 GameSir-Nova Lite 连接时输出设备行)。
顺带: 策略状态卡已确认接的是 busStatus.policy_enabled 真字段, 无需动。
守则纪律: 备份 → assert 锚点 → 替换 → grep 复核; 幂等(已打补丁则拒绝)。
在鸭子上以 root 运行本脚本, 然后重启 duck-console 服务。
"""
import shutil
import subprocess
import time
from pathlib import Path

SRC = Path("/opt/duck-calib/duck_console.py")

raw = SRC.read_text(encoding="utf-8")
assert "pad_status" not in raw, "补丁已存在, 拒绝重复打"

BAD = "'pad': 'connected' if any('GameSir' in str(j) for j in js) else 'unknown',"
GOOD = "'pad': pad_status(),"
assert raw.count(BAD) == 1, "坏行锚点不唯一: %d" % raw.count(BAD)

HELPER_ANCHOR = "def get_status():"
assert raw.count(HELPER_ANCHOR) == 1, "get_status 锚点不唯一"

HELPER = '''def pad_status():
    """手柄真实连接状态(2026-12-14 修复): 蓝牙有已连接设备 → connected。
    旧实现在 busStatus 舵机 joints 里找 'GameSir' 字符串——数据源就错了
    (手柄走蓝牙/padd, 不在舵机总线数据里), 条件永假, 卡片恒显 unknown。"""
    try:
        r = subprocess.run(["bluetoothctl", "devices", "Connected"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            return "connected"
    except Exception:
        pass
    return "disconnected"


'''

out = raw.replace(HELPER_ANCHOR, HELPER + HELPER_ANCHOR).replace(BAD, GOOD)

ts = time.strftime("%Y%m%d-%H%M%S")
bak = "%s.bak-padfix-%s" % (SRC, ts)
shutil.copy2(SRC, bak)
tmp = str(SRC) + ".new"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(out)
    f.flush()
    import os as _os
    _os.fsync(f.fileno())
import os as _os
_os.replace(tmp, SRC)

# ── 落盘复核(grep 原文件) ─────────────────────────────────────────────────
back = SRC.read_text(encoding="utf-8")
assert "pad_status()," in back and BAD not in back
assert back.count("def pad_status():") == 1
print("OK 手柄判定已修; 备份:", bak)

# 快速自检: 新函数直接调一次看返回值
r = subprocess.run(["/usr/bin/python3", "-c",
                    "import sys; sys.path.insert(0, '/opt/duck-calib'); "
                    "import importlib.util as u; spec=u.spec_from_file_location('dc','%s'); "
                    "m=u.module_from_spec(spec); spec.loader.exec_module(m); "
                    "print('pad_status() =', m.pad_status())" % SRC],
                   capture_output=True, text=True, timeout=30)
print(r.stdout.strip() or r.stderr.strip()[-300:])
