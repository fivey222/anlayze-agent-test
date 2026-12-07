# 指标口径

## 市值与权重

- 市值 `market_value = shares × price`
- 权重 `w_i = market_value_i / Σ market_value`
- 总市值 = 所有持仓市值之和（**不含加仓未成交部分**）

## 集中度

- `HHI = Σ w_i²`，取值 (0, 1]：只有 1 只持仓时为 1
- 参考区间：HHI < 0.15 分散；0.15–0.30 中等；> 0.30 集中
- Top1 / Top3 权重同样用于判断"单只风险"

## 行业暴露

按 `sector` 聚合权重。单一行业权重 > 40% 视为行业集中，需要在报告里点名。

## 盈亏

- `pnl = (price - cost) × shares`
- `pnl_pct = (price - cost) / cost`
- 成本价来自持仓 CSV 的 `cost` 列，不代表真实成交记录

## 数据来源

- 行情来自腾讯行情接口；接口失败时回退到 CSV 的 `ref_price`，此时报告必须标 `source=fallback`
- 基准总市值（10,000 元）是按 `ref_price` 计算的，实时行情会带来小幅偏离
