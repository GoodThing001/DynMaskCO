"""Standalone train-only diagnostic figures; all source observations retained."""
import argparse
import collections
import json
import os
from pathlib import Path
import numpy as np

def smooth(values,width=25):
    x=np.asarray([np.nan if v is None else v for v in values],dtype=float)
    return np.array([np.nanmean(x[max(0,i-width+1):i+1]) if np.isfinite(x[max(0,i-width+1):i+1]).any() else np.nan for i in range(len(x))])

def save(fig,out,name):
    fig.savefig(out/(name+'.png'),dpi=200,bbox_inches='tight',facecolor='white')
    fig.savefig(out/(name+'.svg'),bbox_inches='tight',facecolor='white');plt.close(fig)

def main():
    p=argparse.ArgumentParser();p.add_argument('--curves',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    os.environ['MPLCONFIGDIR']=str(a.out/'matplotlib_cache')
    import matplotlib
    matplotlib.use('Agg')
    global plt
    import matplotlib.pyplot as plt
    data=json.loads(a.curves.read_text(encoding='utf-8'))
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none'})
    methods=list(data);fig,axes=plt.subplots(len(methods),3,figsize=(13,2.65*len(methods)),constrained_layout=True)
    for i,method in enumerate(methods):
        rows=data[method];x=[r['update'] for r in rows]
        if not rows:continue
        for j,(field,title,unit) in enumerate([('gradient','Actor gradient before decay','L2 norm'),('entropy','Policy entropy','nats'),('reward_std','Within-instance reward differences','standard deviation U')]):
            ax=axes[i,j];ax.plot(x,[r[field] for r in rows],color='#A8B6C7',lw=.35,alpha=.6)
            ax.plot(x,smooth([r[field] for r in rows]),color=['#265A85','#9E5628','#40755D'][j],lw=1.1)
            if j==0:ax.set_yscale('symlog',linthresh=1e-8)
            if j==2:
                ax.plot(x,smooth([r['advantage_std']*1000 for r in rows]),ls='--',lw=.8,color='#9E5628',label='advantage std U')
                if i==0:ax.legend(loc='upper right',fontsize=7)
            ax.set(title=method+': '+title,ylabel=unit,xlabel='completed train case-condition updates')
            ax.grid(alpha=.17);ax.axvline(456,color='#777777',lw=.6,ls=':')
    fig.suptitle('TRAIN ONLY. Raw observations and 25-task rolling means. 228 tasks per epoch. No convergence claim.',fontsize=11)
    save(fig,a.out,'training_diagnostics_overview')
    for method,rows in data.items():
        if not rows:continue
        x=[r['update'] for r in rows];groups=sorted({k for r in rows for k in r['gradient_groups']})
        fig,axes=plt.subplots(2,2,figsize=(12,7),constrained_layout=True)
        ax=axes[0,0]
        for key in groups:ax.plot(x,smooth([r['gradient_groups'].get(key,0) for r in rows]),label=key,lw=.9)
        ax.set_yscale('symlog',linthresh=1e-8);ax.set(title='All trainable parameter groups',ylabel='gradient L2 before clipping / decay')
        ax.legend(fontsize=6,ncol=2)
        axes[0,1].plot(x,smooth([r['entropy'] for r in rows]),label='entropy nats')
        axes[0,1].plot(x,smooth([r['depot_probability'] for r in rows]),label='legal depot probability')
        saturation=[r['saturation'] for r in rows]
        if any(v is not None for v in saturation):axes[0,1].plot(x,smooth(saturation),label='tanh saturation fraction')
        axes[0,1].set_title('Action diagnostics');axes[0,1].legend(fontsize=8)
        epochs=collections.defaultdict(list)
        for r in rows:epochs[r['epoch']].append(r)
        complete={e:rs for e,rs in epochs.items() if len(rs)==228}
        axes[1,0].plot(list(complete),[np.mean([r['net_benefit_U'] for r in rs]) for rs in complete.values()],marker='o',ms=3)
        axes[1,0].set(title='All six conditions, complete epochs only',xlabel='epoch',ylabel='sample mean net benefit U')
        axes[1,1].plot(x,smooth([r['vehicles'] for r in rows]),color='#74638E')
        axes[1,1].set(title='Vehicle count is diagnostic, not the objective',ylabel='sample mean vehicles')
        for ax in axes.flat:ax.grid(alpha=.17)
        for ax in [axes[0,0],axes[0,1],axes[1,1]]:ax.set_xlabel('completed train updates')
        fig.suptitle(method+' / frozen original 100-customer train data / no validation selection',fontsize=12)
        save(fig,a.out,method+'_train_diagnostics')

if __name__=='__main__':main()
