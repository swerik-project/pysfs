"""
Fix OCR errors of sort:
"SFS 2018:108 Lag__ . . Utkom från trycket om ändring i lagen"
"""

from trainerlog import get_logger
LOGGER = get_logger("scrape-dates")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pyriksdagen.io import write_tei

import argparse
import tqdm
import re


def main(args):
    for file in args.input_files:
        root = etree.parse(file)

        body = root.findall(f".//{TEI_NS}body")[0]
        for div in tqdm.tqdm(list(body.findall(f".//{TEI_NS}div"))):
            if div.get("type") == "lag":
                for elem in div.iter():
                    if elem.text is not None:
                        t = " ".join(elem.text.split())
                        newtext = re.sub(r"(Lag__).{1,15}Utkom från", "Lag Utkom från", t)
                        newtext = re.sub(r"Förordning.{1,10}Utkom från", "Förordning Utkom från", newtext)
                        newtext = re.sub(r"SES (\d{4}:\d{1,4})", r"SFS \1", newtext)

                        if newtext != t:
                            elem.text = newtext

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
