"""Contact sheet of body pages. usage: sheet.py pdf out.png [first] [count]"""
import sys, pymupdf
doc = pymupdf.open(sys.argv[1])
first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
count = min(int(sys.argv[4]) if len(sys.argv) > 4 else 6, len(doc) - first + 1)
cols = 3; rows = (count + 2) // 3
w, h = doc[0].rect.width, doc[0].rect.height
out = pymupdf.open(); page = out.new_page(width=w*cols, height=h*rows)
for i in range(count):
    r = pymupdf.Rect((i%cols)*w, (i//cols)*h, (i%cols+1)*w, (i//cols+1)*h)
    page.show_pdf_page(r, doc, first-1+i); page.draw_rect(r, color=(.6,.6,.6))
page.get_pixmap(dpi=60).save(sys.argv[2])