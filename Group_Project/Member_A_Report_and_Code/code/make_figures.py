#!/usr/bin/env python3
"""Rebuild Member A report figures from the packaged project snapshot.

No basemap downloads and no invented observations. All distances are the
unrounded exported PostGIS WGS84 spheroidal distances. EPSG:2326 is used
only to draw maps; it does not replace the analytical distance calculation.
"""
from pathlib import Path
import json
import hashlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
import pandas as pd
from matplotlib import colors, font_manager
from matplotlib.lines import Line2D
from matplotlib.collections import PatchCollection
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MPath
from shapely import wkt, make_valid
from shapely.ops import transform
from shapely.geometry import Point
from pyproj import Transformer
from PIL import Image, ImageDraw, ImageFont
from nature_style import landed_report

plt.rcParams.update({
    'font.family':'sans-serif', 'font.sans-serif':['Arial'],
    'font.size':9, 'axes.labelsize':9, 'xtick.labelsize':8.5,
    'ytick.labelsize':8.5, 'legend.fontsize':8.5,
    'axes.unicode_minus':False, 'pdf.fonttype':42, 'ps.fonttype':42,
    'svg.fonttype':'none', 'mathtext.fontset':'custom',
    'mathtext.rm':'Arial', 'mathtext.it':'Arial:italic',
    'mathtext.bf':'Arial:bold', 'mathtext.default':'regular',
    'axes.linewidth':0.6, 'xtick.major.width':0.6,
    'ytick.major.width':0.6, 'xtick.major.size':3,
    'ytick.major.size':3, 'savefig.dpi':300,
    'figure.facecolor':'white', 'axes.facecolor':'white',
    'axes.edgecolor':'#4D5960', 'text.color':'#253840',
    'axes.labelcolor':'#253840', 'xtick.color':'#4D5960',
    'ytick.color':'#4D5960',
})

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'source_data'
MM=1/25.4
C={'badminton':'#AACDEB','basketball':'#FB9587','ink':'#28313B',
   'badminton_line':'#416DB5','basketball_line':'#BC655C',
   'navy':'#284976','muted':'#AEB9C7','land':'#F5F6F8',
   'border':'#B5BECA','grid':'#E7EAF0','zero':'#F8F9FC'}
types=['Badminton Court','Basketball Court','Tennis Court','Country Park',
       'Fitness Room','Parks, Zoos and Gardens','Sports Ground','Swimming Pool']
labels=['Badminton','Basketball','Tennis','Country parks','Fitness rooms',
        'Parks / gardens','Sports grounds','Swimming pools']
fac=pd.read_csv(DATA/'Facilities_master_781.csv')
fac['facility_id']=np.arange(1,len(fac)+1)
links=pd.read_csv(DATA/'q2_facility_links.csv')
div=pd.read_csv(DATA/'q1_district_diversity.csv').sort_values('normalized_diversity',ascending=False)
mix=pd.read_csv(DATA/'q1_type_mix.csv')
coverage=pd.read_csv(DATA/'q2_threshold_coverage.csv')
summary=pd.read_csv(DATA/'q2_direction_summary.csv')
admin=pd.read_csv(DATA/'hk_admin_wkt.csv').sort_values('district_id')
proj=Transformer.from_crs(4326,2326,always_xy=True)
polygons=[make_valid(wkt.loads(s)) for s in admin.geom]
projected=[transform(proj.transform,g) for g in polygons]
fx,fy=proj.transform(fac.longitude.values,fac.latitude.values)
fac['x']=fx;fac['y']=fy
bx=np.array([g.bounds for g in projected])
EXTENT=[bx[:,0].min()-1700,bx[:,2].max()+1700,bx[:,1].min()-1800,bx[:,3].max()+1800]
audits={}

def polygon_parts(g):
    if g.geom_type=='Polygon':yield g
    elif hasattr(g,'geoms'):
        for h in g.geoms:yield from polygon_parts(h)

def poly_path(p):
    # Opposite ring winding preserves polygon holes in vector backends.
    from shapely.geometry.polygon import orient
    p=orient(p,sign=1)
    vertices=[]; codes=[]
    for ring in [p.exterior,*p.interiors]:
        a=np.asarray(ring.coords);vertices.extend(a)
        codes.extend([MPath.MOVETO]+[MPath.LINETO]*(len(a)-2)+[MPath.CLOSEPOLY])
    return MPath(np.asarray(vertices),codes)

def base_map(ax):
    patches=[PathPatch(poly_path(p)) for g in projected for p in polygon_parts(g)]
    ax.add_collection(PatchCollection(patches,facecolor=C['land'],edgecolor=C['border'],linewidth=.32,zorder=1))
    ax.set_xlim(EXTENT[:2]);ax.set_ylim(EXTENT[2:]);ax.set_aspect('equal');ax.set_axis_off()

def scale_north(ax,scale=10000):
    x0=EXTENT[0]+2200;y0=EXTENT[2]+2400
    ax.plot([x0,x0+scale],[y0,y0],color=C['ink'],lw=1.2,zorder=8)
    for x in [x0,x0+scale]:ax.plot([x,x],[y0-450,y0+450],color=C['ink'],lw=.7,zorder=8)
    ax.text(x0+scale/2,y0+900,f'{scale/1000:g} km',ha='center',va='bottom',fontsize=8)
    # Grid north for the Hong Kong 1980 Grid; not an unlabelled true-north claim.
    ax.annotate('',xy=(.94,.94),xytext=(.94,.83),xycoords='axes fraction',
                arrowprops={'arrowstyle':'-|>','color':C['ink'],'lw':.8})
    ax.text(.94,.965,'N',transform=ax.transAxes,ha='center',fontsize=8)

def geo_labels(ax,small=False):
    # Context labels added as independent vector text; no third-party map tiles.
    for lon,lat,name in [(114.12,22.49,'New Territories'),(113.94,22.24,'Lantau'),
                         (114.20,22.275,'Hong Kong Island'),(114.20,22.355,'Kowloon')]:
        x,y=proj.transform(lon,lat)
        ax.text(x,y,name,ha='center',va='center',fontsize=6.8 if small else 8,
                color='#65757C',zorder=3)

def clean(ax,grid=True):
    ax.spines[['top','right']].set_visible(False)
    if grid:ax.grid(axis='y',color=C['grid'],lw=.6,ls=(0,(3,3)));ax.set_axisbelow(True)

def letter(fig,x,y,s):fig.text(x,y,s,fontsize=11.5,fontweight='bold',va='top')

def save(fig,name):
    fig.canvas.draw()
    rows,bad=landed_report(fig,180,verbose=False)
    assert bad==0,(name,rows)
    audits[name]={'drawn_width_mm':180,'placed_width_mm':180,'draw_scale':1,
                  'height_mm':float(fig.get_figheight()/MM),'font_sizes':rows,
                  'font_violations':bad,'png_dpi':300}
    for fmt in ['pdf','svg','png']:
        # Explicit canvas preserves exactly 180 mm; tight cropping would alter it.
        fig.savefig(ROOT/fmt/f'{name}.{fmt}',dpi=300,facecolor='white')
    plt.close(fig)

def figure1():
    fig=plt.figure(figsize=(180*MM,102*MM))
    axes=[fig.add_axes([.012,.13,.478,.73]),fig.add_axes([.510,.13,.478,.73])]
    for ax,typ,color,mark,lab in zip(axes,types[:2],[C['badminton'],C['basketball']],['o','^'],['a','b']):
        base_map(ax);geo_labels(ax,small=True);scale_north(ax)
        d=fac[fac.facility_type==typ]
        edge=C['badminton_line'] if mark=='o' else C['basketball_line']
        ax.scatter(d.x,d.y,s=8 if mark=='o' else 10,c=color,marker=mark,
                   edgecolors=edge,linewidths=.30,alpha=1,zorder=5)
        x=.02 if lab=='a' else .52
        letter(fig,x,.96,lab)
        handle=Line2D([],[],ls='',marker=mark,ms=4,color=color,markeredgecolor=edge,markeredgewidth=.4)
        fig.legend([handle],[f'{typ.replace(" Court","")} records (n = {len(d)})'],
                   loc='upper left',bbox_to_anchor=(x+.035,.974),frameon=False,handlelength=1)
    save(fig,'Fig01_study_area')

def figure2():
    fig=plt.figure(figsize=(180*MM,178*MM))
    # Shared district ordering is the alignment contract between both panels.
    order=div.district_name.tolist()
    counts=mix.pivot(index='district_name',columns='facility_type',values='facility_count').loc[order,types]
    shares=mix.pivot(index='district_name',columns='facility_type',values='p').loc[order,types]
    ax=fig.add_axes([.245,.24,.445,.70])
    cmap=colors.LinearSegmentedColormap.from_list('record_share',['#F5F7FC','#DDE8F5','#AACDEB','#729AD0','#416DB5'])
    im=ax.imshow(shares.values,cmap=cmap,vmin=0,vmax=.60,aspect='auto')
    ax.set_yticks(range(18),order,fontsize=8)
    ax.set_xticks(range(8),labels,rotation=55,ha='right',rotation_mode='anchor',fontsize=8)
    ax.tick_params(length=0,pad=5)
    ax.set_xticks(np.arange(-.5,8,1),minor=True);ax.set_yticks(np.arange(-.5,18,1),minor=True)
    ax.grid(which='minor',color='white',lw=1.3);ax.tick_params(which='minor',length=0)
    for spine in ax.spines.values():spine.set_visible(False)
    for i in range(18):
        for j in range(8):
            v=int(counts.iloc[i,j]);p=shares.iloc[i,j]
            ax.text(j,i,str(v),ha='center',va='center',fontsize=7.8,
                    color='white' if p>=.43 else (C['muted'] if v==0 else C['ink']))
    ar=fig.add_axes([.775,.24,.18,.70],sharey=ax)
    vals=div.normalized_diversity.values
    ar.hlines(np.arange(18),0,vals,color='#DEE5E8',lw=.9,zorder=1)
    ar.scatter(vals,np.arange(18),s=17,color=C['navy'],zorder=3)
    ar.set_xlim(0,1);ar.set_xticks([0,.5,1]);ar.set_xlabel('Diversity, $D$',labelpad=7)
    ar.tick_params(axis='y',which='both',left=False,labelleft=False)
    ar.spines[['left','top','right']].set_visible(False)
    for i,v in enumerate(vals):
        ar.text(v-.045,i,f'{v:.3f}',ha='right',va='center',fontsize=7.3,color=C['navy'],
                bbox={'facecolor':'white','edgecolor':'none','pad':.3})
    cax=fig.add_axes([.245,.075,.445,.018])
    cb=fig.colorbar(im,cax=cax,orientation='horizontal',ticks=[0,.2,.4,.6])
    cb.ax.xaxis.set_major_formatter(ticker.PercentFormatter(1));cb.set_label('Share of records within each district',labelpad=5)
    cb.outline.set_visible(False)
    letter(fig,.015,.985,'a');letter(fig,.755,.985,'b')
    save(fig,'Fig02_district_diversity')

def figure3():
    fig=plt.figure(figsize=(180*MM,105*MM))
    a=fig.add_axes([.085,.22,.385,.63]);b=fig.add_axes([.60,.22,.37,.63])
    inset=b.inset_axes([.44,.13,.53,.48])
    for k,(typ,col,marker) in enumerate(zip(types[:2],[C['badminton'],C['basketball']],['o','^'])):
        stroke=C['badminton_line'] if k==0 else C['basketball_line']
        s=coverage[coverage.source_facility_type==typ].sort_values('threshold_m')
        xx=np.arange(2)+(k-.5)*.34
        a.bar(xx,s.within_threshold_pct/100,width=.31,color=col,edgecolor=stroke,linewidth=.45)
        for x,(_,r) in zip(xx,s.iterrows()):
            a.text(x,r.within_threshold_pct/100+.016,f'{r.within_threshold_pct:.2f}%',ha='center',fontsize=8)
            a.text(x,.07,f'{r.within_threshold_count}\nof {r.source_record_count}',ha='center',fontsize=7.4,color=C['ink'],linespacing=1.25)
        d=np.sort(links.loc[links.source_facility_type==typ,'nearest_distance_m'].values)/1000
        ux,c=np.unique(d,return_counts=True);yy=np.cumsum(c)/len(d)
        b.step(np.r_[0,ux,10],np.r_[0,yy,1],where='post',c=stroke,lw=1.6,
               ls='-' if k==0 else (0,(4,2)))
        inset.step(np.r_[0,ux*1000,10000],np.r_[0,yy,1],where='post',c=stroke,lw=1.1,
                   ls='-' if k==0 else (0,(4,2)))
        for t in [.5,.8]:b.scatter([t],[(d<=t).mean()],s=18,color=stroke,marker=marker,zorder=4,edgecolors='white',lw=.3)
    a.set_xticks([0,1],['500 m','800 m']);a.set_xlabel('Distance threshold')
    a.set_ylabel('Origins with an opposite-type record')
    a.set_ylim(0,1.08);a.set_yticks([0,.25,.5,.75,1]);a.yaxis.set_major_formatter(ticker.PercentFormatter(1))
    a.set_xlim(-.55,1.55);clean(a)
    b.set_xlim(0,10);b.set_ylim(0,1.08);b.set_xticks([0,2,4,6,8,10]);b.set_yticks([0,.25,.5,.75,1])
    b.yaxis.set_major_formatter(ticker.PercentFormatter(1));b.set_xlabel('Nearest opposite-type distance (km)');b.set_ylabel('Cumulative share of origins')
    for t,style in [(.5,(0,(2,3))),(.8,(0,(5,3)))]:b.axvline(t,color='#A4B0B6',lw=.7,ls=style,zorder=0)
    clean(b)
    inset.set_xlim(0,1000);inset.set_ylim(0,1.03)
    inset.set_xticks([0,500,1000]);inset.set_yticks([0,.5,1])
    inset.yaxis.set_major_formatter(ticker.PercentFormatter(1))
    inset.tick_params(labelsize=6.5,length=2,pad=2)
    inset.set_xlabel('Distance (m)',fontsize=7,labelpad=2)
    inset.spines[['top','right']].set_visible(False)
    for t in [500,800]:inset.axvline(t,c='#B6BEC7',lw=.5,ls=(0,(2,3)),zorder=0)
    handles=[Line2D([],[],color=C['badminton_line'],marker='o',ms=4,lw=1.5),
             Line2D([],[],color=C['basketball_line'],marker='^',ms=4,lw=1.5,ls=(0,(4,2)))]
    fig.legend(handles,['Badminton → basketball (n = 116)','Basketball → badminton (n = 306)'],
               loc='upper center',bbox_to_anchor=(.52,.995),frameon=False,ncol=1,labelspacing=.5)
    letter(fig,.015,.90,'a');letter(fig,.535,.90,'b')
    save(fig,'Fig03_directional_complementarity')

def derive_gap_data():
    b=links[links.source_facility_type=='Basketball Court'].copy()
    districts=[]
    for row in b.itertuples():
        pt=Point(row.source_longitude,row.source_latitude)
        match=[n for n,g in zip(admin.district_name,polygons) if g.covers(pt)]
        assert match, row.source_facility_id
        districts.append(match[0])
    b['district_name']=districts;b['beyond_800m']=b.nearest_distance_m>800
    d=b.groupby('district_name').agg(total=('source_facility_id','size'),beyond_800m=('beyond_800m','sum')).reindex(admin.district_name).reset_index()
    d['share']=d.beyond_800m/d.total
    d=d.sort_values(['beyond_800m','share','district_name'],ascending=[False,False,True])
    b.to_csv(DATA/'derived_basketball_gap_records.csv',index=False)
    d.to_csv(DATA/'derived_basketball_gap_by_district.csv',index=False)
    assert len(b)==306 and b.beyond_800m.sum()==58
    return b,d

def figure4():
    b,d=derive_gap_data()
    fig=plt.figure(figsize=(180*MM,133*MM))
    ax=fig.add_axes([.012,.15,.57,.75]);base_map(ax);geo_labels(ax);scale_north(ax)
    for gap,color,size,z in [(False,'#B8C3C6',7,4),(True,C['basketball'],21,6)]:
        f=b[b.beyond_800m==gap];x,y=proj.transform(f.source_longitude.values,f.source_latitude.values)
        ax.scatter(x,y,s=size,c=color,edgecolors=C['basketball_line'] if gap else 'white',linewidths=.35,zorder=z)
    ax2=fig.add_axes([.80,.18,.155,.70])
    y=np.arange(18)
    ax2.barh(y,d.beyond_800m,color=C['basketball'],edgecolor=C['basketball_line'],linewidth=.4,height=.59,zorder=3)
    ax2.set_yticks(y,d.district_name,fontsize=7.4);ax2.tick_params(axis='y',length=0)
    ax2.invert_yaxis();ax2.set_xlim(0,max(d.beyond_800m)+3.8);ax2.set_xticks([0,5,10,15])
    ax2.set_xlabel('Records >800 m',fontsize=8.4)
    ax2.spines[['top','right','left']].set_visible(False)
    ax2.grid(axis='x',color=C['grid'],lw=.6,ls=(0,(3,3)));ax2.set_axisbelow(True)
    for j,r in enumerate(d.itertuples()):
        ax2.text(r.beyond_800m+.27,j,f'{r.beyond_800m}/{r.total}',ha='left',va='center',fontsize=7.1)
    handles=[Line2D([],[],ls='',marker='o',ms=4,color='#B8C3C6'),Line2D([],[],ls='',marker='o',ms=5,color=C['basketball'])]
    fig.legend(handles,['≤800 m (248 records)','>800 m (58 records)'],loc='lower left',bbox_to_anchor=(.025,.035),frameon=False,ncol=1)
    letter(fig,.015,.97,'a');letter(fig,.61,.97,'b')
    save(fig,'Fig04_spatial_gaps')

def overview():
    files=sorted((ROOT/'png').glob('Fig*.png'))
    thumb_w=1100;thumb_h=1110
    canvas=Image.new('RGB',(2*thumb_w,2*thumb_h),'#EBEFF0')
    draw=ImageDraw.Draw(canvas)
    font=ImageFont.truetype(font_manager.findfont('Arial'),29)
    titles=['01 | Study area and facility records','02 | District mix and diversity',
            '03 | Directional proximity','04 | Spatial distribution of gaps']
    for i,(p,title) in enumerate(zip(files,titles)):
        x=(i%2)*thumb_w;y=(i//2)*thumb_h
        im=Image.open(p).convert('RGB');im.thumbnail((thumb_w-40,thumb_h-90))
        draw.rounded_rectangle((x+12,y+12,x+thumb_w-12,y+thumb_h-12),radius=8,fill='white')
        draw.text((x+30,y+25),title,fill=C['ink'],font=font)
        canvas.paste(im,(x+(thumb_w-im.width)//2,y+65+(thumb_h-90-im.height)//2))
    canvas.save(ROOT/'Figure_overview.png',dpi=(180,180))

def main():
    assert len(fac)==781 and len(links)==422 and len(mix)==144
    assert int(div.facility_records.sum())==779
    assert (mix.groupby('district_name').p.sum()-1).abs().max()<1e-12
    # Accept Arial on any OS, regardless of the font file's basename.
    font_manager.findfont('Arial', fallback_to_default=False)
    for directory in ['pdf','png','svg','verification']:
        (ROOT/directory).mkdir(exist_ok=True)
    figure1();figure2();figure3();figure4();overview()
    (ROOT/'verification/figure_style_audit.json').write_text(json.dumps({'palette':C,'figures':audits},indent=2))
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DATA.glob('*') if p.is_file()}
    (ROOT/'verification/source_sha256.json').write_text(json.dumps(hashes,indent=2))
    print('Exported 4 figures × PDF/SVG/300 dpi PNG; exact 180 mm canvases; font checks passed.')

if __name__=='__main__':main()
