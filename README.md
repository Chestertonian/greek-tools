Grab bag of tools for studying Greek, specifically the New Testament.
Built with Python, using tools from [MorphGNT](http://morphgnt.org/), SBLGNT, and Dodson.

* rare_words.py: input a passage, and see a list of words with less than 30 occurrences in the Greek New Testament. It should give their definitions (in most cases), lexical forms , et cetera.
* make_glosses.py: creates a .tsv file of all the words that rare_words would by default not get, due to their not being included in Dodson/MorphGNT not matching Dodson.
* glosses.tsv: what make_glosses.py should generate, plus the one entry that it still misses.
* reader.py: create reader's edition pdf of a passage.

Glosses.tsv is under the CC BY-SA 3.0 license, since it uses MorphGNT. Everything else is MIT.

At some point in the future, I would like to add Septuagint support.

> Σπούδασον σεαυτὸν δόκιμον παραστῆσαι τῷ Θεῷ, ἐργάτην ἀνεπαίσχυντον, ὀρθοτομοῦντα τὸν λόγον τῆς ἀληθείας.
>
> 2 Timothy 2:15
