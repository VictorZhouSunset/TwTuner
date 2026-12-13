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
采样率、总样本数和块大小。后续每块输出一个 `type=estimate`：

| 字段 | 含义 |
| --- | --- |
| `available_sample` | Runner 持有的已释放音频排他边界；不是算法自行声明的可用时间 |
| `audio_sample` | 夹具对应的最后一个已释放样本，等于 available_sample−1 |
| `frequency_hz` | 固定为 null，无音高估计 |
| `confidence` | 固定为 0 |
| `processing_ns` | Runner 用独立单调时钟包围一次 process 调用的耗时；不含重置及 JSON 格式化 |

输出记录不得缺失、重排或增加。错误参数以非零状态退出，诊断写 stderr。
这里的一块一输出和字段集合是夹具要求，不是最终生产插件的输出能力限制。

## 摘要与证据

成功摘要为 `status=harness-smoke-only`，记录观测数与释放样本数。
`accuracy_metrics` 和 `latency_metrics` 必须为 null。
执行耗时只用于检查测量管线，不视为算法性能结论。
运行目录及追溯要求见[开发指南](../development.md)。
