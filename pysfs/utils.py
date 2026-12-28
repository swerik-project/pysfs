import re
from lxml import etree
from pyriksdagen.utils import TEI_NS, XML_NS
from pyriksdagen.utils import get_formatted_uuid
from trainerlog import get_logger
LOGGER = get_logger("pysfs")
ALTO_XML = "{http://www.loc.gov/standards/alto/ns-v3#}"
from pathlib import Path

TITLE_EXP = re.compile(r"(Förordning|Lag|^|KUNGÖRELSE|REGLEMENTE|FÖRORDNING|INSTRUKTION|STADGA|BREV TILL [A-ZÅÖÄ]{5,40})( )?"
    r"(Utkom från trycket )?"
    r"(angående|om|med|Lag med) [a-zA-ZåöäÅÖÄ§0-9,\(\)\:\- ]{5,200}|REGLEMENTE [a-zA-ZåöäÅÖÄ§0-9,\(\) ]{5,200}")
PRE_TITLE_EXP = re.compile(r"TS (KUNGÖRELSE|REGLEMENTE|FÖRORDNING|INSTRUKTION|CIRKULÄR|BREV)$")

def deterministic_law_uuid(div):
    seed = f"law:\n"
    for elem in div.iter():
        seed += elem.get(f"{XML_NS}id", "")
    if seed == f"law:\n":
        LOGGER.error("Law contains no IDs, randomize XML-ID")
        return get_formatted_uuid()
    else:
        return get_formatted_uuid(seed)

def infer_metadata(filename):
    metadata = {}
    stem = Path(filename).stem
    if "--" in stem:
        p1, p2 = stem.split("--")
        p1 = p1.replace("SFS-", "")
        p1 = p1.replace("_", "-")
        p1 = p1.split("-")
        metadata["year"] = int(p1[0])
        if len(p1) == 2:
            metadata["volume"] = int(p1[1])
        elif len(p1) >= 3:
            LOGGER.warning(f"Incorrectly formatted filename: {stem}")

        if "nr" in p2:
            p2 = p2.split("-")
            number = p2[0].replace("nr", "")
            number_extra = "".join([ch for ch in number if not ch.isnumeric()])
            metadata["number"] = int("".join([ch for ch in number if ch.isnumeric()]))
            if number_extra != "":
                metadata["number_extra"] = number_extra
            metadata["page"] = p2[1]
        else:
            metadata["page"] = p2

        # sometimes you get page '103b' or something
        page = "".join([digit for digit in metadata["page"] if digit.isnumeric()])
        if page != metadata["page"]:
            metadata["page_addition"] = "".join([digit for digit in metadata["page"] if not digit.isnumeric()])

        metadata["page"] = int(page)
        return metadata
    else:
        LOGGER.error(f"Incorrectly formatted filename: {stem}")
    

def how_many_parents(elem, n=0):
    parent = elem.getparent()
    if parent is not None:
        return how_many_parents(parent, n + 1)
    else:
        return n

def replace_eight(s):
    expression = re.compile(r"^(\d(\d)?)( |\.)?(8|S)( |$|.)")

    matches = expression.findall(s)
    def dashrepl(matchobj):
        number = matchobj.group(1)
        return f'{number}§ '

    if len(matches) >= 1:
        s = re.sub(expression, dashrepl, s)
    return s


def remove_unsupported_alto(fp):
    """
    Removes GraphicalElement elements which are not supported
    by the alto-xml module
    """
    root = etree.parse(fp)
    for elem in list(root.findall(f".//{ALTO_XML}GraphicalElement")):
        parent = elem.getparent()
        if parent is not None:
            parent.remove(elem)

    for elem in list(root.findall(f".//{ALTO_XML}Illustration")):
        parent = elem.getparent()
        if parent is not None:
            parent.remove(elem)

    root_str = etree.tostring(root, pretty_print=True, encoding="UTF-8").decode()
    with open(fp, "w") as f:
        f.write(root_str)


def generate_ids(root, skip_existing=True):
    """
    Geneerate a unique, deterministic ID for each element in the document
    that has text content
    """

    def get_seed(root_id, pb, elem, count=0):
        #print(root_id, pb, elem, count)
        s = f"file:{root_id}\n"
        pb_n = pb.get("n")
        s += f"page:{pb_n}\n"
        text = " ".join(" ".join(elem.itertext()).split())
        s += f"content:{text}\n"
        s += f"count:{count}"
        return s
    
    all_ids = set()
    def get_id(root_id, pb, elem, all_ids, count=0):
        seed = get_seed(root_id, pb, elem, count=count)
        formatted_id = get_formatted_uuid(seed)
        if formatted_id not in all_ids:
            return formatted_id
        else:
            LOGGER.debug(f"Duplicate seed for {elem}:\n{seed}")
            return get_id(root_id, pb, elem, all_ids, count=count+1)

    body = root.findall(f".//{TEI_NS}body")[0]

    root_id = root.getroot().get(f"{XML_NS}id")
    for elem in body.iter():
        if "pb" in elem.tag.split("}")[-1]:
            pb = elem        
        elif elem.text is not None:
            if " ".join(elem.text.split()) != "":
                if not skip_existing or f"{XML_NS}id" not in elem.attrib:
                    text = " ".join(" ".join(elem.itertext()).split())
                    element_id = get_id(root_id, pb, elem, all_ids)
                    all_ids.add(element_id)
                    elem.attrib[f"{XML_NS}id"] = element_id

    return root

def detect_references(root):
    """
    Detect references to other laws in the text
    """
    body = root.findall(f".//{TEI_NS}body")[0]
    # (1934:544)
    expression = re.compile(r"(\((\d\d\d\d): ?(\d(\d)?(\d)?(\d)?)\))")
    # 1934 nr 544
    expression2 = re.compile(r"((\d\d\d\d) nr (\d(\d)?(\d)?(\d)?))")

    expression3 = re.compile(r"((\d\d\d\d) \(nr (\d(\d)?(\d)?(\d)?)\))")

    #expression3 = re.compile(r"lagen om")
    for elem in body.iter():
        if elem.text is not None:
            text_before = get_elem_text(elem, recursive=True)
            # Create aux variable so that multiple elements can be added
            current_elem = elem
            current_text = elem.text
            m1 = expression.findall(elem.text)
            m2 = expression2.findall(elem.text)
            m3 = expression3.findall(elem.text)

            for m in m1 + m2 + m3:
                if m is not None:
                    matched_text, matched_year, matched_number = m[:3]
                    LOGGER.debug(f"{matched_text}, {matched_year}, {matched_number}, CURR: {current_text}")
                    if matched_text in current_text:
                        # If elem has no children
                        split = current_text.split(matched_text)
                        text, current_text = split[0], matched_text.join(split[1:])
                        if len(split) >= 3:
                            LOGGER.warning(f"Multiple instances of '{matched_text}' found")
                        #text, current_text = current_text.split(matched_text)
                        ref = etree.Element("ref")
                        ref.attrib["n"] = f"{matched_year}:{matched_number}"
                        ref.text = matched_text

                        if elem == current_elem:
                            current_elem.text = text
                        else:
                            current_elem.tail = text

                        elem.append(ref)
                        current_elem = ref
                        ref.tail = current_text

            text_after = " ".join(elem.itertext())

    return root

def detect_new_law(elem_text, max_len=100):
    """
    Detect where laws start and end and put each law in a div element.

    Also add any metadata within the law, such as titles and dates in the metadata block.
    """
    expression = re.compile(r"(Svensk författningssamling|S*SAMLING)* N:?r (\d(\d)?(\d)?(\d)?)")
    result = expression.search(elem_text[:max_len])
    if result is not None:
        return result.group(0)

    expression = re.compile(r"N:?r (\d(\d)?(\d)?(\d)?)")
    result = expression.search(elem_text[:max_len])

    # Omit "Nr 123 och 124" which are often just margin notes
    banned = ["och", "-", "–"]
    for phrase in banned:
        if phrase in elem_text[:max_len]:
            return None

    anti_expression = re.compile(r"N:?r (\d(\d)?(\d)?(\d)?)( )?(-|–|—|och)( )?\d")
    anti_result = anti_expression.search(elem_text[:max_len])
    if anti_result is not None:
        return None

    anti_expression = re.compile(r"(\d(\d)?(\d)?(\d)?) * (\d(\d)?(\d)?(\d)?).? * N:?r")
    anti_result = anti_expression.search(elem_text[:max_len])
    if anti_result is not None:
        return None

    if result is not None:
        return result.group(0)
    else:
        # Enkammarsriksdagen prefers margin notes of style
        # SFS 1983:123
        expression = re.compile(r"^(Förordning |Lag )?(SFS \d\d\d\d: ?(\d(\d)?(\d)?(\d)?))")
        result = expression.search(elem_text[:max_len])
        if result is not None:
            return result.group(2)

        return None

def remove_law_annotations(root):
    """
    Remove existing law-level divs and the metadata associated with them
    """
    body = root.find(f".//{TEI_NS}body")

    assert body is not None, "Body not found"
    newDiv = etree.Element("div")
    for div in body:
        assert "div" in div.tag
        assert div.get("type", "lag") == "lag"
        for subelem in div:
            newDiv.append(subelem)

        parent = div.getparent()
        parent.remove(div)
    body.append(newDiv)

    # Remove metadata
    for sourceDesc in root.findall(f".//{TEI_NS}sourceDesc"):
        listBibl = sourceDesc.find(f".//{TEI_NS}listBibl")
        if listBibl is not None:
            for subelem in listBibl:
                listBibl.remove(subelem)
        else:
            LOGGER.warning("sourceDesc does not contain a listBibl element")

    return root

def get_elem_text(elem, recursive=False):
    if recursive:
        return " ".join(" ".join(elem.itertext()).split())

    # No children
    if len(elem) == 0:
        if not elem.text is None:
            return " ".join(" ".join(elem.itertext()).split())
    else:
        has_content = elem.text is not None and len(elem.text.strip()) >= 1
        for se in elem:
            se_has_content = se.tail is not None
            se_has_content = se_has_content and len(se.tail.strip()) >= 1
            has_content = has_content or se_has_content

        if has_content:
            return " ".join(" ".join(elem.itertext()).split())

def is_already_moved_recursive(parent, subelem):
    if subelem.getparent() == parent:
        return True
    elif subelem.getparent() is None:
        return False
    else:
        return is_already_moved_recursive(parent, subelem.getparent())


def compare_filepath(self, other):
    m0, m1 = infer_metadata(self), infer_metadata(other)
    if m1 is None or m0 is None:
        LOGGER.error(f"Could not compare {self} and {other} due to failed metadata parsing")
        raise ValueError

    if m0["year"] < m1["year"]:
        return m0["year"] < m1["year"]
    if m0.get("volume", 1) < m1.get("volume", 1):
        return m0.get("volume", 1) < m1.get("volume", 1)

    if m0.get("number", 1) < m1.get("number", 1):
        return m0.get("number", 1) < m1.get("number", 1)

    if m0.get("page", 0) < m1.get("page", 0):
        return m0.get("page", 1) < m1.get("page", 1)

    if m0.get("page_extra", 0) < m1.get("page_extra", 0):
        return m0.get("page_extra", 1) < m1.get("page_extra", 1)

    return False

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
        if tag in ["p", "pb", "note", "item", "list"] and current_div is None:
            prev = elem.getprevious()
            if prev is not None and "div" in prev.tag:
                LOGGER.error(f"TRAILING: {tag}")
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
