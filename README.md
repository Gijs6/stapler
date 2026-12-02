# Stapler

A simple static site generator built with Jinja and Markdown.

## Installation

Clone the repo:

```bash
git clone https://github.com/gijs6/stapler.git
cd stapler
```

Create a virtual environment (recommended):

```bash
python -m venv .venv
source .venv/bin/activate
```

Install:

```bash
pip install -e .
```

Or with dev dependencies:

```bash
pip install -e ".[dev]"
```

## Quick start

1. Create a `stapler.toml` in your project root:

```toml
[site]
url = "https://yoursite.com"
title = "Your site"
```

2. Put your content in a `site/` directory (the default). Templates go in `site/templates/`.

3. Run:

```bash
stapler serve   # local dev server on port 8000
stapler build   # production build
```

## Configuration

### Required

```toml
[site]
url = "https://yoursite.com"
title = "Your site"
```

### Optional

#### Site metadata

```toml
[site]
description = "About your site"
base_path = "/blog"                # Deploy to example.com/blog instead of the root
language = "en"                    # Language of the feeds (default: "en")
```

#### Author info

Used in RSS/Atom feeds.

```toml
[site.author]
name = "Your name"
email = "you@example.com"
```

#### Directories

All paths are relative to where you run `stapler`.

```toml
[directories]
site = "site"                      # Content directory (default: "site")
build = "build"                    # Production output (default: "build")
build_dev = "build-dev"            # Dev server output (default: "build-dev")
templates = "templates"            # Templates folder inside the site directory (default: "templates")
blog = "blog"                      # Blog posts folder inside the site directory (default: "blog")
```

#### Default template

The template used for HTML pages that have front matter but no `template` field.

```toml
[templates]
default = "base.html"
```

#### Blog

```toml
[features.blog]
enabled = true                       # Enable blog functionality (default: false)
path = "blog"                        # URL path of the blog; "" puts it at the site root (default: name of the blog directory)
template = "blog_post.html"          # Template for individual posts
index_template = "blog_index.html"   # Template for the blog index page
tags_path = "tags"                   # URL path of tag pages, relative to the blog; "" disables them (default: "tags")
tag_template = "blog_tag.html"       # Template for a tag page (skipped if missing)
tags_template = "blog_tags.html"     # Template for the list of all tags (skipped if missing)
authors_path = "authors"             # URL path of author pages, relative to the blog; "" disables them (default: "authors")
author_template = "blog_author.html" # Template for an author page (skipped if missing)
authors_template = "blog_authors.html" # Template for the list of all authors (skipped if missing)
```

#### Authors

Posts refer to authors by key. Every author listed here gets a page; all fields are available in templates, except that `url` is always the URL path of their page.

```toml
[authors.jane]
name = "Jane"
website = "https://jane.example"
bio = "Writes things."
```

#### Sitemap and feeds

```toml
[features]
sitemap = true                     # Generate sitemap.xml (default: true)

[features.feeds]
rss = true                         # Generate rss.xml (default: true)
atom = true                        # Generate atom.xml (default: true)
tags = true                        # Also generate <tags_path>/<tag>/rss.xml and atom.xml (default: false)
```

Feeds are only generated when the blog feature is enabled. Their language comes from `site.language` (default: `en`).

#### Markdown extensions

```toml
[markdown]
extensions = ["meta", "tables", "fenced_code"]  # Python-Markdown extensions
```

## How it works

### Pages

Any `.html` or `.md` file in your site directory (excluding the templates and blog folders) becomes a page.

#### Markdown files

Markdown files are always rendered to HTML. If the front matter includes a `template` field, the result is passed to that template as `page.content`. Without a `template` field (or without front matter entirely), the raw HTML is written directly.

```markdown
---
template: base.html
title: My page
---

# Content

Regular markdown here
```

#### HTML files

HTML files with front matter are rendered through a template. The `template` field in front matter takes precedence; if omitted, the default template from `[templates].default` is used.

```html
---
title: My page
---
<h1>Content here</h1>
```

HTML files without front matter are treated as Jinja templates directly:

```html
{% extends "base.html" %}
{% block content %}
<h1>Hello</h1>
{% endblock %}
```

Front matter is YAML. All fields are available as `page.metadata.<field>` in your templates.

#### Static files

Anything that's not a `.html` or `.md` file (and not in your templates or blog folder) is copied as-is to the output directory.

### Blog

Enable the blog feature in your config, then put `.md` files in your blog directory.

```markdown
---
title: My post
date: 2025-01-15
---

Post content here
```

A post is either `<slug>.md` or a folder `<slug>/index.md`. Every other file in a folder post is copied to `<blog path>/<slug>/`, and relative links and images to those files are rewritten, so `![Screenshot](screenshot.png)` just works.

Front matter fields:

- `title`: defaults to the slug
- `date`: optional. If omitted, stapler tries to infer it from the file's git history.
- `updated`: optional date of the last real change
- `summary`: optional; defaults to the text of the first paragraph
- `tags`: list of tag names
- `authors` (or `author`): list of author keys from `[authors]`
- `lang`: optional language of the post
- `draft`: `true` keeps the post out of production builds. Drafts do show in `stapler serve`, with `post.draft` set, but never in feeds or the sitemap.

### Templates

Templates live in the directory you configured (default: `site/templates/`).

#### Available in all templates

- `data`: build info
  - `data.dev`: `true` when building for `stapler serve`
  - `data.now`: current build time
    - `data.now.date.long`: date as `%B %d, %Y` (e.g. `April 12, 2026`)
    - `data.now.date.short`: date as `%Y-%m-%d` (e.g. `2026-04-12`)
    - `data.now.time`: time as `%H:%M:%S`
    - `data.now.iso`: datetime as ISO 8601
  - `data.last_commit`: last git commit info (`None` if not in a git repo)
    - `data.last_commit.hash.short`: short 7-character commit hash
    - `data.last_commit.hash.long`: full commit hash
    - `data.last_commit.dt.date.long`: date as `%B %d, %Y` (e.g. `April 12, 2026`)
    - `data.last_commit.dt.date.short`: date as `%Y-%m-%d` (e.g. `2026-04-12`)
    - `data.last_commit.dt.time`: time as `%H:%M:%S`
    - `data.last_commit.dt.iso`: datetime as ISO 8601

#### Regular page templates

- `page`: the current page
  - `page.active_page`: identifier derived from the filename (e.g. `about` for `about.html`, `home` for `index.html`), useful for highlighting the active nav item
  - `page.canonical_path`: URL path of the page (e.g. `/about`)
  - `page.content`: page content as HTML (only present if the page has front matter)
  - `page.metadata.<field>`: any front matter field (e.g. `page.metadata.title`)

#### Blog post template

- `page`: navigation info
  - `page.active_page`: name of the blog directory (e.g. `blog`)
  - `page.canonical_path`: URL path of the post (e.g. `/blog/my-post`)
- `post`: the current blog post
  - `post.title`: post title (from front matter, or derived from the filename)
  - `post.slug`: URL slug (filename without `.md`)
  - `post.content`: post content as HTML
  - `post.date`: date as `%Y-%m-%d` (e.g. `2026-04-12`), only set if a date is available
  - `post.date_iso`: date as ISO 8601, only set if a date is available
  - `post.created`, `post.updated`: dates as `datetime` (or `None`), for your own formatting
  - `post.updated_date`, `post.updated_iso`: like `date`/`date_iso`, only set if `updated` is given
  - `post.url`: URL path of the post (e.g. `/blog/my-post`)
  - `post.summary`: summary as plain text
  - `post.tags`: list of tags, each with `name`, `slug`, `url` and `posts`
  - `post.authors`: list of authors, each with `key`, `name`, `url` (their page), `posts` and every field from the config
  - `post.lang`: the `lang` front matter field, or `None`
  - `post.draft`: whether the post is a draft
  - `post.meta`: all front matter
- `data`: same as above

#### Blog index template

- `page`: navigation info
  - `page.active_page`: name of the blog directory (e.g. `blog`)
  - `page.canonical_path`: URL path of the blog index (e.g. `/blog`)
- `posts`: list of all blog posts sorted newest first; each item has the same fields as `post` above
- `tags`: all tags, sorted by name
- `authors`: all authors from the config
- `data`: same as above

#### Tag and author templates

- `blog_tag.html`: `tag`, `posts` (that tag's posts), `page`, `data`
- `blog_tags.html`: `tags`, `page`, `data`
- `blog_author.html`: `author`, `posts` (that author's posts), `page`, `data`
- `blog_authors.html`: `authors`, `page`, `data`

## CLI

```bash
# Build with default config (stapler.toml)
stapler build

# Build with custom config
stapler build -c myconfig.toml

# Serve on default port (8000)
stapler serve

# Serve on custom port
stapler serve -p 3000

# Serve with custom config and port
stapler serve -c myconfig.toml -p 3000

# Show version
stapler --version
```
