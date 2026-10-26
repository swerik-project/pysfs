"""
Find non-formulaic and complex references
"""

from trainerlog import get_logger
from pathlib import Path
LOGGER = get_logger(Path(__file__).stem)
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from dateparser.search import search_dates
import argparse
import tqdm
import re

LOGGER.info("Load spacy...")
import spacy
try:
    nlp = spacy.load("sv_core_news_sm")
except Exception as e:
    LOGGER.critical(f"{e}")
    LOGGER.info("Script requires: python -m spacy download sv_core_news_sm")
    exit(1)

LOGGER.info("sv_core_news_sm loaded!")

lax_date_exp = re.compile("den \\d\\d? [A-Za-zåöäÅÖÄ]{2,14}( \\d\\d\\d\\d?\\d?)?")
def get_preceding_text(ref):
    elem = ref.getparent()
    index = elem.index(ref)
    # First reference in the paragraph, get elem.text
    if index == 0:
        return " ".join(elem.text.split())

    # Otherwise, get the tail text from previous ref
    else:
        return " ".join(elem[index - 1].tail.split())

def extend_references(elem):
    """
    Extend formulaic references such as 1933 (nr 234), for example
    "<ref>1933 (nr 234)</ref> om värnplikten" to include the description
    of the law
    """
    for ref in elem.findall(f".//{TEI_NS}ref"):
        if ref.tail is not None and len(ref.tail) >= 5:
            tail = " ".join(ref.tail.split())
            pseudo_sentence = "Lagen " + tail + "."
            pseudo_sentence = pseudo_sentence.replace("ang.", "om")
            pseudo_sentence = pseudo_sentence.replace("angående", "om")
            #print(ref.text, pseudo_sentence)
            preceding_text = get_preceding_text(ref)
            #print(preceding_text, ";", ref.text, ";", ref.tail)
            preceding_text = lax_date_exp.sub("", preceding_text)
            #print(preceding_text)

            subtype = None

            for t in ["kungörelsen", "lagen", "förordningen", "reglementet"]:
                if t in preceding_text[-15:]:
                    subtype = t
                    preceding_text = preceding_text[:-15] + preceding_text[-15:].replace(t, "lagen")

            pseudo_sentence = preceding_text + " " + ref.tail
            pseudo_sentence = " ".join(pseudo_sentence.split())
            doc = nlp(pseudo_sentence)
            description = None
            for token in doc:
                #print(token)
                if token.text.lower() == "lagen":
                    phrase = doc[token.left_edge.i : token.right_edge.i + 1]
                    description = phrase.text
                    #print("Subtree:", [t.text for t in token.subtree])

            if subtype is None or description is None:
                wholetext = ' '.join(ref.getparent().itertext())
                wholetext = " ".join(wholetext.split())
                LOGGER.warning(f"Problems with: {pseudo_sentence}\n({wholetext})")
            else:
                if len(description.split()) >= 3:
                    ref.attrib["ana"] = description
                elif "ana" in ref.attrib:
                    del ref.attrib["ana"] 
                print()
                #exit()

    return elem

def main(args):
    root = etree.parse(args.input_file)

    body = root.findall(f".//{TEI_NS}body")[0]
    dates_map = {}
    for elem in tqdm.tqdm(body.iter()):
        if elem.text is not None:
            elem = extend_references(elem)

    root_str = etree.tostring(root, pretty_print=True, encoding="UTF-8").decode()
    with open(args.input_file, "w") as f:
        f.write(root_str)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
