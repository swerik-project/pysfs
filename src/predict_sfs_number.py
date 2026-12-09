"""
Predict SFS number based on how many signatures etc. were detected before it

The script also imputes incorrect numbers from the previous one
"""

from trainerlog import get_logger
LOGGER = get_logger("detect-law-ends")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from dateparser.search import search_dates
#from pysfs.utils import get_elem_text
from pyriksdagen.io import write_tei
from pathlib import Path
from pysfs.utils import is_already_moved_recursive
from pysfs.utils import TITLE_EXP
from pysfs.utils import detect_new_law
import argparse
import tqdm
import random
import polars as pl
from pysfs.utils import deterministic_law_uuid

def has_title(elem):
    found = False

    for subelem in elem.iter():
        if subelem.get("type") == "title":
            found = True

    if found:
        LOGGER.debug("HAS TITLE")
    return found

def is_law_end(elem):
    if elem.text is None:
        return False
    potential = False

    text = "  " + " ".join(elem.text.split())
    phrases = ["  GUSTAF", "  CUSTAF", "  GUST", "KUNGL. GENERALTULLSTYRELSEN."]
    phrases += ["departementet.)", "departementet)", "byrån.)"]
    for phrase in phrases:
        if phrase in text:
            potential = True

    if not potential:
        return False

    if ("departementet" not in text and len(text.split()) >= 5) or len(text.split()) >= 12:
        return False

    return True

def is_reasonable(y_scrape, y_count):
    if y_count < 4:
        return True

    r = y_scrape / y_count
    if y_count <= 30:
        if r >= 2 or r <= 0.5:
            return False

        return abs(y_scrape - y_count) <= 9
    else:
        
        if r >= 1.3 or r <= 0.7:
            return False
        return True

def detect_sfs_numbers(root, year=None):
    body = root.find(f".//{TEI_NS}body")
    count = 1
    reset = 0

    last_reasonable = 1
    last_count = 1

    reasonables = []
    for elem in tqdm.tqdm(body.iter()):
        tag = elem.tag.split("}")[-1]
        if tag not in ["div", "ref", "list"] and elem.text is not None:
            t = " ".join(elem.text.split())
            if reset == 0 and is_law_end(elem):
                count += 1
                LOGGER.debug(f"Found elem: {t}")
                reset = 3

            reset = max(0, reset - 1)

        elif elem.get("type") == "lag":
            n_scrape = -1
            if elem.get('n') is not None:
                n_scrape = int(elem.get('n').replace("SFS-", "").split(":")[-1])

            reasonable = is_reasonable(n_scrape, count)
            reasonables.append(reasonable)
            if reasonable:
                last_reasonable = n_scrape
            else:
                count_delta = count - last_count
                last_reasonable += count_delta
                if elem.get('n') is not None and year is not None:
                    elem.attrib["n"] = f"SFS-{year}:{last_reasonable}"
                elif has_title(elem) and year is not None:
                    elem.attrib["n"] = f"SFS-{year}:{last_reasonable}"

            LOGGER.debug(f"SFS: {elem.get('n')} (vs count: {count} and y_hat: {last_reasonable}) [reasonable: {reasonable}]")
            last_count = count

    reasonable_rate = sum(reasonables) / len(reasonables)
    LOGGER.train(f"Reasonable rate: {reasonable_rate}")
    return root, count, reasonable_rate


    


def main(args):
    outdict = []
    for file in tqdm.tqdm(sorted(list(args.input_files))):
        year = Path(file).stem.replace("SFS-", "")
        LOGGER.info(f"File: {file}")
        root = etree.parse(file)
        _, count, reasonable_rate = detect_sfs_numbers(root, year=None)

        LOGGER.train(f"SFS found: {count}")
        assert count >= 300, f"Too few SFSs found: {count}. Do not replace"
        assert reasonable_rate >= 0.70, f"Too small proportion of SFS numbers reasonable: {reasonable_rate}. Do not replace"
        root, count, _ = detect_sfs_numbers(root, year=year)

        write_tei(root, file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_files",
                        type=str,
                        nargs="+",
                        required=True)

    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    sample = main(args)
