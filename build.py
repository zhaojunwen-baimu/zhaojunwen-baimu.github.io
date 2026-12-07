#!/usr/bin/env python3
"""Build the static site from Markdown posts and HTML templates.

Usage:
    python build.py

The generated site is written to the repository root. No network access is
required; deploy the generated files directly to GitHub Pages.
"""

from __future__ import annotations

import html
import json
import math
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin
import xml.sax.saxutils as saxutils

try:
    import markdown
    import yaml
except ImportError as exc:  # pragma: no cover
    sys.exit(
        "Missing build dependency. Run: python -m pip install -r requirements.txt\n"
        f"Original error: {exc}"
    )

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
POSTS_DIR = ROOT / "content" / "posts"
STATIC_DIR = ROOT / "static"
SITE_CONFIG = ROOT / "site.json"
TZ = timezone(timedelta(hours=8))


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())

    def get_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.parts)).strip()


def strip_html(source: str) -> str:
    parser = _TextExtractor()
    parser.feed(source)
    parser.close()
    return parser.get_text()


def h(value: Any) -> str:
    return html.escape(str(value), quote=True)


def render(template_name: str, **context: Any) -> str:
    source = (TEMPLATES / template_name).read_text(encoding="utf-8")
    for key, value in context.items():
        source = source.replace("{{" + key + "}}", str(value))
    leftovers = re.findall(r"\{\{[a-zA-Z0-9_]+\}\}", source)
    if leftovers:
        raise ValueError(f"Unresolved template tokens in {template_name}: {sorted(set(leftovers))}")
    return source


def absolute_url(base: str, path: str) -> str:
    if not base:
        return ""
    return urljoin(base.rstrip("/") + "/", path.lstrip("/"))


def parse_post(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---"):
        raise ValueError(f"{path.name}: missing YAML front matter")

    parts = raw.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"{path.name}: malformed front matter")

    meta = yaml.safe_load(parts[1]) or {}
    body = parts[2].lstrip("\n")

    required = ["title", "date", "summary"]
    missing = [key for key in required if not meta.get(key)]
    if missing:
        raise ValueError(f"{path.name}: missing required front matter keys: {missing}")

    post_date = meta["date"]
    if isinstance(post_date, datetime):
        post_date = post_date.date()
    elif isinstance(post_date, str):
        post_date = date.fromisoformat(post_date)
    elif not isinstance(post_date, date):
        raise ValueError(f"{path.name}: invalid date")

    md = markdown.Markdown(
        extensions=["extra", "sane_lists", "smarty"],
        output_format="html5",
    )
    content_html = md.convert(body)
    content_text = strip_html(content_html)
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", content_text))
    latin_words = len(re.findall(r"[A-Za-z0-9]+", content_text))
    reading_time = max(1, math.ceil(chinese_chars / 400 + latin_words / 220))

    tags = meta.get("tags") or []
    if isinstance(tags, str):
        tags = [item.strip() for item in tags.split(",") if item.strip()]

    summary = str(meta["summary"]).strip()
    category = str(meta.get("category") or "随笔").strip()
    slug = path.stem

    return {
        "slug": slug,
        "title": str(meta["title"]).strip(),
        "date": post_date,
        "date_iso": post_date.isoformat(),
        "date_display": post_date.strftime("%Y.%m.%d"),
        "date_short": post_date.strftime("%m.%d"),
        "date_zh": f"{post_date.year} 年 {post_date.month} 月 {post_date.day} 日",
        "year": post_date.year,
        "category": category,
        "tags": [str(tag).strip() for tag in tags if str(tag).strip()],
        "summary": summary,
        "content_html": content_html,
        "content_text": content_text,
        "reading_time": reading_time,
        "url": f"posts/{slug}.html",
    }


def nav_state(key: str) -> dict[str, str]:
    return {
        "writing_current": 'aria-current="page"' if key in {"home", "post"} else "",
        "archive_current": 'aria-current="page"' if key == "archive" else "",
        "about_current": 'aria-current="page"' if key == "about" else "",
    }


def contact_markup(site: dict[str, Any], root: str = "") -> tuple[str, str, str]:
    github = str(site.get("github") or "").strip()
    email = str(site.get("email") or "").strip()

    footer_github = ""
    footer_email = ""
    if github:
        footer_github = f'<a href="{h(github)}" rel="me noopener" target="_blank">GitHub</a>'
    if email:
        footer_email = f'<a href="mailto:{h(email)}">邮箱</a>'

    links: list[str] = []
    if github:
        links.append(
            f'<a href="{h(github)}" rel="me noopener" target="_blank">GitHub <span aria-hidden="true">↗</span></a>'
        )
    if email:
        links.append(f'<a href="mailto:{h(email)}">写一封邮件 <span aria-hidden="true">→</span></a>')

    if links:
        contact = '<div class="contact-links">' + "".join(links) + "</div>"
    else:
        contact = (
            '<p class="contact-note">这个站点还在安静地生长。'
            "如果你愿意，也可以在 GitHub 上找到我。</p>"
        )

    return contact, footer_github, footer_email


def make_page(
    site: dict[str, Any],
    base_url: str,
    *,
    page_key: str,
    page_title: str,
    meta_description: str,
    content: str,
    path: str,
    root: str = "",
    og_type: str = "website",
) -> str:
    canonical = absolute_url(base_url, path) if base_url else ""
    canonical_block = f'<link rel="canonical" href="{h(canonical)}">' if canonical else ""
    og_url_block = f'<meta property="og:url" content="{h(canonical)}">' if canonical else ""
    contact, footer_github, footer_email = contact_markup(site, root)

    base_context = {
        "page_title": h(page_title),
        "meta_description": h(meta_description),
        "author": h(site.get("author") or "一位写作者"),
        "site_title": h(site.get("title") or "留白"),
        "site_title_en": h(site.get("title_en") or ""),
        "root": root,
        "page_key": page_key,
        "body_class": f"page-{page_key}",
        "og_type": og_type,
        "og_image": h(absolute_url(base_url, "static/og.png")),
        "canonical_block": canonical_block,
        "og_url_block": og_url_block,
        "year": date.today().year,
        "footer_tagline": h(site.get("tagline") or site.get("description") or ""),
        "footer_github": footer_github,
        "footer_email": footer_email,
        "content": content,
        **nav_state(page_key),
    }
    return render("base.html", **base_context)


def post_list_markup(posts: list[dict[str, Any]], root: str) -> str:
    rows: list[str] = []
    arrow = (
        '<div class="post-arrow" aria-hidden="true">'
        '<svg viewBox="0 0 24 24"><path d="M6 18 18 6M8 6h10v10"></path></svg>'
        "</div>"
    )
    for index, post in enumerate(posts):
        badge = '<span class="latest-badge">NEW</span>' if index == 0 else ""
        rows.append(
            f'<article class="post-item">'
            f'<a class="post-link" href="{root}{post["url"]}">'
            f'<div class="post-date"><time datetime="{post["date_iso"]}">{post["date_short"]}</time>'
            f'<span>{post["year"]}</span></div>'
            f'<div class="post-main">'
            f'<div class="post-kicker"><span>{h(post["category"])}</span>{badge}</div>'
            f'<h3 class="post-title">{h(post["title"])}</h3>'
            f'<p class="post-summary">{h(post["summary"])}</p>'
            "</div>"
            f"{arrow}"
            "</a>"
            "</article>"
        )
    return "\n".join(rows)


def tag_links_markup(post: dict[str, Any], root: str) -> str:
    if not post["tags"]:
        return ""
    return "".join(
        f'<a class="tag" href="{root}index.html?q={quote(tag)}">{h(tag)}</a>' for tag in post["tags"]
    )


def make_index(site: dict[str, Any], posts: list[dict[str, Any]], base_url: str) -> str:
    content = render(
        "index.html",
        **{
            "root": "",
            "intro": h(site.get("intro") or ""),
            "now": h(site.get("now") or ""),
            "hero_note": h(site.get("hero_note") or ""),
            "author": h(site.get("author") or "一位写作者"),
            "author_en": h(site.get("author_en") or ""),
            "established": h(site.get("established") or str(date.today().year)),
            "post_count": len(posts),
            "posts_html": post_list_markup(posts, ""),
        },
    )
    return make_page(
        site,
        base_url,
        page_key="home",
        page_title=f"{site.get('title', '留白')} · 在喧闹的世界里，留一点空白",
        meta_description=site.get("description") or "",
        content=content,
        path="",
    )


def make_archive(site: dict[str, Any], posts: list[dict[str, Any]], base_url: str) -> str:
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for post in posts:
        grouped[post["year"]].append(post)

    year_blocks: list[str] = []
    for year in sorted(grouped, reverse=True):
        year_posts = grouped[year]
        rows = []
        for post in year_posts:
            rows.append(
                f'<a class="archive-row" href="{post["url"]}">'
                f'<time datetime="{post["date_iso"]}">{post["date_short"]}</time>'
                f'<span class="archive-title">{h(post["title"])}</span>'
                f'<span class="archive-cat">{h(post["category"])}</span>'
                '<span class="archive-arrow" aria-hidden="true">↗</span>'
                "</a>"
            )
        year_blocks.append(
            f'<section class="archive-year">'
            f"<h2>{year}<span>共 {len(year_posts)} 篇</span></h2>"
            f'<div class="archive-list">{"".join(rows)}</div>'
            "</section>"
        )

    counts = Counter(tag for post in posts for tag in post["tags"])
    tag_html = "".join(
        f'<a class="tag" href="index.html?q={quote(tag)}">{h(tag)} '
        f'<span class="tag-count">{count}</span></a>'
        for tag, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    )

    content = render(
        "archive.html",
        **{
            "root": "",
            "post_count": len(posts),
            "tag_count": len(counts),
            "years_html": "\n".join(year_blocks),
            "tags_html": tag_html,
        },
    )
    return make_page(
        site,
        base_url,
        page_key="archive",
        page_title=f"文章归档 · {site.get('title', '留白')}",
        meta_description=f"{site.get('title', '留白')}的全部文章归档，共 {len(posts)} 篇。",
        content=content,
        path="archive.html",
    )


def make_post(
    site: dict[str, Any],
    post: dict[str, Any],
    previous_post: dict[str, Any] | None,
    next_post: dict[str, Any] | None,
    base_url: str,
) -> str:
    if previous_post:
        prev_html = (
            f'<a href="../{previous_post["url"]}">'
            '<span class="post-nav-label">← 更新的文章</span>'
            f'<span class="post-nav-title">{h(previous_post["title"])}</span>'
            "</a>"
        )
    else:
        prev_html = '<span class="post-nav-empty" aria-hidden="true"></span>'

    if next_post:
        next_html = (
            f'<a href="../{next_post["url"]}">'
            '<span class="post-nav-label">更早的文章 →</span>'
            f'<span class="post-nav-title">{h(next_post["title"])}</span>'
            "</a>"
        )
    else:
        next_html = '<span class="post-nav-empty" aria-hidden="true"></span>'

    content = render(
        "post.html",
        **{
            "root": "../",
            "title": h(post["title"]),
            "summary": h(post["summary"]),
            "category": h(post["category"]),
            "date_iso": post["date_iso"],
            "date_display": post["date_display"],
            "date_zh": post["date_zh"],
            "reading_time": post["reading_time"],
            "tags_html": tag_links_markup(post, "../"),
            "content": post["content_html"],
            "prev_html": prev_html,
            "next_html": next_html,
        },
    )
    return make_page(
        site,
        base_url,
        page_key="post",
        page_title=f"{post['title']} · {site.get('title', '留白')}",
        meta_description=post["summary"],
        content=content,
        path=post["url"],
        root="../",
        og_type="article",
    )


def make_about(site: dict[str, Any], base_url: str) -> str:
    contact, _, _ = contact_markup(site)
    avatar = str(site.get("avatar") or "static/avatar.svg")
    avatar_url = avatar if avatar.startswith(("http://", "https://")) else avatar
    content = render(
        "about.html",
        **{
            "root": "",
            "author": h(site.get("author") or "一位写作者"),
            "avatar": h(avatar_url),
            "contact_html": contact,
        },
    )
    return make_page(
        site,
        base_url,
        page_key="about",
        page_title=f"关于 · {site.get('title', '留白')}",
        meta_description=f"关于{site.get('author', '我')}，以及{site.get('title', '留白')}这个小小的角落。",
        content=content,
        path="about.html",
    )


def make_404(site: dict[str, Any], base_url: str) -> str:
    content = render("404.html", root="/")
    return make_page(
        site,
        base_url,
        page_key="404",
        page_title=f"页面未找到 · {site.get('title', '留白')}",
        meta_description="这一页走丢了。",
        content=content,
        path="404.html",
        root="/",
    )


def make_feed(site: dict[str, Any], posts: list[dict[str, Any]], base_url: str) -> str:
    channel_url = absolute_url(base_url, "")
    updated = datetime.combine(posts[0]["date"], time(9, 0), tzinfo=TZ) if posts else datetime.now(TZ)
    items: list[str] = []
    for post in posts:
        url = absolute_url(base_url, post["url"])
        published = datetime.combine(post["date"], time(9, 0), tzinfo=TZ)
        description = saxutils.escape(post["summary"])
        body = post["content_html"].replace("]]>", "]]]]><![CDATA[>")
        items.append(
            "<item>"
            f"<title>{saxutils.escape(post['title'])}</title>"
            f"<link>{saxutils.escape(url)}</link>"
            f'<guid isPermaLink="true">{saxutils.escape(url)}</guid>'
            f"<category>{saxutils.escape(post['category'])}</category>"
            f"<pubDate>{format_datetime(published)}</pubDate>"
            f"<description>{description}</description>"
            f"<content:encoded><![CDATA[{body}]]></content:encoded>"
            "</item>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" '
        'xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
        "<channel>\n"
        f"<title>{saxutils.escape(site.get('title', '留白'))}</title>\n"
        f"<link>{saxutils.escape(channel_url)}</link>\n"
        f"<description>{saxutils.escape(site.get('description', ''))}</description>\n"
        "<language>zh-CN</language>\n"
        f"<lastBuildDate>{format_datetime(updated)}</lastBuildDate>\n"
        f'<atom:link href="{saxutils.escape(absolute_url(base_url, "feed.xml"))}" '
        'rel="self" type="application/rss+xml"/>\n'
        + "\n".join(items)
        + "\n</channel>\n</rss>\n"
    )


def make_sitemap(site: dict[str, Any], posts: list[dict[str, Any]], base_url: str) -> str:
    entries = [
        (absolute_url(base_url, ""), posts[0]["date_iso"] if posts else date.today().isoformat()),
        (absolute_url(base_url, "archive.html"), posts[0]["date_iso"] if posts else date.today().isoformat()),
        (absolute_url(base_url, "about.html"), date.today().isoformat()),
    ]
    entries.extend((absolute_url(base_url, post["url"]), post["date_iso"]) for post in posts)

    urls = "\n".join(
        f"<url><loc>{saxutils.escape(url)}</loc><lastmod>{lastmod}</lastmod></url>"
        for url, lastmod in entries
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n</urlset>\n"
    )


def make_search_index(posts: list[dict[str, Any]]) -> str:
    data = [
        {
            "title": post["title"],
            "summary": post["summary"],
            "content": post["content_text"][:2400],
            "tags": post["tags"],
            "category": post["category"],
            "dateDisplay": post["date_display"],
            "url": post["url"],
        }
        for post in posts
    ]
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def main() -> None:
    site = json.loads(SITE_CONFIG.read_text(encoding="utf-8"))
    base_url = str(site.get("url") or "http://localhost:8000").rstrip("/")

    post_paths = sorted(POSTS_DIR.glob("*.md"))
    if not post_paths:
        sys.exit("No posts found in content/posts")

    posts = [parse_post(path) for path in post_paths]
    posts.sort(key=lambda item: (item["date"], item["slug"]), reverse=True)

    for name in ("posts",):
        target = ROOT / name
        if target.exists():
            shutil.rmtree(target)

    write(ROOT / "index.html", make_index(site, posts, base_url))
    write(ROOT / "archive.html", make_archive(site, posts, base_url))
    write(ROOT / "about.html", make_about(site, base_url))
    write(ROOT / "404.html", make_404(site, base_url))

    for index, post in enumerate(posts):
        newer = posts[index - 1] if index > 0 else None
        older = posts[index + 1] if index + 1 < len(posts) else None
        write(ROOT / "posts" / f"{post['slug']}.html", make_post(site, post, newer, older, base_url))

    write(ROOT / "feed.xml", make_feed(site, posts, base_url))
    write(ROOT / "sitemap.xml", make_sitemap(site, posts, base_url))
    write(ROOT / "search-index.json", make_search_index(posts))
    write(
        ROOT / "robots.txt",
        "User-agent: *\nAllow: /\n\nSitemap: " + absolute_url(base_url, "sitemap.xml") + "\n",
    )
    write(ROOT / ".nojekyll", "")

    print(f"Built {len(posts)} posts into {ROOT}")
    print(f"Base URL: {base_url}")
    print("Open index.html or run: python -m http.server 8000")


if __name__ == "__main__":
    main()
