"""
Detect law ends
"""

from trainerlog import get_logger
LOGGER = get_logger("detect-law-ends")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from dateparser.search import search_dates
#from pysfs.utils import get_elem_text
from pyriksdagen.io import write_tei
from pathlib import Path
from pysfs.utils import is_already_moved_recursive
from pysfs.utils import TITLE_EXP
from pysfs.utils import detect_new_law
import argparse
import tqdm
import random
import polars as pl
from pysfs.utils import deterministic_law_uuid
import re

NAME_REGEX = re.compile(r"^([A-ZÅÄÖ]{1,15} [A-ZÅÄÖ]{1,15} )?[A-ZÅÄÖ][a-zäåö]{1,15} [A-ZÅÄÖ][a-zäåö]{1,15}$")


def no_sibs(elem, n=0):
    """
    How many following sibling elements an element has
    """
    sibling = elem.getnext()
    if sibling is None or n >= 50:
        return n
    else:
        return no_sibs(sibling, n=n+1)

def move_pbs_at_end(root):
    """
    Move page break elements at the end of an SFS div into the subsequent one
    """
    for pb in root.findall(f".//{TEI_NS}pb"):
        parent = pb.getparent()
        nextparent = parent.getnext()
        #if parent.get("type") == "lag":
        if pb.getnext() is None:
            if parent.get("type") == "lag" and nextparent is not None and nextparent.get("type") == "lag":
                nextparent.insert(0, pb)
            elif parent.getnext() is None:
                if parent.getparent().getnext() is not None and parent.getparent().getnext().get("type") == "lag":
                    parent.getparent().getnext().insert(0, pb)

    return root

def remove_empty_divs(root):
    """
    Remove divs with no subelements, both with TEI_NS and plain divs
    """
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
    for div in root.findall(f".//{TEI_NS}div"):
        nextdiv = div.getnext()
        attribs = div.attrib
        if nextdiv is not None and div.get("type") == "lag" and nextdiv.get("type") == "lag":
            if div.get("n") is not None and div.get("n") == nextdiv.get("n"):
                for elem in list(div)[::-1]:
                    nextdiv.insert(0, elem)

                for a in attribs:
                    if a not in nextdiv.attrib:
                        nextdiv.attrib[a] = attribs[a]


    root = remove_empty_divs(root)

    return root


def move_law_ends(root):
    """
    Move elements into the freshly created SFS div
    """
    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if div.get("type") == "lag":
            active = False
            movable = []
            for elem in div.iter():
                if elem.get("startnew") == "sure":
                    LOGGER.debug("ACTIVE")
                    if not active:
                        del elem.attrib["startnew"]
                    active = True
                    movable = []
                if active:
                    movable.append(elem)


            if len(movable) >= 1:
                newdiv = etree.Element("div")
                newdiv.attrib["type"] = "lag"
                parent = div.getparent()
                ix = parent.index(div)
                parent.insert(ix+1, newdiv)
                for elem in movable:
                    already_moved = is_already_moved_recursive(newdiv, elem)
                    if not already_moved:
                        newdiv.append(elem)
                    else:
                        LOGGER.debug(f"Elem {elem} already moved to {newdiv}")

    return root

def split_merged_signatures(root):
    """
    Split paragraphs where the end signature with 'departmentet)'
    has been merged with the subsequent SFS pretitle, number and/or pretitle

    Modern layout.
    """
    body = root.find(f".//{TEI_NS}body")
    for elem in list(body.iter()):
        elemtag = elem.tag.split("}")[-1]
        if elemtag in ["p", "note"] and elem.text is not None:
            
            t = " ".join(" ".join(elem.itertext()).split())
            if "departementet)" in t:
                t_split = t.split("departementet)")[-1]
                ix, head, tail = 99999, None, None

                for wd in ["SFS", "Förordning", "Lag", "Kungörelse"]:
                    if wd in t_split:
                        if t_split.index(wd) < ix:
                            LOGGER.info(f"Split?")
                            ix = t_split.index(wd)
                            head = t.split("departementet)")[0]
                            head += "departementet)"
                            head += t_split[:ix]
                            tail = t_split[ix:]


                if head is not None:
                    LOGGER.info(f"Split {t} => '{head}' and '{tail}'")

                    is_title = elem.get("type") == "title"
                    elem.text = head
                    elem.attrib["split"] = "sure"
                    parent = elem.getparent()
                    ix = parent.index(elem)
                    note = etree.Element(f"{TEI_NS}note")
                    note.text = tail
                    parent.insert(ix+1, note)
                    for subelem in elem:
                        elem.remove(subelem)

                    elem.tail = None
                    if is_title:
                        del elem.attrib["type"]
                        note.attrib["type"] = "title"
    return root

def is_law_end(elem, layout="old"):
    if elem.text is None:
        return False
    potential = False

    # Detect king's signature at the end of an SFS
    text = " ".join(elem.text.split())
    for phrase in ["GUSTAF", "CUSTAF"]:
        if phrase in text:
            potential = layout == "old"

    next_elem = elem.getnext()
    second_elem = None
    if next_elem is not None:
        second_elem = next_elem.getnext()

    # Detect end signature via 'departmentet)'
    if next_elem is not None:
        next_tag =  next_elem.tag.split("}")[-1]
        pb_or_title = next_tag == "pb" or next_elem.get("type") == "title"
        sfs_margin_elem = next_elem.text is not None and "SFS" in next_elem.text
        pb_or_title = pb_or_title or sfs_margin_elem
        if pb_or_title and "departementet)" in text:
            potential = elem.get("type") != "title"

    if not potential and second_elem is not None:
        next_tag =  second_elem.tag.split("}")[-1]
        pb_or_title = next_tag == "pb" or second_elem.get("type") == "title"
        if pb_or_title and "departementet)" in text:
            potential = elem.get("type") != "title"

    # Heuristically detect SFS end signature w/o 'departementet)'
    if not potential and layout == "modern" and next_elem is not None:
        if NAME_REGEX.match(text) is not None:
            next_tag =  next_elem.tag.split("}")[-1]
            pb_or_title = next_tag == "pb" or next_elem.get("type") == "title"
            if next_elem.text is not None:
                next_text = " ".join(next_elem.text.split())
                sfs_margin_elem =  "SFS" in next_text and len(next_text) <= 40
                pb_or_title = pb_or_title or sfs_margin_elem
                potential = pb_or_title and elem.get("type") != "title"
                potential = potential and "departementet)" not in next_text
                if potential:
                    LOGGER.warning(f"Experimental: '{text}' and '{next_text}'")
            elif second_elem is not None and second_elem.get("type") == "title":
                xml_id = second_elem.get(f"{XML_NS}id")
                LOGGER.warning(f"Experimental: '{text}' and '{next_elem} [{xml_id}]'")
                potential = True

    if not potential:
        return False

    if ("departementet" not in text and len(text.split()) >= 5) or len(text.split()) >= 9:
        return False

    # Only return true if another new SFS does not start soon
    return no_sibs(elem, n=0) >= 4

def merge_stubs(root):
    """
    Merge short SFS divs with the subsequent one

    Old layout.
    """
    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if div.get("type") == "lag" and len(div) >= 1 and len(div) <= 5:
            nextdiv = div.getnext()
            next_is_law = nextdiv is not None and nextdiv.get("type") == "lag"
            if div[0].tag.split("}")[-1] == "pb" and next_is_law:
                LOGGER.debug("STEP 1")
                attribs = div.attrib
                if len(nextdiv) >= 1 and nextdiv[0].tag.split("}")[-1] != "pb":
                    LOGGER.debug("STEP 2")
                    movable = list(div)

                    for elem in movable[::-1]:
                        already_moved = is_already_moved_recursive(nextdiv, elem)
                        if not already_moved:
                            nextdiv.insert(0, elem)
                        else:
                            LOGGER.debug(f"Elem {elem} already moved to {nextdiv}")

                    for a in attribs:
                        if a not in nextdiv.attrib:
                            nextdiv.attrib[a] = attribs[a]

    root = remove_empty_divs(root) 
    return root

def detect_titles(root, head=7):
    """
    Detect titles for fresh SFS divs with no title via regular expressions
    """
    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if div.get("type") == "lag" and div.get(f"{XML_NS}id") is None:
            for elem in list(div)[:head]:
                if elem.text is not None:
                    t = " ".join(elem.text.split())
                    if TITLE_EXP.search(t) is not None:
                        elem.attrib["type"] = "title"
                        elem.tag = "note"

                        LOGGER.info(f"Title found: {t}")

    return root

def detect_sfs_numbers(root, year, head=7):
    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if div.get("type") == "lag" and div.get(f"{XML_NS}id") is None:
            for elem in list(div)[:head]:
                if elem.text is not None:
                    t = " ".join(elem.text.split())
                    n = detect_new_law(t)
                    if n is not None and n != "":
                        n = "".join([ch for ch in n.split(":")[-1] if ch.isnumeric()])
                        if n == "":
                            LOGGER.warning(f"Problematic SFS NUMBER: {detect_new_law(t)}")
                        else:
                            LOGGER.info(f"SFS NUMBER FOUND: {n}")
                            if div.get("n") is None:
                                div.attrib["n"] = f"SFS-{year}:{n}"

            # Heurstic fallbacks
            patterns = ["  Nr ", "  N:r ", "Rubrik och datum kun"]
            if div.get("n") is None:
                for pattern in patterns:
                    for elem in list(div)[:head]:
                        if elem.text is not None:
                            t = "  " + " ".join(elem.text.split())
                            if pattern in t and len(t) <= 50:
                                n = [ch for ch in t if ch.isnumeric()]
                                if div.get("n") is None and len(n) >= 1 and len(n) <= 4:
                                    n = "".join(n)
                                    LOGGER.info(f"SFS NUMBER FOUND: {n}")
                                    div.attrib["n"] = f"SFS-{year}:{n}"


    return root


    

def add_law_starts(root):
    """
    Based on the freshly detected SFS ends, find appropriate to actually split into a new SFS
    """
    start_phrases = ["KUNG", "SVENSK", "göras från predikstolen", "Rubrik och datum kun-", "Lag", "Förordning", "Bilaga", "  om ", "  angående", ";"]
    active = False
    counter = 0

    total_new_laws = 0
    body = root.find(f".//{TEI_NS}body")
    for elem in body.iter():
        tag = elem.tag.split("}")[-1]

        if tag != "div" and tag != "ref":
            if elem.attrib.get("split") == "sure":
                active, counter = True, 3
                total_new_laws += 1

            elif active:
                if elem.text is not None:
                    t = "   " + " ".join(elem.text.split())
                    for phrase in start_phrases:
                        if phrase in t or elem.get("type") == "title":
                            elem.attrib["startnew"] = "sure"
                            if elem.getparent().tag.split("}") == "list":
                                elem.getparent().attrib["startnew"] = "sure"
                            active = False

                    #if active and detect_new_law(t.strip()):
                    #    elem.attrib["startnew"] = "sure"
                    #    active = False


                if counter <= 0 or tag == "pb":
                    elem.attrib["startnew"] = "sure"
                    if elem.getparent().tag.split("}") == "list":
                        elem.getparent().attrib["startnew"] = "sure"

                    active = False
                
                counter = counter - 1

    return root, total_new_laws

def remove_split_attribs(root):
    """
    Clean helper attributes that we don't actually want in the data
    """
    body = root.find(f".//{TEI_NS}body")
    for elem in body.iter():
        if "split" in elem.attrib:
            del elem.attrib["split"]

        if "startnew" in elem.attrib:
            del elem.attrib["startnew"]

    return root

def generate_ids(root):
    """
    Generate IDs for all divs that don't have one
    """
    for div in root.findall(f".//{TEI_NS}div") + root.findall(f".//div"):
        if div.get("type") == "lag" and div.get(f"{XML_NS}id") is None:
            law_id = deterministic_law_uuid(div)
            div.attrib[f"{XML_NS}id"] = law_id

    return root

def main(args):
    outdict = []
    for file in tqdm.tqdm(sorted(list(args.input_files))):
        year = Path(file).stem.replace("SFS-", "")
        LOGGER.info(f"File: {file}")
        root = etree.parse(file)
        root = move_pbs_at_end(root)
        if args.layout == "old":
            root = merge_subsequent_divs(root)
            root = move_pbs_at_end(root)
        pbs = list(root.findall(f".//{TEI_NS}pb"))
        assert len(pbs) >= 2, f"Too few page break elements: {len(pbs)}"

        if args.layout == "modern":
            root = split_merged_signatures(root)

        body = root.find(f".//{TEI_NS}body")
        for elem in body.iter():
            tag = elem.tag.split("}")[-1]

            if tag != "div" and tag != "ref":
                if is_law_end(elem, layout=args.layout):
                    elem.attrib["split"] = "sure"
                    LOGGER.debug(f"Split: {elem.text}")

        root, total_new_laws = add_law_starts(root)
        # Multiple rounds for splitting more than 2 laws
        for _ in range(5):
            root = move_law_ends(root)

        root = remove_empty_divs(root)
        if args.layout != "modern":
            root = merge_stubs(root)
        root = remove_empty_divs(root)
        root = detect_titles(root, head=7)
        root = remove_empty_divs(root)
        root = detect_sfs_numbers(root, year)
        root = remove_split_attribs(root)
        root = generate_ids(root)
        write_tei(root, file)

        LOGGER.train(f"{total_new_laws} new laws detected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_files",
                        type=str,
                        nargs="+",
                        required=True)
    parser.add_argument("--layout", default="old", choices=["old", "modern"])
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    sample = main(args)
