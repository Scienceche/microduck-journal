import sys
sys.path.insert(0, r"E:\duck_work\bam")
sys.path.insert(0, r"E:\duck_work\microduck_rl\src")
import mjlab_microduck.tasks  # noqa
from mjlab.envs import ManagerBasedRlEnv
from mjlab.tasks.registry import load_env_cfg
cfg = load_env_cfg("Mjlab-VelStand-Rough-Backlash-MicroDuck", play=True)
cfg.scene.num_envs = 1; cfg.seed = 0
env = ManagerBasedRlEnv(cfg=cfg, device="cpu")
sim, model = env.sim, env.sim.model
print("SIM_TYPE", type(sim).__name__)
print("SIM_ATTRS", [a for a in dir(sim) if not a.startswith("_")])
print("MODEL_ATTRS", [a for a in dir(model) if "name" in a.lower() or "nbody" in a.lower() or "mass" in a.lower() or a in ("nmesh", "ngeom")])
r = env.scene["robot"]
print("ROBOT_ATTRS", [a for a in dir(r) if "body" in a.lower() or "spec" in a.lower()])
print("ROBOT_DATA_ATTRS", [a for a in dir(r.data) if "mass" in a.lower() or "body_pos" in a.lower() or "com" in a.lower()])
