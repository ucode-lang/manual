# The ucode manual

The sources of *A comprehensive ucode programming manual* — a book about
[ucode](https://github.com/ucode-lang/ucode), the small ECMAScript-like
scripting language for Linux systems.

The rendered book is published at
**https://ucode-lang.github.io/manual** on every push to `main`.

## Layout

| Path            | What it is                                        |
|-----------------|---------------------------------------------------|
| `contents.md`   | The book outline: parts, chapters, appendices     |
| `chapters/`     | The chapters, one file each, in reading order     |
| `appendices/`   | The appendices                                    |
| `sources.json`  | The pinned revisions every quoted file is read at |
| `render/`       | The HTML/PDF renderer                             |

## Building the book

    python3 render/render.py            # writes dist/index.html and dist/ucode-manual.pdf
    python3 render/render.py --no-pdf   # HTML only

Dependencies: `pip install markdown-it-py pygments weasyprint` (weasyprint
needs the pango system libraries for the PDF; the HTML alone needs neither
weasyprint nor pango).

The output is a single self-contained page: every chapter on one HTML page,
syntax-highlighted code blocks with copy buttons, and `//!` authoring
directives stripped from the rendered examples.

## CI

`.github/workflows/render.yml` renders the book and publishes it to GitHub
Pages on every push to `main`. The toolchain is two pip packages plus
weasyprint's pango runtime libraries — a few tens of megabytes, no LaTeX.
