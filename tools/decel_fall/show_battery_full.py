#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""只读 (2026-12-14 17:39): 交接电池的完整字段横向表 —— 以前只看了 摔 / 翻转 / 抖动, 漏了 起始倾角 / 末尾倾角 / 末尾前速 / 腿动作最大。
用法: python show_battery_full.py [噪声]      噪声 = 训练 (默认) | 有色 | 无
取数: decel_fall/handover_battery_<存点>_<tag>_1_256.json 的 battery_交接态 (r17q_750 是旧文件名前缀, 2026-12-14 09:25 更正过);
      在役件基线 = verify_handover_reset_<tag>_1_256.json。
  起始倾角中位: 交接态刚交到 stand 槽那一帧的躯干倾角 (各候选用同一套重置分布, 应基本相同 —— 不同就说明不是同一批起点)
  最大倾角中位: 1.5 s 内每个 env 的倾角峰值再取中位。摔 = 倾角 >45° 持续 0.5 s; 所以"最大倾角 50 多度但摔率 1%"= 栽过 45° 又在 0.5 s 内拉回来
  末尾前速: 1.5 s 末的前向速度中位 (m/s); 越接近 0 = 停得越干脆
"""
import json
import sys
from pathlib import Path

DF = Path(r"E:\duck_work\decel_fall")
TAGS = {"训练": "1.0-8.0", "有色": "4.0-4.0", "无": "base"}
ORDER = [("在役", "verify_handover_reset_%s_1_256.json")]
ORDER += [(s, "verify_handover_reset_handover_battery_%s_%%s_1_256.json" % s) for s in ("r17q_750",)]
ORDER += [(s, "handover_battery_%s_%%s_1_256.json" % s) for s in (
    "r17k_250", "r17k_500", "r17m_250", "r17m_500", "r17n_500", "r17q_250", "r17q_500", "r17q_1000", "r17r_250", "r17r_500", "r17r_750",
    "r17s_250", "r17s_500", "r17s_750", "r17s_1000", "r17s_1250", "r17s_1499",
    "r17t_250", "r17t_500", "r17t_750", "r17t_1000", "r17t_1250", "r17t_1499")]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tag = TAGS[sys.argv[1] if len(sys.argv) > 1 else "训练"]
    print("交接电池 [%s噪声]  battery_交接态 (每行 256 env 里落在交接态的那些, 1.5 s = 75 步)" % (
        sys.argv[1] if len(sys.argv) > 1 else "训练"))
    print("  %-9s %5s %6s | %6s %6s %6s %6s | %6s %6s" % ("存点", "n", "摔%", "翻转%", "起始°", "最大°", "末尾°", "末速", "腿动作"))
    for stem, pat in ORDER:
        p = DF / (pat % tag)
        if not p.is_file():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        b = d.get("battery_交接态") or {}
        if not b:
            continue
        print("  %-9s %5d %6.1f | %6.1f %6.1f %6.1f %6.1f | %6.2f %6.2f  抖动 %.3f  (%s)" % (
            stem, b["n"], b["fell_pct"], b["chat_flip_pct"], b["init_tilt_p50"], b["max_tilt_p50"], b["final_tilt_p50"],
            b["final_speed_p50"], b["max_abs_a"], b["chat_p50"], d.get("timestamp", "")[5:16]))


if __name__ == "__main__":
    main()
