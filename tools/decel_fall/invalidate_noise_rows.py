#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""作废环路探针里所有"噪声维"行 (2026-12-14 10:25), 让队列用修好的探针 (patch_loop_probe_leak.py) 重测。可重复执行。

为什么: loop_probe.build_env_over 的指令延迟覆盖会泄漏给同一进程里后面的变体 (probe_r17s_250.log 的"生效参数"为证) ——
  13 变体一次跑的候选, 噪声维 6 行里 5 行实际多带了 12 步延迟; 参照件的 2 行有色噪声也带。逐行追溯是哪一次进程测的太绕, 整维作废重测。
  环路 7 变体不动: 那里带延迟的变体本来就打算带延迟, 前三个变体之前没有任何延迟覆盖。
做什么: ① decel_fall/loop_probe*.json: 删掉名字以"速度观测"开头的行 (改前整份备份到 decel_fall/bak/noise_leak_<时间>/);
        ② verdicts/verdict_*.json: 删掉 probe_noise 一节 (summarize 重跑时会重写), 同样先备份。
只动这两类文件; 探针日志、回放、起身结果不碰。
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
VD = DF / "verdicts"
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BAK = DF / "bak" / ("noise_leak_" + STAMP)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    BAK.mkdir(parents=True, exist_ok=True)
    tot = 0
    for p in sorted(DF.glob("loop_probe*.json")):
        j = json.loads(p.read_text(encoding="utf-8"))
        rows = j.get("rows") or []
        keep = [r for r in rows if not str(r.get("name", "")).startswith("速度观测")]
        drop = [r["name"] for r in rows if str(r.get("name", "")).startswith("速度观测")]
        if not drop and not any(str(r.get("name", "")).startswith("速度观测") for r in rows):
            print("%-28s 没有噪声维行, 不动 (%d 行)" % (p.name, len(keep)))
            continue
        shutil.copy2(p, BAK / p.name)
        j["rows"] = keep
        j["noise_rows_invalidated"] = "2026-12-14 延迟覆盖泄漏 (patch_loop_probe_leak.py), 原行见 bak/%s/" % BAK.name
        p.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
        tot += len(drop)
        print("%-28s 删 %d 行: %s; 留 %d 行" % (p.name, len(drop), " | ".join(drop), len(keep)))
    print("共作废噪声维 %d 行; 备份 %s" % (tot, BAK))
    for p in sorted(VD.glob("verdict_*.json")):
        v = json.loads(p.read_text(encoding="utf-8"))
        if "probe_noise" not in v:
            continue
        shutil.copy2(p, BAK / p.name)
        v.pop("probe_noise")
        v["verdict"] = "INCOMPLETE" if v.get("verdict") != "FAIL" else "FAIL"
        v["noise_note"] = "噪声维已作废待重测 (2026-12-14 延迟覆盖泄漏)"
        p.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
        print("verdict %-22s 去掉 probe_noise (原 %d/6)" % (p.stem, 0))
    # 回读核对
    for p in sorted(DF.glob("loop_probe*.json")):
        rows = json.loads(p.read_text(encoding="utf-8"))["rows"]
        assert not any(str(r.get("name", "")).startswith("速度观测") for r in rows), p.name
    print("回读校验通过")


if __name__ == "__main__":
    main()
