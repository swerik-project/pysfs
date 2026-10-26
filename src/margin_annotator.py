"""
Annotate data for margin note detection
"""
from trainerlog import get_logger
LOGGER = get_logger("margin-annotator-tool")
LOGGER.info("Load packages.")

import polars as pl
import numpy as np
import alto
import argparse

from pathlib import Path
import random
from matplotlib import pyplot as plt
import matplotlib.patches as patches

TEI_NS = "{http://www.tei-c.org/ns/1.0}"
parser = argparse.ArgumentParser()

parser.add_argument('--altofiles_path', type=str)
args = parser.parse_args()

alto_folder = Path(args.altofiles_path)
files = list(alto_folder.glob("*.xml"))
random.shuffle(files)

file = files[0]
print(file)
LOGGER.info(f"Read in file {file}")
alto_file = alto.parse_file(file)

page0 = alto_file.layout.pages[0]
PAGE_WIDTH, PAGE_HEIGHT = alto_file.layout.pages[0].width, alto_file.layout.pages[0].height
file_path = Path(alto_file.description.__dict__["file_name"])

if not file_path.exists():
    LOGGER.warning(f"File {file_path} not found")
    stem, suffix = file_path.stem, file_path.suffix
    for folder in Path(".").glob("*"):
        p = folder / f"{stem}{suffix}"
        if p.exists():
            LOGGER.info(f"Found! {p}")
            file_path = p


print(PAGE_WIDTH, PAGE_HEIGHT, file_path)
fig, ax = plt.subplots()

img = plt.imread(file_path)
imgplot = plt.imshow(img)
text_blocks = alto_file.extract_text_blocks()
random.shuffle(text_blocks)

#full_len = len("".join(alto_file.extract_words()))
#print("FULLLEN", full_len)
features = {}
for tb in text_blocks[:1]:
    print(tb.extract_words(), tb.hpos, tb.vpos)
    features["hpos"] = tb.hpos / PAGE_WIDTH + tb.width /(2 * PAGE_WIDTH)
    features["vpos"] = tb.vpos / PAGE_HEIGHT + tb.height / (2 * PAGE_HEIGHT)

    features["width"] = tb.width / PAGE_WIDTH
    features["height"] = tb.width / PAGE_HEIGHT
    
    text = "".join(tb.extract_words())
    alpha_percentage = 0.0
    for ch in text:
        if ch.isalpha():
            alpha_percentage += 1.0 / len(text)

    features["alpha_percentage"] = alpha_percentage
    features["len"] = float(np.log(len(text) / 10.0)) * 0.5

    rect = patches.Rectangle((tb.hpos, tb.vpos), tb.width, tb.height, linewidth=2, edgecolor='r', facecolor='none')
    ax.add_patch(rect)

    for tl in tb.text_lines:
        for wd in tl.strings:
            rect = patches.Rectangle((wd.hpos, wd.vpos), wd.width, 30, linewidth=1, edgecolor='b', facecolor='none')
            ax.add_patch(rect)

print(features)
plt.show()

training_data_path = Path("src/trainingdata/margins.csv")

response = input("Is this a margin? (m/o)")
if response.lower() not in ["o", "m", "margin", "other"]:
    LOGGER.error(f"Invalid response: {response}")

else:
    if response.lower() in ["m", "margin"]:
        response = "margin"
    else:
        response = "other"

    LOGGER.info(f"Classified as: {response}")

    features["y"] = response

    df = pl.DataFrame([features])
    print(df)

    if training_data_path.exists():
        df_old = pl.read_csv(training_data_path)

        df = pl.concat([df, df_old])
        print(df)

    df.write_csv(training_data_path)
