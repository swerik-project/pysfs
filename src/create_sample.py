"""
Create a simple random sample of pages
"""

from trainerlog import get_logger
LOGGER = get_logger("create-sample")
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

def main(args):
    outdict = []
    for file in tqdm.tqdm(sorted(list(args.input_files))):
        for sample_ix in range(args.n):
            LOGGER.debug(f"Sample from {file}")
            root = etree.parse(file)

            pbs = list(root.findall(f".//{TEI_NS}pb"))
            assert len(pbs) >= 2, f"Too few page break elements: {len(pbs)}"
            pb = random.choice(pbs)

            body = root.find(f".//{TEI_NS}body")
            active = False
            text = [""]
            for elem in body.iter():
                tag = elem.tag.split("}")[-1]
                if elem == pb:
                    active = True
                elif tag == "pb":
                    active = False
                elif active:
                    if tag != "ref":
                        text += [""]
                    if elem.text is not None:
                        text[-1] += " " + elem.text 

            outtext = []
            for ix, tl in enumerate(text):
                t = " ".join(tl.split())
                if t != "":
                    outtext.append(t)

            dict_file = {}
            dict_file["text"] = "\n\n".join(outtext)
            if dict_file["text"] == "":
                dict_file["text"] = None
            dict_file["page"] = pb.attrib["n"]
            dict_file["facs"] = pb.attrib["facs"]
            dict_file["volume"] = Path(file).stem
            dict_file["sample_ix"] = sample_ix
            outdict.append(dict_file)

    df = pl.DataFrame(outdict)
    df = df.with_columns(pl.col("text").fill_null("EMPTY OCR RESULT"))
    return df

def save_df(df, format="ndjson"):
    formats = {"ndjson": df.write_ndjson, "csv": df.write_csv, "json": df.write_json}
    assert format in formats, f"Unsupported format provided: {format}"
    func = formats[format]
    func(f"sample.{format}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_files",
                        type=str,
                        nargs="+",
                        required=True)
    parser.add_argument("--n",
                        help="Number of pages sampled per year",
                        type=int,
                        default=2)
    parser.add_argument("--format",
                        type=str,
                        default="ndjson")
    parser.add_argument("--drop_columns",
                        type=str,
                        nargs="+",
                        default=[])
    args = parser.parse_args()
    LOGGER.train(f"Args: {args}")
    sample = main(args)
    for col in args.drop_columns:
        sample = sample.drop(col)
    print(sample)

    save_df(sample, format=args.format)
