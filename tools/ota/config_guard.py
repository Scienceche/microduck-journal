#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""config_guard: 核心配置的掉电"擦白"自愈守卫(2026-12-07)。

背景: robotd.toml 已三次被掉电写成全 0xFF(11-20/11-24/12-07)。根因 = 毫秒级断电
落在 SD 写入窗口 + ext4 commit=120 的长日志窗口。本脚本作为 robotd 的 ExecStartPre:
启动前校验三个核心配置, 坏了就从同目录 .golden 原子恢复, 坏件存证 .corrupt-<时间戳>。

职责边界(重要):
  - 只管**结构性损坏**: 全 0xFF / 空 / 非 UTF-8 / 解析失败 / 关键键缺失。
  - **不管内容漂移**: 外部写手改 codec 名(aic3104)或换策略路径是合法内容变更,
    由 zzzzz-padd 的条件式 sed 在本脚本之后处理, 这里不做 golden 覆盖。
  - 永远 exit 0: 自愈失败也交给 robotd 自己的明确报错, 不阻断单元。

用法:
  config_guard.py            # 校验+必要时自愈(ExecStartPre 用)
  config_guard.py --refresh  # 把当前(校验通过的)文件刷新进 golden(每次刻意改配置后手动跑)

写入卫生: 所有落盘 = tmp + fsync + os.replace + 目录 fsync(本文件即范本)。
"""
import json
import os
import sys
import time
import tomllib

BASE = "/etc/robot/feetech-ft5"
PROTECTED = [
    (BASE + "/robotd.toml", "robotd"),
    (BASE + "/hd1910-calibration.toml", "calib"),
    (BASE + "/pad-settings.json", "json"),
]


def log(msg):
    print("[config_guard] %s" % msg, flush=True)


def atomic_write(path, data):
    tmp = path + ".guardtmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
    dfd = os.open(os.path.dirname(path), os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def validate(path, kind, data):
    """返回 (ok, 原因)。"""
    if not data:
        return False, "空文件"
    if b"\xff" in data:
        n = data.count(b"\xff")
        return False, "含 0xFF 字节 %d/%d (闪存擦除态, 掉电写入丢失)" % (n, len(data))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        return False, "非 UTF-8: %s" % e
    if kind == "json":
        try:
            json.loads(text)
        except Exception as e:
            return False, "JSON 解析失败: %s" % e
        return True, ""
    try:
        parsed = tomllib.loads(text)
    except Exception as e:
        return False, "TOML 解析失败: %s" % e
    if kind == "robotd":
        policy = parsed.get("policy") or {}
        for key in ("stand", "walk", "shadow_stand"):
            if not policy.get(key):
                return False, "policy.%s 缺失" % key
    return True, ""


def golden_of(path):
    return path + ".golden"


def main():
    refresh = "--refresh" in sys.argv
    for path, kind in PROTECTED:
        golden = golden_of(path)
        try:
            data = open(path, "rb").read()
        except FileNotFoundError:
            log("跳过(文件不存在): %s" % path)
            continue
        ok, why = validate(path, kind, data)

        if refresh:
            if not ok:
                log("拒绝刷新 golden(现行文件损坏): %s — %s" % (path, why))
                sys.exit(1)
            atomic_write(golden, data)
            log("golden 已%s: %s (%d 字节)" % (
                "刷新" if os.path.exists(golden) else "创建", golden, len(data)))
            continue

        if not os.path.exists(golden):
            if ok:
                atomic_write(golden, data)
                log("golden 初始化: %s (%d 字节)" % (golden, len(data)))
            else:
                log("警告: %s 损坏且无 golden, 无法自愈 — %s" % (path, why))
            continue

        if ok:
            continue

        # ---- 损坏 → 存证 + 原子恢复 ----
        ts = time.strftime("%Y%m%d-%H%M%S")
        ev = "%s.corrupt-%s" % (path, ts)
        try:
            os.replace(path, ev)
            log("坏件已存证: %s — %s" % (ev, why))
        except OSError as e:
            log("存证失败(%s), 直接覆盖恢复: %s" % (e, path))
        gdata = open(golden, "rb").read()
        gok, gwhy = validate(path, kind, gdata)
        if not gok:
            log("golden 自身损坏, 不恢复: %s — %s" % (golden, gwhy))
            continue
        atomic_write(path, gdata)
        log("已从 golden 恢复: %s (%d 字节) — %s" % (path, len(gdata), why))

    sys.exit(0)


if __name__ == "__main__":
    main()
