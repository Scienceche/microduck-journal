#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""把候选 stand 策略打成部署包目录 (2026-12-14 17:50) —— 只在本机 E:\duck_work\pkg_build\models\ 下生成, 不碰鸭子。

做法: 以在役 stand 部署包 (run16@750, 38342156…) 为模板, 复制它的 4 个 JSON, 换 policy.onnx, 改掉出处与哈希字段。
  能这么做的前提 (脚本里逐条断言): 同一个导出入口 (mjlab_microduck.export.run_export, 任务 Mjlab-StandUp-Flat-Backlash-MicroDuck)、
  同一份部署契约 (HOME / 观测 61 / 动作 14 / 无滤波), 所以 deployment-contract.json 原样不动。
守则 §2 的哈希链在这里先自检一遍: manifest.onnx_sha256 == runtime.model_sha256 == 文件实际哈希 == 目录名; manifest.task == contract.task。
可重复执行: 目标目录已存在且 onnx 字节相同 → 直接报告; 不同 → 报错退出 (不覆盖)。

用法:
  python make_stand_package.py --onnx cand/r17t_1250.onnx --ckpt <run 目录>\model_1250.pt --name standup_run17t_1250_handover
         --launcher E:\duck_work\launch_run17t.py --lineage "run17t: r17q_750 热启动 (2026-12-14_06-08-19 / model_750.pt)…" --recipe "…"
部署到鸭子仍然要用户在场、Token 现场输入 (getpass), 本脚本不做任何部署动作。
"""
import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(r"E:\duck_work\pkg_build\models")
TEMPLATE = ROOT / "38342156636d037d3a6023debea4f0f5e12884ab587fa5c33757014464be0cba"
TASK = "Mjlab-StandUp-Flat-Backlash-MicroDuck"


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--launcher", default="")
    ap.add_argument("--lineage", default="")
    ap.add_argument("--recipe", default="")
    args = ap.parse_args()
    onnx_path, ckpt = Path(args.onnx).resolve(), Path(args.ckpt).resolve()      # 不叫 onnx: 下面 try 里 `import onnx` 会把同名局部变量绑成模块
    assert onnx_path.is_file() and ckpt.is_file(), (onnx_path, ckpt)
    for f in ("manifest.json", "deployment-contract.json", "deployment-runtime.json", "model-info.json", "policy.onnx"):
        assert (TEMPLATE / f).is_file(), "模板缺 %s" % f
    man = json.loads((TEMPLATE / "manifest.json").read_text(encoding="utf-8"))
    con = json.loads((TEMPLATE / "deployment-contract.json").read_text(encoding="utf-8"))
    run = json.loads((TEMPLATE / "deployment-runtime.json").read_text(encoding="utf-8"))
    info = json.loads((TEMPLATE / "model-info.json").read_text(encoding="utf-8"))
    old = man["onnx_sha256"]
    assert old == run["model_sha256"] == info["onnx_sha256"] == sha256(TEMPLATE / "policy.onnx") == TEMPLATE.name, "模板自身哈希链就不对"
    assert man["task"] == con["task"] == TASK and man["slot"] == "stand" and con["input_dim"] == 61 and con["output_dim"] == 14
    assert con["action_filter"]["enabled"] is False, "模板契约带滤波, 与本脚本假设不符"

    new = sha256(onnx_path)
    try:
        import onnx  # noqa: F401  (装了就查输入输出维度; 没装就只靠契约)
        g = onnx.load(str(onnx_path), load_external_data=False).graph
        dims = [[d.dim_value or d.dim_param for d in v.type.tensor_type.shape.dim] for v in list(g.input) + list(g.output)]
        print("ONNX 输入/输出维度: %s" % dims)
        assert len(g.input) == 1 and len(g.output) == 1 and dims[0][-1] == 61 and dims[1][-1] == 14, dims
    except ImportError:
        print("(venv 里没有 onnx 包, 跳过维度检查; 导出入口与在役件相同)")

    dst = ROOT / new
    if dst.exists():
        same = (dst / "policy.onnx").is_file() and sha256(dst / "policy.onnx") == new
        print("目标目录已存在: %s (%s)" % (dst, "onnx 相同, 不重复生成" if same else "onnx 不同 —— 不覆盖, 请人工处理"))
        return 0 if same else 2
    dst.mkdir()
    for f in ("deployment-contract.json", "deployment-runtime.json", "manifest.json", "model-info.json"):
        shutil.copy2(TEMPLATE / f, dst / f)
    shutil.copy2(onnx_path, dst / "policy.onnx")

    it = int(ckpt.stem.split("_")[-1])
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    man["name"] = args.name
    man["description"] = ("复刻机 stand 槽候选 (松杆交接): %s; 模板 = 在役 stand 包 run16@750 的契约, 只换策略; 离线数字只是上机资格, 真机行为评测才是裁判。"
                          "未部署。" % args.name)
    man["training"] = {"task_id": TASK, "repo": "pollen-robotics/microduck_rl", "checkpoint": it, "source_file": str(ckpt),
                       "source_file_sha256": sha256(ckpt), "launcher": args.launcher, "warm_start": args.lineage, "note": args.recipe}
    man["checkpoint"] = str(ckpt)
    man["model_origin"] = {"tool": "microduck_rl rsl_rl PPO, launcher %s (不是 Training Studio)" % (args.launcher or "?"), "task": TASK,
                           "lineage": args.lineage, "recipe": args.recipe, "selected_iteration": it,
                           "export": "decel_fall/export_cand.py → mjlab_microduck.export.run_export", "packaged": now,
                           "template_package": old, "training_snapshot_sha256": "沿用模板值, 候选训练用环境变量覆盖配方, 未重算"}
    man["onnx_sha256"] = new
    man["deployment_verified"] = False
    man["source_revision"] = "候选: 训练仓库工作区 + 环境变量配方, 见 training.note"
    man["export_source_revision"] = man["source_revision"]
    run["model_sha256"] = new
    run["source_iteration"] = it
    run["provenance"] = "候选包 %s: training_step / num_steps_per_env 沿用模板值未重算; 出处见 manifest.model_origin" % args.name
    info = {"name": args.name, "source_filename": ckpt.name, "onnx_sha256": new,
            "purpose": "stand 槽候选 (松杆交接), 未部署; 上机 2×2 对照的候选臂, 必须用户在场"}
    (dst / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    (dst / "deployment-runtime.json").write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    (dst / "model-info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    # 回读自检 (不信任上面的写入过程)
    m2 = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
    c2 = json.loads((dst / "deployment-contract.json").read_text(encoding="utf-8"))
    r2 = json.loads((dst / "deployment-runtime.json").read_text(encoding="utf-8"))
    i2 = json.loads((dst / "model-info.json").read_text(encoding="utf-8"))
    f2 = sha256(dst / "policy.onnx")
    assert m2["onnx_sha256"] == r2["model_sha256"] == i2["onnx_sha256"] == f2 == new == dst.name, "哈希链不自洽"
    assert m2["task"] == c2["task"] == TASK and c2 == con, "契约被改动或任务不一致"
    for f in ("deployment-runtime.json", "model-info.json"):
        assert old not in (dst / f).read_text(encoding="utf-8"), "%s 里还留着模板的哈希" % f
    mt = (dst / "manifest.json").read_text(encoding="utf-8")
    # manifest.json 里模板哈希只应出现在 model_origin.template_package (出处) 这一处
    assert mt.count(old) == 1 and ('"template_package": "%s"' % old) in mt, "manifest.json 里模板哈希应只在 template_package 一处, 实际 %d 处" % mt.count(old)
    assert sorted(x.name for x in dst.iterdir()) == sorted(x.name for x in TEMPLATE.iterdir()), "文件清单与模板不一致"
    print("已生成候选 stand 部署包 (未部署): %s" % dst)
    print("  policy.onnx sha256 = %s" % f2)
    print("  checkpoint = %s (sha256 %s…)" % (ckpt, sha256(ckpt)[:16]))
    print("  契约 = 模板原样 (任务 %s, 观测 %d / 动作 %d, HOME 同在役 stand 包)" % (TASK, c2["input_dim"], c2["output_dim"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
