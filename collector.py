import hashlib
import html
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = ROOT / "data"
DATA_DIR = Path(os.environ.get("DATA_DIR", DEFAULT_DATA_DIR)).expanduser()
if not DATA_DIR.is_absolute():
    DATA_DIR = ROOT / DATA_DIR
STATIC_DIR = ROOT / "static"
DB_PATH = DATA_DIR / "dashboard.sqlite3"
DEFAULT_MANUAL_DATA_PATH = DEFAULT_DATA_DIR / "manual_data.json"
MANUAL_DATA_PATH = Path(os.environ.get("MANUAL_DATA_PATH", DATA_DIR / "manual_data.json")).expanduser()
if not MANUAL_DATA_PATH.is_absolute():
    MANUAL_DATA_PATH = ROOT / MANUAL_DATA_PATH

CITY_ORDER = ["上海", "成都", "武汉", "深圳", "南京", "杭州", "北京"]
METRIC_ORDER = [
    "social_base_min",
    "social_base_max",
    "avg_salary",
    "min_wage_monthly",
    "min_wage_hourly",
]

METRIC_LABELS = {
    "social_base_min": "社保缴费基数下限",
    "social_base_max": "社保缴费基数上限",
    "avg_salary": "平均工资",
    "min_wage_monthly": "月最低工资",
    "min_wage_hourly": "小时最低工资",
}

STATUS_LABELS = {
    "manual_review_required": "待核验",
    "manual_verified": "人工核验",
    "auto_collected": "自动采集",
    "stale": "沿用旧值",
}

METRIC_SOURCE_CONFIG = {
    "上海": {
        "domains": ("rsj.sh.gov.cn",),
        "social_queries": ("上海 2025 社保缴费基数 上限 下限 全口径平均工资", "site:rsj.sh.gov.cn 上海 社保缴费基数 上限 下限"),
        "wage_queries": ("上海 最低工资标准 2740 25", "site:rsj.sh.gov.cn 上海 最低工资标准"),
    },
    "成都": {
        "domains": ("rst.sc.gov.cn", "www.sc.gov.cn", "sc.gov.cn"),
        "social_queries": ("四川 2025 社会保险缴费基数 上限 下限 4588 22938", "site:rst.sc.gov.cn 四川 社会保险缴费基数 上下限"),
        "wage_queries": ("四川 最低工资标准 2330 23", "site:sc.gov.cn 四川 最低工资标准"),
    },
    "武汉": {
        "domains": ("rst.hubei.gov.cn", "www.wuhan.gov.cn", "www.hubei.gov.cn", "hubei.gov.cn"),
        "social_queries": ("湖北 武汉 2025 社会保险缴费基数 上限 下限", "site:rst.hubei.gov.cn 湖北 社会保险缴费基数 武汉"),
        "wage_queries": ("湖北 武汉 最低工资标准 2400 24", "site:wuhan.gov.cn 湖北 最低工资标准"),
    },
    "深圳": {
        "domains": ("hrss.sz.gov.cn", "hrss.gd.gov.cn"),
        "social_queries": ("广东 深圳 2025 职工基本养老保险 缴费基数 上限 下限", "site:hrss.gd.gov.cn 广东 职工基本养老保险缴费基数上下限"),
        "wage_queries": ("深圳 最低工资标准 2520 23.7", "site:hrss.sz.gov.cn 深圳 最低工资标准"),
    },
    "南京": {
        "domains": ("jshrss.jiangsu.gov.cn",),
        "social_queries": ("江苏 2025 社会保险缴费基数 上限 下限 24762 4952", "site:jshrss.jiangsu.gov.cn 江苏 2025 社会保险缴费基数"),
        "wage_queries": ("江苏 南京 最低工资标准 2490 24", "site:jshrss.jiangsu.gov.cn 江苏 最低工资标准 2490"),
    },
    "杭州": {
        "domains": ("rlsbt.zj.gov.cn",),
        "social_queries": ("浙江 2025 社会保险有关基数 101194", "site:rlsbt.zj.gov.cn 浙江 2025 社会保险有关基数"),
        "wage_queries": ("浙江 杭州 最低工资标准 2660 25", "site:rlsbt.zj.gov.cn 浙江 最低工资标准"),
    },
    "北京": {
        "domains": ("rsj.beijing.gov.cn",),
        "social_queries": ("北京 2025 社会保险缴费工资基数 上限 下限 35811 7162", "site:rsj.beijing.gov.cn 北京 2025 社会保险缴费工资基数"),
        "wage_queries": ("北京 最低工资标准 2540 27.7", "site:rsj.beijing.gov.cn 北京 最低工资标准"),
    },
}

METRIC_CATEGORY_TYPES = {
    "social": ("social_base_min", "social_base_max", "avg_salary"),
    "wage": ("min_wage_monthly", "min_wage_hourly"),
}

POLICY_MIN_DATE = "2023-01-01"
OFFICIAL_POLICY_DOMAINS = ("rsj.sh.gov.cn", "www.shanghai.gov.cn", "shanghai.gov.cn")
POLICY_KEYWORDS = (
    "一次性扩岗补助",
    "一次性吸纳就业补贴",
    "稳岗返还",
    "稳岗补贴",
    "就业补贴",
    "就业见习补贴",
    "职业技能提升补贴",
    "新招用高校毕业生社保补贴",
    "毕业生就业补贴",
    "求职创业补贴",
)
POLICY_TYPE_KEYWORDS = (
    "通知",
    "问答",
    "政策问答",
    "政策解读",
    "办事指南",
    "政策清单",
    "便民问答",
    "补贴范围",
    "补贴标准",
)
POLICY_DISCOVERY_QUERIES = (
    "上海市人力资源和社会保障局 一次性扩岗补助",
    "上海市人力资源和社会保障局 一次性吸纳就业补贴",
    "上海市人力资源和社会保障局 稳岗返还",
    "上海市人力资源和社会保障局 稳岗补贴",
    "上海市人力资源和社会保障局 就业补贴 通知",
    "上海市人力资源和社会保障局 就业补贴 问答",
    "上海市人力资源和社会保障局 就业补贴 办事指南",
    "上海市人力资源和社会保障局 就业见习补贴",
    "上海市人力资源和社会保障局 职业技能提升补贴",
    "上海市人力资源和社会保障局 新招用高校毕业生社保补贴",
    "上海 合并实施 本市重点群体 一次性吸纳就业补贴 一次性扩岗补助 政策 通知",
    "site:rsj.sh.gov.cn 2026 一次性扩岗补助",
    "site:rsj.sh.gov.cn 2026 一次性吸纳就业补贴",
)


def now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def init_db():
    DATA_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS city_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                city TEXT NOT NULL,
                metric_type TEXT NOT NULL,
                value TEXT,
                unit TEXT,
                effective_date TEXT,
                source_title TEXT,
                source_url TEXT,
                collected_at TEXT NOT NULL,
                status TEXT NOT NULL,
                UNIQUE(city, metric_type)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS policies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                summary TEXT,
                agency TEXT,
                published_date TEXT,
                source_url TEXT NOT NULL UNIQUE,
                tags TEXT,
                collected_at TEXT NOT NULL,
                content_hash TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS collection_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                result TEXT NOT NULL,
                error TEXT,
                run_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def load_manual_data():
    path = MANUAL_DATA_PATH if MANUAL_DATA_PATH.exists() else DEFAULT_MANUAL_DATA_PATH
    if not path.exists():
        return {"metrics": [], "policies": []}
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def upsert_metric(conn, item, status=None):
    existing = conn.execute(
        """
        SELECT value, unit, effective_date, source_title, source_url, status
        FROM city_metrics
        WHERE city = ? AND metric_type = ?
        """,
        (item["city"], item["metric_type"]),
    ).fetchone()
    next_row = (
        item.get("value"),
        item.get("unit"),
        item.get("effective_date"),
        item.get("source_title"),
        item.get("source_url"),
        status or item.get("status", "manual_review_required"),
    )
    conn.execute(
        """
        INSERT INTO city_metrics (
            city, metric_type, value, unit, effective_date, source_title,
            source_url, collected_at, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(city, metric_type) DO UPDATE SET
            value=excluded.value,
            unit=excluded.unit,
            effective_date=excluded.effective_date,
            source_title=excluded.source_title,
            source_url=excluded.source_url,
            collected_at=excluded.collected_at,
            status=excluded.status
        """,
        (
            item["city"],
            item["metric_type"],
            item.get("value"),
            item.get("unit"),
            item.get("effective_date"),
            item.get("source_title"),
            item.get("source_url"),
            now_iso(),
            status or item.get("status", "manual_review_required"),
        ),
    )
    if not existing:
        return "created"
    if tuple(existing) != next_row:
        return "updated"
    return "unchanged"


def upsert_policy(conn, item):
    digest = hashlib.sha256(
        (item.get("title", "") + item.get("summary", "") + item.get("source_url", "")).encode("utf-8")
    ).hexdigest()
    existing = conn.execute(
        "SELECT content_hash FROM policies WHERE source_url = ?",
        (item["source_url"],),
    ).fetchone()
    conn.execute(
        """
        INSERT INTO policies (
            title, summary, agency, published_date, source_url,
            tags, collected_at, content_hash
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_url) DO UPDATE SET
            title=excluded.title,
            summary=excluded.summary,
            agency=excluded.agency,
            published_date=excluded.published_date,
            tags=excluded.tags,
            collected_at=excluded.collected_at,
            content_hash=excluded.content_hash
        """,
        (
            item.get("title", "").strip(),
            item.get("summary", "").strip(),
            item.get("agency", "上海市人力资源和社会保障局"),
            item.get("published_date"),
            item["source_url"],
            json.dumps(item.get("tags", []), ensure_ascii=False),
            now_iso(),
            digest,
        ),
    )
    if not existing:
        return "created"
    if existing[0] != digest:
        return "updated"
    return "unchanged"


def apply_manual_data(conn):
    manual = load_manual_data()
    count = 0
    for item in manual.get("metrics", []):
        existing = conn.execute(
            "SELECT status FROM city_metrics WHERE city = ? AND metric_type = ?",
            (item["city"], item["metric_type"]),
        ).fetchone()
        if existing and existing[0] == "auto_collected":
            continue
        if existing and not item.get("value") and item.get("status") == "manual_review_required":
            continue
        upsert_metric(conn, item)
        count += 1
    for item in manual.get("policies", []):
        existing = conn.execute(
            "SELECT id FROM policies WHERE source_url = ?",
            (item["source_url"],),
        ).fetchone()
        if existing:
            continue
        upsert_policy(conn, item)
        count += 1
    return count


def fetch_text(url, timeout=12):
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="ignore")


def strip_tags(text):
    text = re.sub(r"<script[\s\S]*?</script>", "", text, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_url(url):
    url = html.unescape(url).strip()
    url = re.sub(r"[?&](eqid|ivk_sa|version)=[^#&]+", "", url)
    return url.rstrip()


def is_official_domain(url, domains):
    host = urlparse(url).netloc.lower()
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def metric_search_candidate_urls(city, category, seed_urls):
    config = METRIC_SOURCE_CONFIG[city]
    urls = {url for url in seed_urls if url}
    query_key = "social_queries" if category == "social" else "wage_queries"
    for query in config.get(query_key, ()):
        try:
            page = fetch_text("https://www.so.com/s?q=" + quote(query), timeout=12)
        except Exception:
            continue
        found = set(re.findall(r'data-mdurl="([^"]+)"', page))
        found.update(re.findall(r"https?://[^\"'<>\\s]+", page))
        for url in found:
            url = normalize_url(url)
            if is_official_domain(url, config["domains"]) and not url.endswith("/"):
                urls.add(url)
    return list(urls)


def number_text(value):
    value = str(value).replace(",", "").strip()
    if "." in value:
        return str(float(value)).rstrip("0").rstrip(".")
    return str(int(value))


def find_first_number(patterns, text):
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.S)
        if match:
            return number_text(match.group(1))
    return None


def metric_effective_date(text, fallback_url):
    patterns = (
        r"自\s*(20\d{2})年(\d{1,2})月(\d{1,2})日\s*起",
        r"(20\d{2})年(\d{1,2})月(\d{1,2})日\s*起",
        r"(20\d{2})年(\d{1,2})月(\d{1,2})日",
        r"(20\d{2})-(\d{1,2})-(\d{1,2})",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            year, month, day = match.groups()
            return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return date_from_url(fallback_url) or now_iso()[:10]


def make_metric(city, metric_type, value, unit, effective_date, source_title, source_url):
    return {
        "city": city,
        "metric_type": metric_type,
        "value": value,
        "unit": unit,
        "effective_date": effective_date,
        "source_title": source_title,
        "source_url": source_url,
        "status": "auto_collected",
    }


def parse_social_metrics(city, title, text, url):
    compact = re.sub(r"\s+", "", text)
    effective_date = metric_effective_date(text, url)
    max_value = min_value = avg_value = None
    if city == "上海":
        max_value = find_first_number((r"上限调整为([0-9,]+)元/月",), compact)
        min_value = find_first_number((r"下限调整为([0-9,]+)元/月",), compact)
        avg_value = find_first_number((r"平均工资为([0-9,]+)元/月",), compact)
    elif city == "北京":
        max_value = find_first_number((r"月缴费基数上限(?:确定)?为([0-9,]+)元",), compact)
        min_value = find_first_number((r"月缴费基数下限(?:为|确定为)([0-9,]+)元",), compact)
        if max_value:
            avg_value = str(round(int(max_value) / 3))
    elif city == "成都":
        max_value = find_first_number((r"缴费基数上限为([0-9,]+)元/月", r"基数上限为([0-9,]+)元/月"), compact)
        min_value = find_first_number((r"下限为([0-9,]+)元/月",), compact)
        avg_value = find_first_number((r"平均工资的，以([0-9,]+)元/月为依据",), compact)
        if not avg_value and max_value:
            avg_value = str(round(int(max_value) / 3))
    elif city == "武汉":
        match = re.search(r"武汉市和省直，社会保险缴费基数月标准为([0-9,]+)元，个人缴费基数上限为([0-9,]+)元，个人缴费基数下限([0-9,]+)元", compact)
        if match:
            avg_value, max_value, min_value = [number_text(part) for part in match.groups()]
    elif city == "深圳":
        max_value = find_first_number((r"企业职工基本养老保险缴费基数上限调整为([0-9,]+)元",), compact)
        min_value = find_first_number((r"其他地区缴费基数下限调整为([0-9,]+)元", r"缴费基数下限调整为([0-9,]+)元"), compact)
        avg_value = find_first_number((r"养老金计发基数为([0-9,]+)元/月",), compact)
    elif city == "南京":
        max_value = find_first_number((r"缴费工资基数上限标准按([0-9,]+)元执行",), compact)
        min_value = find_first_number((r"下限标准按([0-9,]+)元执行",), compact)
        if max_value:
            avg_value = str(round(int(max_value) / 3))
    elif city == "杭州":
        yearly_avg = find_first_number((r"加权平均工资为([0-9,]+)元",), compact)
        if yearly_avg:
            avg_value = str(round(int(yearly_avg) / 12))
    metrics = []
    if min_value:
        metrics.append(make_metric(city, "social_base_min", min_value, "元/月", effective_date, title, url))
    if max_value:
        metrics.append(make_metric(city, "social_base_max", max_value, "元/月", effective_date, title, url))
    if avg_value:
        metrics.append(make_metric(city, "avg_salary", avg_value, "元/月", effective_date, title, url))
    return metrics


def parse_wage_metrics(city, title, text, url):
    compact = re.sub(r"\s+", "", text)
    effective_date = metric_effective_date(text, url)
    monthly = hourly = None
    if city == "上海":
        monthly = find_first_number((r"月最低工资标准从[0-9,.]+元调整到([0-9,.]+)元",), compact)
        hourly = find_first_number((r"小时最低工资标准从[0-9,.]+元调整为([0-9,.]+)元",), compact)
    elif city == "北京":
        monthly = find_first_number((r"月最低工资标准由每月[0-9,.]+元调整为([0-9,.]+)元",), compact)
        hourly = find_first_number((r"小时最低工资标准由每小时[0-9,.]+元调整为([0-9,.]+)元",), compact)
    elif city == "成都":
        monthly = find_first_number((r"第一档[:：]每月([0-9,.]+)元",), compact)
        hourly = find_first_number((r"第一档[:：]每小时([0-9,.]+)元",), compact)
    elif city == "武汉":
        monthly = find_first_number((r"月最低工资标准按区域划分为三档，依次为([0-9,.]+)元",), compact)
        hourly = find_first_number((r"小时最低工资标准依次为([0-9,.]+)元",), compact)
    elif city == "深圳":
        monthly = find_first_number((r"月最低工资标准从[0-9,.]+元调整至([0-9,.]+)元", r"月最低工资标准为([0-9,.]+)元/月"), compact)
        hourly = find_first_number((r"小时最低工资标准从[0-9,.]+元调整至([0-9,.]+)元", r"小时最低工资标准为([0-9,.]+)元/小时"), compact)
    elif city == "南京":
        monthly = find_first_number((r"月最低工资标准：一类地区([0-9,.]+)元",), compact)
        hourly = find_first_number((r"小时最低工资标准：一类地区([0-9,.]+)元",), compact)
    elif city == "杭州":
        monthly = find_first_number((r"最低月工资标准调整为([0-9,.]+)元",), compact)
        hourly = find_first_number((r"最低小时工资标准调整为([0-9,.]+)元",), compact)
    metrics = []
    if monthly:
        metrics.append(make_metric(city, "min_wage_monthly", monthly, "元/月", effective_date, title, url))
    if hourly:
        metrics.append(make_metric(city, "min_wage_hourly", hourly, "元/小时", effective_date, title, url))
    return metrics


def category_seed_urls(conn, city, category):
    metric_types = METRIC_CATEGORY_TYPES[category]
    rows = conn.execute(
        "SELECT source_url FROM city_metrics WHERE city = ? AND metric_type IN (%s)"
        % ",".join("?" for _ in metric_types),
        (city, *metric_types),
    ).fetchall()
    return [row[0] for row in rows if row[0]]


def parse_metric_page(city, category, url):
    page = fetch_text(url, timeout=14)
    title = extract_title(page)
    text = extract_text(page)
    if category == "social":
        return parse_social_metrics(city, title, text, url)
    return parse_wage_metrics(city, title, text, url)


def collect_city_metrics(conn):
    stats = {"found": 0, "created": 0, "updated": 0, "unchanged": 0, "failed": 0}
    for city in CITY_ORDER:
        for category in ("social", "wage"):
            candidates = metric_search_candidate_urls(city, category, category_seed_urls(conn, city, category))
            parsed_candidates = []
            errors = []
            for url in candidates[:8]:
                try:
                    metrics = parse_metric_page(city, category, url)
                except Exception as exc:
                    errors.append(f"{url}: {exc}")
                    continue
                expected = set(METRIC_CATEGORY_TYPES[category])
                if {item["metric_type"] for item in metrics} & expected:
                    parsed_candidates.append(metrics)
            if not parsed_candidates:
                stats["failed"] += 1
                conn.execute(
                    "INSERT INTO collection_logs(source, result, error, run_at) VALUES (?, ?, ?, ?)",
                    (
                        f"city_metrics:{city}:{category}",
                        "failed",
                        "; ".join(errors[-2:]) or "未解析到官方指标",
                        now_iso(),
                    ),
                )
                continue
            best_metrics = max(parsed_candidates, key=lambda items: max(item.get("effective_date") or "" for item in items))
            stats["found"] += len(best_metrics)
            for item in best_metrics:
                status = upsert_metric(conn, item, status="auto_collected")
                stats[status] += 1
            conn.execute(
                "INSERT INTO collection_logs(source, result, error, run_at) VALUES (?, ?, ?, ?)",
                (
                    f"city_metrics:{city}:{category}",
                    "success",
                    "解析 %s 条，来源：%s" % (len(best_metrics), best_metrics[0]["source_url"]),
                    now_iso(),
                ),
            )
    return stats


def is_official_policy_url(url):
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if not any(host == domain or host.endswith("." + domain) for domain in OFFICIAL_POLICY_DOMAINS):
        return False
    if any(skip in url for skip in ("/index.html", "/txxgk_17196", "zzjb.rsj.sh.gov.cn")):
        return False
    return True


def normalize_policy_url(url):
    url = html.unescape(url).strip()
    url = re.sub(r"[?&](eqid|ivk_sa|version)=[^#&]+", "", url)
    return url.rstrip()


def search_policy_candidate_urls():
    urls = {}
    for query in POLICY_DISCOVERY_QUERIES:
        search_url = "https://www.so.com/s?q=" + quote(query)
        try:
            page = fetch_text(search_url, timeout=15)
        except Exception:
            continue
        found = set(re.findall(r'data-mdurl="([^"]+)"', page))
        found.update(re.findall(r'https?://(?:rsj\.sh\.gov\.cn|www\.shanghai\.gov\.cn|shanghai\.gov\.cn)/[^"\'<>\s]+', page))
        for url in found:
            url = normalize_policy_url(url)
            if is_official_policy_url(url):
                urls.setdefault(url, query)
    return list(urls)


def extract_title(page):
    meta_match = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', page, flags=re.I)
    if meta_match:
        meta_title = strip_tags(meta_match.group(1))
        if meta_title:
            return clean_policy_title(meta_title)
    h1_match = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", page, flags=re.I)
    if h1_match:
        h1_title = strip_tags(h1_match.group(1))
        if h1_title:
            return clean_policy_title(h1_title)
    title_match = re.search(r"<title>([\s\S]*?)</title>", page, flags=re.I)
    if not title_match:
        return "上海就业补贴政策"
    title = strip_tags(title_match.group(1))
    return clean_policy_title(title)


def clean_policy_title(title):
    title = title.split("_", 1)[0].strip()
    title = re.sub(r"[_-](上海市人力资源和社会保障局|上海市人民政府).*$", "", title).strip()
    return title or "上海就业补贴政策"


def extract_text(page):
    text = re.sub(r"<script[\s\S]*?</script>", " ", page, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)
    return re.sub(r"\s+", " ", text).strip()


def date_from_url(url):
    match = re.search(r"/(20\d{2})[/-]?(\d{2})[/-]?(\d{2})/", url)
    if not match:
        match = re.search(r"t(20\d{2})(\d{2})(\d{2})_", url)
    if not match:
        return None
    year, month, day = match.groups()
    return f"{year}-{month}-{day}"


def extract_policy_date(text, url):
    patterns = (
        r"(?:发布时间|发布日期|印发日期)[:：]?\s*(20\d{2})[-年](\d{1,2})[-月](\d{1,2})",
        r"(20\d{2})年(\d{1,2})月(\d{1,2})日",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            year, month, day = match.groups()
            return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return date_from_url(url)


def relevant_policy_text(text):
    return any(keyword in text for keyword in POLICY_KEYWORDS)


def build_policy_summary(text):
    anchors = POLICY_KEYWORDS + ("补贴对象范围", "补贴标准", "免申即享", "申请审核", "有效期")
    positions = [text.find(anchor) for anchor in anchors if text.find(anchor) >= 0]
    if not positions:
        return "由上海官方页面自动发现，详情以来源链接为准。"
    start = max(0, min(positions) - 80)
    snippet = text[start : start + 320]
    snippet = re.sub(r"^(首页|政务公开|便民服务|新闻发布|您现在的位置)[^。；]{0,80}", "", snippet)
    return snippet.strip(" ：;；，。") or "由上海官方页面自动发现，详情以来源链接为准。"


def build_policy_tags(title, text):
    tags = []
    combined = title + text[:600]
    tag_rules = (
        ("一次性扩岗补助", "扩岗"),
        ("一次性吸纳就业补贴", "吸纳"),
        ("稳岗返还", "稳岗"),
        ("就业见习补贴", "见习"),
        ("职业技能提升补贴", "技能提升"),
        ("新招用高校毕业生社保补贴", "社保补贴"),
        ("毕业生就业补贴", "毕业生"),
        ("求职创业补贴", "求职创业"),
    )
    for tag, keyword in tag_rules:
        if keyword in combined and tag not in tags:
            tags.append(tag)
    for keyword in POLICY_TYPE_KEYWORDS:
        if keyword in title and keyword not in tags:
            tags.append(keyword)
    if "1500" in combined and "1500元/人" not in tags:
        tags.append("1500元/人")
    if "2000" in combined and "2000元/人" not in tags:
        tags.append("2000元/人")
    if "免申即享" in combined and "免申即享" not in tags:
        tags.append("免申即享")
    tags.append("自动发现")
    return tags[:6]


def policy_dedupe_key(item):
    title = re.sub(r"[\s_《》“”\"'（）()：:，,。·]+", "", item["title"])
    title = re.sub(r"(政策解读|政策问答|问答)$", "", title)
    return title


def prefer_policy_candidate(current, candidate):
    current_score = 0
    candidate_score = 0
    if "rsj.sh.gov.cn" in current["source_url"]:
        current_score += 3
    if "rsj.sh.gov.cn" in candidate["source_url"]:
        candidate_score += 3
    if any(keyword in current["title"] for keyword in POLICY_TYPE_KEYWORDS):
        current_score += 1
    if any(keyword in candidate["title"] for keyword in POLICY_TYPE_KEYWORDS):
        candidate_score += 1
    if (candidate.get("published_date") or "") > (current.get("published_date") or ""):
        candidate_score += 1
    return candidate if candidate_score > current_score else current


def discover_shanghai_policies():
    candidates_by_title = {}
    seen = set()
    for url in search_policy_candidate_urls():
        if url in seen:
            continue
        seen.add(url)
        try:
            page = fetch_text(url, timeout=15)
        except Exception:
            continue
        title = extract_title(page)
        text = extract_text(page)
        searchable = title + " " + text[:2500]
        if not relevant_policy_text(searchable):
            continue
        published_date = extract_policy_date(text, url)
        if not published_date or published_date < POLICY_MIN_DATE:
            continue
        candidate = {
            "title": title,
            "summary": build_policy_summary(searchable),
            "agency": "上海市人力资源和社会保障局" if "rsj.sh.gov.cn" in url else "上海市人民政府",
            "published_date": published_date,
            "source_url": url,
            "tags": build_policy_tags(title, text),
        }
        key = policy_dedupe_key(candidate)
        if key in candidates_by_title:
            candidates_by_title[key] = prefer_policy_candidate(candidates_by_title[key], candidate)
        else:
            candidates_by_title[key] = candidate
    candidates = list(candidates_by_title.values())
    candidates.sort(key=lambda item: (item.get("published_date") or "", item["title"]), reverse=True)
    return candidates[:40]


def extract_date(text):
    match = re.search(r"(20\d{2})[-年./](\d{1,2})[-月./](\d{1,2})", text)
    if not match:
        return None
    year, month, day = match.groups()
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def collect_policies(conn):
    try:
        policies = discover_shanghai_policies()
    except Exception as exc:
        conn.execute(
            "INSERT INTO collection_logs(source, result, error, run_at) VALUES (?, ?, ?, ?)",
            ("shanghai_policy_discovery", "failed", str(exc), now_iso()),
        )
        return {"found": 0, "created": 0, "updated": 0, "unchanged": 0}
    stats = {"found": len(policies), "created": 0, "updated": 0, "unchanged": 0}
    for policy in policies:
        status = upsert_policy(conn, policy)
        stats[status] += 1
    conn.execute(
        "INSERT INTO collection_logs(source, result, error, run_at) VALUES (?, ?, ?, ?)",
        (
            "shanghai_policy_discovery",
            "success",
            f"发现 {stats['found']} 条，新增 {stats['created']} 条，更新 {stats['updated']} 条",
            now_iso(),
        ),
    )
    return stats


def mark_missing_metrics_stale(conn):
    rows = conn.execute("SELECT city, metric_type FROM city_metrics").fetchall()
    existing = {(row[0], row[1]) for row in rows}
    for city in CITY_ORDER:
        for metric_type in METRIC_ORDER:
            if (city, metric_type) in existing:
                continue
            upsert_metric(
                conn,
                {
                    "city": city,
                    "metric_type": metric_type,
                    "value": None,
                    "unit": "",
                    "effective_date": "",
                    "source_title": "尚未录入官方来源",
                    "source_url": "",
                    "status": "manual_review_required",
                },
            )


def collect_all(trigger="manual"):
    init_db()
    started = time.time()
    with sqlite3.connect(DB_PATH) as conn:
        manual_count = apply_manual_data(conn)
        metric_stats = collect_city_metrics(conn)
        policy_stats = collect_policies(conn)
        mark_missing_metrics_stale(conn)
        conn.execute(
            "INSERT INTO collection_logs(source, result, error, run_at) VALUES (?, ?, ?, ?)",
            (
                f"refresh:{trigger}",
                "success",
                "manual=%s, metrics_found=%s, metrics_created=%s, metrics_updated=%s, policies_found=%s, policies_created=%s, policies_updated=%s, seconds=%.2f"
                % (
                    manual_count,
                    metric_stats["found"],
                    metric_stats["created"],
                    metric_stats["updated"],
                    policy_stats["found"],
                    policy_stats["created"],
                    policy_stats["updated"],
                    time.time() - started,
                ),
                now_iso(),
            ),
        )
        conn.commit()
    return {
        "manual_records": manual_count,
        "metric_records": metric_stats["found"],
        "metric_new_records": metric_stats["created"],
        "metric_updated_records": metric_stats["updated"],
        "metric_unchanged_records": metric_stats["unchanged"],
        "metric_failed_groups": metric_stats["failed"],
        "policy_records": policy_stats["found"],
        "policy_new_records": policy_stats["created"],
        "policy_updated_records": policy_stats["updated"],
        "policy_unchanged_records": policy_stats["unchanged"],
    }


def get_latest_city_metrics():
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM city_metrics").fetchall()
        logs = conn.execute(
            "SELECT * FROM collection_logs ORDER BY id DESC LIMIT 8"
        ).fetchall()
    by_city = {
        city: {
            "city": city,
            "metrics": {},
            "updated_at": None,
            "needs_review": False,
        }
        for city in CITY_ORDER
    }
    for row in rows:
        item = dict(row)
        item["label"] = METRIC_LABELS.get(item["metric_type"], item["metric_type"])
        item["status_label"] = STATUS_LABELS.get(item["status"], item["status"])
        city = by_city.setdefault(item["city"], {"city": item["city"], "metrics": {}})
        city["metrics"][item["metric_type"]] = item
        city["updated_at"] = max(filter(None, [city.get("updated_at"), item["collected_at"]]), default=item["collected_at"])
        if item["status"] in ("manual_review_required", "stale"):
            city["needs_review"] = True
    return {
        "cities": [by_city[city] for city in CITY_ORDER],
        "metric_order": METRIC_ORDER,
        "metric_labels": METRIC_LABELS,
        "logs": [dict(row) for row in logs],
        "generated_at": now_iso(),
    }


def get_latest_policies():
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT * FROM policies
            WHERE published_date >= ?
            ORDER BY COALESCE(published_date, collected_at) DESC, id DESC
            LIMIT 60
            """,
            (POLICY_MIN_DATE,),
        ).fetchall()
    policies = []
    for row in rows:
        item = dict(row)
        try:
            item["tags"] = json.loads(item.get("tags") or "[]")
        except json.JSONDecodeError:
            item["tags"] = []
        policies.append(item)
    return {"policies": policies, "generated_at": now_iso()}
