# Scaffold Protocol — scaffold-v1

用途：检查原生输入供给、算法接线、平台记录音频边界和证据导出。
输入是 `scaffold-silence-v1`，算法是 `null-fixture`；不接受真实算法或评价数据集。
接口是初稿，后续生产协议必须独立版本化。

## 输入

`configs/scaffold-smoke.json` 固定 schema、fixture、dataset 和 seed=0。
sample rate、总样本数与块大小为 1–1,000,000 的整数；拒绝布尔值及未知字段。
音频为 float 单声道零值。块按顺序释放，最后不足整块时仍须供给和记录。

## 原生输出

stdout 是 JSONL。第一行 `type=run` 必须准确回显 schema、fixture、dataset、
采样率、总样本数和块大小。后三项必须以 JSON 整数回显，布尔值和浮点数即使
数值相等也不接受。后续每块输出一个 `type=estimate`：

| 字段 | 含义 |
| --- | --- |
| `available_sample` | Runner 持有的已释放音频排他边界；不是算法自行声明的可用时间 |
| `audio_sample` | 夹具对应的最后一个已释放样本，等于 available_sample−1 |
| `frequency_hz` | 固定为 null，无音高估计 |
| `confidence` | 固定为 0 |
| `processing_ns` | Runner 用独立单调时钟包围一次 process 调用的耗时；不含重置及 JSON 格式化 |

输出记录不得缺失、重排或增加。错误参数或 stdout 写入失败时以非零状态退出，
诊断写 stderr。
这里的一块一输出和字段集合是夹具要求，不是最终生产插件的输出能力限制。

## 摘要与证据

成功摘要为 `status=harness-smoke-only`，记录观测数与释放样本数。
`accuracy_metrics` 和 `latency_metrics` 必须为 null。
执行耗时只用于检查测量管线，不视为算法性能结论。
按[评价器内存与证据留存原则](../architecture.md#benchmark-的内存与证据留存)，
Runner 的原始输出先写入磁盘。Runner 成功退出后，校验器逐行读取 JSONL，
根据序号和配置计算当前块的预期边界，并检查末尾是否有缺失或多余记录。
校验失败时仍保留完整的原始文件。内存开销取决于单行长度、读取缓冲区和滚动窗口。
运行目录及追溯要求见[开发指南](../development.md)。

## 评价层的滚动窗口

窗口参数只用于 Python 评价层，不写入原生输入配置或 JSONL。
`manifest.json` 的 `history` 记录 `seconds`（默认 5）和 `max_records`（默认 2,048），
`reproduce` 显式携带两者。每次运行都从空窗口开始。

1. 观测通过全部字段校验后，以 Runner 的 `available_sample` 为当前边界 T。
   窗口长度 W 为 `ceil(seconds × sample_rate)` 个采样点。保留区间为 (T − W, T]，
   包含当前观测，恰好到达左边界的旧观测过期。短尾块使用实际释放边界。
2. 先移除过期记录，加入当前观测会超过上限时再移除最旧的一条。
   `seconds=0` 时窗口始终为空。所有观测仍逐条校验并保留在磁盘上。
3. `validate_jsonl` 和 `validate_output` 可通过 `on_observation(current, window)`
   将观测交给增量评价器。窗口按从旧到新排列，随下一条记录更新。
   回调应只读使用窗口，不能将其当作历史快照保存。整次校验通过后方可采信结果。

成功摘要的 `history` 给出配置换算的 `window_samples`、实际同时留存的最大条数
`peak_records`，以及因条数上限提前移出的累计条数 `dropped_by_cap`。
自然过期不计入该数。这些字段只用于诊断，原有协议检查和指标定义保持不变。
