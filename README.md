# 基金经理查询与风格分析工具

本项目提供一个可本地运行的 Python 程序，用于：

- 查询中国（CN）和美国（US）公募基金经理信息；
- 基于基金经理历史发言与年报/季报摘要，自动给出投资风格分类；
- 输出当前看好方向、市场展望；
- 展示近两个报告期与“上个报告期至今”收益；
- 支持多位基金经理对比，并将不同字段用 **加粗** 标记；
- 提供公告爬取更新入口（CN/US）。

> 说明：仓库内置了演示数据，便于开箱体验。生产环境请按需持续运行 `update-announcements` 并补充真实报告/业绩数据源。

## 快速开始

```bash
python3 fund_manager_tool.py init-db --seed
python3 fund_manager_tool.py query --all
python3 fund_manager_tool.py query --manager "张坤,Cathie Wood"
python3 fund_manager_tool.py update-announcements --country CN
```

## 命令说明

### 1) 初始化数据库

```bash
python3 fund_manager_tool.py init-db [--seed]
```

### 2) 更新公告披露

```bash
python3 fund_manager_tool.py update-announcements [--manager 姓名] [--country CN|US]
```

- CN：示例接入东方财富搜索接口；
- US：示例接入 SEC 数据接口；
- 失败会自动跳过，程序不会崩溃。

### 3) 查询和对比

```bash
python3 fund_manager_tool.py query --all
python3 fund_manager_tool.py query --manager "张坤,朱少醒"
```

- 单人查询输出完整画像；
- 多人查询输出 Markdown 对比表，不同字段加粗。

## 数据结构

SQLite 数据库 `fund_managers.db` 包含：

- `managers`：基金经理基础信息；
- `statements`：历史发言；
- `reports`：年报/季报摘要；
- `performance`：报告期收益与风险指标；
- `announcements`：外部站点公告更新结果。

## 可扩展建议

- 增加定时任务（cron）每日更新公告；
- 引入 NLP 模型替代关键词规则，提升风格分类精度；
- 对接真实基金净值 API 自动计算“上期至今收益”。
