from lxml import etree
import argparse
from pyriksdagen.utils import XML_NS, TEI_NS
import polars as pl
import tqdm

parser = argparse.ArgumentParser()

parser.add_argument('--input_file', type=str)

args = parser.parse_args()
# looks like boilerplate :-)
print(args)
root = etree.parse(args.input_file)
print(root)

body = root.findall(f".//{TEI_NS}body")[0]
rows = []
for elem in tqdm.tqdm(body.iter()):
    if elem.text is not None:
        t = " ".join(elem.itertext())
        t = " ".join(t.split())
        row = {}
        row["text"] = t
        row["tag"] = elem.tag
        row["file"] = args.input_file
        row["margin_note"] = True
        rows.append(row)

df = pl.DataFrame(rows)
print(df)

df = df.sample(len(df), shuffle=True)
print(df)
df.write_csv(args.input_file + ".csv")
