import argparse
import asyncio
import sys
try:
    from downloader import Downloader
    from config import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES
except ImportError:
    from backend.crawler.downloader import Downloader
    from backend.crawler.config import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES

async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--output", default="mirror")
    parser.add_argument("--max-pages", type=int, default=MAX_CRAWL_PAGES)
    parser.add_argument("--max-depth", type=int, default=MAX_CRAWL_DEPTH)
    args = parser.parse_args()
    downloader = Downloader(args.url, args.output, args.max_pages, args.max_depth)
    await downloader.run()

if __name__ == "__main__":
    asyncio.run(main())
