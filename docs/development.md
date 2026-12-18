# 开发与验证

## 环境

| 环境 | 可执行工作 | 需要另行验证 |
| --- | --- | --- |
| Linux 云端 | Python、C++、合成数据、确定性流式实验、报告 | 真实设备时延与固定硬件计算性能 |
| Windows 本机 | 同一 DSP/Runner/编排；本地数据及工具 | Apple 音频与 App 构建 |
| macOS / macOS CI | 上述工作及后续 Xcode 构建 | 真机输入、物理显示时延 |
| iPhone/iPad | M2/M3 的实际音频、App 与整体时延 | 外部测量装置及测量不确定性 |

仓库不依赖某个 Coding Agent 模型，模型选择在会话环境中管理。
发布前的编译、测试与性能结论必须说明实际执行环境。

## 初始化

Python 3.11+、Git、CMake 3.25+、C++20 编译器是最低依赖。
Linux/macOS 云端可以执行：

```sh
sh tools/bootstrap-cloud.sh
python3 tools/dev.py check
```

初始化脚本只安装固定版本的 CMake 并检查环境。环境必须已经安装 GCC、Clang
或其他可用的 C++20 编译器；缺少时通过云端环境的安装配置补齐。
网络设置必须允许所需的软件包源。该脚本不配置账号、不创建服务、不安装 iOS 工具。
这提供可复现的入口，不表示已经部署或验证了某个用户云端 session。

Windows 使用 Python 和 Visual Studio 的 C++ 工作负载，在 C++ 开发者终端中运行，
确保 `cl`、SDK、头文件和链接库已初始化，并设置当前终端的
`CMAKE_GENERATOR=Ninja`。Windows 的固定构建依赖包含 Ninja。
已有 LLVM-MinGW + Ninja 的环境也可在当前终端设置
`CMAKE_GENERATOR=Ninja`、`CXX=clang++` 后执行相同入口，不需改全局配置。

```sh
python -m pip install -r requirements-dev.txt
python tools/dev.py doctor
python tools/dev.py check
```

`doctor` 导出 JSON；`ready_for_configure` 仅确认 Python/Git/CMake/CTest，
实际 C++20 编译器由 CMake configure 验证。初次 configure 后更换生成器或编译器，
应使用新的构建目录或先保存证据再清理旧构建缓存。

## 分步命令

```sh
python tools/dev.py configure
python tools/dev.py build
python tools/dev.py test
python tools/dev.py smoke
```

`test` 执行 CTest 和 Python 测试，并将原生 Runner 路径传入集成测试，不跳过原生集成。
单独执行 `python tools/python_tests.py` 时，未设置 `TWTUNER_RUNNER` 会显式跳过原生集成。

显式指定 Runner、配置和新的输出目录：

```sh
python tools/dev.py smoke --runner /absolute/path/twtuner_runner --config configs/scaffold-smoke.json --output artifacts/runs/example-001
```

Windows 可执行文件带 `.exe`。Visual Studio 多配置构建的 Runner 位于
`build/dev/benchmark/runner/Debug/`；单配置构建位于 `build/dev/benchmark/runner/`。
入口会自动找到两种位置。

默认 Runner 链接后，CMake 在可执行文件旁生成 `<可执行文件名>.build-info.json`，
其中的 `runner_sha256` 必须与实际文件匹配。显式指定 `--runner` 时不自动使用
默认构建信息，可通过 `--build-info` 提供对应记录。`manifest.json` 中的
`build_binding` 为 `sha256` 表示摘要匹配，为 `unknown` 表示没有构建记录，
为 `unverified` 表示提供了不含摘要的旧记录。摘要不符会终止本次运行。
`check` 的 Python 集成测试和 smoke 使用同一个选定的 Runner，CTest 始终检查 dev 构建。

DSP 可独立验证，不构建 Benchmark：

```sh
cmake -S . -B build/dsp-only -DTWTUNER_BUILD_BENCHMARK=OFF -DBUILD_TESTING=ON
cmake --build build/dsp-only --config Debug
ctest --test-dir build/dsp-only -C Debug --output-on-failure
```

## 运行证据

每次 smoke 独占创建一个新目录。配置文件按原始字节保存为 `config.json`，
其 SHA-256 与 `config_sha256` 一致。若有构建记录，也会归档为 `build-info.json`。
manifest 记录 commit/dirty 状态、配置与二进制 SHA-256、编译器/平台、随机种子、
原生命令及复现入口。初始提交前 `revision` 允许为 null；正式实验需有可追踪 revision。
`reproduce` 使用归档配置和构建记录，仍依赖原路径的解释器、工具及 Runner。

版本探测和主运行分别保存原始输出及诊断，文件为 `version.stdout.log`、
`version.stderr.log`、`observations.jsonl` 和 `runner.stderr.log`。
失败时 `summary.json` 给出失败阶段、错误、可用的非零退出码和是否超时。
尚未执行的阶段没有输出文件。可选的 `--timeout N` 分别限制版本探测和主运行
最多执行 N 秒，默认不限时。超时后保留已经写出的内容。

该输出不包含真实音高精度或音高响应时延指标。完整 M1 的数据版本、标注来源、
失败片段和评分结果将在对应规格制定后加入。

## 滚动观测历史

`smoke` 和 `check` 默认按音频时间保留最近 5 秒的观测，最多 2,048 条。
`--history-seconds` 接受有限的非负秒数，支持小数，设为 0 可关闭历史。
`--history-max-records` 接受正整数。下面两条命令分别扩大窗口和关闭历史。

```sh
python tools/dev.py smoke --history-seconds 10 --history-max-records 4096
python tools/dev.py smoke --history-seconds 0
```

每块一次输出时，按 `ceil(秒数 × 采样率 / 块长) + 1` 留出短尾块的余量。
48 kHz 下，128 点整块每 5 秒有 1,875 条观测，默认容量足够。
若块长减到 16 点，5 秒需要 15,000 条，建议将上限调至 16,384。
上限按需使用，增大它会提高最坏情况下的内存占用。

运行后查看 `summary.json` 的 `history.dropped_by_cap`。大于 0 表示部分观测
在到期前移出了内存窗口，原始文件和全程校验不受影响。有效参数随运行归档，
复现命令会沿用这组参数。详见[窗口边界及诊断字段](specs/scaffold-protocol.md#评价层的滚动窗口)。

## 观测校验的内存回归检查

`python tools/dev.py check` 包含一项 32,768 条观测的回归测试。它用
`tracemalloc` 检查校验阶段新增的 Python 分配峰值低于 512 KiB。
这个预算用于发现重新引入的全量读取或边界列表，不包含解释器、Runner 和生成测试数据的开销。

2026-12-18 在 Windows 11、Python 3.12.10、Clang 23.1.7 Debug 下，
用同一 Runner、相同配置分别运行三个版本的 `python tools/dev.py smoke`。
每组单独启动 Python 进程，约每 5 ms 读取一次 Windows 的峰值工作集计数器，
取观测到的最大值。以下单次测量只用于比较测试平台的内存规模。

| 样本数 | 块长 | 观测条数 | 原校验器（MiB） | 逐行校验（MiB） | 逐行校验加默认窗口（MiB） | 窗口峰值条数 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 128 | 8 | 21.49 | 22.26 | 23.50 | 8 |
| 1,000,000 | 128 | 7,813 | 29.01 | 21.63 | 23.48 | 1,876 |
| 1,000,000 | 16 | 62,500 | 79.94 | 21.78 | 23.57 | 2,048 |
| 1,000,000 | 1 | 1,000,000 | 942.51 | 21.74 | 23.57 | 2,048 |

后两组触及条数上限。表中数值包括 Python 解释器及导入模块，不能用差值推算窗口本身的大小。

复测时复制 `configs/scaffold-smoke.json`，按表设置 `sample_count` 和 `block_size`，
用 `python tools/dev.py smoke --config <配置副本>` 分别运行。比较各版本共有的摘要字段、
协议头及每条观测的确定性字段，单独检查 `processing_ns` 合法即可。
百万条是夹具的压力测试。原始文件仍随观测数增长，需要相应的磁盘空间。

## CI 与账号

CI 在 Linux、Windows、macOS 执行相同的 `check`，保存生成的证据。
Windows CI 显式初始化 MSVC，并通过 Ninja 构建，避免依赖未初始化的 NMake 环境。
CI 通过不代表 iOS 构建、真机测试或硬件性能验收通过。
CI 使用当前仓库的只读 job token，不复用本机个人凭据。

本机 GitHub 操作使用 [项目专用入口](../tools/README.md)。本机认证材料与
被忽略的 `AGENTS.md` 不会随 clone 传输；新环境需单独配置认证，并遵守
[研发规则](development-policy.md)及用户当前授权。
