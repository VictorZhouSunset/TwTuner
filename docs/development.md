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

DSP 可独立验证，不构建 Benchmark：

```sh
cmake -S . -B build/dsp-only -DTWTUNER_BUILD_BENCHMARK=OFF -DBUILD_TESTING=ON
cmake --build build/dsp-only --config Debug
ctest --test-dir build/dsp-only -C Debug --output-on-failure
```

## 运行证据

每次 smoke 创建一个新目录并保存 `manifest.json`、`config.json`、
`observations.jsonl`、`runner.stderr.log` 和 `summary.json`。
manifest 记录 commit/dirty 状态、配置与二进制 SHA-256、编译器/平台、随机种子、
原生命令及复现入口。初始提交前 `revision` 允许为 null；正式实验需有可追踪 revision。
协议失败保留原始输出与失败摘要，既有目录不会被覆盖。

该输出不包含真实音高精度或音高响应时延指标。完整 M1 的数据版本、标注来源、
失败片段和评分结果将在对应规格制定后加入。

## CI 与账号

CI 在 Linux、Windows、macOS 执行相同的 `check`，保存生成的证据。
Windows CI 显式初始化 MSVC，并通过 Ninja 构建，避免依赖未初始化的 NMake 环境。
CI 通过不代表 iOS 构建、真机测试或硬件性能验收通过。
CI 使用当前仓库的只读 job token，不复用本机个人凭据。

本机 GitHub 操作使用 [项目专用入口](../tools/README.md)。本机认证材料与
被忽略的 `AGENTS.md` 不会随 clone 传输；新环境需单独配置认证，并遵守
[研发规则](development-policy.md)及用户当前授权。
