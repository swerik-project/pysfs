"""
Find dates of the introdction of a law in a TEI SFS document
"""

from trainerlog import get_logger
LOGGER = get_logger("sfs-segment")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from pyriksdagen.utils import write_tei
from pysfs.utils import remove_law_annotations
from pysfs.utils import detect_new_law
from pysfs.utils import get_elem_text
#from dateparser.search import remove_l
import argparse
import tqdm

def main(args):
    root = etree.parse(args.input_file)
    root = remove_law_annotations(root)
    body = root.find(f".//{TEI_NS}body")
    for elem in body.iter():
        text = get_elem_text(elem)
        if text is not None:
            detected_law = detect_new_law(text)
            print(elem, text, detected_law, detected_law is not None)
            if detected_law:
                elem.tag = f"{TEI_NS}note"
                elem.attrib["type"] = "lawNumber"
                elem.attrib["n"] = "".join([ch for ch in detected_law if ch.isnumeric()])

    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    
    main(args)
