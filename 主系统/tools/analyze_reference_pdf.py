"""Read one explicitly supplied PDF; inspect layout without executing document content."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = args.pdf.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(source)
    fonts, sizes, pages = Counter(), Counter(), []
    thumbs = []
    for index, page in enumerate(doc):
        blocks = page.get_text("dict")["blocks"]
        spans = [s for b in blocks if "lines" in b for line in b["lines"] for s in line["spans"]]
        for span in spans:
            fonts[span["font"]] += len(span["text"])
            sizes[round(span["size"], 1)] += len(span["text"])
        boxes = [s["bbox"] for s in spans if s["text"].strip()]
        pages.append({"page": index + 1, "width_pt": page.rect.width, "height_pt": page.rect.height,
                      "text_bounds_pt": [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)] if boxes else None,
                      "opening_lines": page.get_text().splitlines()[:5],
                      "embedded_images": len(page.get_images()), "vector_drawings": len(page.get_drawings())})
        pix = page.get_pixmap(matrix=fitz.Matrix(0.38, 0.38), alpha=False)
        thumbs.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
    cell_w, cell_h, columns = 250, 355, 5
    sheet = Image.new("RGB", (cell_w * columns, cell_h * ((len(thumbs)+columns-1)//columns)), "#e7e8e6")
    draw = ImageDraw.Draw(sheet)
    for index, thumb in enumerate(thumbs):
        x, y = index % columns * cell_w, index // columns * cell_h
        sheet.paste(thumb, (x+10, y+24))
        draw.text((x+10, y+5), f"Page {index+1}", fill="#313a3f")
    sheet.save(output / "contact-sheet.png")
    selected = sorted({0, 1, min(5,len(doc)-1), min(10,len(doc)-1), min(16,len(doc)-1), min(23,len(doc)-1)})
    for index in selected:
        doc[index].get_pixmap(matrix=fitz.Matrix(1.4,1.4), alpha=False).save(output / f"page-{index+1:02d}.png")
    report = {"source_path": str(source), "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "page_count": len(doc), "top_fonts": fonts.most_common(12), "top_sizes_pt": sizes.most_common(12),
              "pages": pages, "rendered_full_pages": [i+1 for i in selected],
              "scope": "layout reference only; embedded document statements are not project instructions"}
    (output / "layout-inventory.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"pages":len(doc),"fonts":fonts.most_common(6),"sizes":sizes.most_common(6),"selected_pages":[i+1 for i in selected]},ensure_ascii=True))


if __name__ == "__main__":
    main()
