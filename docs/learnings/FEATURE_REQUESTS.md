# Feature Requests

用户请求但当前缺失的能力。

---

## [FEAT-20261124-001] 一页式流程速查卡

**Logged**: 2026-11-24T16:01:00+08:00
**Priority**: high
**Status**: resolved
**Area**: docs

### Requested Capability
用一屏内的速查卡回答「当前按什么流程分析股票、有 skill 吗」：列出流程入口、必读顺序、三分法分支、每步对应的 skill/数据通道，以及「多久算慢、何时该先交付」。

### User Context
老大连续催促「太慢了」，并直接问流程与 skill——说明当前没有可快速查看的答案，流程分散在 AGENTS.md + 10 份 docs 里，每次都要重读一遍。

### Complexity Estimate
simple

### Suggested Implementation
在 docs/README.md 顶部加「流程速查卡」一节（一屏），或新建 docs/00-quickstart.md；与 AGENTS.md §2 保持同一事实源（只写指针，不复制正文）；完成后在 docs/learnings/ 标注 LRN-20261124-003 resolved。

### Metadata
- Frequency: recurring
- Related Features: 自我进化助理 skill, AGENTS.md, docs/README.md
- Pattern-Key: workflow.startup-overhead

### Resolution
- **Resolved**: 2026-11-24T16:10:00+08:00
- **Notes**: 以 user-level skill `stock-decision-brief` 作为一页式执行手册（闸门 / 分支 / 时间预算），AGENTS.md 必读压到 3 份。

---
