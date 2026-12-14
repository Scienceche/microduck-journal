import py_compile
from pathlib import Path
P = Path(r"E:\duck_work\decel_fall\handover_openloop.py")
s = P.read_text(encoding="utf-8")

def rep(old, new):
    global s
    assert s.count(old) == 1, (old[:60], s.count(old))
    s = s.replace(old, new)

rep('BB2TR = {', '# wire 序的 HOME (黑匣子 q/tg 是 wire 序: 嘴在 9, 右腿四个关节在 10..13 = 训练序 9..12, 右踝没记)\nHOME_W_WIRE = HOME_W[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]\nHOME_S_WIRE = HOME_S[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12]]\nBB2TR = {')
rep('    lo, hi = B[m - span].get("wall"), B[m + span].get("wall")\n',
    '    if (m - span) not in B or (m + span) not in B:\n        return 0.06 * span\n    lo, hi = B[m - span].get("wall"), B[m + span].get("wall")\n')
rep('    q_rel = w2t(B[m]["q"] - HOME_S)\n', '    q_rel = w2t(B[m]["q"]) - HOME_S\n')
rep('                    last = w2t((B[i - 1]["tg"] - HOME_W) * B[i - 1]["v"])\n', '                    last = w2t((B[i - 1]["tg"] - HOME_W_WIRE) * B[i - 1]["v"])\n')
rep('                    last = w2t((B[m - 1]["tg"] - HOME_S) * B[m - 1]["v"])\n', '                    last = w2t((B[m - 1]["tg"] - HOME_S_WIRE) * B[m - 1]["v"])\n')
rep('                R[k] = w2t((B[m]["tg"] - HOME_S) * B[m]["v"])\n', '                R[k] = w2t((B[m]["tg"] - HOME_S_WIRE) * B[m]["v"])\n')
rep('                             last0=w2t((B[i - 1]["tg"] - HOME_W) * B[i - 1]["v"]), B0=(fs, i)))\n',
    '                             last0=w2t((B[i - 1]["tg"] - HOME_W_WIRE) * B[i - 1]["v"]), B0=(fs, i)))\n')
rep('            last = w2t((B[m - 1]["tg"] - HOME_S) * B[m - 1]["v"])\n            p = net(inputs(B, m, vel_kind, gyro_on, last)[None, :])[0]\n            r = w2t((B[m]["tg"] - HOME_S) * B[m]["v"])\n',
    '            last = w2t((B[m - 1]["tg"] - HOME_S_WIRE) * B[m - 1]["v"])\n            p = net(inputs(B, m, vel_kind, gyro_on, last)[None, :])[0]\n            r = w2t((B[m]["tg"] - HOME_S_WIRE) * B[m]["v"])\n')
P.write_text(s, encoding="utf-8")
py_compile.compile(str(P), doraise=True)
c = P.read_text(encoding="utf-8")
assert "HOME_W_WIRE" in c and "HOME_S_WIRE" in c and c.count("HOME_W_WIRE") == 3 and c.count("HOME_S_WIRE") == 4, (c.count("HOME_W_WIRE"), c.count("HOME_S_WIRE"))
print("ok")
