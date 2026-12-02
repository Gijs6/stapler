import html
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timezone

from feedgen.feed import FeedGenerator
from jinja2 import TemplateNotFound

from .. import config as cfg
from ..core.utils import parse_front_matter, warn


LINK_ATTR_PATTERN = re.compile(r'(\s(?:src|href)=")([^"]+)(")')
FIRST_PARAGRAPH_PATTERN = re.compile(r"<p>(.*?)</p>", re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")


def process_blog(config, template_env, md_processor, data, build_dir, is_dev=False):
    blog_dir = cfg.get_blog_dir(config)
    entries = sorted(os.listdir(blog_dir)) if os.path.isdir(blog_dir) else []

    posts = []
    slugs = set()
    for entry in entries:
        source = _find_post_source(blog_dir, entry)
        if not source:
            continue
        filepath, slug, asset_dir = source

        if slug in slugs:
            warn(f"Duplicate blog slug: {slug}")
        slugs.add(slug)

        post = _process_post(config, md_processor, filepath, slug, asset_dir)
        if post["draft"] and not is_dev:
            continue
        posts.append(post)

    posts.sort(key=lambda p: p["created"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    out_dir = os.path.join(build_dir, cfg.get_blog_path(config))
    os.makedirs(out_dir, exist_ok=True)

    tags = _collect_tags(config, posts)
    authors = _collect_authors(config, posts)

    _render(template_env, cfg.get_blog_index_template(config), os.path.join(out_dir, "index.html"), posts=posts, tags=tags, authors=authors, page=_page(config, cfg.blog_url_path(config, "")), data=data)

    for post in posts:
        _render(template_env, cfg.get_blog_template(config), os.path.join(out_dir, f"{post['slug']}.html"), post=post, page=_page(config, post["url"]), data=data)
        if post["asset_dir"]:
            _copy_assets(post["asset_dir"], os.path.join(out_dir, post["slug"]))

    tags_path = cfg.get_blog_tags_path(config)
    if tags_path:
        tags_dir = os.path.join(out_dir, tags_path)
        _render(template_env, cfg.get_blog_tags_template(config), os.path.join(tags_dir, "index.html"), tags=tags, page=_page(config, cfg.blog_url_path(config, tags_path)), data=data, optional=True)
        for tag in tags:
            _render(template_env, cfg.get_blog_tag_template(config), os.path.join(tags_dir, f"{tag['slug']}.html"), tag=tag, posts=tag["posts"], page=_page(config, tag["url"]), data=data, optional=True)

    authors_path = cfg.get_blog_authors_path(config)
    if authors_path:
        authors_dir = os.path.join(out_dir, authors_path)
        _render(template_env, cfg.get_blog_authors_template(config), os.path.join(authors_dir, "index.html"), authors=authors, page=_page(config, cfg.blog_url_path(config, authors_path)), data=data, optional=True)
        for author in authors:
            _render(template_env, cfg.get_blog_author_template(config), os.path.join(authors_dir, f"{author['key']}.html"), author=author, posts=author["posts"], page=_page(config, author["url"]), data=data, optional=True)

    if cfg.has_feeds(config):
        feed_posts = [p for p in posts if not p["draft"]]
        _write_feeds(config, out_dir, cfg.get_site_title(config), cfg.blog_url_path(config, ""), feed_posts)
        if tags_path and cfg.has_tag_feeds(config):
            for tag in tags:
                tag_posts = [p for p in tag["posts"] if not p["draft"]]
                if tag_posts:
                    _write_feeds(config, os.path.join(out_dir, tags_path, tag["slug"]), f"{cfg.get_site_title(config)}: {tag['name']}", tag["url"], tag_posts)

    return posts


def _find_post_source(blog_dir, entry):
    path = os.path.join(blog_dir, entry)
    if entry.startswith("."):
        return None
    if os.path.isfile(path) and entry.endswith(".md"):
        return path, entry[:-3], None
    if os.path.isdir(path):
        index = os.path.join(path, "index.md")
        if os.path.isfile(index):
            return index, entry, path
    return None


def _process_post(config, md_processor, filepath, slug, asset_dir):
    with open(filepath, "r", encoding="utf-8") as f:
        metadata, markdown_content = parse_front_matter(f.read())

    content = md_processor.convert(markdown_content)
    md_processor.reset()

    url = cfg.blog_url_path(config, slug)
    if asset_dir:
        content = _rewrite_relative_links(content, asset_dir, url)

    created = _to_datetime(metadata.get("date")) or _get_git_date(filepath)
    if not created:
        warn(f"No date found for blog post: {slug}")
    updated = _to_datetime(metadata.get("updated"))

    summary = metadata.get("summary")
    if not summary:
        match = FIRST_PARAGRAPH_PATTERN.search(content)
        summary = html.unescape(TAG_PATTERN.sub("", match.group(1))) if match else ""

    post = {
        "title": metadata.get("title", slug.replace("-", " ").title()),
        "slug": slug,
        "url": url,
        "content": content,
        "content_absolute": _absolute_links(content, cfg.get_site_url(config)),
        "summary": " ".join(str(summary).split()),
        "created": created,
        "updated": updated,
        "lang": metadata.get("lang"),
        "draft": bool(metadata.get("draft", False)),
        "tag_names": _as_list(metadata.get("tags")),
        "author_keys": _as_list(metadata.get("authors", metadata.get("author"))),
        "meta": metadata,
        "filepath": filepath,
        "asset_dir": asset_dir,
    }
    if created:
        post["date"] = created.strftime("%Y-%m-%d")
        post["date_iso"] = created.isoformat()
    if updated:
        post["updated_date"] = updated.strftime("%Y-%m-%d")
        post["updated_iso"] = updated.isoformat()
    return post


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value]


def _to_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time()).replace(tzinfo=timezone.utc)
    return datetime.strptime(str(value), "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _get_git_date(filepath):
    try:
        output = subprocess.check_output(
            ["git", "log", "--follow", "--format=%ct", "--", filepath],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if output:
            return datetime.fromtimestamp(int(output.split("\n")[-1]), tz=timezone.utc)
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        pass
    return None


def _rewrite_relative_links(content, asset_dir, post_url):
    def replace(match):
        target = match.group(2)
        if target.startswith(("/", "#")) or ":" in target:
            return match.group(0)
        path = target.split("#")[0].split("?")[0]
        if not os.path.isfile(os.path.join(asset_dir, path)):
            return match.group(0)
        return f"{match.group(1)}{post_url.rstrip('/')}/{target}{match.group(3)}"

    return LINK_ATTR_PATTERN.sub(replace, content)


def _absolute_links(content, site_url):
    def replace(match):
        target = match.group(2)
        if target.startswith("/") and not target.startswith("//"):
            return f"{match.group(1)}{site_url.rstrip('/')}{target}{match.group(3)}"
        return match.group(0)

    return LINK_ATTR_PATTERN.sub(replace, content)


def slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _collect_tags(config, posts):
    tags_path = cfg.get_blog_tags_path(config)
    tags = {}
    for post in posts:
        post["tags"] = []
        for name in post["tag_names"]:
            slug = slugify(name)
            if slug not in tags:
                url = cfg.blog_url_path(config, f"{tags_path}/{slug}") if tags_path else None
                tags[slug] = {"name": name, "slug": slug, "url": url, "posts": []}
            tags[slug]["posts"].append(post)
            post["tags"].append(tags[slug])
    return sorted(tags.values(), key=lambda t: t["name"].lower())


def _collect_authors(config, posts):
    authors_path = cfg.get_blog_authors_path(config)
    authors = {}
    for key, info in cfg.get_authors(config).items():
        url = cfg.blog_url_path(config, f"{authors_path}/{key}") if authors_path else None
        authors[key] = {**info, "key": key, "name": info.get("name", key), "url": url, "posts": []}

    for post in posts:
        post["authors"] = []
        for key in post["author_keys"]:
            if key not in authors:
                warn(f"Unknown author '{key}' in blog post: {post['slug']}")
                post["authors"].append({"key": key, "name": key, "url": None, "posts": []})
                continue
            authors[key]["posts"].append(post)
            post["authors"].append(authors[key])
    return list(authors.values())


def _page(config, canonical_path):
    return {"active_page": cfg.get_blog_path(config) or "home", "canonical_path": canonical_path}


def _render(template_env, template_name, output_path, optional=False, **context):
    try:
        template = template_env.get_template(template_name)
    except TemplateNotFound:
        if not optional:
            raise
        return
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(template.render(**context))


def _copy_assets(asset_dir, target_dir):
    for root, dirs, files in os.walk(asset_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for filename in files:
            if filename.startswith(".") or (filename == "index.md" and root == asset_dir):
                continue
            source = os.path.join(root, filename)
            target = os.path.join(target_dir, os.path.relpath(source, asset_dir))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)


def _write_feeds(config, out_dir, title, url_path, posts):
    site_url = cfg.get_site_url(config).rstrip("/")
    page_url = f"{site_url}{url_path}"
    feed_base = page_url.rstrip("/")

    fg = FeedGenerator()
    fg.title(title)
    fg.description(cfg.get_site_description(config) or title)
    fg.id(page_url)
    fg.language(cfg.get_language(config))

    author_name = cfg.get_author_name(config)
    if author_name:
        fg.author(name=author_name, email=cfg.get_author_email(config) or None, uri=site_url)

    newest = max((p["updated"] or p["created"] for p in posts if p["created"]), default=None)
    if newest:
        fg.updated(newest)

    for post in reversed(posts):
        post_url = f"{site_url}{post['url']}"
        fe = fg.add_entry()
        fe.id(post_url)
        fe.title(post["title"])
        fe.link(href=post_url)
        if post["summary"]:
            fe.summary(post["summary"])
        fe.content(post["content_absolute"], type="html")
        for author in post.get("authors", []):
            entry = {"name": author["name"]}
            if author.get("url"):
                entry["uri"] = f"{site_url}{author['url']}"
            fe.author(entry)
        for tag in post.get("tags", []):
            fe.category(term=tag["slug"], label=tag["name"])
        if post["created"]:
            fe.published(post["created"])
            fe.updated(post["updated"] or post["created"])

    os.makedirs(out_dir, exist_ok=True)
    for kind in cfg.get_feed_formats(config):
        fg.link([{"href": page_url, "rel": "alternate"}, {"href": f"{feed_base}/{kind}.xml", "rel": "self"}], replace=True)
        if kind == "rss":
            fg.rss_file(os.path.join(out_dir, "rss.xml"), pretty=True)
        else:
            fg.atom_file(os.path.join(out_dir, "atom.xml"), pretty=True)
