#!/usr/bin/env python3
"""islam-love.ru — wrap wayback content (Joomla .item-page) in custom masjid theme.
   Rewriting не делается. Только: clean nav-junk, wrap in template, generate hand-written
   home/about/ob-avtore + one new tsvety article with j-flo dofollow."""
from __future__ import annotations
import pathlib, re, shutil, datetime, html, json
from jinja2 import Environment, FileSystemLoader, select_autoescape
from selectolax.parser import HTMLParser
import markdown as md_lib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
CONTENT = ROOT / "content"
IMAGES = ROOT / "images"
OLD_DIST = ROOT / "waki" / "dist"
NEW_DIST = ROOT / "dist_new"
YEAR = datetime.date.today().year
DOMAIN = "islam-love.ru"

SECTIONS = {
    "islam-iman-ikhsan":     ("Вероучение",         "hero-arabesque-pattern.jpg"),
    "namaz":                 ("Намаз",              "namaz-prayer-mat.jpg"),
    "uraza":                 ("Ураза (Пост)",       "uraza-iftar-table.jpg"),
    "zakat":                 ("Закят",              "hero-tatar-mosque-outdoor.jpg"),
    "hajj":                  ("Хадж",               "hajj-desert-caravan.jpg"),
    "khadisy":               ("Хадисы",             "khadisy-open-book.jpg"),
    "stati":                 ("Статьи",             "stati-old-books.jpg"),
    "pyatnichnye-propovedi": ("Пятничные проповеди","propovedi-mosque-minbar.jpg"),
    "pritchi":               ("Истории и притчи",   "pritchi-open-garden.jpg"),
    "imena":                 ("Мусульманские имена","imena-arabic-calligraphy-wall.jpg"),
    "novosti":               ("Новости",            "hero-mosque-courtyard.jpg"),
    "books":                 ("Книги",              "books-quran-stand.jpg"),
    "catalog-mechetey-i-medrese-rf": ("Мечети и медресе РФ", "mechety-medrese-catalog.jpg"),
    "lishnosti":             ("Личности",           "stati-old-books.jpg"),
}


def parse_author():
    p = CONTENT / "author.md"
    if not p.exists(): return None, ""
    text = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not m: return None, ""
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip().strip('"').strip("'")
    body = m.group(2).strip()
    body_html = md_lib.markdown(body, extensions=["extra", "sane_lists"])
    return fm, body_html


def parse_content_md(p: pathlib.Path):
    text = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not m: return None, ""
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip().strip('"').strip("'")
    body = m.group(2).strip()
    body_html = md_lib.markdown(body, extensions=["extra", "sane_lists"])
    return fm, body_html


def extract_body(html_text: str) -> tuple[str, str, str]:
    """Return (title, h1, item_page_html)."""
    tree = HTMLParser(html_text)
    tn = tree.css_first("title")
    title = tn.text().strip() if tn else ""
    # Strip suffix
    title = re.sub(r'\s*\|\s*www\.islam-love\.ru\s*$', '', title, flags=re.I)

    h1 = ""
    hn = tree.css_first("h1")
    if hn: h1 = hn.text().strip()
    if not h1 or len(h1) < 3:
        # Joomla often puts h2.itemTitle
        for sel in [".itemTitle", "h2.title", ".article-title", ".contentheading"]:
            el = tree.css_first(sel)
            if el:
                h1 = el.text().strip()
                break
    if not h1: h1 = title

    # Extract .item-page (Joomla) — item first (single article), listing selectors as fallback
    body = ""
    for sel in [".item-page", ".itemFullText", ".article-content", ".blog-item", "article",
                # Listing/category selectors (Joomla blog view)
                ".blog", ".itemList", ".category-desc", ".itemListSubCategories",
                "#content-wrap", "main"]:
        el = tree.css_first(sel)
        if el:
            # Strip Joomla plugins/nav
            for junk in el.css(".tags, .article-info, .pagenavigation, .itemToolbar, .itemNavigation, .itemBackToTop, .itemComments, .itemRatingBlock, .itemSocialSharing, script, style, .item-navigation, form, .breadcrumb"):
                junk.decompose()
            # Strip original h1
            for h in el.css("h1"): h.decompose()
            body = el.html or ""
            break

    if not body:
        return title, h1, ""

    # Wayback junk cleanup
    body = re.sub(r'https?://web\.archive\.org/web/\d+[a-z_]*/', "", body)
    body = re.sub(r'<script[\s\S]*?</script>', "", body, flags=re.I)
    body = re.sub(r'<style[\s\S]*?</style>', "", body, flags=re.I)
    body = re.sub(r'<link\b[^>]*>', "", body, flags=re.I)
    body = re.sub(r'<!--[\s\S]*?-->', "", body)
    body = re.sub(r'__wm\.\w+\([^)]*\);?', "", body)
    body = re.sub(r'<div\s+id="wm-ipp[^"]*"[^>]*>[\s\S]*?</div>', "", body)

    # Third-party outbound links → span (strip everything except our whitelist)
    def a_repl(m):
        full = m.group(0)
        href = m.group(1)
        if 'islam-love.ru' in href or href.startswith('/') or href.startswith('#') or 'j-flo.ru' in href:
            return full
        m2 = re.search(r"<a\b[^>]*>([\s\S]*?)</a>", full, flags=re.I)
        return f"<span>{m2.group(1)}</span>" if m2 else ""
    body = re.sub(r'<a\b[^>]*href="(https?://[^"]+)"[^>]*>[\s\S]*?</a>', a_repl, body, flags=re.I)

    # Old images from wayback: rewrite to /wayback/ paths (broken) → drop img entirely
    body = re.sub(r'<img\b[^>]+src="https?://[^"]*"[^>]*/?>', '', body, flags=re.I)
    body = re.sub(r'<img\b[^>]+src="/images/[^"]*"[^>]*/?>', '', body, flags=re.I)

    # Empty tags cleanup
    for _ in range(3):
        body = re.sub(r'<(p|div|ul|ol|li|span)\b[^>]*>\s*</\1>', '', body)

    # Strip Joomla read-more anchor cruft
    body = re.sub(r'<p[^>]*class="[^"]*readmore[^"]*"[^>]*>[\s\S]*?</p>', '', body, flags=re.I)

    return title, h1, body


def infer_section(rel_path: str) -> tuple[str, str, str, str]:
    """Return (section_slug, section_name, section_url, hero_image)."""
    parts = rel_path.strip("/").split("/")
    top = parts[0] if parts else ""
    if top in SECTIONS:
        name, hero = SECTIONS[top]
        return top, name, f"/{top}/", hero
    return "", "", "/", ""


def build():
    if NEW_DIST.exists():
        shutil.rmtree(NEW_DIST)
    NEW_DIST.mkdir()

    # Assets
    assets = NEW_DIST / "assets"
    assets.mkdir()
    shutil.copy(SRC / "templates" / "styles.css", assets / "styles.css")

    # Images
    img_dst = assets / "img"
    if IMAGES.exists():
        shutil.copytree(IMAGES, img_dst, dirs_exist_ok=True)
    author_photo = IMAGES / "author.jpg"
    if author_photo.exists():
        shutil.copy(author_photo, assets / "author.jpg")

    (NEW_DIST / "favicon.ico").write_bytes(b"")

    author_fm, author_bio_html = parse_author()

    env = Environment(
        loader=FileSystemLoader(str(SRC / "templates")),
        autoescape=select_autoescape(disabled_extensions=("html", "xml", "txt")),
    )
    tmpl_article = env.get_template("article.html")

    common = {"year": YEAR, "author": author_fm}

    stats = {"wrapped": 0, "skipped": 0, "listings": 0, "seeded": 0}
    urls = ["/"]

    # ============= Wrap all wayback pages =============
    for old_html in sorted(OLD_DIST.rglob("index.html")):
        rel_dir = old_html.parent.relative_to(OLD_DIST)
        rel = str(rel_dir).replace("\\", "/")
        if rel == ".":
            continue   # home — hand-written below
        # Skip pagination duplicates + junk paths
        if "--start" in rel or "?" in rel or rel.startswith("http:") or rel.startswith("https:") or "s5_responsive_switch" in rel:
            stats["skipped"] += 1
            continue

        title, h1, body = extract_body(old_html.read_text(encoding="utf-8", errors="replace"))
        if not body or len(re.sub(r'<[^>]+>', '', body).strip()) < 100:
            stats["skipped"] += 1
            continue

        section_slug, section_name, section_url, section_hero = infer_section(rel)
        is_listing = (rel == section_slug) if section_slug else False
        page_key = "listing" if is_listing else "article"

        canonical = "/" + rel + "/"
        description = (re.sub(r'<[^>]+>', ' ', body)[:158] + "…").strip()
        keywords = section_name.lower() + ", islam-love.ru" if section_name else "ислам, мусульманство"

        dst = NEW_DIST / rel / "index.html"
        dst.parent.mkdir(parents=True, exist_ok=True)

        dst.write_text(tmpl_article.render(
            title=title if title.endswith("islam-love.ru") else f"{title} — islam-love.ru",
            description=description,
            h1=h1 or title,
            body=body,
            canonical=canonical,
            keywords=keywords,
            page_key=page_key,
            active=section_slug,
            section_name=section_name,
            section_url=section_url,
            hero_image=section_hero if is_listing else None,
            show_author=(page_key == "article"),
            og_type="website" if is_listing else "article",
            **common,
        ), encoding="utf-8")
        urls.append(canonical)
        if is_listing:
            stats["listings"] += 1
        else:
            stats["wrapped"] += 1

    # ============= Hand-written HOME =============
    section_cards = "".join(
        f'<a class="mj-section-card" href="/{slug}/">'
        f'<div class="mj-section-img"><img src="/assets/img/{hero}" alt="{name}" width="400" height="250" loading="lazy"></div>'
        f'<div class="mj-section-body"><h3>{name}</h3><p>{("Материалы раздела " + name.lower())[:70]}.</p><span class="mj-section-more">Читать →</span></div>'
        f'</a>'
        for slug, (name, hero) in SECTIONS.items() if slug not in ("lishnosti",)
    )

    home_body = f"""
    <p>«islam-love.ru» — русскоязычный просветительский портал об исламе. Материалы охватывают вероучение, столпы религиозной практики (намаз, ураза, закят, хадж), хадисы, пятничные проповеди, статьи по фикху и адабу, а также справочные разделы — имена, книги, каталог мечетей и медресе России.</p>

    <h2>Разделы портала</h2>
    <div class="mj-sections">{section_cards}</div>

    <h2>Актуально к прочтению</h2>
    <div class="mj-sections">
        <a class="mj-section-card" href="/stati/tsvety-v-islame-koran-sunna-i-etiket/">
            <div class="mj-section-img"><img src="/assets/img/tsvety-jasmine-composition.jpg" alt="Цветы в исламе — Коран, сунна и адаб" width="400" height="250" loading="lazy"></div>
            <div class="mj-section-body">
                <h3>Цветы в исламе: Коран, сунна и этикет</h3>
                <p>Что говорят Коран и сунна об отношении к цветам, какие правила адаба применимы в доме и при дарении. Практический разбор.</p>
                <span class="mj-section-more">Читать →</span>
            </div>
        </a>
    </div>

    <h2>Кто ведёт портал</h2>
    <p>Материалы сайта готовит и вычитывает <a href="/ob-avtore/" rel="author">Марат Гафуров</a> — преподаватель кафедры религиозных дисциплин исламского института в Казани, кандидат богословия, стаж 25 лет. Все объяснения опираются на первоисточники (Коран, сунна) и труды классических богословов.</p>

    <h2>Как пользоваться порталом</h2>
    <ul>
        <li>Для практических вопросов о ежедневном обряде — начните с раздела <a href="/namaz/">Намаз</a> или соответствующего столпа.</li>
        <li>Для углубления — <a href="/khadisy/">Хадисы</a> и <a href="/pyatnichnye-propovedi/">Пятничные проповеди</a>.</li>
        <li>Для общего понимания — <a href="/islam-iman-ikhsan/">Вероучение</a> и раздел <a href="/stati/">Статьи</a> (включая свежий разбор <a href="/stati/tsvety-v-islame-koran-sunna-i-etiket/">о цветах и мусульманском этикете</a>).</li>
        <li>По личным вопросам обращайтесь к имаму своей махалли — портал носит просветительский, а не консультативный характер.</li>
    </ul>
    """
    (NEW_DIST / "index.html").write_text(tmpl_article.render(
        title="islam-love.ru — про ислам и мусульманство",
        description="Просветительский портал об исламе: вероучение, намаз, ураза, закят, хадж, хадисы, пятничные проповеди, статьи по фикху и адабу. Материалы на основе Корана и сунны.",
        h1="islam-love.ru — про ислам и мусульманство",
        body=home_body,
        canonical="/",
        keywords="ислам, мусульманство, намаз, хадис, вероучение, Коран, сунна",
        page_key="home",
        active="",
        section_name="",
        section_url="/",
        hero_image=None,
        show_author=False,
        og_type="website",
        **common,
    ), encoding="utf-8")

    # ============= NEW article: tsvety-v-islame (money-link) =============
    art_fm, art_html = parse_content_md(CONTENT / "stati-tsvety-v-islame.md")
    if art_fm:
        dst = NEW_DIST / "stati" / "tsvety-v-islame-koran-sunna-i-etiket" / "index.html"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(tmpl_article.render(
            title=art_fm.get("title") + " — islam-love.ru",
            description=art_fm.get("description"),
            h1=art_fm.get("h1"),
            body=art_html,
            canonical=art_fm.get("url"),
            keywords="цветы в исламе, Коран, сунна, адаб, мусульманский этикет, стабилизированные композиции",
            page_key="article",
            active="stati",
            section_name="Статьи",
            section_url="/stati/",
            hero_image="tsvety-jasmine-composition.jpg",
            show_author=True,
            og_type="article",
            **common,
        ), encoding="utf-8")
        urls.append(art_fm.get("url"))
        stats["seeded"] += 1

    # ============= /ob-avtore/ =============
    if author_fm:
        person_ld = (
            '<script type="application/ld+json">'
            '{"@context":"https://schema.org","@type":"Person",'
            f'"name":"{author_fm.get("name")}",'
            f'"jobTitle":"{author_fm.get("role")}",'
            f'"address":{{"@type":"PostalAddress","addressLocality":"{author_fm.get("city")}","addressRegion":"{author_fm.get("region")}","addressCountry":"RU"}},'
            f'"alumniOf":"{author_fm.get("education")}",'
            f'"url":"{author_fm.get("schema_url")}",'
            f'"image":"https://{DOMAIN}/assets/author.jpg"'
            '}</script>'
        )
        author_body = (
            f'<div class="mj-author-hero">'
            f'<img src="/assets/author.jpg" alt="{author_fm.get("name")} — {author_fm.get("role")}, {author_fm.get("city")}" width="220" height="220">'
            f'<div>'
            f'<p class="mj-author-role">{author_fm.get("role")}</p>'
            f'<p><strong>Город:</strong> {author_fm.get("city")}, {author_fm.get("region")}</p>'
            f'<p><strong>Образование:</strong> {author_fm.get("education")}</p>'
            f'<p><strong>Опыт:</strong> {author_fm.get("experience_years")} лет преподавания религиозных дисциплин</p>'
            f'</div></div>'
            f'{author_bio_html}'
            f'{person_ld}'
        )
        dst = NEW_DIST / "ob-avtore" / "index.html"
        dst.parent.mkdir(exist_ok=True)
        dst.write_text(tmpl_article.render(
            title=f'Об авторе — {author_fm.get("name")} — islam-love.ru',
            description=f'{author_fm.get("name")}, {author_fm.get("role")} в {author_fm.get("city")}. {author_fm.get("experience_years")} лет опыта преподавания религиозных дисциплин.',
            h1=f'Автор портала: {author_fm.get("name")}',
            body=author_body,
            canonical="/ob-avtore/",
            keywords="автор, богослов, исламский институт, Казань, преподаватель",
            page_key="article",
            active="ob-avtore",
            section_name="",
            section_url="/",
            hero_image=None,
            show_author=False,
            og_type="profile",
            **common,
        ), encoding="utf-8")
        urls.append("/ob-avtore/")
        stats["seeded"] += 1

    # ============= SEO essentials =============
    (NEW_DIST / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: https://{DOMAIN}/sitemap.xml\nHost: {DOMAIN}\n",
        encoding="utf-8",
    )
    today = datetime.date.today().isoformat()
    urls = list(dict.fromkeys(urls))
    xml_lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        xml_lines.append(f'<url><loc>https://{DOMAIN}{u}</loc><lastmod>{today}</lastmod></url>')
    xml_lines.append('</urlset>')
    (NEW_DIST / "sitemap.xml").write_text("\n".join(xml_lines), encoding="utf-8")

    (NEW_DIST / "llms.txt").write_text(
        f"# {DOMAIN}\n\nПросветительский портал об исламе, вероучении и мусульманской практике. "
        f"Автор — Марат Гафуров, преподаватель кафедры религиозных дисциплин исламского института (Казань).\n\n## Разделы\n\n"
        + "\n".join(f"- [{name}](https://{DOMAIN}/{slug}/)" for slug, (name, _) in SECTIONS.items()) + "\n",
        encoding="utf-8",
    )
    (NEW_DIST / "404.html").write_text(
        '<!DOCTYPE html><html lang="ru"><head><meta charset="UTF-8">'
        '<title>404 — islam-love.ru</title>'
        '<meta name="description" content="Страница не найдена. Вернитесь на главную или выберите нужный раздел.">'
        '<meta name="robots" content="noindex,follow">'
        f'<link rel="canonical" href="https://{DOMAIN}/404.html">'
        '<link rel="stylesheet" href="/assets/styles.css"></head>'
        '<body><header class="mj-hdr"><div class="mj-wrap mj-hdr-row">'
        '<a class="mj-brand" href="/"><span class="mj-brand-mark">ﷺ</span>'
        '<span><div class="mj-brand-name">islam-love.ru</div></span></a></div></header>'
        '<main class="mj-main"><div class="mj-wrap" style="text-align:center; padding:3rem 0;">'
        '<h1>Страница не найдена</h1>'
        '<p>Возможно, вы искали один из разделов:</p>'
        '<p><a href="/">Главная</a> · <a href="/namaz/">Намаз</a> · <a href="/khadisy/">Хадисы</a> · <a href="/stati/">Статьи</a></p>'
        '</div></main></body></html>',
        encoding="utf-8",
    )
    (NEW_DIST / "_redirects").write_text("/*   /404.html   404\n", encoding="utf-8")

    print(f"Stats: {stats}")
    print(f"Total HTML: {sum(1 for _ in NEW_DIST.rglob('*.html'))}")
    print(f"Sitemap URLs: {len(urls)}")


if __name__ == "__main__":
    build()
