"""
Find dates of the introdction of a law in a TEI SFS document
"""

from trainerlog import get_logger
LOGGER = get_logger("sfs-segment")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pyriksdagen.io import write_tei
from pysfs.utils import detect_new_law
from pysfs.utils import get_elem_text
from pysfs.utils import TITLE_EXP
#from dateparser.search import remove_l
import argparse
import tqdm
import re

def label_king(elem, text, head=28):
    if len(text) < head:
        if "GUSTAF" in text:
            elem.tag = f"{TEI_NS}note"
            elem.attrib["type"] = "kingsName"
    elif "GUSTAF" in text:
        pass#print("Gustaf found", text)

        #exit()
    return False

def label_pretitle(elem, text, max_len=100):
    possible_subtypes = ["KUNGÖRELSE", "REGLEMENTE", "FÖRORDNING", "INSTRUKTION", "STADGA", "BREV", "LAG"]
    if detect_new_law(text) is None:
        if len(text) >= 15 and len(text) < max_len:
            uppercase_ratio = sum([ch == ch.upper() for ch in text]) / len(text)
            if uppercase_ratio >= 0.5:
                subtype = None
                for s in possible_subtypes:
                    if s in text.upper():
                        elem.tag = f"{TEI_NS}note"
                        elem.attrib["type"] = "preTitle"


TITLE_EXP_V2 = re.compile(r"SFS \d{4}:\d{1,4}.{1,25}"
    r"(Utkom från trycket ) ?"
    r"(angående|om|med) [a-zA-ZåöäÅÖÄ§0-9,\(\) ]{5,200}")

def label_title(elem, text, max_len=200):
    found = False
    if elem.tag.split("}")[-1] not in ["div", "ref", "list"] and len(text) < max_len:
        m = TITLE_EXP.search(text)

        if m is not None:
            LOGGER.debug(f"found: {m}")
            elem.tag = f"{TEI_NS}note"
            elem.attrib["type"] = "title"
            found = True
        else:
            print(text)
            m = TITLE_EXP_V2.search(text)
            if m is not None:
                LOGGER.info(f"found: {m}")
                elem.tag = f"{TEI_NS}note"
                elem.attrib["type"] = "title"
                found = True

    return found


def label_signature(elem, text, max_len=100):
    if detect_new_law(text) is None:
        if len(text) >= 15 and len(text) < max_len:
            if "departementet" in text and "(" in text:
                elem.tag = f"{TEI_NS}note"
                elem.attrib["type"] = "signature"


def main(args):
    root = etree.parse(args.input_file)
    body = root.find(f".//{TEI_NS}body")
    for elem in body.iter():
        text = get_elem_text(elem)
        if text is not None:
            if "king" in args.methods:
                label_king(elem, text)
            if "pretitle" in args.methods:
                label_pretitle(elem, text)
            if "signature" in args.methods:
                label_signature(elem, text)
        #else:
            #print(elem)

    no_found_titles = 0
    if "title" in args.methods:
        for div in body.findall(f".//{TEI_NS}div"):
            if div.get("type") == "lag":
                has_title = False
                for elem in div:
                    if elem.get("type") == "title":
                        has_title = True

                for elem in div:
                    if not has_title:
                        text = get_elem_text(elem)
                        if text is not None:
                            has_title = label_title(elem, text)
                            no_found_titles += has_title

    LOGGER.info(f"Found {no_found_titles} new title(s).")


    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    parser.add_argument("--methods",
                        type=str,
                        nargs="+",
                        default=["king", "pretitle", "title", "signature"])
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
