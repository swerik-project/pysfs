"""
Merge consecutive laws with the same SFS number
"""

from trainerlog import get_logger
LOGGER = get_logger("merge-laws")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pyriksdagen.io import write_tei
from pathlib import Path
import argparse
import tqdm

def remove_empty_divs(root):
    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if div.get("type") == "lag" and len(div) == 0:
            if div.getnext().get("type") == "lag":
                nextdiv = div.getnext()
                for a in div.attrib:
                    if a not in nextdiv.attrib:
                        nextdiv.attrib[a] = div.attrib[a]
            parent = div.getparent()
            parent.remove(div)

    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if len(div) == 0:
            parent = div.getparent()
            parent.remove(div)

    return root

def merge_subsequent_divs(root):
    for div in tqdm.tqdm(root.findall(f".//{TEI_NS}div")):
        nextdiv = div.getnext()
        attribs = div.attrib
        if nextdiv is not None and div.get("type") == "lag" and nextdiv.get("type") == "lag":
            if div.get("n") is not None and div.get("n") == nextdiv.get("n") and len(" ".join(" ".join(div.itertext())).split()) <= 500:
                for elem in list(div)[::-1]:
                    nextdiv.insert(0, elem)

                for a in attribs:
                    if a not in nextdiv.attrib:
                        nextdiv.attrib[a] = attribs[a]

        root = remove_empty_divs(root)
    return root


def main(args):
    outdict = []
    for file in tqdm.tqdm(sorted(list(args.input_files))):
        year = Path(file).stem.replace("SFS-", "")
        LOGGER.info(f"File: {file}")
        root = etree.parse(file)
        root = merge_subsequent_divs(root)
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
