"""
Label titles with a BERT text classification model
"""

from trainerlog import get_logger

LOGGER = get_logger("titles-bert")
# from dateparser.search import remove_l
import argparse
import re

import tqdm
from lxml import etree
from pyriksdagen.io import write_tei
from pyriksdagen.utils import TEI_NS, XML_NS
from transformers import pipeline

from pysfs.utils import TITLE_EXP, detect_new_law, get_elem_text


def classify(clf, t, head=1100):
    t = t[:head]
    try:
        prediction = clf(t)[0]
        return prediction
    except Exception as ex:
        LOGGER.error(f"Ex: {ex}")
        return classify(clf, t, head=int(5 * head / 6))


def label_titles_w_bert(root, clf):
    total_new_titles = 0
    body = root.find(f".//{TEI_NS}body")
    for div in body.findall(f".//{TEI_NS}div"):
        title_count = 0
        for elem in div.iter():
            if elem.get("type") == "title":
                title_count += 1

        if title_count == 0 and div.get("type") == "lag":
            for elem in div.iter():
                tag = elem.tag.split("}")[-1]
                acceptable = tag not in ["ref", "list", "div", "pb"]
                acceptable = acceptable and div.get("n") is not None
                if acceptable and title_count <= 1:
                    t = " ".join(elem.itertext())
                    t = " ".join(t.split())

                    # t = t[:900]
                    prediction = classify(clf, t)  # clf(t)[0]

                    if prediction.get("label") == "title":
                        elem_id = elem.get(f"{XML_NS}id")
                        LOGGER.info(
                            f"Title found: {t} ({div.attrib.get('n')}; {tag}; {elem_id})"
                        )
                        elem.tag = "note"
                        elem.attrib["type"] = "title"
                        title_count += 1

            total_new_titles += title_count

    return root, total_new_titles


def main(args):
    clf = pipeline("text-classification", model=args.model_path)
    for fn in args.input_file:
        root = etree.parse(fn)
        root, total_new_titles = label_titles_w_bert(root, clf)
        LOGGER.train(f"{total_new_titles} title(s) added for {fn}")
        write_tei(root, fn)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_path", type=str, required=True)
    parser.add_argument("--input_file", nargs="+", type=str, required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
