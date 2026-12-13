# Word count is wrong in the editor status bar

- An empty document shows "1 word".
- Text pasted with line breaks, tabs or double spaces gets the wrong count, e.g.
  `"a  b\nc\td"` reports 3 words instead of 4.

`average_word_length` seems fine.
