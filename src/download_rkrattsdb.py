"""
Scrape SFS PDFs from rkrattsdb.se
"""
import requests
from trainerlog import get_logger
import time
import argparse
import tqdm

LOGGER = get_logger("download-rkrattsdb")

def main(args):
    for year in range(args.start, args.end + 1):
        LOGGER.info(f"Year: {year}")
        shortyear = f"{year % 100:02d}"
        LOGGER.info(f"Short year: {shortyear}")
        for nr in tqdm.tqdm(range(1, 2000)):
            url = f"https://rkrattsdb.gov.se/SFSDOC/{shortyear}/{shortyear}{nr:04d}.pdf"
            LOGGER.info(f"URL {url}")
            r = requests.get(url)
            LOGGER.info(f"r : {r}")
            LOGGER.info(f"Status code : {r.status_code}")
            if r.status_code == 404:
                LOGGER.warning(f"File not found (url: {url})")
                break
            elif r.status_code != 200:
                LOGGER.error(f"HTTP error: {r.status_code} (url: {url})")
                exit(1)

            with open(f"pdfs/SFS-{year}--nr{nr:04d}.pdf", "wb") as f:
                f.write(r.content)
            time.sleep(1)

        LOGGER.info(f"Wait 25 seonds before moving on to next year")
        time.sleep(25)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--start', type=int, default=1999)
    parser.add_argument('--end', type=int, default=2018)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
