"""
Detect law ends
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

import argparse
import tqdm
import random
import polars as pl

def no_sibs(elem, n=0):
    sibling = elem.getnext()
    if sibling is None:
        return n
    else:
        return no_sibs(sibling, n=n) + 1

def is_law_end(elem):
    if elem.text is None:
        return False
    potential = False

    text = " ".join(elem.text.split())
    for phrase in ["GUSTAF", "CUSTAF"]:
        if phrase in text:
            potential = True

    if not potential:
        return False

    if len(text.split()) >= 5:
        return False

    return no_sibs(elem, n=0) >= 4



def main(args):
    outdict = []
    for file in tqdm.tqdm(sorted(list(args.input_files))):
        LOGGER.info(f"File: {file}")
        root = etree.parse(file)

        pbs = list(root.findall(f".//{TEI_NS}pb"))
        assert len(pbs) >= 2, f"Too few page break elements: {len(pbs)}"
        pb = random.choice(pbs)

        body = root.find(f".//{TEI_NS}body")
        for elem in body.iter():
            tag = elem.tag.split("}")[-1]

            if tag != "div" and tag != "ref":
                if is_law_end(elem):
                    elem.attrib["split"] = "sure"
                    LOGGER.info(f"Split: {elem.text}")

        write_tei(root, file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_files",
                        type=str,
                        nargs="+",
                        required=True)
    parser.add_argument("--n",
                        help="Number of pages sampled per year",
                        type=int,
                        default=2)
    parser.add_argument("--format",
                        type=str,
                        default="ndjson")
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    sample = main(args)
