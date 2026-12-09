"""
Convert a TEI SFS document to a structured HTML webpage
"""
from lxml import etree
import argparse
from pyriksdagen.utils import XML_NS, TEI_NS
from trainerlog import get_logger
LOGGER = get_logger("sfs-to-html")
import re
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--input_file', type=str)
parser.add_argument("--sfs_folder",
                        type=str,
                        required=True)
args = parser.parse_args()

LOGGER.train(f"Args: {args}")
root = etree.parse(args.input_file)
body = root.findall(f".//{TEI_NS}body")[0]

#remove_tags = ["pb"]
remove_tags = []
for elem in body.iter():
	tag = elem.tag.split("}")[-1]
	if tag in remove_tags:
		parent = elem.getparent()
		parent.remove(elem)
	elif tag == "pb":
		elem.tag = "a"
		facs =  elem.attrib.get("facs", "")
		n =  elem.attrib.get("n", "")
		elem.text = f"[New page: {facs} ({n})]"
		elem.attrib["href"] = facs
	elif tag == "list":
		elem.tag = "ul"
	elif tag == "item":
		elem.tag = "li"
	elif tag == "ref":
		elem.tag = "a"
		elem.attrib["href"] = elem.attrib.get("n", "")
		elem.attrib["title"] = "Cross-reference to law: " + elem.attrib.get("n", "")

	elif tag in ["div", "p"]:
		if elem.attrib.get("type", "") in ["lag", "paragraf", "kapitel", "moment"]:
			elem.attrib["class"] = elem.attrib["type"]
			elem.attrib["title"] = elem.attrib["type"] + " " + elem.attrib.get("n", "???")
	if tag in ["note"]:
		if elem.attrib.get("type") == "title":
			elem.attrib["class"] = "title"
		elif elem.attrib.get("type") == "date":
			elem.attrib["class"] = "date"
		else:
			elem.attrib["class"] = (elem.attrib.get("class", "") + " note").strip()
			elem.attrib["title"] = "Margin note"

with (Path(args.sfs_folder) /"templates/template.html").open() as f:
	template = f.read()


metadata = {}

for div in root.findall(f".//{TEI_NS}div"):
	if div.get("type") == "lag":
		law_id = div.get(f"{XML_NS}id")
		law_n = div.get(f"n")
		law_dict = {}
		law_dict["number"] = law_n
		metadata[law_id] = law_dict

toc_ul = etree.Element("ul")
sourceDesc = root.findall(f".//{TEI_NS}sourceDesc")[0]

number_exp = re.compile(r"Nr [0-9]{1,4}.? ?")
for bibl in sourceDesc.findall(f".//{TEI_NS}bibl"):
	bibl_str = etree.tostring(bibl, pretty_print=True, encoding="UTF-8").decode()

	ref_id = bibl.findall(f".//{TEI_NS}ptr")[0].get("target", "")
	law_id = ref_id.replace("#", "")
	law_dict = metadata.get(law_id, {})

	title = bibl.findall(f".//{TEI_NS}title")[0].text
	title = " ".join(title.split())
	title = number_exp.sub("", title)

	li = etree.SubElement(toc_ul, "li")
	a = etree.SubElement(li, "a")
	a.text = law_dict.get("number", "") + ": " + title
	a.attrib["href"] = ref_id

	law_dict["title"] = title

	date_elem = bibl.find(f".//{TEI_NS}date")
	if date_elem is not None:
		law_dict["date"] = date_elem.get("when")

	metadata[law_id] = law_dict

# Add HTML id elements to the laws that the TOC refers to
for div in root.findall(f".//{TEI_NS}div"):
	if div.get("type") == "lag":
		law_id = div.get(f"{XML_NS}id")
		div.attrib["id"] = law_id
		if law_id in metadata:
			law_dict = metadata[div.attrib["id"]]
			if "subtype" in div.attrib:
				law_dict["subtype"] = div.get("subtype")
			
			table = etree.Element("table")
			table.attrib["class"] = "metadataTable"
			for key, value in law_dict.items():
				row = etree.SubElement(table, "tr")
				cell1 = etree.SubElement(row, "td")
				cell2 = etree.SubElement(row, "td")

				cell1.text = f"{key}: "
				cell2.text = f"{value}"

			div.insert(0,table)

		else:
			LOGGER.debug(f"No metadata found for: {law_id}")


title = etree.Element("h1")
title.text = root.getroot().get(f"{XML_NS}id")
body.insert(0, title)

toc_title = etree.Element("h1")
toc_title.text = "Table of Contents"
body.insert(0, toc_ul)
body.insert(0, toc_title)

body_str = etree.tostring(body, pretty_print=True, encoding="UTF-8").decode()
html_str = template.replace("BODY_GOES_HERE", body_str)
html_str = html_str.replace("TITLE_GOES_HERE", args.input_file.replace(".xml", ""))

with open(args.input_file.replace(".xml", ".html"), "w") as f:
	f.write(html_str)

