# TwTuner

面向小提琴音准练习的 iOS App 研发项目。核心目标是**低延迟的有效音准反馈**与
**高精度音高分析**，通过可复现的实验判断算法与工程方案。

当前处于 **M1 工程起始阶段**：已建立 C++20 接口骨架、原生流式 Runner、
Python 编排、证据导出和 CI。`null-fixture` 仅验证管线，不检测音高，
不提供准确率或时延基线。iOS 实现安排在 M2。

## 开始开发

需要 Python 3.11+、Git、CMake 3.25+ 和 C++20 编译器。
Python 编排代码仅依赖标准库，无需先安装项目包。

```sh
python -m pip install -r requirements-dev.txt
python tools/dev.py doctor
python tools/dev.py check
```

Windows 使用 Visual Studio C++ 开发者终端，并在当前终端设置 `CMAKE_GENERATOR=Ninja`；
Linux/macOS 使用系统的 GCC/Clang。
可通过 `CMAKE_GENERATOR` 和 `CXX` 选择其他已安装的构建工具链。
环境初始化与故障排查见[开发指南](docs/development.md)。

`check` 执行配置、构建、C++/Python 测试和一次管线检查。
每次运行将独立证据写入 `artifacts/runs/<run-id>/`，包括版本信息、配置、
原始 JSONL 和结果摘要；不会覆盖既有运行。

## 文档与模块

| 内容 | 入口 |
| --- | --- |
| 项目目标与 M1–M4 路线 | [项目计划](docs/project-plan.md) |
| 模块边界、依赖与分析路径 | [架构说明](docs/architecture.md) |
| 本机、云端及 CI 执行命令 | [开发指南](docs/development.md) |
| 自主执行、验收独立性和证据要求 | [研发规则](docs/development-policy.md) |
| 当前可运行协议与后续规格 | [规格目录](docs/specs/README.md) |
| 单仓库决策 | [ADR 0001](docs/decisions/0001-monorepo.md) |
| 本机专属 GitHub 入口 | [工具说明](tools/README.md) |

`dsp/` 只定义平台无关算法接口；`benchmark/` 持有输入供给、测量与编排；
`datasets/`、`reference/`、`experiments/` 和 `ios/` 明确记录各自的后续职责。

`AGENTS.md` 与 `tmp/` 是本地材料，按项目约定不提交。
构建产物、大型音频和实验输出也不进入 Git。新 clone 不包含本机账号凭据；
云端使用自己的工具链和经核验的认证配置。
