"""
Scrape modern SFS PDFs from svenskforfattningssamling.se
"""
import requests
from lxml import etree
from trainerlog import get_logger
from pathlib import Path
import time
import argparse
import tqdm

LOGGER = get_logger("scrape-pages")

def main(args):
    parser = etree.HTMLParser()

    for page in tqdm.tqdm(range(1, 1000)):
        url = f"https://svenskforfattningssamling.se/regulations/{args.year}/index.html%3Fpage={page}.html"

        r = requests.get(url)
        if r.status_code != 200:
            LOGGER.error(f"HTTP error: {r.status_code} (url: {url})")
            exit(1)
        LOGGER.info(f"Status code : {r.status_code}")

        root = etree.fromstring(r.content, parser)
        links = [elem.get("href") for elem in root.findall(".//a")]
        doclinks = [l for l in links if "../../doc" in l]

        LOGGER.info(f"Found doc links: {doclinks}")

        for link in tqdm.tqdm(doclinks):
            base_url = "https://svenskforfattningssamling.se/"

            p = Path(link)
            LOGGER.info(p.stem + p.suffix)
            url = base_url +"doc/"+ p.stem + p.suffix

            r = requests.get(url)
            content_str = r.content
            LOGGER.debug(f"Content: {r.content}")

            html_root = etree.fromstring(content_str, parser)
            links = [elem.get("href") for elem in html_root.findall(".//a")]
            LOGGER.debug(f" found: {links}")

            pdf_links = [l for l in links if ".pdf" in l]
            LOGGER.info(f"PDFs found: {pdf_links}")

            for l in pdf_links:
                l = l.replace("../", "")
                url = base_url +l 
                LOGGER.info(url)

                filepath = Path(url)
                filename = filepath.stem + filepath.suffix

                LOGGER.info(filename)

                outpath = Path("pdfs/" + filename)
                if outpath.exists():
                    LOGGER.warning(f"{outpath} exits, skipping")
                else:
                    with outpath.open("wb") as f:
                        r = requests.get(url)
                        f.write(r.content)
                        LOGGER.info(f"URL: {url}, request OK: {r.ok}, saved to {outpath}")

                    time.sleep(1)

            time.sleep(2)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--year', type=int, required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
