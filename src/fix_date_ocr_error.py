"""
Revert OCR errors of pattern 'den I mars 1983' -> 'den 1 mars 1983'
"""

from trainerlog import get_logger
LOGGER = get_logger("scrape-dates")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from dateparser.search import search_dates
from pysfs.utils import get_elem_text
from pyriksdagen.io import write_tei

import argparse
import tqdm
import re

OCR_ERROR_REGEX = re.compile(r"den I (\w{4,10}) (\d{3,4})")

def main(args):
    root = etree.parse(args.input_file)

    body = root.findall(f".//{TEI_NS}body")[0]
    dates_map = {}
    for div in tqdm.tqdm(list(body.findall(f".//{TEI_NS}div"))):
        for elem in list(div.iter()):
            if elem.text is not None:
                t = " ".join(elem.text.split())
                m = OCR_ERROR_REGEX.search(t)
                if m is not None:
                    m_str = m.group(0)
                    replacement = m_str.replace(" I ", " 1 ")
                    t = t.replace(m_str, replacement)

                    elem.text = t

    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
