"""
Find dates of the introdction of a law in a TEI SFS document
"""

from trainerlog import get_logger
LOGGER = get_logger("sfs-segment")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pyriksdagen.utils import write_tei
from pysfs.utils import detect_new_law
from pysfs.utils import get_elem_text
#from dateparser.search import remove_l
import argparse
import tqdm

def label_king(elem, text, head=28):
    if len(text) < head:
        if "GUSTAF" in text:
            elem.tag = f"{TEI_NS}note"
            elem.attrib["type"] = "kingsName"
    elif "GUSTAF" in text:
        print("Gustaf found", text)

        #exit()
    return False

def label_pretitle(elem, text):
    possible_subtypes = ["KUNGÖRELSE", "REGLEMENTE", "FÖRORDNING", "INSTRUKTION", "STADGA", "BREV", "LAG"]
    if detect_new_law(text) is None:
        if len(text) >= 15 and len(text) < 100:
            uppercase_ratio = sum([ch == ch.upper() for ch in text]) / len(text)
            if uppercase_ratio >= 0.5:
                subtype = None
                for s in possible_subtypes:
                    if s in text.upper():
                        elem.tag = f"{TEI_NS}note"
                        elem.attrib["type"] = "preTitle"


def label_signature(elem, text):
    if detect_new_law(text) is None:
        if len(text) >= 15 and len(text) < 100:
            if "departementet" in text and "(" in text:
                elem.tag = f"{TEI_NS}note"
                elem.attrib["type"] = "signature"


def main(args):
    root = etree.parse(args.input_file)
    body = root.find(f".//{TEI_NS}body")
    for elem in body.iter():
        text = get_elem_text(elem)
        if text is not None:
            label_king(elem, text)
            label_pretitle(elem, text)
            label_signature(elem, text)
        #else:
            #print(elem)

    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    
    main(args)
