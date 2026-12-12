#!/usr/bin/env python3
"""analysis_results/ から静的サイト（Web公開用）を生成する。

各銘柄ディレクトリのHTMLレポートはそのままコピーし、raw_data_*.mdは
整形表示（Markdown→HTML）と生データ表示（<pre>）の2種類のページを生成する。
併せて銘柄一覧のトップページ・各銘柄ディレクトリの一覧ページと、
market_watch/quotes/ の最新スナップショットから株価ダッシュボード(dashboard.html)も生成する。

使い方: python3 scripts/build_static_site.py [--src analysis_results] [--out analysis_results/_site]
                                            [--quotes-dir market_watch/quotes]
"""
import argparse
import html
import re
import shutil
from pathlib import Path

from markdown_it import MarkdownIt

from dashboard_page import DASHBOARD_CSS, load_latest_snapshot, render_dashboard_body
from dividends_page import DIVIDENDS_CSS, render_dividends_body

REPO_ROOT = Path(__file__).resolve().parent.parent

DATE_RE = re.compile(r"_(\d{8})\.")
LAST_UPDATED_RE = re.compile(r"最終更新日[:：]\s*(\d{4})-(\d{2})-(\d{2})")
URL_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")

STYLE_CSS = """
:root {
  --bg: #21222c; --container-bg: #282a36; --fg: #f8f8f2; --muted: #6272a4; --border: #44475a; --th-bg: #44475a;
  --stripe-bg: #2d2f3f; --box-bg: #343649;
  --cyan: #8be9fd; --green: #50fa7b; --orange: #ffb86c; --pink: #ff79c6; --purple: #bd93f9; --yellow: #f1fa8c;
}
html[data-theme="catppuccin-mocha"] {
  --bg: #181825; --container-bg: #1e1e2e; --fg: #cdd6f4; --muted: #7f849c; --border: #45475a; --th-bg: #45475a;
  --stripe-bg: #313244; --box-bg: #313244;
  --cyan: #89dceb; --green: #a6e3a1; --orange: #fab387; --pink: #f5c2e7; --purple: #cba6f7; --yellow: #f9e2af;
}
html[data-theme="catppuccin-latte"] {
  --bg: #e6e9ef; --container-bg: #eff1f5; --fg: #4c4f69; --muted: #6c6f85; --border: #bcc0cc; --th-bg: #4c4f69;
  --stripe-bg: #e6e9ef; --box-bg: #ccd0da;
  --cyan: #04a5e5; --green: #40a02b; --orange: #fe640b; --pink: #ea76cb; --purple: #8839ef; --yellow: #df8e1d;
}
body { font-family: "Hiragino Sans", "Helvetica Neue", Arial, "Yu Gothic", sans-serif; line-height: 1.7; color: var(--fg); background: var(--bg); margin: 0; padding: 0; }
.container { max-width: 1000px; margin: 0 auto; padding: 30px 24px 80px; background: var(--container-bg); box-shadow: 0 0 24px rgba(0,0,0,0.5); }
.controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; }
.controls label { font-size: 0.85rem; color: var(--muted); }
.controls label[for="theme-select"] { margin-left: auto; }
.controls select { font: inherit; font-size: 0.85rem; padding: 6px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--box-bg); color: var(--fg); }
h1 { font-size: 1.7em; color: var(--purple); border-bottom: 4px solid var(--purple); padding-bottom: 12px; margin-bottom: 16px; }
h2 { font-size: 1.25em; color: var(--container-bg); background: var(--purple); padding: 8px 14px; margin-top: 36px; border-radius: 4px; }
h3 { font-size: 1.05em; color: var(--cyan); border-left: 4px solid var(--pink); padding-left: 10px; margin-top: 24px; }
a { color: var(--cyan); text-decoration: none; }
a:hover { text-decoration: underline; color: var(--pink); }
table { border-collapse: collapse; width: 100%; margin: 14px 0 24px; font-size: 0.92em; }
th, td { border: 1px solid var(--border); padding: 6px 10px; text-align: right; color: var(--fg); }
th { background: var(--th-bg); color: var(--yellow); text-align: center; }
td:first-child, th:first-child { text-align: left; }
tr:nth-child(even) td { background: var(--stripe-bg); }
.note { color: var(--muted); font-size: 0.88em; }
.file-list { list-style: none; padding: 0; }
.file-list li { background: var(--box-bg); border: 1px solid var(--border); border-radius: 6px; padding: 10px 14px; margin: 8px 0; }
#company-table th { cursor: pointer; user-select: none; }
#company-table th:hover { color: var(--pink); }
#company-table th.sort-asc::after { content: " \\25B2"; }
#company-table th.sort-desc::after { content: " \\25BC"; }
.filter-box { width: 100%; box-sizing: border-box; padding: 10px 14px; margin: 12px 0 20px; font-size: 1em; background: var(--box-bg); color: var(--fg); border: 1px solid var(--border); border-radius: 6px; }
pre { background: var(--box-bg); border: 1px solid var(--border); border-radius: 6px; padding: 16px; overflow-x: auto; white-space: pre-wrap; word-break: break-word; font-size: 0.88em; }
.md-content ul, .md-content ol { padding-left: 1.4em; }
.md-content strong { color: var(--yellow); }
footer { margin-top: 60px; color: var(--muted); font-size: 0.8em; text-align: center; }
""".strip()

SITE_JS = """
(function() {
  var KEY = "stock-analysis-theme";
  var select = document.getElementById("theme-select");
  function apply(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    if (select) select.value = theme;
  }
  apply(localStorage.getItem(KEY) || "dracula");
  if (select) {
    select.addEventListener("change", function() {
      localStorage.setItem(KEY, select.value);
      apply(select.value);
    });
  }
})();
""".strip()

THEME_CONTROLS = """<div class="controls">
<label for="theme-select">配色</label>
<select id="theme-select">
<option value="dracula">\U0001F9DB Dracula</option>
<option value="catppuccin-mocha">\U0001F431 Catppuccin Mocha</option>
<option value="catppuccin-latte">☕ Catppuccin Latte</option>
</select>
</div>"""


def render_markdown(text: str) -> str:
    # 日本語の句読点・括弧がURLに巻き込まれるlinkify-itの誤爆を避けるため、
    # 自前の正規表現でURL範囲を確定してから <URL> 形式のautolinkに変換する。
    text = URL_RE.sub(lambda m: f"<{m.group(0)}>", text)
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    return md.render(text)


def extract_date(filename: str) -> str:
    m = DATE_RE.search(filename)
    return m.group(1) if m else ""


def extract_last_updated(path: Path) -> str:
    """raw_data.md冒頭の「最終更新日」行から日付(YYYYMMDD)を取得する。無ければ空文字。

    軽量フロー更新（既存raw_data.mdへのEdit追記）ではファイル名は変わらないため、
    ファイル名の日付だけでは実際の分析日とズレる。SKILL.mdの規約で毎回更新される
    この明示フィールドを優先的な情報源として使う。
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    m = LAST_UPDATED_RE.search(text)
    return f"{m.group(1)}{m.group(2)}{m.group(3)}" if m else ""


def md_date(path: Path) -> str:
    """raw_data.mdの実際の分析日。最終更新日フィールドを優先し、無ければ
    （フィールド未導入の旧ファイル向けに）ファイル名の日付にフォールバックする。"""
    return extract_last_updated(path) or extract_date(path.name)


def format_date(d: str) -> str:
    return f"{d[0:4]}/{d[4:6]}/{d[6:8]}" if len(d) == 8 else d


def page(title: str, breadcrumb: str, body: str, depth: int, wide: bool = False) -> str:
    prefix = "../" * depth
    container_class = "container wide" if wide else "container"
    return f"""<!DOCTYPE html>
<html lang="ja" data-theme="dracula">
<head>
<meta charset="UTF-8">
<title>{html.escape(title)}</title>
<link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body>
<div class="{container_class}">
{THEME_CONTROLS}
{breadcrumb}
{body}
</div>
<script src="{prefix}assets/site.js"></script>
</body>
</html>
"""


def company_breadcrumb(company_dirname: str, filename: str) -> str:
    return (
        f'<p class="note"><a href="../index.html">銘柄一覧</a> &raquo; '
        f'<a href="index.html">{html.escape(company_dirname)}</a> &raquo; {html.escape(filename)}</p>'
    )


def build(src: Path, out: Path, quotes_dir: Path) -> int:
    # outディレクトリ自体はrmtreeで作り直さず、中身だけ消す。
    # 本番配信先(/var/www/stock-analysis等)は親ディレクトリがroot所有で、
    # ディレクトリ自体の削除にはparentへの書き込み権限が要るため失敗しうる。
    if out.exists():
        for child in out.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
    else:
        out.mkdir(parents=True)
    assets = out / "assets"
    assets.mkdir()
    (assets / "style.css").write_text(STYLE_CSS + "\n" + DASHBOARD_CSS + "\n" + DIVIDENDS_CSS, encoding="utf-8")
    (assets / "site.js").write_text(SITE_JS, encoding="utf-8")

    companies = []
    for company_dir in sorted(src.iterdir()):
        if not company_dir.is_dir() or company_dir.name.startswith("_"):
            continue
        m = re.match(r"^(.+?)_(.+)$", company_dir.name)
        code, name = (m.group(1), m.group(2)) if m else (company_dir.name, "")
        out_company = out / company_dir.name
        out_company.mkdir(parents=True, exist_ok=True)

        reports = sorted(company_dir.glob("*.html"), key=lambda p: extract_date(p.name), reverse=True)
        mds = sorted(company_dir.glob("*.md"), key=md_date, reverse=True)

        report_links = []
        for f in reports:
            shutil.copy2(f, out_company / f.name)
            report_links.append((f.name, format_date(extract_date(f.name))))

        md_links = []
        for f in mds:
            text = f.read_text(encoding="utf-8")
            rendered_name = f.stem + ".html"
            raw_name = f.stem + ".raw.html"
            rendered_body = (
                f'<h1>{html.escape(f.name)}</h1>'
                f'<p class="note"><a href="{raw_name}">生データ表示</a></p>'
                f'<div class="md-content">{render_markdown(text)}</div>'
            )
            (out_company / rendered_name).write_text(
                page(f.name, company_breadcrumb(company_dir.name, f.name), rendered_body, depth=1),
                encoding="utf-8",
            )
            raw_body = (
                f'<h1>{html.escape(f.name)}（生データ）</h1>'
                f'<p class="note"><a href="{rendered_name}">整形表示</a></p>'
                f'<pre>{html.escape(text)}</pre>'
            )
            (out_company / raw_name).write_text(
                page(f.name + "（生データ）", company_breadcrumb(company_dir.name, f.name), raw_body, depth=1),
                encoding="utf-8",
            )
            md_links.append((f.name, rendered_name, raw_name, format_date(md_date(f))))

        body = f"<h1>{html.escape(name)}（{html.escape(code)}）</h1>"
        body += '<h2>分析レポート</h2><ul class="file-list">'
        for fname, d in report_links:
            body += f'<li><a href="{html.escape(fname)}">{html.escape(fname)}</a> <span class="note">{d}</span></li>'
        body += "</ul>"
        if md_links:
            body += '<h2>生データ (raw_data)</h2><ul class="file-list">'
            for fname, rendered_name, raw_name, d in md_links:
                body += (
                    f'<li>{html.escape(fname)} <span class="note">{d}</span> — '
                    f'<a href="{rendered_name}">整形表示</a> / <a href="{raw_name}">生データ</a></li>'
                )
            body += "</ul>"
        body += '<p><a href="../index.html">&larr; 銘柄一覧に戻る</a></p>'
        (out_company / "index.html").write_text(
            page(f"{name}（{code}）", "", body, depth=1), encoding="utf-8"
        )

        # 「最新レポート日」は会社ディレクトリ内の全ファイルから見た実際の最新分析日。
        # HTMLはフル再生成時のみファイル名が更新されるが、raw_data.mdは軽量フロー更新でも
        # 最終更新日フィールドが都度更新されるため、両者を突き合わせて最大値を取る。
        raw_dates = [extract_date(f.name) for f in reports] + [md_date(f) for f in mds]
        raw_dates = [d for d in raw_dates if d]
        latest_date = format_date(max(raw_dates)) if raw_dates else ""
        companies.append((code, name, company_dir.name, latest_date))

    companies.sort(key=lambda c: c[0])
    rows = "\n".join(
        f'<tr><td>{html.escape(code)}</td><td><a href="{html.escape(dirname)}/index.html">{html.escape(name)}</a></td>'
        f'<td>{d}</td></tr>'
        for code, name, dirname, d in companies
    )
    snapshot = load_latest_snapshot(quotes_dir)
    dashboard_note = f"(最新: {html.escape(snapshot['date'])}の終値)" if snapshot else ""
    body = f"""<h1>日本株分析レポート一覧</h1>
<p><a href="dashboard.html">💹 株価ダッシュボード →</a> <span class="note">{dashboard_note}</span>
　<a href="dividends.html">💰 受取配当金 →</a></p>
<p class="note">{len(companies)}銘柄</p>
<input type="text" id="filter" class="filter-box" placeholder="銘柄コード・会社名で絞り込み" oninput="filterTable()">
<table id="company-table">
<thead><tr>
<th onclick="sortTable(0,'num')">コード</th>
<th onclick="sortTable(1,'str')">会社名</th>
<th onclick="sortTable(2,'str')">最新レポート日</th>
</tr></thead>
<tbody>
{rows}
</tbody>
</table>
<script>
function filterTable() {{
  const q = document.getElementById('filter').value.toLowerCase();
  document.querySelectorAll('#company-table tbody tr').forEach(function(tr) {{
    tr.style.display = tr.textContent.toLowerCase().includes(q) ? '' : 'none';
  }});
}}
let sortState = {{col: -1, asc: true}};
function sortTable(colIndex, type) {{
  const table = document.getElementById('company-table');
  const tbody = table.tBodies[0];
  const rows = Array.from(tbody.rows);
  const asc = sortState.col === colIndex ? !sortState.asc : true;
  rows.sort(function(a, b) {{
    let va = a.cells[colIndex].textContent.trim();
    let vb = b.cells[colIndex].textContent.trim();
    if (type === 'num') {{ va = parseFloat(va) || 0; vb = parseFloat(vb) || 0; }}
    if (va < vb) return asc ? -1 : 1;
    if (va > vb) return asc ? 1 : -1;
    return 0;
  }});
  rows.forEach(function(r) {{ tbody.appendChild(r); }});
  sortState = {{col: colIndex, asc: asc}};
  table.querySelectorAll('th').forEach(function(th, i) {{
    th.classList.remove('sort-asc', 'sort-desc');
    if (i === colIndex) th.classList.add(asc ? 'sort-asc' : 'sort-desc');
  }});
}}
</script>
"""
    (out / "index.html").write_text(page("日本株分析レポート一覧", "", body, depth=0), encoding="utf-8")

    dashboard_crumb = '<p class="note"><a href="index.html">銘柄一覧</a> &raquo; 株価ダッシュボード</p>'
    (out / "dashboard.html").write_text(
        page("株価ダッシュボード", dashboard_crumb,
             render_dashboard_body(snapshot, {code: dirname for code, _, dirname, _ in companies}),
             depth=0, wide=True),
        encoding="utf-8")
    dividends_crumb = '<p class="note"><a href="index.html">銘柄一覧</a> &raquo; 受取配当金</p>'
    (out / "dividends.html").write_text(
        page("受取配当金", dividends_crumb, render_dividends_body(), depth=0, wide=True), encoding="utf-8")
    return len(companies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", default="analysis_results", help="入力ディレクトリ（既定: analysis_results）")
    parser.add_argument("--out", default="analysis_results/_site", help="出力ディレクトリ（既定: analysis_results/_site）")
    parser.add_argument("--quotes-dir", default=str(REPO_ROOT / "market_watch" / "quotes"),
                        help="株価スナップショットのディレクトリ（既定: market_watch/quotes）")
    args = parser.parse_args()
    count = build(Path(args.src), Path(args.out), Path(args.quotes_dir))
    print(f"生成完了: {args.out}（{count}銘柄）")


if __name__ == "__main__":
    main()
