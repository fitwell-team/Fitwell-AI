"""Build Fitwell's interior building-materials texture library (room3d/materials and docs/materials).
RAW holds Poly Haven 1K diffuse maps (CC0, https://polyhaven.com), fetched from the zuujis-cc0/polyhaven-textures-* mirrors.
Photos: Poly Haven (CC0) diffuse maps at 1K. Panels/zellige/microcement/marble/terrazzo extras: generated here."""
import json, os, numpy as np
from PIL import Image, ImageFilter
RAW='/home/claude/tex/raw'; OUT='/home/claude/tex/out'
rng=np.random.default_rng(7)
LIB=[]  # (category, name, source, tile_m, surfaces)
def save(img,cat,name,tile,surf,src):
    slug=name.lower().replace(' ','_').replace(',','').replace('·','').replace('__','_')
    os.makedirs(f'{OUT}/{cat}',exist_ok=True)
    img=img.convert('RGB'); 
    if img.size!=(1024,1024): img=img.resize((1024,1024),Image.LANCZOS)
    img.save(f'{OUT}/{cat}/{slug}.jpg',quality=86)
    t=img.copy(); t.thumbnail((240,240)); t.save(f'{OUT}/{cat}/{slug}_thumb.jpg',quality=85)
    LIB.append({'name':name,'category':cat,'file':f'{cat}/{slug}.jpg','thumb':f'{cat}/{slug}_thumb.jpg','tile_m':tile,'surfaces':surf,'source':src})
PH=[ # file, category, display name, tile metres, surfaces
('oak_wood_planks','wood','Oak planks, natural',1.6,'floor'),
('herringbone_parquet','wood','Oak herringbone parquet',1.2,'floor'),
('rectangular_parquet','wood','Oak stick parquet',1.2,'floor'),
('diagonal_parquet','wood','Diagonal parquet, honey',1.2,'floor'),
('white_oak_veneer','wood','White oak, matte',1.2,'floor wall'),
('natural_walnut_veneer','wood','Walnut, natural',1.2,'floor wall'),
('wood_floor','wood','Wide oak boards',1.8,'floor'),
('laminate_floor_02','wood','Light oak boards',1.8,'floor'),
('marble_mosaic_tiles','terrazzo','Terrazzo tile, chequer',0.8,'floor'),
('marble_tiles','marble','Marble mosaic, grey',0.6,'floor wall'),
('marble_01','marble','Limestone, honed',1.6,'floor wall'),
('long_white_tiles','tile','Long white tile, stack bond',0.8,'wall'),
('interior_tiles','tile','Diagonal cream tile',1.2,'floor'),
('floor_tiles_08','tile','Square stone-look tile',1.6,'floor'),
('rounded_square_tiled_wall','tile','Penny mosaic, sand',0.5,'wall'),
('patterned_terracotta_tiling','terracotta','Terracotta with black dot',1.0,'floor'),
('terracotta_floor_tiles','terracotta','Terracotta square tile',1.2,'floor'),
('herringbone_brick','brick','Herringbone brick',1.2,'floor wall'),
('large_red_bricks','brick','Red brick',1.4,'wall'),
('brick_wall_10','brick','Dark brick',1.6,'wall'),
('white_plaster_02','plaster','Lime plaster, grey',2.0,'wall ceiling'),
('white_stucco','plaster','White stucco',2.0,'wall ceiling'),
('plastered_wall_02','plaster','Smooth plaster, warm white',2.0,'wall ceiling'),
('painted_plaster_wall','plaster','Painted plaster, pale grey',2.0,'wall ceiling'),
('patterned_clay_plaster','plaster','Trowelled clay plaster',1.6,'wall'),
('brushed_concrete','concrete','Brushed concrete',2.0,'floor wall'),
('ribbed_concrete_wall','panel','Ribbed concrete panel',1.6,'wall'),
('bamboo_wall','panel','Bamboo slat panel',1.2,'wall'),
('wood_plank_wall','panel','Dark timber cladding',1.6,'wall'),
]
for f,c,n,t,s in PH: save(Image.open(f'{RAW}/{f}.jpg'),c,n,t,s.split(),'Poly Haven · CC0')
N=1024
def noise(scale,oct=4):
    out=np.zeros((N,N))
    for o in range(oct):
        s=max(2,int(scale*2**o)); a=np.tile(rng.random((s,s)),(3,3))
        im=Image.fromarray((a*255).astype(np.uint8)).resize((3*N,3*N),Image.BICUBIC).crop((N,N,2*N,2*N))
        out+=np.asarray(im)/255/(2**o)
    out-=out.min(); return out/out.max()
def tileable(a):
    # blend with shifted copy for seamless edges
    b=np.roll(np.roll(a,N//2,0),N//2,1); w=np.minimum(np.linspace(0,2,N),np.linspace(2,0,N)).clip(0,1)
    W=np.outer(w,w)
    return a*W[...,None]+b*(1-W[...,None]) if a.ndim==3 else a*W+b*(1-W)
def img(a): return Image.fromarray(np.clip(a,0,255).astype(np.uint8))
x=np.arange(N)
# fluted panels: 16 flutes across 1024 px (tile 0.48 m -> 3 cm flutes)
fl=16; ph=(x%(N/fl))/(N/fl); prof=0.72+0.28*np.sin(np.pi*ph)**0.6; prof[(ph<0.04)|(ph>0.96)]*=0.55
oak=np.asarray(Image.open(f'{RAW}/white_oak_veneer.jpg').convert('RGB').resize((N,N))).astype(float)
save(img(oak*prof[None,:,None]*1.08),'panel','Fluted oak panel',0.48,['wall'],'Fitwell · from Poly Haven oak')
wal=np.asarray(Image.open(f'{RAW}/natural_walnut_veneer.jpg').convert('RGB').resize((N,N))).astype(float)
save(img(wal*prof[None,:,None]*1.05),'panel','Fluted walnut panel',0.48,['wall'],'Fitwell · from Poly Haven walnut')
for col,nm in [((238,234,224),'Fluted panel, chalk white'),((150,163,138),'Fluted panel, sage')]:
    n=noise(6,3)[...,None]*10
    save(img(np.array(col)[None,None,:]*prof[None,:,None]+n-5),'panel',nm,0.48,['wall'],'Fitwell · generated')
# wainscoting / boiserie: 2 raised panels across, 1 tall
def boiserie(col):
    a=np.ones((N,N))*1.0; m=60; g=10
    for i in range(2):
        x0,x1=i*N//2+m, (i+1)*N//2-m; y0,y1=m,N-m
        a[y0:y1,x0:x1]=0.97
        a[y0:y0+g,x0:x1]=1.06; a[y0:y1,x0:x0+g]=1.06; a[y1-g:y1,x0:x1]=0.82; a[y0:y1,x1-g:x1]=0.84
        a[y0+g+18:y1-g-18,x0+g+18:x1-g-18]=1.0
    a=np.asarray(img(a*200).filter(ImageFilter.GaussianBlur(2))).astype(float)/200
    n=noise(8,3)*8-4
    return img(np.array(col)[None,None,:]*a[...,None]+n[...,None])
save(boiserie((236,231,220)),'panel','Wall panelling, warm white',1.0,['wall'],'Fitwell · generated')
save(boiserie((122,140,118)),'panel','Wall panelling, olive',1.0,['wall'],'Fitwell · generated')
# zellige 10 cm tiles, 6x6 per 0.6m
def zellige(base,var):
    a=np.zeros((N,N,3)); s=N//6
    for i in range(6):
        for j in range(6):
            c=np.array(base)*(1+rng.normal(0,var/100))+rng.normal(0,var/4,3)
            n=noise(3,2)[:s,:s,None]*30-15
            a[i*s:(i+1)*s,j*s:(j+1)*s]=c+n
    gl=np.zeros((N,N)); gl[(x%s)<5,:]=1; gl[:,(x%s)<5]=1
    a=a*(1-gl[...,None])+np.array([205,200,190])*gl[...,None]
    return img(a).filter(ImageFilter.GaussianBlur(0.8))
save(zellige((52,98,78),14),'tile','Zellige, bottle green',0.6,['wall'],'Fitwell · generated')
save(zellige((236,232,222),8),'tile','Zellige, natural white',0.6,['wall'],'Fitwell · generated')
save(zellige((128,160,182),12),'tile','Zellige, dusty blue',0.6,['wall'],'Fitwell · generated')
# microcement
n=noise(3,6); n2=noise(40,2)
for col,nm in [((214,208,198),'Microcement, warm grey'),((236,232,224),'Microcement, white')]:
    a=np.array(col)[None,None,:]*(0.93+0.1*n[...,None])+(n2[...,None]*6-3)
    save(img(a),'concrete',nm,2.0,['floor','wall'],'Fitwell · generated')
# calacatta marble
def marble(base,vein):
    yy,xx=np.mgrid[0:N,0:N]/N; w=noise(2,6)*3.2
    v=np.abs(np.sin((xx*2+yy*1+w*0.5)*np.pi*2)); v=(1-v)**14
    v2=np.abs(np.sin((xx*1-yy*3+w*0.8)*np.pi*2)); v2=(1-v2)**30*0.6
    t=np.clip(v+v2,0,1)[...,None]
    a=np.array(base)[None,None,:]*(0.97+0.04*noise(6,3)[...,None])*(1-t)+np.array(vein)[None,None,:]*t
    return img(a).filter(ImageFilter.GaussianBlur(0.6))
save(marble((240,238,233),(150,140,128)),'marble','Calacatta marble',1.6,['floor','wall'],'Fitwell · generated')
save(marble((232,226,214),(170,140,100)),'marble','Marble, warm veined',1.6,['floor','wall'],'Fitwell · generated')
# cream terrazzo
a=np.ones((N,N,3))*np.array([233,226,214])*(0.96+0.05*noise(8,3)[...,None])
pal=[(190,120,90),(120,120,115),(220,200,170),(90,110,100),(250,250,245),(170,150,120)]
from PIL import ImageDraw
im=img(a); d=ImageDraw.Draw(im)
for _ in range(1400):
    cx,cy=rng.integers(0,N,2); r=rng.integers(3,16); c=pal[rng.integers(len(pal))]
    pts=[(cx+r*np.cos(t)*rng.uniform(.6,1.2),cy+r*np.sin(t)*rng.uniform(.6,1.2)) for t in np.linspace(0,2*np.pi,7)[:-1]]
    for dx in (-N,0,N):
        for dy in (-N,0,N): d.polygon([(p[0]+dx,p[1]+dy) for p in pts],fill=c)
save(im.filter(ImageFilter.GaussianBlur(0.5)),'terrazzo','Terrazzo, cream',0.8,['floor','wall'],'Fitwell · generated')
json.dump(LIB,open(f'{OUT}/materials.json','w'),indent=1)
print(len(LIB))
