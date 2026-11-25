"""
Normalize law 'n' attribute to 1999:123 format
"""

from trainerlog import get_logger
LOGGER = get_logger("scrape-dates")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from dateparser.search import search_dates
from pyriksdagen.io import write_tei
from pysfs.utils import infer_metadata

import argparse
import tqdm
import re
from pathlib import Path

EXP = re.compile(r"SFS-\w{4}:\w{1,4}R?r?")

def main(args):
    for file in args.input_files:
        root = etree.parse(file)

        year = int(Path(file).stem.replace("SFS-", ""))

        body = root.findall(f".//{TEI_NS}body")[0]
        for div in tqdm.tqdm(list(body.findall(f".//{TEI_NS}div"))):
            if div.get("type") == "lag":
                if "n" in div.attrib:
                    n = div.attrib["n"]
                    n_old = n

                    if EXP.match(n.replace(" ", "")) is not None:
                        n = n.replace(" ", "")
                    elif EXP.match(n) is None:
                        n = n.split(":")[-1]
                        number = "".join([ch for ch in n if ch.isnumeric()])

                        n = f"SFS-{year}:{number}"

                    if n != n_old:
                        LOGGER.info(f"Replace {n_old} => {n}")
                        div.attrib["n"] = n



        write_tei(root, file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_files",
                        type=str,
                        nargs="+",
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
