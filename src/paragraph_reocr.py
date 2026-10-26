"""
Prototype implementation of selective re-OCRing of paragraph signs
"""
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from PIL import Image, ImageOps
import subprocess
from trainerlog import get_logger
from alto import parse_file
import alto
ALTO_XML = "{http://www.loc.gov/standards/alto/ns-v3#}"
from lxml import etree

def process_result(r):
    r = r.replace("$", "§")
    numbers = [str(n) for n in range(0,10)]
    accepted = numbers + ["§"]
    r = "".join([letter for letter in r if letter in accepted])
    return r

def change_contrast(img, level):
    factor = (259 * (level + 255)) / (255 * (259 - level))
    def contrast(c):
        return 128 + factor * (c - 128)
    return img.point(contrast)

imgpath = 'img/Image_690.tif'
#imgpath = 'img/Image_077.tif'
imgpath = 'img/Image_075.tif'
#imgpath = 'im2.tif'

LOGGER = get_logger("ocr")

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

#command = ["tesseract", "-l", "swe", imgpath, "tmp", "alto"]
command = ["tesseract", imgpath, "tmp", "alto"]
command = ["tesseract", imgpath, "-l", "deu", "tmp", "alto"]
LOGGER.info("Run tesseract for the whole page...")
output = subprocess.run(command, capture_output=True)

remove_unsupported_alto("tmp.xml")
alto_document = parse_file("tmp.xml")

rects = []

text_lines = alto_document.extract_text_lines()
for tl in text_lines:
    
    text = " ".join(tl.extract_words())
    
    #print(text)
    if len(text) < 20:
        #print(tl)
        for string in tl.strings:
            if isinstance(string, alto.String):
                #print(string, type(string))
                hpos = string.hpos
                # more than 35% and less than 65%
                # TODO get image width
                if hpos > 700 and hpos < 1700:
                    print(string)
                    rects.append([hpos, string.vpos, string.width, string.height])

    #print()
im = Image.open(imgpath)

im2 = change_contrast(im, 100)
im2.save("im2.tif")

# Create figure and axes
fig, ax = plt.subplots()

# Display the image
ax.imshow(im)



for ix, r in enumerate(rects):
    for MARGIN in [50, 120, 200]:
        HALFMARGIN = MARGIN/2

        HPOS, VPOS, WIDTH, HEIGHT = r
        HPOS=int(HPOS) - HALFMARGIN
        VPOS=int(VPOS) - HALFMARGIN
        WIDTH=int(WIDTH) + MARGIN
        HEIGHT=int(HEIGHT) + MARGIN

        subimage = im.crop((HPOS, VPOS, HPOS + WIDTH, VPOS + HEIGHT))
        subimage_name = f"subimage-{ix}.png"

        subimage = change_contrast(subimage, 100)
        subimage = ImageOps.grayscale(subimage) 

        subimage.save(subimage_name)

        #command = ["tesseract", "-l", "swe", subimage_name, subimage_name.replace(".png", "")]
        #command = ["tesseract", "-l", "deu", subimage_name, subimage_name.replace(".png", "")]
        command = ["tesseract", subimage_name, subimage_name.replace(".png", "")]
        LOGGER.debug(f"Run tesseract for {subimage_name}...")
        output = subprocess.run(command, capture_output=True)

        with open(subimage_name.replace(".png", ".txt")) as f:
            result = f.read()
            for rl in result.split("\n"):
                if "§" in rl or "$" in rl:
                    print("Result:", process_result(rl))

for r in rects:
    HPOS, VPOS, WIDTH, HEIGHT = r
    HPOS=int(HPOS) - HALFMARGIN
    VPOS=int(VPOS) - HALFMARGIN
    WIDTH=int(WIDTH) + MARGIN
    HEIGHT=int(HEIGHT) + MARGIN

    # Create a Rectangle patch
    rect = patches.Rectangle((HPOS, VPOS), WIDTH, HEIGHT, linewidth=1, edgecolor='r', facecolor='none')

    # Add the patch to the Axes
    ax.add_patch(rect)

plt.show()