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

FORCE_REGEX = re.compile(r"träder i kraft den (\d{1,2}) (\w{3,9}) (\d{3,4})")
def detect_goes_into_force(t):
    m = FORCE_REGEX.search(t)

    if m is None:
        return None
    else:
        LOGGER.info(f"m: {m}")
        day, month, year = m.group(1), m.group(2), m.group(3)
        result = search_dates(m.group(0), settings={'REQUIRE_PARTS': ['day', 'month', 'year']})
        if result is not None:
            return result[0]

UTFARDAD_REGEX = re.compile(r"(U|u)tfärdad den (\d{1,2}) (\w{3,9}) (\d{3,4})")
def detect_utfardad(t):
    m = UTFARDAD_REGEX.search(t)
    if m is None:
        return None
    else:
        day, month, year = m.group(1), m.group(2), m.group(3)
        result = search_dates(m.group(0), settings={'REQUIRE_PARTS': ['day', 'month', 'year']})
        if result is not None:
            return result[0]

UTKOM_REGEX = re.compile(r"(U|u)tkom från trycket den (\d{1,2}) (\w{3,9}) (\d{3,4})")
def detect_utkom(t):
    m = UTKOM_REGEX.search(t)
    if m is None:
        return None
    else:
        day, month, year = m.group(1), m.group(2), m.group(3)
        result = search_dates(m.group(0), settings={'REQUIRE_PARTS': ['day', 'month', 'year']})
        if result is not None:
            return result[0]




def main(args):
    root = etree.parse(args.input_file)

    body = root.findall(f".//{TEI_NS}body")[0]
    dates_map = {}
    for div in tqdm.tqdm(list(body.findall(f".//{TEI_NS}div"))):
        if div.get("type") == "lag":
            for elem in list(div.iter())[:10]:
                given = elem.text is not None
                given = given and ("give" in elem.text or "gifve" in elem.text)
                if given:
                    text = " ".join(elem.text.split())
                    if "give" in text:
                        text = text[text.index("give"):]
                    else:
                        text = text[text.index("gifve"):]
                    text = text[:100]
                    found_dates = search_dates(text, settings={'REQUIRE_PARTS': ['day', 'month', 'year']})
                    if found_dates is not None and len(found_dates) == 1:
                        if "give" in text:
                            text = text.split("give")[-1]

                        # Account for old spelling
                        elif "gifve" in text:
                            text = text.split("gifve")[-1]

                        for date_str, date in found_dates:
                            LOGGER.debug(f"Date found in: '{text}': {date}")
                            law_id = div.get(f"{XML_NS}id")

                            # Only scrape the first mention
                            if (law_id, "issued") not in dates_map:
                                dates_map[(law_id, "issued")] = (date_str, date)
                                elem.tag = "note"
                                if elem.get("type") != "title":
                                    elem.attrib["type"] = "date"

                    elif found_dates is not None and len(found_dates) >= 2:
                        LOGGER.warning(f"Multiple dates found in: '{text}': {found_dates}")
            for elem in list(div.iter()):
                if elem.text is not None:

                    t = " ".join(" ".join(elem.itertext()).split())[:120]
                    if len(t) >= 7:
                        LOGGER.debug(f"Try on: {t}")
                        result = detect_goes_into_force(t)
                        if result is not None:
                            LOGGER.train(f"Found effective date: {result} ({t})")
                            law_id = div.get(f"{XML_NS}id")
                            dates_map[(law_id, "effective")] = result

                        result = detect_utfardad(t)
                        if result is not None:
                            LOGGER.train(f"Found issued date: {result} ({t})")
                            law_id = div.get(f"{XML_NS}id")
                            dates_map[(law_id, "issued")] = result

                        result = detect_utkom(t)
                        if result is not None:
                            LOGGER.train(f"Found printed date: {result} ({t})")
                            law_id = div.get(f"{XML_NS}id")
                            dates_map[(law_id, "printed")] = result


    for div in tqdm.tqdm(list(body.iter())):
        if "div" in div.tag:
            for elem in div:
                text = get_elem_text(elem)
                if text is not None:
                    for give in ["give", "gifve"]:
                        if give in text and len(text) < 100:
                            text = text[text.index(give):]
                            found_dates = search_dates(text, settings={'REQUIRE_PARTS': ['day', 'month', 'year']})
                            if found_dates is not None and len(found_dates) == 1:
                                for date_str, date in found_dates:
                                    LOGGER.debug(f"Date found in: '{text}': {date}")
                                    elem.tag = "note"
                                    if elem.get("type") != "title":
                                        elem.attrib["type"] = "date"




    sourceDesc = root.find(f".//{TEI_NS}sourceDesc")
    for bibl in sourceDesc.findall(f".//{TEI_NS}bibl"):
        # Remove all previously added dates
        for date in bibl.findall(f"{TEI_NS}date"):
            parent = date.getparent()
            parent.remove(date)

        law_id = bibl.find(f"{TEI_NS}ptr").get(f"target", "").replace("#", "")
        for date_type in ["issued", "printed", "effective"]:
            if (law_id, date_type) in dates_map:
                date_str, date_object = dates_map[(law_id, date_type)]
                date = etree.SubElement(bibl, "date")
                date.attrib["type"] = date_type
                date.attrib["when"] = date_object.date().isoformat()
                date.text = date_str


    write_tei(root, args.input_file)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        required=True)
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    main(args)
