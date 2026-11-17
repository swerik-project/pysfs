"""
Convert ALTO files of a SFS to a TEI document
"""

from trainerlog import get_logger
LOGGER = get_logger("create-tei")
import lxml
from lxml import etree
import argparse
import re
from pathlib import Path
import alto
from pyriksdagen.utils import get_formatted_uuid
from pyriksdagen.utils import TEI_NS, XML_NS
from pyriksdagen.io import write_tei

import tqdm
from pysfs.utils import replace_eight
from pysfs.utils import remove_unsupported_alto
from pysfs.utils import generate_ids
from pysfs.utils import detect_references
from pysfs.utils import detect_new_law
from pysfs.utils import infer_metadata
from pysfs.utils import compare_filepath
from pysfs.utils import remove_law_annotations

from functools import cmp_to_key

LOGGER.info("Load spacy...")
import spacy
try:
    nlp = spacy.load("sv_core_news_sm")
except Exception as e:
    LOGGER.critical(f"{e}")
    LOGGER.info("Script requires: python -m spacy download sv_core_news_sm")
    exit(1)

LOGGER.info("sv_core_news_sm loaded!")

INDENT = 1
    
def get_page_url(filename, base_url="https://pdf.swedeb.se/sfs-pdf/"):
    p = Path(filename)
    url = p.stem + ".pdf"
    metadata = infer_metadata(url)
    year = metadata['year']
    if "volume" in metadata:
        year = f"{year}_{metadata['volume']}"
    url = f"{base_url}{year}/{url}"
    return url

def is_already_moved_recursive(parent, subelem):
    if subelem.getparent() == parent:
        return True
    elif subelem.getparent() is None:
        return False
    else:
        return is_already_moved_recursive(parent, subelem.getparent())

def detect_laws_from_filename(root):
    body = root.findall(f".//{TEI_NS}body")[0]

    current_number = None
    div_law = None
    for elem in list(body.iter()):
        if "pb" in elem.tag:
            url = elem.get("facs")
            LOGGER.debug(url)
            page_metadata = infer_metadata(elem.get("facs"))
            new_number = str(page_metadata["number"]) + page_metadata.get("number_extra", "")
            if new_number != current_number:
                LOGGER.debug("New page detected")
                current_number = new_number
                div_law = etree.Element("div")
                div_law.attrib["type"] = "lag"
                div_law.attrib["n"] = f"{page_metadata['year']}:{new_number}"
                body.append(div_law)
        if div_law is not None:
            # Check if element is already moved due to its parent being moved
            already_moved = is_already_moved_recursive(div_law, elem)
            if not already_moved:
                div_law.append(elem)
            else:
                LOGGER.debug(f"Elem {elem} already moved to {div_law}")
        else:
            LOGGER.warning(f"Skipping element: {elem}")


    return root

def remove_trailing_p_elems(root):
    """
    TEI disallows divs followed by p elements.
    This function wraps trailing p elements in another div.
    """
    body = root.find(f".//{TEI_NS}body")

    current_div = None
    current_parent = None
    for elem in list(body.iter()):
        tag = elem.tag.split("}")[-1]
        if tag == "p":# and current_div is None:
            prev = elem.getprevious()
            if prev is not None and "div" in prev.tag:
                LOGGER.error("TRAILING P")
                current_div = etree.Element("div")
                current_parent = elem.getparent()
                ix = current_parent.index(elem)
                current_parent.insert(ix, current_div)

        if elem.getparent() != current_parent:
            if not is_already_moved_recursive(current_parent, elem):
                current_parent = elem.getparent()
                current_div = None

        if current_div is not None:
            if not is_already_moved_recursive(current_div, elem):
                current_div.append(elem)


    return root

def detect_law_margin_notes(root):
    body = root.findall(f".//{TEI_NS}body")[0]
    laws = set()
    if len(body) >= 2:
        LOGGER.warning(f"More than one div found, skipping law detection from margin notes...")
    else:
        expression = re.compile(r"SFS (\d\d\d\d): ?(\d(\d)?(\d)?(\d)?)")
        for elem in body.iter():
            if elem.text is not None and len(elem.text) > 0:
                elem_text = " ".join(elem.text.split())
                result = expression.search(elem_text[:35])
                if result is not None:
                    LOGGER.info(f"Found margin note: {elem_text}, {result}")
                    laws.add(result.group(0))

                    elem.attrib["type"] = "margin"

        if len(laws) >= 1:
            LOGGER.info(f"Found laws: {laws}")
            for law in laws:
                body[0].attrib["n"] = law
                body[0].attrib["type"] = "lag"
                #TODO: add to metadata block too
                
        else:
            LOGGER.warning(f"No laws found")

    return root

def create_lists(root):
    body = root.findall(f".//{TEI_NS}body")[0]
    current_list = None
    parents = set()
    LOGGER.error("Create litss...")
    for p in body.findall(f".//p"):
        if "listItem" in p.attrib.get("type", ""):
            parents.add(p.getparent())

    for elem in parents:
        if "div" in elem.tag:
            for subelem in list(elem):
                if "listItem" in subelem.attrib.get("type", ""):
                    prev_elem = subelem.getprevious()
                    del subelem.attrib["type"]
                    subelem.tag = "item"
                    if prev_elem is None or not "list" in prev_elem.tag:
                        parent = subelem.getparent()
                        index = parent.index(subelem)
                        current_list = etree.Element("list")
                        parent.insert(index, current_list)

                    current_list.append(subelem)
                else:
                    current_list = None


    return root


def is_margin_heuristic(elem, page_width, page_height, margin=0.28):
    """
    Heuristically define margins as the 27% from both sides
    """
    elem_text = " ".join(elem.extract_words())
    if "§" in elem_text or "$" in elem_text:
        return False
    leftmost = elem.hpos
    rightmost = elem.width + elem.hpos
    if rightmost < page_width * margin:
        return True
    elif leftmost > page_width * (1.0 - margin):
        return True
    else:
        return False

def is_continuation(s):
    s = " ".join(s.split())
    if len(s) < 2 or (not s[0].isalpha() and not s[1].isalpha()):
        return False
    elif s[0] != s[0].upper():
        return True
    else:
        return False


def get_plain_paragraphs(s):
    p = s.split("\n\n")
    return [" ".join(t.split()) for t in p]

def find_moment(root):
    mom_expression = re.compile(r"^(\d(\d)?)( )?mom")

    body = root.findall(f".//{TEI_NS}body")[0]
    for p in body.findall(f".//p"):
        text = " ".join(p.text.split())
        result = mom_expression.search(text)
        if result is not None:
            #p.attrib["type"] = "moment"
            p.attrib["n"] = result.group(0)

    return root

def text_block_to_paragraph(tb, exceptions=["och", "eller"]):
    # Legacy

    result = " ".join(tb.extract_words())
    #print(result)
    lines = [" ".join(tl.extract_words()) for tl in tb.text_lines]
    #print(lines)

    result = " "
    for l in lines:
        de_hyphenate = False
        if result[-1] == "-" and l[0].islower():
            de_hyphenate = True
            LOGGER.debug(f"Hyphenate?\n{result[:100]} and {l}")
            for exception in exceptions:
                if exception == l[:len(exception)]:
                    LOGGER.debug(f"Do not hyphenate due to exception: {exception}")
                    de_hyphenate = False

        if de_hyphenate:
            result = result[:-1] + l
        else:
            result += " " + l


    # Ad hox fixes

    result = result.replace("m. m.", "m.m.")

    return result.strip()


def populate_sections(root, ps=None, alto_files=[], input_files=[]):
    body = root.findall(f".//{TEI_NS}body")[0]
    current_law = body.findall(f".//{TEI_NS}div")[0]
    current_kap = None
    current_div = current_law
    current_p, elem = None, None

    kap_expression = re.compile(r"^\d(\d)? kap")
    para_expression = re.compile(r"^\d(\d)?( )?§( |$|.)")
    list_expression = re.compile(r"^(\d(\d)?|[a-z])(\)|\.)")
    laws = set()

    for ix, file_tuple in enumerate(zip(alto_files, input_files)):
        alto_file, filepath = file_tuple
        pages = alto_file.layout.pages
        assert len (pages) == 1, "Each Alto XML document should have one page only"
        PAGE_WIDTH, PAGE_HEIGHT = alto_file.layout.pages[0].width, alto_file.layout.pages[0].height
        LOGGER.debug(f"Alto XML no. {ix}")

        pages = alto_file.layout.pages
        pb = etree.Element("pb")
        pb.attrib["n"] = str(ix + 1)
        #file_name = Path(alto_file.description.__dict__["file_name"])
        #file_name = file_name.stem + file_name.suffix
        pb.attrib["facs"] = get_page_url(filepath)

        current_div.append(pb)
        for composed_block in alto_file.extract_composed_blocks():
            cb_text = " ".join(composed_block.extract_words())
            is_margin = is_margin_heuristic(composed_block, PAGE_WIDTH, PAGE_HEIGHT)
            
            # Boolean hack; avoid unnecessary regex checking
            if is_margin:
                is_new_law = detect_new_law(cb_text)
                text_sequences = [text_block_to_paragraph(tb) for tb in composed_block.text_blocks]
                is_new_law_any = any([detect_new_law(tb) for tb in text_sequences])

                if not is_new_law and is_new_law_any:
                    LOGGER.error(f"MISMATCH FOR : {cb_text}")

                is_margin = is_margin and kap_expression.search(cb_text) is None and not is_new_law

            if is_margin:
                elem = etree.SubElement(current_div, "note")
                elem.attrib["type"] = "margin"
                elem.text = cb_text
                current_p = None

            else:
                text_sequences = [text_block_to_paragraph(tb) for tb in composed_block.text_blocks]
                if args.split_sentences:
                    processed_sequences = []
                    for ts in text_sequences:
                        processed = list(nlp(ts).sents)
                        processed_sequences += [str(s) for s in processed]

                    text_sequences = processed_sequences

                for p in text_sequences:
                    p = p.replace("$", "§")
                    p = replace_eight(p)

                    LOGGER.debug(f"p:\n{p}\n\n")
                    law_result = detect_new_law(p)
                    kap_result = kap_expression.search(p)
                    para_result = para_expression.search(p)
                    list_result = list_expression.search(p)

                    # Kapitel and paragraf fidnings supercede list findings
                    if kap_result is not None or para_result is not None:
                        list_result = None

                    # Start new law
                    if law_result is not None:
                        if law_result not in laws:
                            LOGGER.debug(f"New law found: {law_result}, {laws}")
                            current_law = etree.SubElement(body, "div")
                            current_law.attrib["type"] = "lag"
                            current_div = current_law
                            current_law.attrib["n"] = law_result
                            current_kap = None
                            laws.add(law_result)
                        else:
                            LOGGER.debug(f"Duplicate law found: {law_result}")
                    # Start new 'kapitel'
                    elif kap_result is not None:
                        current_kap = etree.SubElement(current_law, "div")
                        current_kap.attrib["type"] = "kapitel"
                        current_div = current_kap
                        desc = kap_result.group(0)
                        current_div.attrib["n"] = desc
                        current_p = None

                    # Start new 'paragraf'
                    elif para_result is not None or len(p) < 7 and "§" in p:
                        if current_kap is None:
                            current_div = etree.SubElement(current_law, "div")
                        else:
                            current_div = etree.SubElement(current_kap, "div")
                        current_div.attrib["type"] = "paragraf"
                        if para_result is not None:
                            desc = para_result.group(0)
                        else:
                            desc = p

                        law_number = " ".join(desc.split())
                        # Ad hoc replacements of bad characters
                        law_number = law_number.replace("&", "")
                        law_number = law_number.replace('"', "")

                        current_div.attrib["n"] = law_number
                        current_p = None

                    elem_text = " ".join(p.split(" ")) + "\n"

                    # Check whether text is continuation of previous sentence
                    #new_sentence = not is_continuation(elem_text)

                    new_sentence = True or list_result is not None

                    if current_p is None or new_sentence:
                        elem = etree.SubElement(current_div, "p")
                        current_p = elem
                        elem.text = ""
                        if not list_result is None:
                            elem.attrib["type"] = "listItem"
                    else:
                        elem = current_p
                    
                    elem.text += " " + elem_text
    return root

def load_template(sfs_folder):
    root = etree.parse(Path(sfs_folder) / "templates/tei.xml")
    return root

def get_document_id(filenames):
    extensions = [Path(fn).suffix for fn in filenames]
    filenames = [Path(fn).stem for fn in filenames]
    # Multiple volumes e.g. 1919_1 and 1919_2
    if "_" in filenames[0]:
        filenames = [fn.split("_")[0] for fn in filenames]
    elif "--" in filenames[0]:
        filenames = [fn.split("--")[0] for fn in filenames]
    else:
        filenames = ["-".join(fn.split("-")[:-1]) for fn in filenames]
    assert len(set(filenames)) == 1, f"Only one filename should be present, got {set(filenames)}"
    assert len(set(extensions)) == 1, f"Only one extensions should be present, got {set(extensions)}"
    return filenames[0], extensions[0]

def scrape_law_title(root, n_first_elems=10):
    title_exp = re.compile(r"(Förordning|Lag|^|KUNGÖRELSE|REGLEMENTE|FÖRORDNING|INSTRUKTION|STADGA|BREV TILL [A-ZÅÖÄ]{5,40})( )?"
        r"(Utkom från trycket )?"
        r"(angående|om|med|Lag med) [a-zA-ZåöäÅÖÄ§0-9,\(\)\:\- ]{5,200}|REGLEMENTE [a-zA-ZåöäÅÖÄ§0-9,\(\) ]{5,200}")
    pre_title_exp = re.compile(r"TS (KUNGÖRELSE|REGLEMENTE|FÖRORDNING|INSTRUKTION|CIRKULÄR|BREV)$")
    body = root.findall(f".//{TEI_NS}body")[0]

    title_dict = {}
    id_dict = {}

    def deterministic_law_uuid(div):
        seed = f"law:\n"
        for elem in div.iter():
            seed += elem.get(f"{XML_NS}id", "")

        return get_formatted_uuid(seed)

    # Detect title
    for div in body.findall(f".//div"):
        if div.attrib.get("type", "") == "lag":
            law_n = div.attrib.get("n")
            law_id = div.attrib.get(f"{XML_NS}id")
            if law_id is None:
                law_id = deterministic_law_uuid(div)
                div.attrib[f"{XML_NS}id"] = law_id
            id_dict[law_n] = law_id

            LOGGER.debug(f"Law: {div.attrib.get('n')}")
            next_is_title = False
            title, title_id = None, None

            law_subtype = None
            for elem in list(div.iter())[:n_first_elems]:
                if elem.text is not None and title is None:
                    text = " ".join(elem.text.split())
                    m = title_exp.search(text)
                    m2 = pre_title_exp.search(text)
                    if m is not None:
                        title = m.group(0).replace("Utkom från trycket ", "")
                        LOGGER.debug(f"Found title: {title} ({text})")
                        elem.tag = "note"
                        elem.attrib["type"] = "title"
                        title_id = elem.get(f"{XML_NS}id")


                    elif next_is_title:
                        title = text
                        LOGGER.debug(f"Found title: {text}")
                        elem.tag = "note"
                        elem.attrib["type"] = "title"
                        title_id = elem.get(f"{XML_NS}id")

                    if m2 is not None:
                        pre_title = m2.group(0)
                        LOGGER.debug(f"Found pre-title: {pre_title}")
                        law_subtype = m2.group(1).lower()
                        elem.tag = f"{TEI_NS}note"
                        elem.attrib["type"] = "preTitle"
                        next_is_title = True
                    else:
                        next_is_title = False

            if title is not None:
                title_dict[law_n] = title

                # Limit to 100 chars to ignore 'ändring' in the later part of long titles 
                if "ändr" in title[:100]:
                    law_subtype = "ändring"
                elif law_subtype is None:
                    possible_subtypes = ["KUNGÖRELSE", "REGLEMENTE", "FÖRORDNING", "INSTRUKTION", "STADGA", "BREV", "LAG"]
                    for st in possible_subtypes:
                        if st.lower() in title[:100].lower():
                            law_subtype = st.lower()

                if law_subtype is not None:
                    div.attrib["subtype"] = law_subtype

            # If a title is found, recreate the ID based off it
            if title_id is not None:
                seed = f"law:{law_n}\n"
                seed += f"title_id:{title_id}"
                law_id = get_formatted_uuid(seed)
                div.attrib[f"{XML_NS}id"] = law_id
                id_dict[law_n] = law_id
            else:
                law_id = deterministic_law_uuid(div)
                div.attrib[f"{XML_NS}id"] = law_id
                LOGGER.debug(f"No title for law {law_n} found, ID generated from all subelem IDs")

    
    # Add metadata to teiHeader
    sourceDesc = root.findall(f".//{TEI_NS}sourceDesc")[0]
    list_elem = etree.SubElement(sourceDesc, "listBibl")
    for law, title_text in title_dict.items():
        bibl = etree.SubElement(list_elem, "bibl")
        title = etree.SubElement(bibl, "title")
        title.text = law + ". " + title_text
        ptr = etree.SubElement(bibl, "ptr")
        ptr.attrib["target"] = "#" + id_dict[law]
        ptr.text = None

    for div in body.findall(f".//div"):
        if div.attrib.get("type", "") == "lag":
            for elem in list(div.iter())[:n_first_elems]:
                if elem.text is not None and title is None:
                    text = " ".join(elem.text.split())
                    m = title_exp.search(text)
                    m2 = pre_title_exp.search(text)
                    if m is not None:
                        title = m.group(0)
                        LOGGER.info(f"Found title: {title} ({text})")

    return root

def main(args):
    input_files = sorted(args.input_file, key=cmp_to_key(compare_filepath))
    document_id, filetype = get_document_id(input_files)
    ps, alto_files = [], []

    assert filetype in [".xml"], f"File type should be Alto-XML, got {filetype}"
    for fn in tqdm.tqdm(input_files):
        try:
            LOGGER.debug(f"Read in file {fn}")
            alto_file = alto.parse_file(fn)
            alto_files.append(alto_file)
        except Exception as e:
            LOGGER.error(f"Error loading in {fn}: {e}")
            LOGGER.info(f"Attempt to fix via removing unsupported elements")
            remove_unsupported_alto(fn)

            LOGGER.info(f"Retry reading in the file")
            alto_file = alto.parse_file(fn)
            alto_files.append(alto_file)

    root = load_template(args.sfs_folder)
    root.getroot().attrib[f"{XML_NS}id"] = document_id

    populate_sections(root, alto_files=alto_files, input_files=input_files, ps=ps)
    if args.law_detection_startegy != "regex":
        root = remove_law_annotations(root)

    root = create_lists(root)
    root = generate_ids(root)
    root = find_moment(root)

    if args.law_detection_startegy == "regex":
        root = detect_law_margin_notes(root)
    elif args.law_detection_startegy == "filename":
        LOGGER.warning("Find laws based on the filename")
        root = detect_laws_from_filename(root)

    root = scrape_law_title(root)
    root = detect_references(root)

    root = remove_trailing_p_elems(root)

    absolute_path_str = str((Path(args.sfs_folder) / "data" / f"{document_id}.xml").absolute())
    write_tei(root, absolute_path_str)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file",
                        type=str,
                        nargs="+",
                        required=True)
    parser.add_argument("--law_detection_startegy",
                        type=str,
                        choices=["regex", "filename", "none"],
                        required=True)
    parser.add_argument("--split_sentences",
                        type=bool,
                        default=False)
    parser.add_argument("--sfs_folder",
                        type=str,
                        required=True)

    args = parser.parse_args()
    args_str = f"{args}"
    if len(args_str) >= 600:
        args_str = args_str[:300] + " [...] " + args_str[-300:]
    LOGGER.train(f"Args: {args_str}")
    main(args)
