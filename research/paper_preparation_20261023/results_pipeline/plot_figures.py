"""Publication figures from normalized tables, with one experimental panel per file."""
import json
import os
from pathlib import Path

COLORS = ['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9','#000000','#666666']
MARKERS = ['o','s','^','D','v','P','X','*']


def build(out, tables):
    os.environ['MPLCONFIGDIR'] = str(out/'matplotlib_cache')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.labelsize':8,
        'axes.titlesize':9,'legend.fontsize':7,'xtick.labelsize':7,'ytick.labelsize':7,
        'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'svg.fonttype':'none'})
    folder=out/'figures';folder.mkdir()
    index=[]

    def save(fig,name,caption,data_table,panels):
        for ext in ('pdf','svg','png'):
            fig.savefig(folder/(name+'.'+ext),dpi=300,bbox_inches='tight',facecolor='white')
        plt.close(fig)
        index.append(dict(figure=name,caption=caption,table=data_table,panels=panels,
                          files=[f'figures/{name}.{ext}' for ext in ('pdf','svg','png')]))

    for panel in sorted({r['panel'] for r in tables['per_record']}):
        macro=[r for r in tables['geometry_equal_weight'] if r['panel']==panel and r['net_benefit_U'] is not None
               and r['objective']=='publication_net_benefit_U']
        if not macro:continue
        title=panel.replace('_',' ')
        caption=(f'{panel}. Archived development observations, nominal main_Product1 quality threshold 0.8. '
                 'Training repeats, then search seeds, then instances, then geometries are averaged. '
                 'Methods use the hardware shown in per_record.csv; batches are separate. No inferential error bars.')
        methods=[r['method'] for r in macro]
        fig,axes=plt.subplots(1,3,figsize=(7.2,2.6),layout='constrained')
        for ax,metric,label in zip(axes,['net_benefit_U','quality_loss_value_U','used_vehicles'],
                                  ['Net benefit (U)','Quality value loss (U)','Used vehicles (count)']):
            ax.barh(methods,[r[metric] for r in macro],color=[COLORS[i%len(COLORS)] for i in range(len(methods))])
            ax.set_xlabel(label);ax.set_ylabel('Method' if ax==axes[0] else '')
            ax.invert_yaxis();ax.ticklabel_format(axis='x',style='plain',useOffset=False)
            ax.grid(axis='x',alpha=.18);ax.set_axisbelow(True)
        fig.suptitle(title+' | geometry-equal means',fontsize=9)
        save(fig,panel+'_outcomes',caption,'geometry_equal_weight.csv',[panel])

        fig,ax=plt.subplots(figsize=(7.2,2.8),layout='constrained')
        left=[0.0]*len(macro)
        for metric,label,color,hatch in [('quality_loss_value_U','Quality loss',COLORS[0],''),
                 ('distance_cost_U','Distance cost',COLORS[1],'//'),('refrigeration_cost_U','Refrigeration',COLORS[2],'..')]:
            values=[r[metric] for r in macro]
            ax.barh(methods,values,left=left,label=label,color=color,hatch=hatch)
            left=[a+b for a,b in zip(left,values)]
        ax.set_xlabel('Equivalent loss cost (U)');ax.set_ylabel('Method');ax.invert_yaxis()
        ax.set_title(title);ax.legend(loc='upper center',bbox_to_anchor=(.5,1.26),ncol=3,frameon=False)
        ax.grid(axis='x',alpha=.18);ax.set_axisbelow(True)
        save(fig,panel+'_costs',caption+' Distance coefficient is 1 U/km. Components sum to equivalent loss cost.',
             'geometry_equal_weight.csv',[panel])

        curve=[r for r in tables['anytime_geometry_equal_weight'] if r['panel']==panel]
        if any(r['net_benefit_U'] is not None for r in curve):
            fig,ax=plt.subplots(figsize=(3.55,2.8),layout='constrained')
            for i,method in enumerate(methods):
                rows=sorted([r for r in curve if r['method']==method],key=lambda r:r['seconds'])
                ax.plot([r['seconds'] for r in rows],[float('nan') if r['net_benefit_U'] is None else r['net_benefit_U'] for r in rows],
                        label=method,color=COLORS[i%len(COLORS)],marker=MARKERS[i%len(MARKERS)],
                        ls=['-','--',':','-.'][i%4],ms=3,lw=1)
            ax.set(xscale='log',xlabel='Online budget (s)',ylabel='Geometry-equal net benefit (U)',title=title)
            ax.set_xticks([1,10,60],labels=['1','10','60']);ax.ticklabel_format(axis='y',style='plain',useOffset=False)
            ax.grid(alpha=.18);ax.legend(frameon=False,loc='upper left',bbox_to_anchor=(1,1))
            save(fig,panel+'_anytime',caption+' Points are archived 1/10/60 s endpoints; segments only guide the eye. Missing endpoints break the line.',
                 'anytime_geometry_equal_weight.csv',[panel])

        pairs=[r for r in tables['paired_by_instance'] if r['panel']==panel and r['delta_net_benefit_U'] is not None
               and (r['left']=='MASKCO-base' or r['left']=='ALNS')]
        contrasts=sorted({(r['left'],r['right']) for r in pairs})
        if contrasts:
            fig,axes=plt.subplots(len(contrasts),1,figsize=(7.2,max(2.2,1.8*len(contrasts))),layout='constrained',squeeze=False)
            for j,(lhs,rhs) in enumerate(contrasts):
                rows=sorted([r for r in pairs if r['left']==lhs and r['right']==rhs],key=lambda r:(r['fold'],r['instance']))
                ax=axes[j,0];ax.axhline(0,color='#777777',lw=.7)
                for i,g in enumerate(['C2','R','RC','C1']):
                    points=[(k,r) for k,r in enumerate(rows) if r['geometry']==g]
                    if points:ax.scatter([k for k,r in points],[r['delta_net_benefit_U'] for k,r in points],
                                         color=COLORS[i],marker=MARKERS[i],s=15,label=g)
                ax.set_xticks(range(len(rows)),[r['instance'] for r in rows],rotation=90 if len(rows)>10 else 0)
                ax.set(ylabel=f'{lhs} - {rhs} (U)',xlabel='Archived instance',title=title)
                ax.grid(axis='y',alpha=.18);ax.legend(frameon=False,ncol=4,loc='upper left',bbox_to_anchor=(1,1))
            save(fig,panel+'_paired',caption+' Each point is one instance after averaging its repetitions; colors denote geometry.',
                 'paired_by_instance.csv',[panel])

        geometry=[r for r in tables['per_geometry'] if r['panel']==panel and r['net_benefit_U'] is not None
                  and r['objective']=='publication_net_benefit_U']
        if len({r['geometry'] for r in geometry})>1:
            fig,ax=plt.subplots(figsize=(7.2,2.8),layout='constrained')
            labels=['C2','R','RC','C1']
            for i,method in enumerate(methods):
                lookup={r['geometry']:r['net_benefit_U'] for r in geometry if r['method']==method}
                ax.plot(labels,[lookup.get(g,float('nan')) for g in labels],label=method,color=COLORS[i],marker=MARKERS[i],ls=['-','--',':'][i%3],lw=1)
            ax.set(xlabel='Geometry group',ylabel='Within-geometry mean net benefit (U)',title=title)
            ax.ticklabel_format(axis='y',style='plain',useOffset=False);ax.grid(alpha=.18);ax.legend(frameon=False,bbox_to_anchor=(1,1))
            save(fig,panel+'_geometry',caption,'per_geometry.csv',[panel])

    # Controls and failed attempts get status plots, without a fabricated U bar.
    statuses=tables['source_batch_summary']
    shown=[r for r in statuses if r['objective']=='distance_proxy']
    if shown:
        fig,ax=plt.subplots(figsize=(7.2,2.8),layout='constrained')
        labels=[r['method']+' / '+r['source_batch'] for r in shown]
        for key,label,color,leftkey in [('infeasible_cells','Hard infeasible',COLORS[1],None),
                ('failed_cells','Runtime failed',COLORS[0],'infeasible_cells')]:
            # Failure and infeasibility may overlap; plot separately rather than stack counts.
            pos=[i+(-.16 if key=='infeasible_cells' else .16) for i in range(len(shown))]
            ax.barh(pos,[r[key] for r in shown],height=.3,label=label,color=color)
        ax.set_yticks(range(len(shown)),labels);ax.invert_yaxis()
        ax.set(xlabel='Recorded attempts (count)',ylabel='Distance proxy batch',title='Frozen-constraint status of distance controls')
        ax.legend(frameon=False,bbox_to_anchor=(1,1));ax.grid(axis='x',alpha=.18);ax.set_axisbelow(True)
        save(fig,'distance_controls_status','Distance proxies remain outside full-objective rankings. U is null for invalid outputs; runtime failure and hard infeasibility counts are separate.',
             'source_batch_summary.csv',sorted({r['panel'] for r in shown}))
    (out/'figure_index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'figure_captions.md').write_text('\n\n'.join(f"**{r['figure']}**\n\n{r['caption']}\n\nData: `{r['table']}`." for r in index)+'\n',encoding='utf-8')
