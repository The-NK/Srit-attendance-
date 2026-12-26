"""Native vector artwork in points, with one coordinate system per figure."""
from math import sin,cos,radians,pi,tan,isfinite
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
N='#152F49'; T='#006C70'; O='#BC5123'; L='#C9D9DE'; S='#466074'; F='#F3F7F8'
MODERN=(N,T,O,L,S,F)
def graphic(c,key,x,y,w,h,items=None,classic=False):
    if classic:
        N,T,O,L,S,F='#28201F','#285346','#922B26','#D8D0C2','#524A41','#FAF8F3'
        CARD='#FFFFFF'
    else:
        N,T,O,L,S,F=MODERN
        CARD='#FFFFFF'
    c.saveState()
    c.translate(x,y)
    c.scale(w/460,h/176)
    def line(a,b,u,v,col=N,sz=1):
        c.setStrokeColor(HexColor(col));c.setLineWidth(sz);c.line(a,b,u,v)
    def box(x,y,w,h,col,stroke=None,sw=.8,r=0):
        c.setFillColor(HexColor(col))
        if stroke:
            c.setStrokeColor(HexColor(stroke));c.setLineWidth(sw)
        if r:
            c.roundRect(x,y,w,h,r,stroke=1 if stroke else 0,fill=1)
        else:
            c.rect(x,y,w,h,stroke=1 if stroke else 0,fill=1)
    def txt(x,y,s,size=10,col=N,font='Sans',align='center'):
        c.setFont(font,max(10,size));c.setFillColor(HexColor(col));getattr(c,{'center':'drawCentredString','left':'drawString','right':'drawRightString'}[align])(x,y,s)
    def dot(x,y,col=T,r=3):
        c.setFillColor(HexColor(col));c.circle(x,y,r,stroke=0,fill=1)
    def arc(x,y,r,a,b,col=O):
        c.setLineWidth(1.3);c.setStrokeColor(HexColor(col));c.arc(x-r,y-r,x+r,y+r,a,b)
    def path(coords,col=T,weight=2):
        p=c.beginPath();p.moveTo(*coords[0])
        for pos in coords[1:]:p.lineTo(*pos)
        c.setLineWidth(weight);c.setStrokeColor(HexColor(col));c.drawPath(p)
    def wrap(value,font,size,width,max_lines):
        value=str(value).strip()
        glyphs=pdfmetrics.getFont(font).face.charToGlyph
        if any(not ch.isspace() and not glyphs.get(ord(ch)) for ch in value):raise ValueError('Unsupported character in diagram label.')
        lines=simpleSplit(value,font,size,width)
        if not lines or len(lines)>max_lines or any(c.stringWidth(z,font,size)>width+.1 for z in lines):
            raise ValueError('Diagram label cannot fit at readable size: '+value[:80]+'. Rewrite the complete label.')
        return lines
    box(0,0,460,176,F)
    if key in ['tower','triangle']:
        a,b=58,35
        dx=200;dy=dx*tan(pi/6);u,v=a+dx,b+dy
        if key=='tower':
            box(u,b-9,24,dy+9,'#DFE6DD' if classic else '#D2E2E6')
            for i in range(8):
                line(u+6,b+i*14,u+18,b+i*14,T,2.8)
            line(u-4,v,u+28,v,N,2.6);line(25,b-9,310,b-9,L,2)
            line(a,b,a-6,b-9,N);line(a,b,a+6,b-9,N)
            txt(u+39,88,'Vertical rise',10,T,'SansB','left');txt(u+39,72,'28.87 m',14,T,'SerB','left')
            txt(a+68,103,'Line of sight',10,O,'SansB')
            txt(a+dx/2,13,'Horizontal distance: 50.00 m',10,N,'SansB')
            txt(22,b+10,'Observer',9,N,'Sans','left')
            line(u+34,38,u+34,v-2,T,.6)
        else:
            txt(a+dx/2,13,'Adjacent side',11,N,'SansB')
            txt(u+12,87,'Opposite side',11,T,'SansB','left')
            txt(a+64,101,'Hypotenuse',11,O,'SansB')
        line(a,b,u,b,N,1.8);line(u,b,u,v,T,2.3);line(a,b,u,v,O,2)
        path([(u-11,b),(u-11,b+11),(u,b+11)],N,1)
        arc(a,b,37,0,30);txt(a+53,b+9,'30°',11,O,'SansB')
        dot(a,b,N);dot(u,v,O)
    elif key=='circle':
        x,y,r=130,87,65
        line(x-r-16,y,x+r+18,y,L);line(x,y-r-9,x,y+r+10,L)
        arc(x,y,r,0,360,N);u=x+r*cos(pi/3);v=y+r*sin(pi/3)
        line(x,y,u,v,O,2);line(x,y,u,y,T,2);line(u,y,u,v,T,1.6);arc(x,y,17,0,60)
        dot(u,v,O);txt(u+10,v+6,'P',10,O,'SansB','left')
        txt(x-7,y-13,'O');txt(x+85,y-10,'x');txt(x-8,y+71,'y')
        txt(140,123,'1',11,O,'SansB');txt(180,110,'sin',9,T,'SansB');txt(148,75,'cos',9,T,'SansB')
        line(242,23,242,153,L)
        for yy,s,f,col in [(135,'POINT P AT 60°',10,T),(105,'x = cos 60° = 0.500',14,N),(78,'y = sin 60° = 0.866',14,N),(40,'Radius = 1 unit',10,S)]:
            txt(270,yy,s,f,col,'SerB' if f>10 else 'SansB','left')
    elif key in ['wave','phase']:
        a,b=43,82
        for n in range(5):
            x=a+95*n;line(x,30,x,134,L,.65);txt(x,14,str(90*n)+'°',9,S)
        for j in [-1,0,1]:
            y=b+50*j;line(a,y,423,y,S if not j else L,.8);txt(29,y-3,str(j),9,S)
        for ph,col in ([(0,T),(90,O)] if key=='wave' else [(0,T),(45,O)]):
            path([(a+i*380/360,b+50*sin(radians(i+ph))) for i in range(361)],col,2)
        for x,cap,col in [(58,'Sine',T),(236,'Cosine' if key=='wave' else 'Sine shifted by 45°',O)]:
            line(x,155,x+22,155,col,2.5);txt(x+30,151,cap,10,col,'SansB','left')
    elif key=='sensitivity':
        # A zoomed continuous response plot, not bars misleadingly starting at 27 m.
        x0,x1=68,432; y0,y1=34,130; low,high=27,31
        def gx(deg):return x0+(deg-29)/2*(x1-x0)
        def gy(rise):return y0+(rise-low)/(high-low)*(y1-y0)
        txt(68,157,'Vertical rise (m) vs elevation angle',11,N,'SansB','left')
        txt(68,143,'50 m baseline | expanded y-axis (27–31 m)',10,S,'Sans','left')
        for v in range(low,high+1):
            line(x0,gy(v),x1,gy(v),L,.7);txt(x0-8,gy(v)-3,str(v),10,S,'Sans','right')
        line(x0,y0,x0,y1,S,1);line(x0,y0,x1,y0,S,1)
        pts=[(gx(29+j*.5),gy(50*tan(radians(29+j*.5)))) for j in range(5)]
        path(pts,T,2)
        for i,(x,y) in enumerate(pts):
            ang=29+i*.5;rise=50*tan(radians(ang))
            dot(x,y,O if i==2 else T,3.2)
            txt(x+(13 if i==0 else 0),y+9,f'{rise:.2f}',10,N,'SansB')
            txt(x,18,f'{ang:g}°',10,S)
        txt(250,5,'Elevation angle',10,S)
    elif key=='survey_method':
        cards=[('1. Measure baseline','Use horizontal distance,','not distance along slope.'),
               ('2. Record the datum','Measure instrument height;','level the sighting device.'),
               ('3. Calculate rise','Evaluate d × tan θ;','retain unrounded values.'),
               ('4. Verify and report','Add e, repeat from a new','station, report uncertainty.')]
        for i,(title,l1,l2) in enumerate(cards):
            x=16+(i%2)*226;y=94-(i//2)*80
            box(x,y,202,68,CARD,L,.8,r=5)
            box(x,y+49,202,19,T)
            txt(x+101,y+55,title,10,'#FFFFFF','SansB')
            txt(x+101,y+31,l1,10,N);txt(x+101,y+17,l2,10,N)
        # Simple numbered boxes are read in row-major order; no misleading process links.
    elif key=='survey_tower':
        # Diagram: correct 30° triangle with separately labelled instrument offset.
        a=62;b=39;dx=200;dy=dx*tan(pi/6);u=a+dx;v=b+dy;ground=20
        line(18,ground,436,ground,S,1.0)
        box(u-3,ground,20,v-ground,'#D2E2E6',L,.6)
        line(u-8,v,u+22,v,N,2)
        # Telescope and tripod; offset enlarged slightly for legibility
        line(a,ground,a,b,N,1.5);line(a-9,ground,a,b,N,.9);line(a+9,ground,a,b,N,.9)
        dot(a,b,O,2.8)
        line(a,b,u,b,T,1.2);line(a,b,u,v,O,2.0);line(u,b,u,v,T,1.8)
        path([(u-9,b),(u-9,b+9),(u,b+9)],N,.8)
        arc(a,b,28,0,30);txt(a+40,b+5,'30°',10,O,'SansB')
        txt(a+90,b+75,'Sight line',10,O,'SansB')
        txt(a+dx/2,b-13,'50.00 m horizontal',10,N,'SansB')
        txt(a-12,ground+10,'1.50 m',10,N,'SansB','right')
        line(a-8,ground+2,a-8,b-1,S,.7)
        line(u+31,b,u+31,v,T,1.1);line(u+27,b,u+36,b,T);line(u+27,v,u+36,v,T)
        txt(u+40,b+78,'Rise',10,T,'SansB','left');txt(u+40,b+64,'28.87 m',11,T,'SansB','left')
        line(u+116,ground,u+116,v,N,.9);line(u+111,ground,u+121,ground,N);line(u+111,v,u+121,v,N)
        txt(u+104,b+33,'Total',10,N,'SansB','right');txt(u+104,b+19,'30.37 m',10,N,'SansB','right')
        txt(32,6,'Common ground datum | instrument offset schematic',10,S,'Sans','left')
    elif key=='period':
        for n in range(5):
            x=39+95*n;line(x,31,x,132,L,.65);txt(x,14,str(n*5)+' ms',9,S)
        line(39,81,419,81,S,.7)
        for i in (-1,1):txt(32,77+50*i,str(i*10),9,S,'Sans','right')
        path([(39+i*380/360,81+50*sin(radians(i))) for i in range(361)],T,2)
        for i in range(5):
            x=39+95*i;y=81+50*sin(i*pi/2);dot(x,y,O,3.5)
        txt(39,151,'Voltage (V)',10,N,'SansB','left');txt(419,151,'50 Hz / 20 ms per cycle',10,T,'SansB','right')
    elif key=='flow':
        assert 3<=len(items)<=5
        width=436/len(items)
        for i,s in enumerate(items):
            mid=12+width*(i+.5)
            if i<len(items)-1:
                x2=mid+width-20
                line(mid+19,117,x2,117,L,1.6);path([(x2-6,121),(x2,117),(x2-6,113)],T,1.5)
            dot(mid,117,T if i else N,16);txt(mid,113,str(i+1),11,'#ffffff','SansB')
            words=wrap(s,'SansB',10.5,width-9,4)
            if len(words)>4 or any(c.stringWidth(z,'SansB',10.5)>width-4 for z in words):raise ValueError('Shorten the diagram labels and retry.')
            for j,z in enumerate(words):txt(mid,79-14*j,z,10.5,N,'SansB')
    elif key=='er':
        entities=items['entities'];links=items['relationships']
        for j,z in enumerate(wrap(items['title'],'SansB',10,420,2)):txt(20,168-j*11,z,10,N,'SansB','left')
        # 2×2 grid with clear connector lanes between cards.
        coords=[(20,86),(274,86),(20,8),(274,8)]
        bw,bh=166,57
        for i,entity in enumerate(entities):
            px,py=coords[i];box(px,py,bw,bh,CARD,L,.9,r=4)
            box(px,py+bh-17,bw,17,T)
            names=wrap(entity['name'],'SansB',10,bw-12,1)
            txt(px+bw/2,py+bh-12,names[0],10,'#FFFFFF','SansB')
            for j,z in enumerate(wrap(entity['keys'],'Sans',10,bw-12,3)):txt(px+bw/2,py+29-11*j,z,10,N,'Sans')
        for edge in links:
            a,b=edge['from'],edge['to'];ax,ay=coords[a];bx,by=coords[b]
            card=edge['cardinality']
            if ax>bx or ay<by:
                card=':'.join(reversed(card.split(':')))
            if ay==by:
                u=ax+bw if ax<bx else ax;v=bx if ax<bx else bx+bw;y=ay+bh/2
                line(u,y,v,y,S,1.3);txt((u+v)/2,y+5,card,10,T,'SansB')
            else:
                if ax!=bx:raise ValueError('ER relationship requires adjacent aligned entities.')
                u=ay+bh if ay<by else ay;v=by if ay<by else by+bh;x=ax+bw/2
                line(x,u,x,v,S,1.3);txt(x+23,(u+v)/2-3,card,10,T,'SansB')
    elif key=='architecture':
        if isinstance(items,dict):
            blocks=items.get('blocks',[])
            header=items.get('title','System Architecture')
            fb=items.get('feedback','Feedback and validation')
        else:
            blocks=[(item,'') for item in (items or [])]
            header='System Architecture'; fb='Feedback and validation'
        if not 3<=len(blocks)<=4:raise ValueError('Architecture requires three or four complete nodes.')
        for j,z in enumerate(wrap(header,'SansB',10,420,2)):txt(20,165-j*11,z,10,N,'SansB','left')
        line(20,142,440,142,L,.8)
        n=len(blocks); gap=14; bw=(420-gap*(n-1))/n
        for i,entry in enumerate(blocks):
            title_s,sub_s=entry if isinstance(entry,(list,tuple)) and len(entry)>=2 else (str(entry),'')
            bx=20+i*(bw+gap); by=46; bh=90
            accent=O if i==n-1 else (N if i==0 else T)
            box(bx,by,bw,bh,CARD,L,.9,r=5)
            box(bx,by+bh-18,bw,18,accent)
            txt(bx+bw/2,by+bh-13,f'STAGE {i+1}',10,'#FFFFFF','SansB')
            ls=wrap(title_s,'SansB',10,bw-10,3)
            for j,z in enumerate(ls):txt(bx+bw/2,by+57-j*11,z,10,N,'SansB')
            if sub_s:
                sl=wrap(sub_s,'Sans',10,bw-10,3)
                if len(ls)+len(sl)>5:raise ValueError('Architecture node needs shorter complete title/detail.')
                for j,z in enumerate(sl):txt(bx+bw/2,by+57-len(ls)*11-4-j*11,z,10,S,'Sans')
            if i<n-1:
                ax1=bx+bw+2; ax2=bx+bw+gap-2; ay=by+bh/2-5
                line(ax1,ay,ax2,ay,T,1.6)
                path([(ax2-4.5,ay+3.2),(ax2,ay),(ax2-4.5,ay-3.2)],T,1.4)
        rx1=20+bw/2; rx2=20+(n-1)*(bw+gap)+bw/2
        path([(rx2,46),(rx2,32),(rx1,32),(rx1,43)],S,1.2)
        path([(rx1-3.5,39),(rx1,44),(rx1+3.5,39)],S,1.2)
        for j,z in enumerate(wrap(fb,'SansB',10,420,2)):txt(230,19-j*11,z,10,T,'SansB')
    elif key=='bar':
        title_s=items.get('title','Performance Comparison') if isinstance(items,dict) else 'Performance Comparison'
        bars=items.get('bars',[]) if isinstance(items,dict) else []
        hi=items.get('highlight',len(bars)//2) if isinstance(items,dict) else 0
        if not 3<=len(bars)<=6:raise ValueError('Use three to six complete chart labels.')
        vals=[float(v) for _,v in bars]
        if any(not isfinite(v) for v in vals):raise ValueError('Invalid non-finite chart value.')
        lo=min(0,min(vals));upper=max(0,max(vals))
        extent=upper-lo
        if not isfinite(extent) or extent<=0:raise ValueError('Chart needs a finite, nonzero range.')
        # Leave room outside both ends for the exact printed measurements.
        lo-=extent*.22 if lo<0 else 0
        span=(upper-lo)*1.25
        if not isfinite(span):raise ValueError('Rescale the chart using a common unit.')
        for j,z in enumerate(wrap(title_s,'SansB',10,420,2)):txt(20,165-j*11,z,10,N,'SansB','left')
        n=len(bars);slot=374/n;bw=min(42,slot*.52);bottom=45;top=138
        def yval(v):return bottom+(v-lo)/span*(top-bottom)
        zero=yval(0)
        for step_i in range(5):
            gv=lo+span*step_i/4;gy=yval(gv)
            tick=f'{gv:.4g}'
            if c.stringWidth(tick,'Sans',10)>47:raise ValueError('Choose a shorter common scale for the chart axis.')
            line(55,gy,438,gy,L,.7); txt(49,gy-3,tick,10,S,'Sans','right')
        line(55,zero,438,zero,S,1.1)
        for i,(blabel,bval) in enumerate(bars):
            fv=float(bval);cx=61+slot*(i+.5);yy=yval(fv)
            box(cx-bw/2,min(yy,zero),bw,max(.3,abs(yy-zero)),O if i==hi else T)
            label=str(fv).removesuffix('.0')
            if c.stringWidth(label,'SansB',10)>slot-4:raise ValueError('Use a common scale that fits the complete chart values.')
            ly=yy+5 if fv>=0 else yy-12
            txt(cx,max(bottom+1,min(top+3,ly)),label,10,N,'SansB')
            for j,z in enumerate(wrap(blabel,'Sans',10,slot-4,3)):txt(cx,31-j*11,z,10,S,'Sans')
    elif key=='compare':
        lt=items.get('leftTitle','Approach A');rt=items.get('rightTitle','Approach B')
        lp=items.get('leftPoints',[]);rp=items.get('rightPoints',[])
        if len(lp)>4 or len(rp)>4:raise ValueError('Comparison needs at most four complete points on each side.')
        for px,pt,pts,col in [(18,lt,lp,T),(242,rt,rp,O)]:
            box(px,8,200,160,CARD,L,.9,r=6);box(px,135,200,33,col)
            for j,z in enumerate(wrap(pt,'SansB',10,186,2)):txt(px+100,154-j*11,z,10,'#FFFFFF','SansB')
            yy=121
            for pt_s in pts:
                dot(px+12,yy+3,col,2.6)
                ls=wrap(pt_s,'Sans',10,172,2)
                for j,z in enumerate(ls):txt(px+21,yy-j*11,z,10,N,'Sans','left')
                yy-=27.5
        box(219,78,22,18,F);txt(230,84,'vs',10,S,'SerB')
    else:raise ValueError('Unknown figure')
    c.restoreState()
