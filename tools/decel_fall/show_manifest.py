import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
root = Path(r"E:\duck_work\pkg_build\models")
for pre in sys.argv[1:]:
    d = next(p for p in root.iterdir() if p.name.startswith(pre))
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    print("=====", d.name[:12], "files:", sorted(x.name for x in d.iterdir()))
    for k in ("name", "task", "slot", "kind", "entry_pose", "action_scale", "action_filter", "required_policy_settings",
              "home", "home_q", "training_action_scale", "runtime_execution_profile", "zero_command_padding", "command"):
        if k in m:
            print("  %-28s %s" % (k, json.dumps(m[k], ensure_ascii=False)[:420]))
    print("  other keys:", [k for k in m if k not in ("name", "task", "slot", "kind", "entry_pose", "action_scale", "action_filter",
          "required_policy_settings", "home", "home_q", "training_action_scale", "runtime_execution_profile", "zero_command_padding", "command")])
