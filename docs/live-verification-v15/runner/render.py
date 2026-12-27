import sys, json
from pathlib import Path
import pymupdf
from PIL import Image, ImageDraw

root=Path(sys.argv[1]); case=sys.argv[2]
out=Path(r"C:\tmp\srit-v15\visual")/root.name/case
out.mkdir(parents=True,exist_ok=True)
for pdf in sorted((root/case/"reports").glob("*.pdf")):
 doc=pymupdf.open(pdf)
 style=pdf.stem[len(case)+1:]
 thumbs=[]
 for i,p in enumerate(doc):
  pix=p.get_pixmap(matrix=pymupdf.Matrix(1.25,1.25),alpha=False)
  path=out/f"{style}-{i+1:02d}.png"
  pix.save(path)
  im=Image.open(path).convert("RGB")
  im.thumbnail((420,594))
  canvas=Image.new("RGB",(430,620),"white")
  canvas.paste(im,(5,22))
  ImageDraw.Draw(canvas).text((5,4),f"{style} page {i+1}",fill="black")
  thumbs.append(canvas)
 for start in range(0,len(thumbs),6):
  group=thumbs[start:start+6]
  sheet=Image.new("RGB",(430*3,620*((len(group)+2)//3)),(210,210,210))
  for j,im in enumerate(group):
   sheet.paste(im,((j%3)*430,(j//3)*620))
  path=out/f"sheet-{style}-{start//6+1}.png"
  sheet.save(path)
  print(path)
