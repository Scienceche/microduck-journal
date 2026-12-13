# 调试记录 2026-12-12 — duck_work 迁 E 盘（C 盘 91% 满）

> 一句话：`C:\duck_work`（16G：两个 git 仓库 + 交叉工具链 + sysroot + 全部运维脚本）整体迁到
> `E:\duck_work`，115 个活件 231 处路径引用扫替，E 盘全量重编通过。**C 盘从此没有项目数据。**

## 为什么

C 盘 200G 用到 91%（剩 19G）；E 盘 254G 只用 17%（剩 213G）。duck_work 独占 16G。

## 为什么放 `E:\duck_work` 而不是工作区里面

`E:\c1349\复刻microduck` 是 sync.sh 的同步范围（每日推 GitHub 私仓）。工具链、构建产物、
训练日志这些不该进仓库——放工作区外面，名字镜像原样，最小化混淆。

## 迁移流程（脚本归档在 `microduck-journal/tools/migration/`）

1. **复制**：`robocopy C:\duck_work E:\duck_work /E /COPY:DAT /DCOPY:DAT`，1 分钟，349MB/s。
   第一次跑完 17 个"失败"——全是 sysroot 里 tar 解包留下的**断链符号链接**（`.so` 开发链接，
   目标文件 19 包清单里就没有，交叉编译从没用过它们，build 一直成功的原因）；robocopy 把
   它们落成 0 字节占位，功能等价。
2. **一个活文件**：`console_v167\...\logs\system-20261211-212112.log` 复制后还在长——昨天
   21:21 启动的官方 Console 遥测转发器（`console.py --dashboard`）还在后台跑，鸭子离线后它
   纯空转重试。`taskkill /T /F` 清掉进程树，补拷该目录。**教训：迁移前先查后台常驻进程。**
3. **校验（verify_copy.py）**：87192 文件 / 18.371GB 双侧对齐；两类已知差异各核销——
   A 类 17 断链→0 字节占位 17/17；B 类 `libffi-dev` 是 sysroot 里唯一**目录符号链接**，
   os.walk(followlinks=False) 看不见其内 20 个 HTML 文档而 robocopy 跟随链接拷成了实体
   目录（拷贝质量反而更好），20 个逐个回源哈希一致；抽样哈希 6 个全同（含已部署 mediad
   `3275fe71…`、官方控制台备份 `c755892f…`）。
4. **扫替（patch_paths.py）**：四种写法（`C:\duck_work`、`C:\\duck_work` 转义、`C:/duck_work`、
   `/c/duck_work`）×115 个活件 231 处。范围：duck_work 根 + ota/ 全部 + kissqy-firmware 的
   `.cargo/config.toml`（构建配置，git 仓库内唯一引用）+ 工作区 `sync.sh` + `AGENTS.md`。
   **不进**两个 git 仓库内部（除 config.toml，grep 证实无其他引用）、**不改**历史 journal
   文档（12-11/12 文档里的两处**活回退指针**单独更新，排坑叙事保留原路径）。
5. **功能验证**：`build_mediad.cmd`（已指向 E 盘）全量重编——RUSTFLAGS 里 sysroot 路径变了
   必然全量，正好把 zig 包装器/pkgconf/sysroot/cargo 一整条链从新位置跑通。
6. **删源**：编译通过后 `rmdir /s /q C:\duck_work`。

## 已知残留（备注，非问题）

- 两个 venv（`microduck_rl/.venv`、`bam/.venv`）的 `Scripts\*.exe` shebang 里烤死了 C 盘绝对
  路径——`.venv\Scripts\pip` 直呼会断，用 `.venv\Scripts\python -m pip` 不受影响；真坏了
  就重建 venv（RL 训练本来跑在 Linux 测试机上，本地 venv 是辅助）。
- 控制台遥测转发器要用时从 `E:\duck_work\console_v167\...` 重启（鸭子在线时才有意义）。
- journal 里 2026-10/11 月的**历史**文档里 C 盘路径保持原样——那是当时的事实记录。

## 新路径速记（给下个会话）

| 原 | 新 |
|---|---|
| `C:\duck_work\microduck_rl` | `E:\duck_work\microduck_rl` |
| `C:\duck_work\kissqy-firmware` | `E:\duck_work\kissqy-firmware` |
| `C:\duck_work\acceptance_pipeline.py` / `eval_getup.py` / `sim_bridge.py` / `deploy_verify.py` | `E:\duck_work\...` 同名 |
| `C:\duck_work\ota\`（ota_gate.py 等全部运维脚本） | `E:\duck_work\ota\` |
| SSH 密钥 `~/.ssh/id_ed25519_duck` | 不动（用户配置，在 C 盘用户目录） |

## 第二幕：Rust 工具链也搬了（用户确认"需要"）

`.cargo`（422MiB，18279 文件）+ `.rustup`（3.05GiB，851 文件）→ **`E:\rust\cargo` / `E:\rust\rustup`**。

**三处配置跟着走**：
1. 用户环境变量：`CARGO_HOME=E:\rust\cargo`、`RUSTUP_HOME=E:\rust\rustup`（注册表 User 层）；
2. 用户 PATH：`C:\Users\c1349\.cargo\bin` → `E:\rust\cargo\bin`——用 RegistryKey 原始值读改写
   （`ExpandString` 类型保住，PATH 里 `%USERPROFILE%\.dotnet\tools` 字面量不被展开固化）；
   **不用 `setx PATH`**（1024 字符截断风险）；
3. `build_mediad.cmd`：自包含声明三行（PATH 前插 E:\rust\cargo\bin + 两个 HOME）+ 两处
   llvm-ar 硬编码路径改指 `E:\rust\rustup\toolchains\...`（鸭子侧唯一的 .rustup 引用就是它）。

**坑（robocopy 退出码）**：`robocopy A B && robocopy C D` ——第一条"成功复制"返回 **1**，
cmd 的 `&&` 把非零当失败，**第二条静默没跑**（日志文件都不存在）。教训：robocopy 后别用
`&&` 串联，rc 0-7 都是成功；每条单独跑、各查各的日志。

**验证链（三步闭环，比预想多一步）**：
1. 两树数量/字节一致 + 抽样哈希 5 件（cargo/rustup/rustc/llvm-ar/settings.toml）全同 →
   冒烟（`where cargo` E 盘优先、`cargo --version`、`rustup show` 正常）；
2. E 盘工具链全量重编 mediad → `cargo_exit=0` 但产物 **`4f5f9ea4…` ≠ 在役 `3275fe71…`**。
   不猜：字符串取证（`probe_binary_paths.py`）——新二进制含 **766 处**
   `E:\rust\cargo\registry\src`、**0 处**旧 `C:\Users\...\.cargo\registry\src`：依赖 crate 的
   panic 位置字符串烤着 CARGO_HOME 注册表路径，路径变→字符串变→哈希变，功能等价；
3. **junction 探针定版铁证**：C 盘原件已删、`C:\Users\c1349\.cargo`/`.rustup` 换成指向
   `E:\rust` 的 junction（老路径全兼容），用**原始 C 盘式环境**（不设 HOME、原始路径、
   `junction_probe.cmd` 复刻 00:47 那次构建的全部条件）重编 → **精确复现
   `3275fe7140e77194fa10ec6ce55ab8e9b20703250989cd7210f1a39d734b9888`**，与鸭子在役件、
   迁移前 C 盘构建三方一致。E 工具链逐比特等价，结论坐实。

**迁移后的两个确定性锚点**（供下个会话对哈希）：
- `build_mediad.cmd`（走注册表环境）→ mediad `4f5f9ea4e61351b3…`（新基线，已验证两次）
- `junction_probe.cmd`（走 C 盘式路径）→ mediad `3275fe7140e77194…`（与鸭子在役件一致）
两者源码相同、运行等价，差异仅在 766 处路径字符串。**鸭子侧无需重推**：在役的
`3275fe71` 就是从这份源码编出的，探针已证。

**注意**：本会话已开的终端环境变量是旧的（注册表改前快照），build_mediad.cmd 靠自身
`set` 行免疫；新开终端/重启后一切自动生效。C 盘 `~\.cargo`/`~\.rustup` 现在是 junction，
**老习惯路径（含 venv shebang 里的 cargo 引用、任何硬编码）全部兼容**，venv pip 直呼也
恢复了。

## 第三幕：imu_build + 遗漏的 xpack 13.2.1（同日续）

用户点名 `C:\imu_build`（986K，STM32G031 IMU 固件工作目录 + 早期 RL 试验脚本）→ `E:\imu_build`。

顺藤摸出第二个漏网：**C 盘根目录 `C:\xpack-arm-none-eabi-gcc-13.2.1-1.1`（1.4G）**——
10 月固件的旧版工具链（journal 2026-10-09 有案：`make 不可用时直接抄 gcc 命令行`），
无任何活件引用（仅历史文档提及）→ 搬到 `E:\duck_work\` 与 15.2.1 并排，零扫替。

**验证链**：
- imu_build：49 文件**全量逐文件 sha256** 一致（小树全量比抽样硬）；14 处路径扫替
  （内部 6 个试验脚本 + `watch_status.py` 的 status.json 路径）；
- xpack13：5386 文件数量/大小一致 + 抽样哈希 + **E 盘 `--version` 可执行**（答 13.2.1）；
- **A/B 构建取证（这轮的真本事）**：用 Makefile `g031-dxl` 的原样 gcc 命令行从
  C/E 两盘各编一份 `imu_to_dxl.elf` → 哈希**不同**！没有糊弄过去：字节级 diff 定位到
  **仅 6 字节、单区间**，上下文是 `cc0BOnvt.o` vs `ccKQy21v.o`——**gcc 给 `.s` 启动文件
  生成的随机临时目标名**，烤进 ELF 符号表（STT_FILE）。同目录连编三次哈希互不相同
  （`aa97/3c80/1b06`）坐实这与位置无关、是配方天然不确定性。正确判据是：**全部差异
  字节落在 `cc<6随机>.o` 符号串内 = 6/6 全归因，位置无关性成立** → 删源。
  （若当初只对哈希就敢删源，会把"配方不确定性"误判成"迁移损坏"——和 Rust 那轮的
  766 处注册表路径字符串是同一课：哈希不等 ≠ 搬坏了，先取证再下结论。）

**删源**：`C:\imu_build`、`C:\xpack-arm-none-eabi-gcc-13.2.1-1.1` 均已删。

**C 盘根目录盘点残留**（未动，待用户拍板）：
- `C:\fr_work`（807M）：TraceForge 安装包 + `board.dsn` PCB 设计文件 + `fr-241.jar` +
  训练日志——内容像另一个项目（逆向/PCB），非鸭子工程，不擅自搬；
- `C:\swdist`（15M）：SolidWorks 2026 安装包，应用软件非项目数据；
- `C:\xt`（~0）：2023-11 半途而废的工具链空壳（空目录+README），可删可忽略。

迁移工具链全家（`tools/migration/`）：verify_copy / patch_paths / verify_rust /
probe_binary_paths / junction_probe.cmd / patch_imu_paths / ab_build_imu——下次
搬盘直接复用。

## 第四幕：用户拍板三项（同日续）

- `C:\fr_work`（807M，**31232 个文件**——TraceForge/PCB 另一项目）→ `E:\fr_work`：
  拷贝后**全量逐文件 sha256** 校验 31232/31232 一致（无活引用、无占用进程，零扫替）→ 删源。
- `C:\swdist`（SolidWorks 2026 安装包）：**用户明令删除**，未搬，直接 `rmdir /s /q`。
- `C:\xt`（2023-11 工具链空壳）：**用户明令删除**，直接 `rmdir /s /q`。

**迁移战役总账（12-12 当日）**：`duck_work` 16G + Rust 工具链 3.5G + xpack13 1.4G +
fr_work 0.8G + 零头——C 盘 91%(19G 可用) → **81%(39G 可用)**，净清出 **20G**。
E 盘新增 `E:\duck_work`/`E:\rust`/`E:\imu_build`/`E:\fr_work`，全部有校验链。
