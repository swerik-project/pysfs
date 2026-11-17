for YEAR in (seq 2002 2025)
    echo Year $YEAR starting...
    set output_folder /mnt/meni-thing/sfs-images/$YEAR

    mkdir -p $output_folder

    function zero_pad_filename
        set f $argv[1]
        set n (string split '-' (string replace '.jpg' '' $f))[-1]

        # Do nothing if the scraped "pagenumber" is not numeric
        if not string match -qr '^[0-9]+$' -- $n
            echo $f
            return
        end

        set n_padded (string pad -c 0 -w 3 -- $n)
        echo (string replace -- "-$n.jpg" "-$n_padded.jpg" $f)
    end

    for file in pdfs/SFS-$YEAR*.pdf
        echo $file
        set stem (string split "/" $file)[-1]
        set stem (string replace ".pdf" "" $stem)
        echo $stem
        pdftoppm -jpeg -r 600 $file $output_folder/$stem

        for imgfile in $output_folder/$stem*.jpg
            set new_filename (zero_pad_filename $imgfile)
            mv $imgfile $new_filename
        end
        #exit
    end
end
