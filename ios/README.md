# iOS App — M2

预留给 Swift/SwiftUI、Apple 音频输入、录制回放、UI 和真机事件测量。
当前没有 Xcode 工程，也未实现或验证 App。

后续直接集成同一生产 DSP 实现；DSP 不依赖 iOS。桥接方式、实时调度、
音频 timeline 与 App 时钟对齐在 M2 单独设计。构建需要 macOS/Xcode，
App Latency 和整体时延需要 iPhone/iPad 真机及相应测量环境。
