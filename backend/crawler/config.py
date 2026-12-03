import os

from dotenv import load_dotenv

load_dotenv()

MAX_CRAWL_PAGES = int(os.getenv("MAX_CRAWL_PAGES", "10"))
# Link hops from the start URL. Kept generous on purpose: the crawl is bounded by
# MAX_URL_PATH_SEGMENTS and MAX_CRAWL_PAGES, and a level-1 page is often linked
# only from another level-1 page rather than from the home page.
MAX_CRAWL_DEPTH = int(os.getenv("MAX_CRAWL_DEPTH", "2"))
# URL path segments allowed per page: "/" and "/services/" pass, "/services/drains/" does not.
MAX_URL_PATH_SEGMENTS = int(os.getenv("MAX_URL_PATH_SEGMENTS", "1"))
