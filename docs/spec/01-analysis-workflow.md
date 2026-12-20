# 01 · 股票财经晨报标准流程

> **⚠️ 2026-11-24 16:10 起**：执行入口改为 skill `stock-decision-brief`；**每次执行（含重复触发、追问、质疑）都必须重拉最新行情与资金数据**；§5 的三档落档改为 `docs/10` 六因子打分；§3 三分法扩为 skill §2 的 A/B/C/D 四分支并带时间预算；交付顺序改为先交付后校验。

> 适用：每日自动化 `automation-1788871447907`（15:30 HKT）及任何临时的晨报/复盘请求。
> 更新日期：2026-11-23 09:15（§1.2 固定标的 7→8 只、汇丰银行股补数通道；§5 组合视角单列第二条现金流链）｜2026-11-05 ｜ 归纳自 2026-09-08 起 60 余期执行记录。

## 0. 前置检查（动手取数前）

1. **读规范**：按 `AGENTS.md` §2 顺序读 `docs/`，其中 `spec/05-user-focus.md` 与 `spec/03-conclusion-discipline.md` 不可跳过。
2. **交易日结构双查**（历史多次踩坑）：
   - A 股：`westock data_trade_calendar`
   - 港股：neodata 查「香港交易所 X 日是否为交易日」
   - 必须确认「港股开市 / A 股开市 / 港股通南向是否开通」**三者状态**。曾出现「有交易、无南向」连续 3–4 个交易日，此时全文第一变量是南向断流，须写进页首 notice。
   - 周末/节假日版一律改面向「下一个共同交易日」，行情取上一交易日收盘，显式写「非盘中快照」。
3. **同日重复触发判定**：先 `ls -la reports/daily/{DATE}-财经晨报.html` 看 mtime，按 §3 三分法处置，**不要无条件重跑整条管线**。
4. **凭证探测**：先跑一条 neodata 探测查询；返回 `TOKEN_EXPIRED` / `TOKEN_MISSING` 立即 `connect_cloud_service` 取 tempToken + `--save-token`，再跑批量。凭证常跨不过夜。

## 1. 取数

### 1.1 五维度文档召回（neodata）
每维单独查询，**全部执行不可遗漏**：① 港股市场 ② 国际宏观 ③ 内地政策 ④ 香港地产 ⑤ 商品/外汇。
- 调用：`python scripts/query.py -q "<自然语言>" -d doc`（脚本在 neodata-financial-search skill 目录）。
- 实践规模：上午 79 组 + 下午定向 57 组；**两轮查询有效**（单轮约 200 唯一，两轮可到 300+）。
- 字段：`data.docData.docRecall[].docList[]` 的 `title / publishTime / source(publish) / url / content`。
- 正常现象：港股维度部分查询返回空 `docRecall`、香港地产专项 7 组仅命中 1 条。写进缺口声明，**不用内地地产数据凑数**。

### 1.2 westock 六接口（当期标的 + 指数，一次批量）
`data_quote` / `data_fund_flow` / `data_technical` / `data_fund_short` / `data_south_holding` / `data_rating`，均支持 `codes` 批量（rating 需单码）。**2026-11-23 起固定标的 8 只**（港股 5 只＝智谱 / MiniMax / 小米 / 腾讯 / 汇丰控股，美股 3 只＝纳指 / 英伟达 / 谷歌），见 `02` §1。汇丰属银行股，另需 `data_profile` / `data_dividend` / `data_consensus` / `data_notice` / `data_finsearch` 补基本面（结构化财报为空时按 `data_finance` 接口提示改走公告与原文检索，禁止改 type/fields 重试）。详见 `spec/02-data-channels.md`。

### 1.3 定向新闻与快讯
- `data_news_search`（近 7 天、带原文 URL）：**用单关键词**，多词组合命中率极低。
- `data_flash_news_search`（24h 快讯，无独立 URL）：按 `keyword` 定向；`offset=50` 会报 `collect flashnews param invalid`。
- 个股下午盘异动、南向股数只有 westock 能拿到，neodata 抓不到。

### 1.4 ★ 反向验证查询（必须专门跑一轮）
主动搜「选举冲击 / 地缘升级 / 机构内部分歧 / 早间已见报时点 / 政策最早发布时间」，防止把主线写成单边利好。历史教训：曾把「V 型反弹」单一归因于选举利好，补查后修正为「选举冲击消化 + 国内政策加码」双驱动；也曾把 15:27 的转述稿误判为政策首发，写出错误因果。

## 2. 解析、时间过滤与去重

固定脚本 `extract.py`（每期复制上一期改窗口）：

- **窗口**：`WIN_START = 昨日 00:00 HKT` → `WIN_END = 当前 HKT`，全部用 `datetime.timezone(timedelta(hours=8))`。`publishTime` 是 Unix 秒，>1e12 时先 `//1000`。
- **唯一**：按 URL 优先、标题兜底；同 key 保留 `content` 更长者。
- **窗口过滤**：`WIN_START <= ts <= WIN_END`；`ts == 0` 单列为 `NO_TS`。
- **去重**：标题相似度 > 80% 且时间差 < 30min 视为同一条；`simp()` 去标点后取字符集 Jaccard；冲突时保留权威源（新华社/财联社/证券时报/第一财经…优先于自媒体）与内容更长者。
- **统计卡六个数字必须来自 extract 实际输出**：查询组数 / 原始抓取 / 唯一 / 窗口内 / 去重后 / 最终入报。历史多次出现统计卡与 build 输出不一致。

参考量级（2026-11-05 收盘前版）：167 组 → raw 965 → uniq 362 → win 208 → dedup 198 → 入报 145。

## 3. 同日重复触发三分法（务必沿用）

| 情形 | 处置 |
|---|---|
| 距上版 **< 30min 且无新事件** | 只复核行情 + `present_files`，**不重跑**（60+ 次工具调用换 0.5pp 漂移不划算） |
| 距上版 **> 2h** | **复用上午 articles 数据 + 新增时间分片 py + 重写 meta + build 重排节号**。上版全部深度摘要保留，信息量净增 |
| **< 30min 但有新事件**（收盘定格、政策细节） | 复用全文 + 增量 patch + 数字口径一致性收尾 |
| 恰逢收盘（≥16:10） | 把「决策基准」显式切到新节，旧节标题降级为「历史对照」，**不逐处回改 100+ 处旧数字** |

必备动作：备份上一版 HTML；patch 脚本一律用 Write 工具写成 `.py` 再跑（bash heredoc 会被引号/中文括号破坏），**每轮带 MISS 断言**；收尾 `grep` 旧数字必须归零。

## 4. 主题聚类与深度摘要

- 主题按当日新闻灵活调整；同主题按时间从早到晚；同一事件连续报道合并为一条（保留最新进展）。
- 每条写 **200–400 字、2–3 段**：核心事件 → 具体数字 → 关键人物表态 → 背景前因后果 → 市场影响。
- 末尾补「**所以呢**」：数据背后的含义或可观察信号，**不做买卖建议**。
- 每条含：完整标题、精确到分钟的时间（`MM-DD HH:MM`）、来源标签、可点击原文链接。无独立 URL 的标注「快讯流，无独立原文页」；结构化接口条目标注「结构化行情接口复核，无原文页」。
- 正文含 `%` 时不要用 `%` 格式化模板，改 `.replace('__URL__', url)`；URL 含 `&` 必须写 `&amp;`。

## 5. 四股结构化数据与三档概率落档

- 每只个股卡字段：盘中区间/前收、成交额/量比/换手、委比、资金流（主力/散户/合计）、技术（MACD 柱/DIF/RSI6/KDJ J）、BOLL 三轨、估值、官方卖空、南向持仓、机构评级、区间涨跌、研判、条件化观察。
- 三档概率（涨/平/跌，合计 100%）必须是**方向分布，不是点预测**，附免责声明。
- **落档前必跑「四问」并显式写出权重** → 见 `spec/03-conclusion-discipline.md`。
- 组合视角单独写一段：当期标的在同一条现金流链上的位置（受益端 / 受损端），以及次日逐只要问的「哪一种结构先被打破」。**8 只中含银行股时须单列「利率 / 信用 / 股息」这条与 AI 资本开支链不同的第二条链**，不得把汇丰硬塞进「用 AI 的 vs 造 AI 的」框架。
- 上期三档 vs 实况落档的**校准表**建议每期做，发现哪一档被系统性低估。

## 6. 生成 HTML

### 脚本分层（推荐结构，一次通过率最高）
```
.workbuddy/tmp/newsNN/
  ├─ run_queries.py / run2_queries.py   批量取数（结果落盘不进上下文）
  ├─ extract.py                         解析 + 窗口 + 去重 → all.json
  ├─ articles_a.py / _b.py / _c.py      分节数据（A(sec,tm,src,title,url,p[],sw)）
  ├─ meta.py                           TITLE/SUBTITLE/WINDOW/GEN/NOTICE/
  │                                    STATS/KEYPOINTS/CHECKLIST/GAPS/CSS
  ├─ cards.py                          STOCKS / FC / EXPERT
  └─ build.py                          组装 + 结构自检输出
```
- **最省事的做法（强烈建议固化）**：`import meta as M` 后覆盖 `M.TITLE/STATS/KEYPOINTS/CHECKLIST/GAPS/NOTICE`，**直接复用 `M.CSS`**，不要全量重写 meta.py。
- 分片过大报 SyntaxError 时，报错行常指向文件末尾而非真实位置 → 拆成 `part_a/b/c.py` 三分片后再汇总；写完 `py_compile` 三个分片。
- `art()` 渲染层必须防御：无 URL 条目在分片重建时会被错位填成首段正文（判断 `url` 不以 http 开头则 `paras.insert(0, raw)` 还原并置空）；`sw` 若自带「所以呢：」前缀，渲染时只保留一份。
- `A()` 的 `sw` 与 `p` 字段名在不同期分片中出现过 `imp/so` 与 `p/sw` 不一致，build 里做兼容回退。

## 7. 生成后复核行情并回写（历史 5 次验证必需）

- 写完 HTML 后**必须再查一次 `data_quote`**（四股 + 指数）。09:50→10:25 曾漂移 2pp、15:25→15:43 漂移 ≤0.56pp、15:38→收盘智谱回吐 1.42%。
- **价格漂移 <1pp 但出现结构性变化**（由跌转涨、委比由负转正、四股由三涨一平变全红）也必须回写，且新增对照条目而非抹掉旧观测。
- 复核结论写进页首 notice；若方向未变、漂移在噪声带内，明确写「概率与个股卡不重算」及理由，**不能沉默略过**。
- 若正式修正结论，一次性同步：预测卡、个股卡、要点、清单、统计/footer 口径说明，并重新校验（见 `04` §3）。

## 8. 校验与交付

- 校验清单见 `spec/04-report-spec.md` §3（html.parser / div 配平 / CSS 括号 / 裸 `&` / 外链资源为 0 / 非 http href 为 0 /「所以呢：所以呢：」为 0）。
- 交付：`present_files` 展示 `reports/daily/{DATE}-财经晨报.html`；对话只给一句摘要 + 路径。
- 无内联 JS 时无需 `node --check`；若有，`node --check` 通过才算完成。

## 9. 记忆回写

1. 追加 `.workbuddy/memory/YYYY-MM-DD.md`（当日日志，append-only）。
2. 向 `.workbuddy/automations/automation-1788871447907/memory.md` 写**简短高层摘要**（不写全文）：处置方式、产物大小与结构、抓取统计、主线、四股与三档、新增经验。
3. 长期约定 / 用户偏好写 `.workbuddy/memory/MEMORY.md` 并同步 `docs/` 指针。
4. 新踩的坑按主题追加到 `spec/06-incident-lessons.md`。
