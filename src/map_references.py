"""
Map references of type SFS-2021:123 to the actual XML-ID
of the element across documents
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


def main(args):
    files = sorted(args.input_file)
    reference_map = {}

    for file in tqdm.tqdm(files):
        LOGGER.info(f"Process file: {file}")
        root = etree.parse(file)
        body = root.findall(f".//{TEI_NS}body")[0]

        for ref in body.findall(f".//{TEI_NS}ref"):
            n = ref.get("n", "")
            if "SFS" not in n:
                n = "SFS-" + n

            #print(n)
            if n in reference_map:
                LOGGER.debug(f"{n} points to {reference_map[n]}")
                ref.attrib["target"] = f"#{reference_map[n]}"

            #exit()
        for div in tqdm.tqdm(list(body.findall(f".//{TEI_NS}div"))):
            if div.get("type") == "lag":
                law_id = div.get(f"{XML_NS}id")
                law_n = div.get(f"n")
                if law_id is not None and law_n is not None:
                    if law_n not in reference_map:
                        reference_map[law_n] = law_id

        #print(reference_map)
        write_tei(root, file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        nargs="+",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
