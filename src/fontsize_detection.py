"""
Prototype implementation of font size detection from tessarect ALTO output
"""
from trainerlog import get_logger
LOGGER = get_logger("margin-annotator-tool")
LOGGER.info("Load packages.")

import polars as pl
import numpy as np
import alto
import argparse
from lxml import etree
import seaborn as sns

from pathlib import Path
import random
from matplotlib import pyplot as plt
import matplotlib.patches as patches

ALTO_XML = "{http://www.loc.gov/standards/alto/ns-v3#}"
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
remove_unsupported_alto(file)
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
#random.shuffle(text_blocks)

#full_len = len("".join(alto_file.extract_words()))
#print("FULLLEN", full_len)
features = {}

all_heights = []


for tb in text_blocks:
    for text_line in tb.text_lines:
        for s in text_line.strings:
            try:
                if len(s.content) >= 3:#is_word:
                    all_heights.append(s.height / PAGE_HEIGHT * 1000)

            except Exception as e:
                #LOGGER.warning(f"{e}")
                pass

mean_word_height = np.mean(all_heights)
median_word_height  = np.median(all_heights)

LOGGER.info(f"Word height mean: {mean_word_height}, median: {median_word_height}")

for tb in text_blocks:

    w_per_chars = []
    heights = []
    #print(tb.extract_words(), tb.hpos, tb.vpos)
    features["hpos"] = tb.hpos / PAGE_WIDTH + tb.width /(2 * PAGE_WIDTH)
    features["vpos"] = tb.vpos / PAGE_HEIGHT + tb.height / (2 * PAGE_HEIGHT)

    features["width"] = tb.width / PAGE_WIDTH
    features["height"] = tb.width / PAGE_HEIGHT

    for text_line in tb.text_lines:
        for s in text_line.strings:
            try:
                content = s.content
                is_word = True
                #for ch in content:
                #    if not ch.isalpha():
                #        is_word = False

                if len(content) >= 3:#is_word:
                    w_per_chars.append(s.width / len(content))
                    heights.append(s.height)
            except Exception as e:
                #LOGGER.warning(f"{e}")
                pass

    color = "r"
    if len(w_per_chars) >= 1:
        median_w_per_chars = np.mean(w_per_chars) / PAGE_WIDTH * 1000
        median_height = np.mean(heights) / PAGE_HEIGHT * 1000
        LOGGER.info(f"w per ch {median_w_per_chars}")
        LOGGER.info(f"height {median_height}")
        #if median_w_per_chars >= 11.7:
        #    color = "b"
        if median_height >= median_word_height * 1.23:
            color = "b"
        #elif median_w_per_chars >= 11.0:
        #    color = "g"
    rect = patches.Rectangle((tb.hpos, tb.vpos), tb.width, tb.height, linewidth=2, edgecolor=color, facecolor='none')
    ax.add_patch(rect)

print(features)
plt.show()
plt.savefig("large-fonts.png")

#df = pl.DataFrame({"height": all_heights})
#print(df)
#sns.kdeplot(df, x="height")
#plt.show()
