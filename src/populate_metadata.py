"""
Find dates of the introdction of a law in a TEI SFS document
"""

from trainerlog import get_logger
LOGGER = get_logger("scrape-dates")
import lxml
from lxml import etree
from pyriksdagen.utils import XML_NS, TEI_NS
from dateparser.search import search_dates
from pysfs.utils import get_elem_text
from pyriksdagen.io import write_tei

import argparse
import tqdm
import re


def get_bibl_target(bibl):
    law_id = None
    for ptr in bibl.findall(f"{TEI_NS}ptr") + bibl.findall(f"ptr"):
        if ptr.get("type") is None:
            law_id = ptr.get("target", "").replace("#", "")

    return law_id
        
def format_title_str(title_str):
    orig = title_str
    if "SFS" not in title_str:
        title_str = re.sub(r'^\. ', "", title_str)
        title_str = title_str.split(";")[0]

        title_str = title_str.split(":TS ")[-1] 
        title_str = title_str.replace("UNGL.", "KUNGL").replace(":T", "T")
        title_str = title_str.split("Kungl. Maj:ts")[-1]
        title_str = title_str.split("Kungl.")[-1]
        title_str = title_str.split(":ts")[-1]

    title_str = re.sub(r'(Nr \d{1,5}\d)\.', r'\1', title_str)
    if "SFS" not in title_str:
        title_str = title_str.split("MAJTS")[-1]
        title_str = title_str.split("NÅDIGA")[-1]
        title_str = title_str.split(". ")[0]

    title_str = title_str.replace("Utkom från trycket ", "")

    if title_str in ["", "KUNGÖRELSE"]:
        LOGGER.error(f"Empty title: {orig}")
        
    return title_str


def main(args):

    for file in args.input_file:
        root = etree.parse(file)

        body = root.findall(f".//{TEI_NS}body")[0]
        all_metadata = {}
        laws = []
        all_ids = set()
        all_ids_list = []
        seen_ns = set()
        for elem in tqdm.tqdm(list(body.iter())):
            elem_id = elem.get(f"{XML_NS}id")
            if elem_id is not None:
                all_ids.add(elem_id)
                all_ids_list.append(elem_id)

        for div in tqdm.tqdm(list(body.findall(f".//{TEI_NS}div"))):
            if div.get("type") == "lag":        
                metadata = {}
                for a in div.attrib:
                    metadata[a] = div.get(a)

                for subelem in div.iter():
                    if subelem.get("type") == "title":
                        metadata["title"] = " ".join(" ".join(subelem.itertext()).split())
                        
                        for ref in subelem:
                            if "ref" in ref.tag:
                                metadata["amends"] = (ref.get("target"), ref.get("n"))

                law_id = div.get(f"{XML_NS}id")
                if div.get("n") not in seen_ns:
                    all_metadata[law_id] = metadata
                    laws.append(law_id)
                    seen_ns.add(div.get("n"))

        sourceDesc = root.find(f".//{TEI_NS}sourceDesc")

        # Remove dead links
        for bibl in sourceDesc.findall(f".//{TEI_NS}bibl"):
            law_id = get_bibl_target(bibl)
            
            if law_id is None:
                LOGGER.error("LAW ID NONe")
            elif law_id not in all_ids:
                parent = bibl.getparent()
                parent.remove(bibl)

        print("Update", len(all_metadata))
        # Update existing elements
        for bibl in sourceDesc.findall(f".//{TEI_NS}bibl"):
            law_id = get_bibl_target(bibl)
            
            if law_id in all_metadata:
                metadata = all_metadata[law_id]

                bibl.attrib["type"] = metadata["type"]
                if "subtype" in metadata:
                    bibl.attrib["subtype"] = metadata["subtype"]

                if "n" in metadata:
                    bibl.attrib["n"] = metadata["n"]

                del all_metadata[law_id]

                if len(list(bibl.findall(f".//{TEI_NS}title"))) == 0:
                    if metadata.get("title") is not None:
                        LOGGER.debug(f"missing title: {metadata}")

                        title = etree.Element("title")
                        title.text = format_title_str(metadata.get("title"))
                        bibl.insert(0, title)

        print("Missing", len(all_metadata))
        parent = sourceDesc.find(f".//{TEI_NS}bibl").getparent()
        for ix, law_id in enumerate(laws):
            if law_id in all_metadata:
                metadata = all_metadata[law_id]
                bibl = etree.Element(f"{TEI_NS}bibl")

                bibl.attrib["type"] = metadata["type"]
                if "subtype" in metadata:
                    bibl.attrib["subtype"] = metadata["subtype"]

                if "n" in metadata:
                    bibl.attrib["n"] = metadata["n"]

                ptr = etree.Element("ptr")
                bibl.append(ptr)
                ptr.attrib["target"] = f"#{law_id}"

                title_str = metadata.get("title")
                if title_str is not None:

                    # Ad hoc fixes to clean up the title
                    title = etree.Element("title")
                    title.text = format_title_str(title_str)
                    bibl.insert(0, title)

                if "amends" in metadata:
                    amends_id, amends_n = metadata["amends"]
                    ptr = etree.Element("ptr")
                    bibl.append(ptr)
                    ptr.attrib["type"] = "amends"
                    if amends_id is not None:
                        ptr.attrib["target"] = amends_id
                    ptr.attrib["n"] = amends_n

                if ix < len(parent):
                    parent.insert(ix, bibl)
                else:
                    parent.append(bibl)

        bibls = list(sourceDesc.findall(f".//{TEI_NS}bibl"))
        bibls = sorted(bibls, key=lambda x: all_ids_list.index(get_bibl_target(x)))
        listBibl = sourceDesc.find(f".//{TEI_NS}listBibl")
        listBibl[:] = bibls
        write_tei(root, file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        nargs="+",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
