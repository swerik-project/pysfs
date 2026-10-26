set original_dir (pwd)

set xml_folder /mnt/meni-thing/sfs-ocr-not-preprocessed/altofiles
set image_folder /mnt/meni-thing/sfs-images

mkdir -p $xml_folder

set -x TESSDATA_PREFIX /mnt/basement/sfs/
cd $image_folder

for f in data/1999 data/2*
    echo $f
    echo Number of JPG files: (ls $f/**.jpg | wc -l)

    for file in $f/**.jpg
        echo tif file $file

        echo Currently (ls $xml_folder/**.xml | wc -l) XML files produced...
        set corpus_year (string split "/" $file)[-2]
        set corpus_year (string replace " " "-" $corpus_year)
        echo Corpus year $corpus_year

        set filename (string split "/" $file)[-1]

        if string match -q  -- "SFS*.jpg" $filename
            echo Filename already follows format $filename
        else
            set new_filename (string replace "Image" "" $filename)
            set new_filename (string replace "_" "-" $new_filename)
            set new_filename SFS-$corpus_year-$new_filename

            mv data/$corpus_year/$filename data/$corpus_year/$new_filename

            set filename $new_filename
        end

        set stem (string replace ".jpg" "" $filename)
        echo Tesseract $stem

        #echo tesseract -l swe $filename $stem alto
        tesseract -l swe data/$corpus_year/$filename $stem -c tessedit_create_alto=1
        mkdir $xml_folder/$corpus_year
        mv **.xml $xml_folder/$corpus_year
    end
end

cd $original_dir
