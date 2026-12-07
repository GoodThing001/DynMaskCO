"""Plot paired seeds and geometry means from complete archived stages."""
import argparse
import collections
import csv
import json
from pathlib import Path
import statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from analyze_completed import ROOT,read


def main():
    parser=argparse.ArgumentParser();parser.add_argument('phases',nargs='+',choices=['B','C']);args=parser.parse_args()
    phases=sorted(set(args.phases));groups=[];sources=[]
    for phase in phases:
        folder=ROOT/phase;summary=read(folder/'summary.json');plan=read(folder/'plan.json')
        assert summary['status']=='COMPLETE' and summary['valid_tickets']==len(plan['cells'])
        with (folder/'paired_blocks.csv').open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
        grouped=collections.defaultdict(list)
        for row in rows:grouped[row['geometry']].append(row)
        for geo in sorted(grouped,key=lambda g:int(g.split('n')[-1])):
            samples=sorted(grouped[geo],key=lambda r:int(r['seed']))
            assert len(samples)==(2 if phase=='B' else 3)
            groups.append((phase,geo,samples))
        sources.append(dict(phase=phase,path=str((folder/'paired_blocks.csv').resolve()),blocks=len(rows),geometries=len(grouped)))
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,
                         'pdf.fonttype':42,'svg.fonttype':'none'})
    fig,axes=plt.subplots(1,2,figsize=(11,max(5.5,len(groups)*.31+1.8)),sharey=True)
    colors={'B':'#23649A','C':'#168273'}
    for ax,baseline,title in zip(axes,['ALNS','REFERENCE'],['Candidate - ALNS','Candidate - Reference']):
        ax.axvline(0,color='#555555',lw=.9,ls='--',zorder=1)
        for y,(phase,geo,rows) in enumerate(groups):
            values=[float(r['PREFILTER'])-float(r[baseline]) for r in rows]
            offsets=[(i-(len(values)-1)/2)*.17 for i in range(len(values))]
            ax.scatter(values,[y+o for o in offsets],s=20,color=colors[phase],alpha=.38,zorder=2)
            ax.plot(statistics.mean(values),y,marker='D',color=colors[phase],ms=4.7,zorder=3)
        if len(phases)>1:ax.axhline(sum(g[0]=='B' for g in groups)-.5,color='#C0C0C0',lw=.8)
        ax.set_title(title,loc='left',fontweight='bold',pad=10)
        ax.set_xlabel('Net benefit difference (U)')
        ax.grid(axis='x',color='#DDDDDD',lw=.5,zorder=0)
        ax.margins(x=.12)
    axes[0].set_yticks(range(len(groups)),[phase+'  '+geo.replace('XTW-','') for phase,geo,_ in groups])
    axes[0].invert_yaxis()
    legend=[Line2D([],[],color=colors[p],marker='D',linestyle='',markersize=5,
                  label={'B':'B: development, 2 seeds','C':'C: seen geometries, 3 new seeds'}[p]) for p in phases]
    legend.append(Line2D([],[],color='#777777',marker='o',alpha=.4,linestyle='',markersize=5,label='Individual paired seeds'))
    fig.legend(handles=legend,loc='lower center',ncol=len(legend),frameon=False,bbox_to_anchor=(.5,.012))
    fig.suptitle('Equal-budget 60 s comparisons on previously seen geometries',x=.08,ha='left',fontsize=12,fontweight='bold')
    fig.text(.08,.935,'Diamonds: per-geometry mean. Positive values favor the candidate.',fontsize=9,color='#555555')
    fig.subplots_adjust(left=.11,right=.98,top=.875,bottom=.13,wspace=.16)
    target=ROOT/'figures';target.mkdir(exist_ok=True);stem='paired_'+''.join(phases)
    for extension in ('png','pdf','svg'):fig.savefig(target/(stem+'.'+extension),dpi=300,bbox_inches='tight',facecolor='white')
    plt.close(fig)
    record=dict(status='COMPLETE',source_stages=sources,real_new_route_evaluations=0,
                marks='All paired seeds; geometry means; no omitted geometries or seeds',method_final=False)
    (target/(stem+'.json')).write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record))


if __name__=='__main__':main()
