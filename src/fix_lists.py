"""
Move nonsuitable elemeents inside lists outside them
"""

from trainerlog import get_logger
LOGGER = get_logger("fix-lists")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pysfs.utils import get_elem_text, remove_trailing_p_elems
from pyriksdagen.io import write_tei

import argparse
import tqdm

def main(args):
    root = etree.parse(args.input_file)
    body = root.find(f".//{TEI_NS}body")

    for elem in body.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "list":
            for subelem in elem:
                subtag = subelem.tag.split("}")[-1]
                if subtag != "item":
                    LOGGER.error(f"Problematic element found in list: {subelem}")

                    if len(elem) == 1:
                        parent = elem.getparent()
                        ix = parent.index(elem)
                        parent.insert(ix,subelem)
                    else:
                        if "type" in subelem.attrib:
                            del subelem.attrib["type"]

                        subelem.tag = "item"

    for elem in body.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "list":
            if len(elem) == 0:
                LOGGER.warning(f"Empty list: {elem}")
                parent = elem.getparent()
                parent.remove(elem)

    root = remove_trailing_p_elems(root)

    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
