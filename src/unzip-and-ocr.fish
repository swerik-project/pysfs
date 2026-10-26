cd /mnt/basement/sfs
ls
set -x TESSDATA_PREFIX .
set lines (zip -sf SFS\ Digitisering.zip)

echo $lines[9]

for l in $lines 
    #echo $l
    set filename (string split "/" $l)[-1]
    if string match -q  -- "*.tif" $filename
        echo tif file $l
        set corpus_year (string split "/" $l)[-2]
        set corpus_year (string replace " " "-" $corpus_year)
        echo Corpus year $corpus_year
        unzip -j SFS\ Digitisering.zip (string trim $l)

        set new_filename $corpus_year$filename
        set new_filename (string replace "Image" "" $new_filename)
        set new_filename (string replace "_" "-" $new_filename)

        mv $filename $new_filename
        set stem (string replace ".tif" "" $new_filename)
        ls
        echo tesseract -l swe $new_filename $stem alto
        tesseract -l swe $new_filename $stem -c tessedit_create_alto=1
        rm $new_filename
    else
        echo not a tif file $l
    end
end