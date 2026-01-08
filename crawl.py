import sys
sys.stdout.reconfigure(encoding='utf-8')
import json
import argparse
import asyncio
import re
import os
from urllib.parse import urljoin, urlparse
import aiohttp
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
import sys
import logging
from datetime import datetime

# =========================================================
# 🧾 Logging Configuration
# =========================================================
os.makedirs("logs", exist_ok=True)
log_file = os.path.join("logs", "crawler_log.txt")

logging.basicConfig(
    filename=log_file,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

def log_info(msg):
    print(msg)
    logging.info(msg)

def log_error(msg):
    print(msg)
    logging.error(msg)

# Windows asyncio fix
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# =========================================================
# Fetch static and dynamic pages
# =========================================================
async def fetch(session, url):
    try:
        async with session.get(url, timeout=20) as response:
            if response.status == 200:
                log_info(f"the url is {url}")
                return await response.text()
    except Exception as e:
        log_error(f"[Error] {url}: {e}")
    return None

async def fetch_dynamic(url):
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage"
                ]
            )

            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                )
            )

            page = await context.new_page()

            await page.goto(url, wait_until="networkidle", timeout=65000)

            # ✅ SAME selector, but non-blocking
            try:
                await page.wait_for_selector("section.elementor-section", timeout=30000)
            except:
                log_info("⚠️ Elementor selector not found, continuing anyway")

            # ✅ Allow JS to settle
            await page.evaluate("() => new Promise(r => setTimeout(r, 3000))")

            html = await page.content()

            await browser.close()
            log_info(f"the url is {url}")
            return html

    except Exception as e:
        log_error(f"[JS Error] {url}: {e}")
        return None


    except Exception as e:
        log_error(f"[JS Error] {url}: {e}")
        return None


# =========================================================
# Improved text extraction
# =========================================================
def extract_text_from_html(html):
    soup = BeautifulSoup(html, 'html.parser')

    for tag in soup(['script', 'style', 'noscript', 'header', 'footer',
                     'nav', 'svg', 'img', 'meta', 'link', 'iframe']):
        tag.decompose()

    seen_texts = set()
    unique_blocks = []

    for tag in soup.find_all(['article', 'main', 'section', 'div', 'p',
                              'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li']):
        text = tag.get_text(separator=' ', strip=True)
        if not text or len(text.split()) < 4:
            continue

        normalized = ' '.join(text.lower().split())
        is_duplicate = False

        for seen in list(seen_texts):
            if normalized in seen or seen in normalized:
                if len(normalized) > len(seen):
                    seen_texts.discard(seen)
                    unique_blocks[:] = [b for b in unique_blocks
                                        if ' '.join(b.lower().split()) != seen]
                else:
                    is_duplicate = True
                    break

        if not is_duplicate:
            seen_texts.add(normalized)
            unique_blocks.append(text)

    all_text = ' '.join(unique_blocks)
    final_text = clean_and_dedup_sentences(all_text)
    title = soup.title.string.strip() if soup.title and soup.title.string else "No Title"
    return title, final_text

def clean_and_dedup_sentences(text):
    text = re.sub(r'\s+', ' ', text).strip()
    sentences = re.split(r'(?<=[.!?])\s+', text)
    seen = set()
    unique_sentences = []

    for sentence in sentences:
        s_norm = ' '.join(sentence.lower().split())
        if len(s_norm.split()) < 3:
            continue
        if s_norm not in seen:
            seen.add(s_norm)
            unique_sentences.append(sentence.strip())

    return ' '.join(unique_sentences)
# =========================================================
# Link extraction
# =========================================================
def extract_links(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    links = set()
    parsed_base = urlparse(base_url)
    has_endpoint = parsed_base.path not in ["", "/"]

    if has_endpoint:
        for tag in soup(['header', 'nav', 'footer', 'aside']):
            tag.decompose()

    content_sections = soup.find_all(['main', 'section', 'article', 'div']) if has_endpoint else [soup]

    for section in content_sections:
        for a in section.find_all('a', href=True):
            href = a['href'].strip()
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)

            if parsed.netloc == parsed_base.netloc:
                clean_url = full_url.split('#')[0].split('?')[0]
                links.add(clean_url)

    if has_endpoint:
        blacklist = ["contact", "about", "career", "privacy", "terms", "login", "register"]
        links = {link for link in links if not any(b in link.lower() for b in blacklist)}

    return links

# =========================================================
# Main crawler logic
# =========================================================
async def crawl(start_url, limit, use_js):
    visited = set()
    to_visit = [start_url]
    parsed_url = urlparse(start_url)

    domain_netloc = parsed_url.netloc.replace("www.", "")
    domain = domain_netloc.replace('.', '_')

    os.makedirs("output", exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    output_file = f"output_{domain}_{timestamp}.json"
    output_path = os.path.join("output", output_file)

    all_pages = []

    try:
        async with aiohttp.ClientSession() as session:
            while to_visit and len(visited) < limit:
                url = to_visit.pop(0)
                if url in visited:
                    continue
                visited.add(url)

                log_info(f"[{len(visited)}/{limit}] Crawling: {url}")

                # ---------------------------------------------------------
                # UPDATED LOGIC: HTML first → fallback to JS
                # ---------------------------------------------------------
                if use_js:
                    html = await fetch_dynamic(url)
                else:
                    html = await fetch(session, url)

                    if not html or len(html.strip()) < 500:
                        log_info(f"⚠️ HTML insufficient → JS fallback for {url}")
                        html = await fetch_dynamic(url)

                if not html:
                    log_error(f"❌ Skipping {url} (no HTML/JS content)")
                    continue

               # ---------------------------------------------------------

                title, text = extract_text_from_html(html)
                if not text and html:
                    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
                log_info(f"🧾 Extracted words: {len(text.split())}")


                if len(text.split()) < 2:
                    log_info(f"⚠️ Skipped (insufficient content): {url}")
                    continue

                all_pages.append({
                    "url": url,
                    "title": title,
                    "description": text,
                    "word_count": len(text.split())
                })

                new_links = extract_links(html, start_url)
                for link in new_links:
                    if link not in visited and link not in to_visit and len(visited) + len(to_visit) < limit:
                        to_visit.append(link)

    except Exception as e:
        log_error(f"Error during crawling: {e}")
        import traceback
        log_error(traceback.format_exc())

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(all_pages, f, indent=2, ensure_ascii=False)

        log_info(f"\n🎯 Crawling finished! Scraped {len(all_pages)} pages.")
        log_info(f"📁 Data saved as '{output_path}'")

    except Exception as e:
        log_error(f"Error saving JSON file: {e}")
        raise

# =========================================================
# CLI
# =========================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Async web crawler")
    parser.add_argument("--start-url", required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--js", action="store_true")
    args = parser.parse_args()

    asyncio.run(crawl(args.start_url, args.limit, args.js))