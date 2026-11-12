"""Synthetic palette demonstrations. Outputs must be outside this repository."""
import argparse, json, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, TwoSlopeNorm
from matplotlib.patches import Patch
from PIL import Image
from palette_contract import build_palette
root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(); p.add_argument('--output',type=Path,required=True); out=p.parse_args().output.resolve()
if out.is_relative_to(root): sys.exit('output must be outside repository')
out.mkdir(parents=True,exist_ok=True)
d=json.loads((root/'templates/figures/palettes.json').read_text(encoding='utf-8')); table=np.array(build_palette(d['sequential']['user_ember_v1'])); np.savetxt(out/'python-rgb.csv',table,delimiter=',',fmt='%.17g')
cmap=ListedColormap(table).with_extremes(bad='#999999'); x=np.linspace(-1,1,80); X,Y=np.meshgrid(x,x); Z=np.exp(-4*(X**2+Y**2)); Z[30:38,35:45]=np.nan
plt.rcParams.update({'font.size':9,'figure.facecolor':'white','savefig.facecolor':'white'})
def save(fig,name):
 for ext in ('png','pdf'): fig.savefig(out/(name+'.'+ext),dpi=300)
 plt.close(fig)
 im=Image.open(out/(name+'.png')).convert('L'); im.save(out/(name+'-gray.png'))
fig=plt.figure(figsize=(8,3.5),layout='constrained'); ax=fig.add_subplot(121,projection='3d'); surf=ax.plot_surface(X,Y,Z,facecolors=cmap(np.ma.masked_invalid(Z)),shade=False,linewidth=0); ax.set(xlabel='x (1)',ylabel='y (1)',zlabel='',title='Synthetic field'); ax2=fig.add_subplot(122); img=ax2.imshow(Z,origin='lower',extent=(-1,1,-1,1),vmin=0,vmax=1,cmap=cmap); ax2.set(title='2D slice; gray = missing',xlabel='x (1)',ylabel='y (1)'); fig.colorbar(img,ax=ax2,label='value (1)'); save(fig,'field-slice')
fig,ax=plt.subplots(figsize=(7,3.5),layout='constrained'); t=np.linspace(0,1,80)
for i,(c,ls,marker) in enumerate(zip(d['categorical']['user_ember_v1'],['-','--','-.',':'],['o','s','^','D'])): ax.plot(t,(i+1)*t/(1+t),color=c,linestyle=ls,marker=marker,markevery=12,label=f'Group {i+1}')
ax.set(xlabel='input (1)',ylabel='response (1)',title='Synthetic categorical curves'); ax.legend(); save(fig,'categorical-curves')
fig,ax=plt.subplots(figsize=(7,3.5),layout='constrained'); R=X*np.exp(-2*(X**2+Y**2)); img=ax.imshow(R,origin='lower',extent=(-1,1,-1,1),cmap='RdBu_r',norm=TwoSlopeNorm(vmin=-.5,vcenter=0,vmax=.5)); ax.contour(X,Y,R,levels=[-.2],colors='black',linestyles='dashed'); ax.contour(X,Y,R,levels=[.2],colors='black',linestyles='solid'); ax.set(title='Synthetic residual: dashed negative, solid positive',xlabel='x (1)',ylabel='y (1)'); fig.colorbar(img,ax=ax,label='residual (1); zero centered'); save(fig,'signed-residual')
np.savez_compressed(out/'synthetic-data.npz',x=x,field=Z,residual=R)
