"""
Move nonsuitable elemeents inside lists outside them and
wrap non-div elements that appear after a div in divs.

Also merges consequtive divs with no metadata.
"""

from trainerlog import get_logger
LOGGER = get_logger("fix-lists")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pysfs.utils import get_elem_text, remove_trailing_p_elems
from pysfs.utils import is_already_moved_recursive
from pyriksdagen.io import write_tei

import argparse
import tqdm

def convert_item_to_p(root):
    """
    If 'item' elements have ended up outside a list, convert them to 'p's
    """
    body = root.find(f".//{TEI_NS}body")
    for elem in body.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "item":
            parent = elem.getparent()
            if "list" not in parent.tag:
                elem.tag = f"{TEI_NS}p"

    return root

def merge_unannotated_divs(root):
    """
    If two consequtive divs have no attributes, merge them
    """
    body = root.find(f".//{TEI_NS}body")
    def has_div_attribs(elem):
        has_type = "type" in elem.attrib
        has_n = "n" in elem.attrib
        has_subtype = "subtype" in elem.attrib
        return has_type or has_n or has_subtype

    for elem in body.iter():
        tag = elem.tag.split("}")[-1]
        next = elem.getnext()
        if len(elem) >= 0 and tag == "div" and next is not None and "div" in next.tag:
            if not (has_div_attribs(elem) or has_div_attribs(next)):
                LOGGER.debug("Merge")
                for subelem in next.iter():
                    if not is_already_moved_recursive(elem, subelem) and subelem != next:
                        elem.append(subelem)

    for elem in body.iter():
        tag = elem.tag.split("}")[-1]
        if len(elem) == 0 and tag == "div":
            parent = elem.getparent()
            parent.remove(elem)

    return root


def main(args):
    root = etree.parse(args.input_file)
    root = convert_item_to_p(root)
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
    root = merge_unannotated_divs(root)
    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
