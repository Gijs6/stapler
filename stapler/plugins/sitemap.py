import os
import xml.etree.ElementTree as ET

from .. import config as cfg


def generate_sitemap(config, build_dir, posts):
    site_url = cfg.get_site_url(config).rstrip("/")
    lastmods = {}
    drafts = set()
    for post in posts:
        if post["draft"]:
            drafts.add(post["url"])
        elif post.get("created"):
            lastmods[post["url"]] = (post.get("updated") or post["created"]).strftime("%Y-%m-%d")

    paths = []
    for root, _, files in os.walk(build_dir):
        for filename in files:
            if not filename.endswith(".html") or filename == "404.html":
                continue
            rel_path = os.path.relpath(os.path.join(root, filename), build_dir).replace("\\", "/")
            if rel_path == "index.html":
                url_path = "/"
            elif rel_path.endswith("/index.html"):
                url_path = "/" + rel_path[: -len("index.html")]
            else:
                url_path = "/" + rel_path[: -len(".html")]
            paths.append(cfg.get_base_path(config).rstrip("/") + url_path)

    urlset = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in sorted(paths, key=lambda p: (p != "/", p)):
        key = path.rstrip("/") or "/"
        if key in drafts:
            continue
        url = ET.SubElement(urlset, "url")
        ET.SubElement(url, "loc").text = f"{site_url}{path}"
        if key in lastmods:
            ET.SubElement(url, "lastmod").text = lastmods[key]

    tree = ET.ElementTree(urlset)
    ET.indent(tree, space="    ")
    tree.write(os.path.join(build_dir, "sitemap.xml"), encoding="utf-8", xml_declaration=True)
