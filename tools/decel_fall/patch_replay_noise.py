#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补丁 (2026-12-14 07:20): real_state_replay.py 加 关节速度观测噪声 选项 (--jv / --ou-tau / --seed)。

为什么: 回放门之前只在"仿真舵机增益 ×2 + 延迟常数 12 步"下跑, 而这两个值已被走线真机划掉(12-14 记录 8.1:
  真机等效增益 ≲1.6×、延迟 ≲6 步)。现在最接近真机的条件是"速度观测噪声 σ≈2.5 + 标称舵机"(8.3, 未实测)。
  要回答: 把 11 次真机减速摔的交接状态放回仿真, 加上这个噪声, 仿真能不能复现"摔的摔、没摔的不摔"。
  能 → 回放 + 噪声就是真机口径的验收门; 不能 → 仿真还缺真机的触发条件, 得等上机全速率记录。
默认值 jv=0 与改前完全相同 (verdict 流水线的 replay 步骤不受影响)。
守则: 落盘 .py 执行; 每处锚点 assert 恰好 1 次; 备份; py_compile; 打完 grep 复核。
用法: python patch_replay_noise.py
"""
import py_compile
import shutil
import sys
from datetime import datetime
from pathlib import Path

P = Path(r"E:\duck_work\decel_fall\real_state_replay.py")

EDITS = [
    # ① 带噪声的网络包装 (hg.Net 外面只给速度观测槽 [20:34] 加噪)
    ('''def quat_from_gravity(gb):
''',
     '''class NoisyNet(hg.Net):
    """hg.Net + 关节速度观测噪声 (2026-12-14): 只加在 actor 观测的速度槽 [20:34], 口径同
    decel_capture_gate.WrappedNet —— ou_tau=0 白噪声, ou_tau>0 为 AR(1) 有色 (dt=20ms)。
    真机速度观测噪声没实测 (黑匣子没记速度); 这里用来问: 真机减速摔的交接状态 + σ2.5 噪声,
    仿真能不能复现真机的"摔的摔、没摔的不摔"。"""

    def __init__(self, fn, home_net, home_env, dev, jv, ou_tau):
        super().__init__(fn, home_net, home_env, dev)
        self.jv, self.ou_tau, self.ou = float(jv), float(ou_tau), None

    def act(self, obs, zero_last=False):
        o = obs.clone()
        if self.jv > 0:
            if self.ou is None:
                self.ou = torch.zeros_like(o[:, 20:34])
            if self.ou_tau > 0:
                rho = float(torch.exp(torch.tensor(-0.02 / self.ou_tau)))
                self.ou = rho * self.ou + float((1 - rho * rho) ** 0.5) * self.jv * torch.randn_like(self.ou)
                o[:, 20:34] += self.ou
            else:
                o[:, 20:34] += torch.randn_like(o[:, 20:34]) * self.jv
        return super().act(o, zero_last)


def quat_from_gravity(gb):
'''),
    # ② 命令行参数
    ('''    ap.add_argument("--lag", default=None, help="仿真执行器指令延迟(物理步) 'lo,hi'; 相等即常数。默认不改")
    a = ap.parse_args()
''',
     '''    ap.add_argument("--lag", default=None, help="仿真执行器指令延迟(物理步) 'lo,hi'; 相等即常数。默认不改")
    ap.add_argument("--jv", type=float, default=0.0, help="关节速度观测噪声 std(rad/s); 0=不加(默认, 与以前相同)")
    ap.add_argument("--ou-tau", type=float, default=0.0, help="速度观测噪声 AR(1) 相关时间(s); 0=白噪声")
    ap.add_argument("--seed", type=int, default=0, help="噪声随机种子")
    a = ap.parse_args()
    assert a.jv >= 0 and a.ou_tau >= 0, (a.jv, a.ou_tau)
    torch.manual_seed(a.seed)
    if a.jv > 0:
        over += "_jv%g%s_s%d" % (a.jv, ("_ou%g" % a.ou_tau) if a.ou_tau > 0 else "", a.seed)
        print("速度观测噪声: σ=%g rad/s, τ=%g s, seed=%d (只加在 actor 观测速度槽)" % (a.jv, a.ou_tau, a.seed), flush=True)
'''),
    # ③ 网络构造
    ('''    net = hg.Net(dg.DualOnnxMLP(a.onnx or str(hg.STAND), DEV), home_stand, home_env, DEV)   # 原生: 观测原样进, 输出原样出
''',
     '''    _fn = dg.DualOnnxMLP(a.onnx or str(hg.STAND), DEV)
    net = (NoisyNet(_fn, home_stand, home_env, DEV, a.jv, a.ou_tau) if a.jv > 0
           else hg.Net(_fn, home_stand, home_env, DEV))   # 原生: 观测原样进, 输出原样出; --jv>0 时速度观测槽加噪
'''),
    # ④ 结果 json 记下噪声口径
    ('''        sim_override=dict(kp=a.kp, act_lag=(tuple(int(v) for v in a.lag.split(",")) if a.lag else None)),
''',
     '''        sim_override=dict(kp=a.kp, act_lag=(tuple(int(v) for v in a.lag.split(",")) if a.lag else None),
                          jv_noise=a.jv, ou_tau=a.ou_tau, seed=a.seed),
'''),
]


def main():
    s = P.read_text(encoding="utf-8")
    if "class NoisyNet" in s:
        print("已经打过, 不重复:", P)
        return
    bak = P.with_name(P.name + ".bak-noise-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(P, bak)
    for old, new in EDITS:
        assert s.count(old) == 1, "锚点应恰好 1 次: %r (%d)" % (old[:60], s.count(old))
        s = s.replace(old, new)
    P.write_text(s, encoding="utf-8")
    py_compile.compile(str(P), doraise=True)
    chk = P.read_text(encoding="utf-8")
    for key in ("class NoisyNet", '"--jv"', '"--ou-tau"', '"--seed"', "NoisyNet(_fn, home_stand", "jv_noise=a.jv", "torch.manual_seed(a.seed)"):
        assert key in chk, key
    print("已打补丁: %s (备份 %s)" % (P, bak.name))


if __name__ == "__main__":
    sys.exit(main())
