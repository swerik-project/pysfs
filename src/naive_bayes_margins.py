"""
Use a naive Bayes classifier to detect margin notes
"""
import polars as pl
import numpy as np

from lxml import etree
import argparse
from trainerlog import get_logger

LOGGER = get_logger("naive-bayes")

TEI_NS = "{http://www.tei-c.org/ns/1.0}"
parser = argparse.ArgumentParser()

parser.add_argument('--input_file', type=str)

args = parser.parse_args()
# looks like boilerplate :-)
print(args)
root = etree.parse(args.input_file)
print(root)
df = pl.read_csv("src/trainingdata/naive_bayes_margin_notes.tsv", separator="\t")
onedict = {}
zerodict = {}

for t, l in df.iter_rows():
    for ch in t:
        if l == "margin":
            onedict[ch] = onedict.get(ch,0) + 1
        else:
            zerodict[ch] = zerodict.get(ch, 0) + 1

# smoothing
allchars = set(onedict).union(set(zerodict))
for ch in allchars:
    onedict[ch] = onedict.get(ch,0) + 1
    zerodict[ch] = zerodict.get(ch,0) + 1

onedict_s = sum(onedict.values())
zerodict_s = sum(zerodict.values())


print("sums", onedict_s, zerodict_s)
for ch in allchars:
    onedict[ch] = onedict[ch] / onedict_s
    zerodict[ch] = zerodict[ch] / zerodict_s


def classify(s):
    p1 = 0.0
    p0 = 0.0

    for ch in s:
        if ch in allchars:
            p1 += np.log(onedict[ch])
            p0 += np.log(zerodict[ch])

    if p1 > p0:
        return "margin", p1 -p0
    else:
        return "other", p1 -p0


def detect_law_margin_notes(root):
    body = root.findall(f".//{TEI_NS}body")[0]
    for elem in body.iter():
        if elem.text is not None and len(elem.text.strip()) > 1:
            elem_text = " ".join(elem.text.split())
            y_hat, delta = classify(elem_text)
            if y_hat == "margin":
                if len(elem.text.strip()) <= 5 and "§" in elem_text:
                    y_hat = "other"
            
            first_child = elem.getparent().index(elem) == 0
            not_a_link = "ref" not in elem.tag
            if abs(delta) >= 3.0 and y_hat == "margin" and not first_child and not_a_link:
                elem.tag = "note"
                LOGGER.info(f"Text: {elem_text}, class: {y_hat}, first_child: {first_child}")

    return root

root = detect_law_margin_notes(root)
root_str = etree.tostring(root, pretty_print=True, encoding="UTF-8").decode()
with open(args.input_file, "w") as f:
    f.write(root_str)
