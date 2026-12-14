import sys
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, r"E:\duck_work\microduck_rl\src")
sys.path.insert(0, r"E:\duck_work\microduck_rl\scripts")
import velstand_bench as vb
env = vb.build_env(2, "cpu", 0)
env.reset()
r = env.scene["robot"]
print("WRITE_METHODS", [a for a in dir(r) if "write_root" in a])
import inspect
for a in [a for a in dir(r) if "write_root" in a and "veloc" in a]:
    print(a, inspect.signature(getattr(r, a)))
q = r.data.root_link_quat_w
print("QUAT_SHAPE", tuple(q.shape), "QVEL_SHAPE", tuple(env.sim.data.qvel.shape), "NENV", env.num_envs)
