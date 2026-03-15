#!/usr/bin/env python3
"""公募基金经理研究与对比工具。"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import textwrap
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional

DB_PATH = Path("fund_managers.db")


def connect_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS managers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            country TEXT NOT NULL CHECK(country IN ('CN','US')),
            company TEXT,
            fund_name TEXT,
            bio TEXT
        );

        CREATE TABLE IF NOT EXISTS statements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            manager_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            source TEXT NOT NULL,
            content TEXT NOT NULL,
            FOREIGN KEY(manager_id) REFERENCES managers(id)
        );

        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            manager_id INTEGER NOT NULL,
            period TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            FOREIGN KEY(manager_id) REFERENCES managers(id)
        );

        CREATE TABLE IF NOT EXISTS performance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            manager_id INTEGER NOT NULL,
            period TEXT NOT NULL,
            return_pct REAL NOT NULL,
            drawdown_pct REAL,
            volatility_pct REAL,
            FOREIGN KEY(manager_id) REFERENCES managers(id)
        );

        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            manager_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT,
            source TEXT NOT NULL,
            UNIQUE(manager_id, date, title),
            FOREIGN KEY(manager_id) REFERENCES managers(id)
        );
        """
    )
    conn.commit()


def seed_demo_data(conn: sqlite3.Connection) -> None:
    exists = conn.execute("SELECT COUNT(*) AS c FROM managers").fetchone()["c"]
    if exists:
        return

    managers = [
        ("张坤", "CN", "易方达基金", "易方达蓝筹精选", "长期价值投资，偏好消费与互联网龙头。"),
        ("朱少醒", "CN", "富国基金", "富国天惠成长", "成长和均衡并重，注重估值安全边际。"),
        ("Cathie Wood", "US", "ARK Invest", "ARK Innovation ETF", "高成长科技与颠覆式创新投资。"),
        ("Peter Lynch", "US", "Fidelity", "Magellan Fund", "自下而上选股，寻找可理解且高增长公司。"),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO managers(name,country,company,fund_name,bio)
        VALUES(?,?,?,?,?)
        """,
        managers,
    )

    statements = [
        ("张坤", "2024-03-31", "季报", "我们继续看好高ROE、自由现金流稳健的消费龙头。"),
        ("张坤", "2024-12-31", "年报", "市场短期波动不改变长期价值，维持集中持仓与逆向布局。"),
        ("朱少醒", "2024-03-31", "季报", "重视成长确定性，同时警惕高估值板块的回撤风险。"),
        ("朱少醒", "2024-12-31", "年报", "持续聚焦盈利质量改善、现金流优异的公司。"),
        ("Cathie Wood", "2024-03-31", "Shareholder Letter", "AI、基因编辑和自动驾驶仍处于指数级成长前夜。"),
        ("Cathie Wood", "2024-12-31", "Annual Letter", "利率下行周期将提升创新资产估值弹性。"),
        ("Peter Lynch", "2024-03-31", "Commentary", "寻找PEG合理且业务清晰的成长股，避免过度故事化。"),
        ("Peter Lynch", "2024-12-31", "Annual Commentary", "盈利持续性与管理层执行力仍是选股核心。"),
    ]

    for name, date, source, content in statements:
        manager_id = conn.execute("SELECT id FROM managers WHERE name = ?", (name,)).fetchone()[0]
        conn.execute(
            "INSERT INTO statements(manager_id,date,source,content) VALUES(?,?,?,?)",
            (manager_id, date, source, content),
        )

    reports = [
        ("张坤", "2024Q3", "2024年三季报", "重点持有高端白酒、互联网平台和医疗服务。"),
        ("张坤", "2024Q4", "2024年年报", "强调估值修复和龙头集中度提升。"),
        ("朱少醒", "2024Q3", "2024年三季报", "成长与价值均衡，增配先进制造。"),
        ("朱少醒", "2024Q4", "2024年年报", "关注景气改善与供给格局优化。"),
        ("Cathie Wood", "2024Q3", "Q3 Letter", "AI云基础设施和机器人表现突出。"),
        ("Cathie Wood", "2024Q4", "Annual Report", "继续看好创新平台公司的长期复利。"),
        ("Peter Lynch", "2024Q3", "Q3 Commentary", "消费和医疗中的中盘成长机会增多。"),
        ("Peter Lynch", "2024Q4", "Annual Commentary", "现金流稳健公司的估值性价比更优。"),
    ]

    for name, period, title, summary in reports:
        manager_id = conn.execute("SELECT id FROM managers WHERE name = ?", (name,)).fetchone()[0]
        conn.execute(
            "INSERT INTO reports(manager_id,period,title,summary) VALUES(?,?,?,?)",
            (manager_id, period, title, summary),
        )

    perf = [
        ("张坤", "2024Q3", 6.2, -8.5, 16.1),
        ("张坤", "2024Q4", 8.9, -7.3, 15.4),
        ("张坤", "SINCE_LAST", 2.4, -2.1, 12.0),
        ("朱少醒", "2024Q3", 4.8, -6.2, 14.3),
        ("朱少醒", "2024Q4", 7.1, -5.8, 13.8),
        ("朱少醒", "SINCE_LAST", 1.9, -1.7, 11.4),
        ("Cathie Wood", "2024Q3", 9.5, -14.0, 28.0),
        ("Cathie Wood", "2024Q4", 12.7, -12.2, 25.4),
        ("Cathie Wood", "SINCE_LAST", 3.1, -4.5, 22.5),
        ("Peter Lynch", "2024Q3", 5.4, -5.1, 12.1),
        ("Peter Lynch", "2024Q4", 6.0, -4.7, 11.8),
        ("Peter Lynch", "SINCE_LAST", 1.5, -1.0, 9.9),
    ]
    for name, period, ret, dd, vol in perf:
        manager_id = conn.execute("SELECT id FROM managers WHERE name = ?", (name,)).fetchone()[0]
        conn.execute(
            "INSERT INTO performance(manager_id,period,return_pct,drawdown_pct,volatility_pct) VALUES(?,?,?,?,?)",
            (manager_id, period, ret, dd, vol),
        )
    conn.commit()


@dataclass
class ManagerProfile:
    name: str
    country: str
    company: str
    fund_name: str
    style: str
    favored_themes: str
    outlook: str
    latest_returns: str


def keyword_style(text: str) -> str:
    growth_kw = ["成长", "innovation", "AI", "高增长", "disrupt", "科技"]
    value_kw = ["价值", "估值", "现金流", "ROE", "安全边际"]
    balance_kw = ["均衡", "diversified", "平衡", "质量"]

    score = Counter()
    t = text.lower()
    score["成长"] = sum(k.lower() in t for k in growth_kw)
    score["价值"] = sum(k.lower() in t for k in value_kw)
    score["均衡"] = sum(k.lower() in t for k in balance_kw)

    style, val = score.most_common(1)[0]
    if val == 0:
        return "均衡"
    return style


def performance_style(vol: float, drawdown: float) -> str:
    if vol >= 20 or abs(drawdown) >= 12:
        return "进攻型"
    if vol <= 12 and abs(drawdown) <= 5:
        return "稳健型"
    return "均衡型"


def derive_profile(conn: sqlite3.Connection, manager_row: sqlite3.Row) -> ManagerProfile:
    mid = manager_row["id"]
    stmts = conn.execute(
        "SELECT content FROM statements WHERE manager_id=? ORDER BY date DESC", (mid,)
    ).fetchall()
    reports = conn.execute(
        "SELECT summary FROM reports WHERE manager_id=? ORDER BY period DESC", (mid,)
    ).fetchall()
    perf = conn.execute(
        "SELECT period, return_pct, drawdown_pct, volatility_pct FROM performance WHERE manager_id=?",
        (mid,),
    ).fetchall()

    text = " ".join([r["content"] for r in stmts] + [r["summary"] for r in reports] + [manager_row["bio"] or ""])
    base_style = keyword_style(text)

    since = next((p for p in perf if p["period"] == "SINCE_LAST"), None)
    if since:
        risk_style = performance_style(since["volatility_pct"] or 0, since["drawdown_pct"] or 0)
    else:
        risk_style = "未知"

    themes = extract_themes(text)
    outlook = summarize_outlook(text)

    period_map = {p["period"]: p for p in perf}
    def perf_val(period: str) -> str:
        row = period_map.get(period)
        return str(row['return_pct']) if row else 'N/A'

    latest_returns = (
        f"近两期: {perf_val('2024Q3')}%, {perf_val('2024Q4')}%; "
        f"上期至今: {perf_val('SINCE_LAST')}%"
    )

    return ManagerProfile(
        name=manager_row["name"],
        country=manager_row["country"],
        company=manager_row["company"] or "",
        fund_name=manager_row["fund_name"] or "",
        style=f"{base_style}/{risk_style}",
        favored_themes="、".join(themes),
        outlook=outlook,
        latest_returns=latest_returns,
    )


def extract_themes(text: str) -> List[str]:
    theme_map = {
        "消费": ["消费", "白酒"],
        "科技创新": ["科技", "AI", "innovation", "机器人"],
        "医疗健康": ["医疗", "基因"],
        "先进制造": ["制造", "自动驾驶", "工业"],
        "互联网平台": ["互联网", "平台"],
    }
    lower = text.lower()
    out = [theme for theme, kws in theme_map.items() if any(k.lower() in lower for k in kws)]
    return out or ["全市场均衡配置"]


def summarize_outlook(text: str) -> str:
    if re.search(r"利率|rate", text, flags=re.IGNORECASE):
        return "关注利率周期变化对估值的影响，偏乐观看待中长期修复。"
    if re.search(r"波动|回撤|风险", text, flags=re.IGNORECASE):
        return "强调控制回撤与估值安全边际，策略上偏审慎。"
    return "预计市场将继续分化，重视基本面和盈利兑现。"


def markdown_profile(profile: ManagerProfile) -> str:
    return textwrap.dedent(
        f"""
        ### {profile.name} ({profile.country})
        - 基金公司: {profile.company}
        - 代表基金: {profile.fund_name}
        - 风格分类: {profile.style}
        - 当前看好方向: {profile.favored_themes}
        - 市场展望: {profile.outlook}
        - 收益情况: {profile.latest_returns}
        """
    ).strip()


def compare_profiles(profiles: List[ManagerProfile]) -> str:
    fields = [
        ("country", "国家"),
        ("company", "公司"),
        ("fund_name", "代表基金"),
        ("style", "风格"),
        ("favored_themes", "看好方向"),
        ("outlook", "市场展望"),
        ("latest_returns", "收益"),
    ]
    lines = ["| 指标 | " + " | ".join(p.name for p in profiles) + " |", "|---|" + "---|" * len(profiles)]

    for attr, title in fields:
        vals = [getattr(p, attr) for p in profiles]
        unique = len(set(vals)) > 1
        display = [f"**{v}**" if unique else v for v in vals]
        lines.append("| " + title + " | " + " | ".join(display) + " |")
    return "\n".join(lines)


def fetch_cn_announcements(manager_name: str) -> List[dict]:
    # 东方财富搜索接口（示例）。实际字段会因网站升级变化，可按需要调整。
    q = urllib.parse.quote(manager_name)
    url = f"https://searchapi.eastmoney.com/api/suggest/get?input={q}&type=14"
    try:
        with urllib.request.urlopen(url, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8", errors="ignore"))
    except Exception:
        return []
    results = []
    for item in data.get("QuotationCodeTable", {}).get("Data", [])[:10]:
        title = item.get("Name") or manager_name
        results.append(
            {
                "date": dt.date.today().isoformat(),
                "title": f"东方财富条目: {title}",
                "url": "https://fund.eastmoney.com/",
                "source": "eastmoney",
            }
        )
    return results


def fetch_us_announcements(manager_name: str) -> List[dict]:
    q = urllib.parse.quote(manager_name)
    url = f"https://data.sec.gov/submissions/{q}.json"
    req = urllib.request.Request(url, headers={"User-Agent": "fund-research-tool/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            raw = json.loads(r.read().decode("utf-8", errors="ignore"))
    except Exception:
        return []

    filings = raw.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    dates = filings.get("filingDate", [])
    results = []
    for form, date in list(zip(forms, dates))[:10]:
        results.append(
            {
                "date": date,
                "title": f"SEC filing {form}",
                "url": "https://www.sec.gov/",
                "source": "sec",
            }
        )
    return results


def update_announcements(conn: sqlite3.Connection, manager_name: Optional[str], country: Optional[str]) -> int:
    query = "SELECT * FROM managers WHERE 1=1"
    params: list = []
    if manager_name:
        query += " AND name=?"
        params.append(manager_name)
    if country:
        query += " AND country=?"
        params.append(country)

    managers = conn.execute(query, params).fetchall()
    inserted = 0
    for m in managers:
        items = fetch_cn_announcements(m["name"]) if m["country"] == "CN" else fetch_us_announcements(m["name"])
        for it in items:
            try:
                conn.execute(
                    "INSERT INTO announcements(manager_id,date,title,url,source) VALUES(?,?,?,?,?)",
                    (m["id"], it["date"], it["title"], it["url"], it["source"]),
                )
                inserted += 1
            except sqlite3.IntegrityError:
                pass
    conn.commit()
    return inserted


def query_profiles(conn: sqlite3.Connection, names: Optional[Iterable[str]], all_managers: bool) -> List[ManagerProfile]:
    if all_managers:
        rows = conn.execute("SELECT * FROM managers ORDER BY country,name").fetchall()
    else:
        if not names:
            raise ValueError("请使用 --all 或 --manager 指定至少一位基金经理。")
        placeholders = ",".join("?" * len(list(names)))
        rows = conn.execute(f"SELECT * FROM managers WHERE name IN ({placeholders})", list(names)).fetchall()
    return [derive_profile(conn, r) for r in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description="中国/美国公募基金经理风格分析与对比")
    parser.add_argument("--db", default=str(DB_PATH), help="数据库路径")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-db", help="初始化数据库")
    p_init.add_argument("--seed", action="store_true", help="写入演示数据")

    p_update = sub.add_parser("update-announcements", help="更新经理历史公告")
    p_update.add_argument("--manager", help="单个基金经理名称")
    p_update.add_argument("--country", choices=["CN", "US"], help="国家过滤")

    p_query = sub.add_parser("query", help="查询基金经理")
    p_query.add_argument("--manager", help="多个经理用逗号分隔")
    p_query.add_argument("--all", action="store_true", help="查询所有经理")

    args = parser.parse_args()
    conn = connect_db(Path(args.db))

    if args.command == "init-db":
        init_db(conn)
        if args.seed:
            seed_demo_data(conn)
        print("数据库初始化完成。")

    elif args.command == "update-announcements":
        init_db(conn)
        inserted = update_announcements(conn, args.manager, args.country)
        print(f"公告更新完成，新增 {inserted} 条。")

    elif args.command == "query":
        init_db(conn)
        names = [x.strip() for x in args.manager.split(",")] if args.manager else None
        profiles = query_profiles(conn, names, args.all)
        if len(profiles) == 1:
            print(markdown_profile(profiles[0]))
        elif len(profiles) > 1:
            print("## 基金经理对比")
            print(compare_profiles(profiles))
        else:
            print("未找到符合条件的基金经理。")


if __name__ == "__main__":
    main()
