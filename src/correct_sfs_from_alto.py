"""
Fetch correct SFS number based on paragraph coordinates from ALTO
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
import argparse
import tqdm
import random
import polars as pl
import re
import alto
from Levenshtein import distance

SFS_PATTERN = re.compile(r"SFS(-| )\d\d\d\d: ?\d{1,4}")

def closest_match(options, t):
    dists = [distance(o, t) / max(len(t), len(o)) for o in options]
    y = list(zip(options, dists))
    y = [k for k, v in sorted(y, key=lambda x: x[1])]
    return y[0], options.index(y[0])

def get_alto(fn):
    try:
        alto_file = alto.parse_file(fn)
    except Exception as exception:
        LOGGER.error(f"{exception}")
        return None
    return alto_file

def recursive_law_parent(elem):
    if elem.get("type") == "lag":
        return elem
    elif elem.getparent() is not None:
        return recursive_law_parent(elem.getparent())
    else:
        return None

def get_dict_max(d, minval=10):
    if len(d) == 0:
        return None
    maxval = max(d.values())
    if maxval <= minval:
        return None
    if maxval < sum(d.values()) * 0.5:
        return None
    for k, v in d.items():
        if v == maxval:
            return k


def fix_sfs_number(root, alto_root):
    body = root.find(f".//{TEI_NS}body")
    page_n = None
    alto_fn = None
    alto_file = None
    page_elems = []
    page_sfs_hits = []
    for elem in body.iter():
        elemtag = elem.tag.split("}")[-1]
        if elemtag == "pb":

            alto_file = get_alto(alto_fn)

            if alto_file is not None:
                tb_texts = []

                positions = []
                is_sfs = []

                sfs_map = {}
                tbs = list(alto_file.extract_text_blocks())
                for tb in tbs:
                    t_alto = " ".join(tb.extract_words())
                    tb_texts.append(t_alto)

                    t_alto = t_alto.replace("SES", "SFS")
                    m = SFS_PATTERN.search(t_alto)
                    tb_is_sfs = m is not None
                    is_sfs.append(tb_is_sfs)
                    LOGGER.debug(f"Found : {t_alto}")
                    positions.append(tb.vpos)

                    if tb_is_sfs and len(t_alto) <= 50:
                        pred = m.group(0)
                        pred = pred.replace("SFS 1", "SFS-1")
                        pred = pred.replace(": ", ":")
                        sfs_map[pred] = tb.vpos

                
                #for page_elem in page_elems:
                    #elem_text = " ".join(page_elem.text.split())
                elem_texts = [" ".join(page_elem.text.split()) for page_elem in page_elems]
                #print(tb_texts)
                #print(positions)

                closest_matches = [closest_match(tb_texts, t)[1] for t in elem_texts]
                #print("CLOSEST", closest_matches)

                count_map = {}
                for e in page_elems:
                    law_parent = recursive_law_parent(e)
                    if law_parent is not None:
                        count_map[law_parent] = {}

                for match_ix, e, pos in zip(closest_matches, page_elems, positions):
                    LOGGER.debug(f"{match_ix}, {e}, {' '.join(e.text.split())}, {tb_texts[match_ix]}, {pos}")

                    current_height = -1
                    current_sfs = None
                    for sfs, vpos in sfs_map.items():
                        if vpos <= pos + 10 and vpos >= current_height:
                            #print("EXCEEDS ", sfs, "(", pos)
                            current_height = vpos
                            current_sfs = sfs


                    law_parent = recursive_law_parent(e)
                    if law_parent is not None:
                        count_map[law_parent][current_sfs] = count_map[law_parent].get(current_sfs, 0) + 1
                

                for law_parent, subdict in count_map.items():
                    #print(law_parent, law_parent.get("n"), get_dict_max(subdict))
                    #print(subdict)

                    current = law_parent.get("n")
                    pred = get_dict_max(subdict)
                    if pred is not None:
                        pred = pred.replace("SFS 1", "SFS-1")
                        pred = pred.replace(": ", ":")

                    law_first_elem = law_parent[0]
                    if "pb" in law_first_elem.tag and law_first_elem.getnext() is not None:
                        law_first_elem.getnext()

                    first_is_sfs = law_first_elem.text is not None
                    first_is_not_title = True
                    if first_is_sfs:
                        first_t = " ".join(law_first_elem.text.split())
                        first_m = SFS_PATTERN.match(first_t)
                        first_is_sfs = first_m is not None
                        #if first_is_sfs:
                        #    print(first_t, first_m)
                        first_is_sfs = first_is_sfs and first_m.group(0) == first_t
                        for wd in ["Förordning", "Lag", "Kungörelse"]:
                            if wd in first_t:
                                first_is_not_title = False
                        first_is_not_title = first_is_not_title or "SFS" not in first_t

                    if current != pred and pred is not None and SFS_PATTERN.match(pred) is not None:
                        parent_id = law_parent.get(f"{XML_NS}id")
                        if first_is_sfs:
                            law_parent.attrib["n"] = pred
                            LOGGER.train(f"Pred and current differ for {parent_id}: predicted '{pred}' vs. '{current}', changing...")
                            prev_law = law_parent.getprevious()
                            if prev_law is not None and "pb" not in law_parent[0].tag:
                                append_second = law_parent[1].text is not None and "Utkom" in law_parent[1].text
                                prev_law.append(law_parent[0])
                                if append_second:
                                    prev_law.append(law_parent[0])


                        elif first_is_not_title:
                            LOGGER.train(f"Pred and current differ for {parent_id}: predicted '{pred}' vs. '{current}'")
                        

                LOGGER.debug(f"{sfs_map}")
                #if sum(is_sfs) >= 2:

                #    #print(alto_fn, positions, page_n)
                    

            # NEW PAGE"
            page_n = elem.get("n")
            page_elems = []

            alto_fn = alto_root / (Path(elem.get("facs")).stem + ".xml")
            #print(alto_file)
            if not alto_fn.exists():
                LOGGER.error(f"File not in {alto_root}, exiting")
   
                     

        elif elem.text is not None:
            t = " ".join(elem.text.split())
            if len(t) <= 20 and (m := SFS_PATTERN.search(t)) is not None:
                LOGGER.debug(f"Founbd : {t} ({m}) in {elem}")


            if "div" not in elem.tag:
                page_elems.append(elem)

    return root


def main(args):
    alto_root = Path(args.alto_root)
    for file in tqdm.tqdm(sorted(list(args.input_files))):
        year = Path(file).stem.replace("SFS-", "")
        LOGGER.info(f"File: {file}")
        root = etree.parse(file)
        root = fix_sfs_number(root, alto_root)
        write_tei(root, file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_files",
                        type=str,
                        nargs="+",
                        required=True)
    parser.add_argument("--alto_root", default="./altofiles")
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    sample = main(args)
