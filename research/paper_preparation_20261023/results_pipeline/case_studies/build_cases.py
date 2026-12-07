"""Explain independently audited archived MASKCO/ALNS routes without solving or rescheduling."""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from pipeline import ROOT, EXT, CROSS, read, save, csvout

METHODS=('maskco_base','alns')
LABELS={'maskco_base':'MASKCO-base','alns':'ALNS'}
COLORS=['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9','#000000','#777777','#8C564B']


def rel(p):return Path(p).resolve().relative_to(ROOT).as_posix()


def close(a,b,label,checks):
    assert math.isclose(a,b,rel_tol=0,abs_tol=1e-6),(label,a,b)
    checks[label.split(':')[0]]+=1


def select_candidates(tables):
    candidates=[r for r in tables['paired_by_instance'] if r['panel']=='crossfold_v3_development'
                and r['left']=='MASKCO-base' and r['right']=='ALNS' and r['complete']]
    def pick(rows):
        median=statistics.median(r['delta_net_benefit_U'] for r in rows)
        row=min(rows,key=lambda r:(round(abs(r['delta_net_benefit_U']-median),8),r['instance']))
        return row,median
    selected=[]
    for label,subset in [('overall_median',candidates),
                          ('positive_median',[r for r in candidates if r['delta_net_benefit_U']>1e-7]),
                          ('nonpositive_median',[r for r in candidates if r['delta_net_benefit_U']<=1e-7])]:
        row,median=pick(subset)
        selected.append(dict(selection=label,case=row['instance'],fold=row['fold'],
                       delta_U=row['delta_net_benefit_U'],subset_n=len(subset),subset_median_delta_U=median))
    return candidates,selected


def changed_components(routes):
    parent={i:i for i in range(1,101)}
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for rs in routes.values():
        for r in rs:
            for i in r['route'][1:]:parent[find(i)]=find(r['route'][0])
    result=defaultdict(list)
    for i in parent:result[find(i)].append(i)
    return sorted(result.values(),key=lambda ids:min(ids))


def extract_case(case,selection,tables,details,config,out,checks):
    records={method:next(r for r in tables['per_record'] if r['panel']=='crossfold_v3_development'
                      and r['instance']==case and r['method']==LABELS[method]) for method in METHODS}
    raw={m:read(ROOT/r['raw_path']) for m,r in records.items()}
    a,b=raw['maskco_base'],raw['alns']
    assert a['task']==b['task'] and a['timing']['budget_s']==b['timing']['budget_s']==60
    assert not a['formal_experiment'] and not b['formal_experiment']
    assert records['maskco_base']['training_seed']==1000
    assert records['maskco_base']['search_seed']==records['alns']['search_seed']==1000
    assert all(r['valid_budget_result'] for r in records.values())
    audit=read(CROSS/'crossfold_audit.json')
    assert audit['status']=='COMPLETE_AUDITED_DEVELOPMENT_PANEL' and not audit['missing_cells'] and not audit['failures']
    # The registered panel contains distinct method processes. Verify both source jobs are in it.
    runtime=read(CROSS/'corrective_runtime_v2.json')
    jobs={j['label']:j for j in runtime['jobs']}
    for m,r in records.items():
        job=jobs[r['source_batch']]
        assert job['fold']==selection['fold'] and audit['jobs'][r['source_batch']]['exit_code']==0
    original=EXT/config['dataset']['root']/(case+'.txt')
    nodes=[list(map(float,line.split())) for line in original.read_text().splitlines() if line.strip()]
    assert len(nodes)==101 and [int(n[0]) for n in nodes]==list(range(101))
    node={int(n[0]):n for n in nodes}
    price=config['money']['reference_value_U_per_kg']
    nominal=price*sum(n[3] for n in nodes)
    rate=60*config['quality']['profiles']['main_Product1']['k_ref_per_s']
    assert config['quality']['T_cabin_K']==config['quality']['T_ref_K']
    detail_indices={m:next(i for i,d in enumerate(details) if d['case']==case and d['method']==m and d['fold']==selection['fold']) for m in METHODS}
    routes={m:details[i]['routes'] for m,i in detail_indices.items()}
    route_rows=[];stops=[];bycustomer={};metric_rows=[]
    for method,rs in routes.items():
        assert [r['route'] for r in rs]==raw[method]['routes']
        assert sorted(i for r in rs for i in r['route'])==list(range(1,101))
        for j,r in enumerate(rs):
            routeid=('M' if method=='maskco_base' else 'A')+f'{j+1:02d}'
            r['route_id']=routeid
            assert [s['customer'] for s in r['stops']]==r['route']
            rr=dict(case=case,method=LABELS[method],route_id=routeid,sequence=[0]+r['route']+[0],
                  departure_min=r['departure'],return_min=r['returned'],duration_min=r['returned']-r['departure'],
                  load_kg=sum(node[i][3] for i in r['route']),distance_km=r['distance'],
                  delivered_value_U=r['revenue'],quality_loss_value_U=price*sum(node[i][3] for i in r['route'])-r['revenue'],
                  refrigeration_cost_U=r['refrigeration_cost'],net_benefit_U=r['net_benefit'],
                  waiting_min=sum(s['wait'] for s in r['stops']),
                  detail_pointer=f"/{detail_indices[method]}/routes/{j}",raw_path=records[method]['raw_path'],
                  audit_detail_source=rel(CROSS/'independent_route_details.json'))
            route_rows.append(rr)
            distances=sum(math.dist(node[u][1:3],node[v][1:3]) for u,v in zip(rr['sequence'],rr['sequence'][1:]))
            close(distances,r['distance'],'coordinate_distance:'+routeid,checks)
            close(rr['duration_min']*config['money']['refrigeration']['cost_U_per_vehicle_min'],r['refrigeration_cost'],'archived_cold:'+routeid,checks)
            revenue=0
            previous_completion=r['departure'];previous_customer=0
            for position,s in enumerate(r['stops'],1):
                i=s['customer'];n=node[i]
                age=s['completion']-r['departure']
                close(s['start']-s['arrival'],s['wait'],'archived_wait:'+str(i),checks)
                close(s['completion']-s['start'],n[6],'archived_service:'+str(i),checks)
                close(s['quality'],1-rate*age,'archived_quality:'+str(i),checks)
                close(s['arrival']-previous_completion,math.dist(node[previous_customer][1:3],n[1:3])/config['routing']['speed_km_per_min'],
                      'archived_arc_time:'+str(i),checks)
                revenue+=price*n[3]*s['quality']
                row=dict(case=case,method=LABELS[method],route_id=routeid,position=position,customer=i,
                      x_original=n[1],y_original=n[2],demand_kg=n[3],window_open_min=n[4],window_close_min=n[5],
                      service_min=n[6],departure_min=r['departure'],arrival_min=s['arrival'],start_min=s['start'],
                      completion_min=s['completion'],waiting_min=s['wait'],transport_age_min=age,
                      quality=s['quality'],quality_loss_value_U=price*n[3]*(1-s['quality']),
                      route_sequence=r['route'],detail_pointer=f'/{detail_indices[method]}/routes/{j}/stops/{position-1}',
                      raw_path=records[method]['raw_path'],audit_detail_source=rel(CROSS/'independent_route_details.json'))
                stops.append(row);bycustomer[(method,i)]=row
                previous_completion=s['completion'];previous_customer=i
            close(revenue,r['revenue'],'archived_route_revenue:'+routeid,checks)
        final=raw[method]['final']
        for metric,field in [('net_benefit_U','net_benefit'),('distance_km','distance'),('refrigeration_cost_U','refrigeration_cost')]:
            close(sum(r[field] for r in rs),final[metric],'final_route_sum:'+metric,checks)
        close(nominal-sum(r['revenue'] for r in rs),final['quality_loss_value_U'],'final_quality_loss:'+method,checks)
        close(len(rs),final['used_vehicles'],'final_vehicle_count:'+method,checks)
        metric_rows.append(dict(case=case,method=LABELS[method],**{m:final[m] for m in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles')},
                      waiting_min=sum(s['waiting_min'] for s in stops if s['method']==LABELS[method]),
                      vehicle_duration_min=sum(r['returned']-r['departure'] for r in rs),raw_path=records[method]['raw_path']))
    customer_pairs=[]
    for i in range(1,101):
        left,right=bycustomer[('maskco_base',i)],bycustomer[('alns',i)]
        row=dict(case=case,customer=i,demand_kg=left['demand_kg'])
        for key in ('route_id','route_sequence','departure_min','arrival_min','start_min','completion_min','waiting_min','transport_age_min','quality','quality_loss_value_U'):
            row['MASKCO_'+key]=left[key];row['ALNS_'+key]=right[key]
            if isinstance(left[key],(float,int)):row['delta_'+key]=left[key]-right[key]
        row['quality_value_gain_U']=price*left['demand_kg']*(left['quality']-right['quality'])
        row['MASKCO_detail_pointer']=left['detail_pointer'];row['ALNS_detail_pointer']=right['detail_pointer']
        customer_pairs.append(row)
    components=[]
    for j,ids in enumerate(changed_components(routes),1):
        rr={m:[r for r in route_rows if r['method']==LABELS[m] and set(r['sequence'][1:-1]).issubset(ids)] for m in METHODS}
        c=dict(case=case,component_id=f'G{j:02d}',customers=ids,n_customers=len(ids),
               MASKCO_routes=[r['route_id'] for r in rr['maskco_base']],ALNS_routes=[r['route_id'] for r in rr['alns']],
               unchanged=(sorted(r['sequence'] for r in rr['maskco_base'])==sorted(r['sequence'] for r in rr['alns'])))
        for metric in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','waiting_min','duration_min'):
            for m in METHODS:c[LABELS[m]+'_'+metric]=sum(r[metric] for r in rr[m])
            c['delta_'+metric]=c['MASKCO-base_'+metric]-c['ALNS_'+metric]
        c['quality_contribution_U']=-c['delta_quality_loss_value_U']
        c['distance_contribution_U']=-config['money']['distance_U_per_km']*c['delta_distance_km']
        c['cold_contribution_U']=-c['delta_refrigeration_cost_U']
        close(c['delta_net_benefit_U'],sum(c[k] for k in ('quality_contribution_U','distance_contribution_U','cold_contribution_U')),
              'component_accounting:'+c['component_id'],checks)
        components.append(c)
    components.sort(key=lambda c:(-abs(c['delta_net_benefit_U']),c['component_id']))
    focus=next(c for c in components if not c['unchanged'])
    totals={r['method']:r for r in metric_rows}
    delta={m:totals['MASKCO-base'][m]-totals['ALNS'][m] for m in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','waiting_min','vehicle_duration_min')}
    close(delta['net_benefit_U'],selection['delta_U'],'paired_summary_match:'+case,checks)
    close(sum(c['delta_net_benefit_U'] for c in components),delta['net_benefit_U'],'component_solution_sum:'+case,checks)
    close(sum(c['quality_value_gain_U'] for c in customer_pairs),-delta['quality_loss_value_U'],'customer_quality_sum:'+case,checks)
    focuscustomers=[r for r in customer_pairs if r['customer'] in focus['customers']]
    chosen=[]
    for key,reverse in [('quality_value_gain_U',True),('quality_value_gain_U',False),('delta_waiting_min',True)]:
        s=sorted(focuscustomers,key=lambda r:((-r[key] if reverse else r[key]),r['customer']))[0]
        if s['customer'] not in chosen:chosen.append(s['customer'])
    globalgain=max(customer_pairs,key=lambda r:(r['quality_value_gain_U'],-r['customer']))
    if globalgain['customer'] not in chosen:chosen.append(globalgain['customer'])
    caseout=out/case;caseout.mkdir()
    for name,rows in [('metrics',metric_rows),('routes',route_rows),('customer_schedule',stops),
                      ('customer_pairs',customer_pairs),('route_components',components),
                      ('coordinates',[dict(customer=int(n[0]),x=n[1],y=n[2],demand_kg=n[3],window_open_min=n[4],window_close_min=n[5],service_min=n[6],original_source=rel(original)) for n in nodes])]:
        csvout(caseout/(name+'.csv'),rows)
    case_data=dict(case=case,selection=selection,paired_panel='crossfold_v3_development',fold=selection['fold'],
             original_coordinates=rel(original),model_config=rel(EXT/'configs/static_delivery/publication_model_v1.json'),
             raw_paths={m:r['raw_path'] for m,r in records.items()},
             source_jobs={m:r['source_batch'] for m,r in records.items()},
             hardware={m:r['hardware'] for m,r in records.items()},
             task=a['task'],search_seed=1000,training_seed_MASKCO=1000,budget_s=60,
             metrics=metric_rows,delta_MASKCO_minus_ALNS=delta,components=components,
             focused_component=focus['component_id'],illustrated_customers=chosen,
             routes=route_rows,customer_pairs=customer_pairs,
             evidence_level='AUDITED_ARCHIVED_DEVELOPMENT_ROUTES; timing/quality derived only from archived records',
             audit_source=rel(CROSS/'crossfold_audit.json'),detail_source=rel(CROSS/'independent_route_details.json'))
    save(caseout/'case_data.json',case_data)
    plot_case(case_data,nodes,caseout,config)
    return case_data


def plot_case(data,nodes,out,config):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    case=data['case'];node={int(n[0]):n for n in nodes}
    focus=next(c for c in data['components'] if c['component_id']==data['focused_component'])
    featured=set(focus['customers'])
    xmin,xmax=min(n[1] for n in nodes),max(n[1] for n in nodes)
    ymin,ymax=min(n[2] for n in nodes),max(n[2] for n in nodes)
    def export(fig,name):
        for ext in ('png','pdf','svg'):fig.savefig(out/(name+'.'+ext),dpi=300,bbox_inches='tight',facecolor='white')
        plt.close(fig)
    for focused in (False,True):
        fig,axes=plt.subplots(1,2,figsize=(7.2,4.2 if not focused else 4.9),layout='constrained')
        for ax,method in zip(axes,['MASKCO-base','ALNS']):
            routes=[r for r in data['routes'] if r['method']==method]
            highlighted=[r for r in routes if set(r['sequence'][1:-1]).issubset(featured)]
            if not focused:
                for r in routes:
                    sequence=r['sequence'];ax.plot([node[i][1] for i in sequence],[node[i][2] for i in sequence],color='#c4c4c4',lw=.55,zorder=1)
                ax.scatter([n[1] for n in nodes[1:]],[n[2] for n in nodes[1:]],s=7,c='#555555',zorder=2)
            for j,r in enumerate(highlighted):
                sequence=r['sequence'];color=COLORS[j%len(COLORS)] if focused else '#0072B2'
                ax.plot([node[i][1] for i in sequence],[node[i][2] for i in sequence],lw=1 if focused else .8,
                        color=color,label=r['route_id'],ls=['-','--',':'][j%3] if focused else '-',zorder=3)
                if focused:
                    for u,v in zip(sequence,sequence[1:]):
                        x,y=node[u][1:3];dx,dy=node[v][1]-x,node[v][2]-y
                        ax.annotate('',xy=(x+.64*dx,y+.64*dy),xytext=(x+.48*dx,y+.48*dy),
                            arrowprops=dict(arrowstyle='->',color=color,lw=.7),zorder=4)
            ids=featured if focused else set(data['illustrated_customers'])
            for i in sorted(ids):
                ax.scatter(node[i][1],node[i][2],s=10,c='black',zorder=5)
                ax.annotate(str(i),(node[i][1],node[i][2]),xytext=(3,3),textcoords='offset points',fontsize=6.5,zorder=6)
            ax.scatter(node[0][1],node[0][2],marker='*',s=65,c='black',zorder=7)
            ax.annotate('0',(node[0][1],node[0][2]),xytext=(4,-9),textcoords='offset points',fontsize=7)
            displaynodes=[node[i] for i in featured|{0}] if focused else nodes
            bounds=(min(n[1] for n in displaynodes)-10,max(n[1] for n in displaynodes)+10,
                    min(n[2] for n in displaynodes)-10,max(n[2] for n in displaynodes)+10)
            ax.set(xlim=bounds[:2],ylim=bounds[2:],xlabel='Original x coordinate (km)',ylabel='Original y coordinate (km)',title=method)
            ax.set_aspect('equal');ax.grid(alpha=.12)
            if focused:ax.legend(ncol=3,fontsize=6.5,frameon=False,loc='upper center',bbox_to_anchor=(.5,-.23))
        fig.suptitle(f'{case} | '+(f"closed customer group {focus['component_id']}" if focused else 'all 100 customers; focused group in blue'),fontsize=10)
        export(fig,'focused_routes' if focused else 'all_routes')
    metrics=data['metrics'];delta=data['delta_MASKCO_minus_ALNS']
    fig,axes=plt.subplots(1,3,figsize=(7.2,2.8),layout='constrained')
    for ax,field,ylabel in [(axes[0],'net_benefit_U','Net benefit (U)'),(axes[2],'used_vehicles','Vehicles (count)')]:
        ax.bar(['MASKCO','ALNS'],[r[field] for r in metrics],color=[COLORS[0],COLORS[1]],width=.6)
        ax.set_ylabel(ylabel);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
        for j,r in enumerate(metrics):ax.text(j,r[field],f"{r[field]:.1f}" if field!='used_vehicles' else str(r[field]),ha='center',va='bottom',fontsize=7)
        ax.margins(y=.14);ax.ticklabel_format(axis='y',style='plain',useOffset=False)
    bottom=[0,0]
    for field,label,color,hatch in [('quality_loss_value_U','Quality loss',COLORS[0],''),('distance_km','Distance cost',COLORS[1],'//'),('refrigeration_cost_U','Refrigeration',COLORS[2],'..')]:
        values=[r[field] for r in metrics];axes[1].bar(['MASKCO','ALNS'],values,bottom=bottom,color=color,label=label,hatch=hatch,width=.6)
        bottom=[a+b for a,b in zip(bottom,values)]
    axes[1].set_ylabel('Equivalent loss cost (U)');axes[1].legend(frameon=False,fontsize=6,loc='upper center',bbox_to_anchor=(.5,1.32))
    fig.suptitle(f"{case} | MASKCO minus ALNS = {delta['net_benefit_U']:+.3f} U",fontsize=9)
    export(fig,'outcome_decomposition')
    contributions=[-delta['quality_loss_value_U'],-delta['distance_km'],-delta['refrigeration_cost_U'],delta['net_benefit_U']]
    fig,ax=plt.subplots(figsize=(5,2.65),layout='constrained')
    ax.barh(['Quality value effect','Distance cost effect','Refrigeration effect','Net benefit difference'],contributions,
            color=[COLORS[0],COLORS[1],COLORS[2],'#555555'])
    ax.axvline(0,c='black',lw=.6);ax.invert_yaxis();ax.set(xlabel='Contribution to MASKCO minus ALNS (U)',title=case)
    for i,value in enumerate(contributions):ax.annotate(f'{value:+.3f}',(value,i),xytext=(4 if value>=0 else -4,0),
            textcoords='offset points',ha='left' if value>=0 else 'right',va='center',fontsize=7)
    ax.margins(x=.25);export(fig,'difference_accounting')
    ids=data['illustrated_customers'];lookup={r['customer']:r for r in data['customer_pairs']}
    fig,ax=plt.subplots(figsize=(7.2,max(2.8,len(ids)*.65)),layout='constrained')
    for j,i in enumerate(ids):
        r=lookup[i]
        for k,prefix,color in [(0,'MASKCO',COLORS[0]),(1,'ALNS',COLORS[1])]:
            y=2*j+k;dep=r[prefix+'_departure_min'];arrival=r[prefix+'_arrival_min'];start=r[prefix+'_start_min'];completion=r[prefix+'_completion_min']
            ax.plot([dep,completion],[y,y],c=color,lw=2)
            ax.scatter([dep,arrival,start,completion],[y]*4,c=color,s=[16,12,14,20],marker='o',zorder=3)
            if start>arrival+1e-7:ax.plot([arrival,start],[y,y],c='#111111',lw=4)
            ax.annotate(f"age {r[prefix+'_transport_age_min']:.1f} min; q={r[prefix+'_quality']:.4f}",
                 (completion,y),xytext=(5,0),textcoords='offset points',va='center',fontsize=6.5)
    ax.set_yticks(range(2*len(ids)),[f'{i} / {m}' for i in ids for m in ['MASKCO','ALNS']]);ax.invert_yaxis()
    ax.set(xlabel='Archived model time (min; no clock-of-day conversion)',ylabel='Customer / method',title=case+' | own-route dispatch to service completion')
    ax.margins(x=.2);ax.grid(axis='x',alpha=.15)
    ax.legend(handles=[Patch(color=COLORS[0],label='MASKCO-base'),Patch(color=COLORS[1],label='ALNS'),Patch(color='black',label='Waiting at shown customer')],frameon=False,fontsize=7,loc='upper center',bbox_to_anchor=(.5,1.24),ncol=3)
    export(fig,'archived_timing')


def captions(cases,out):
    index=[]
    for case in cases:
        name=case['case'];focus=case['focused_component']
        texts={
            'all_routes':f'{name}原100客户路线对照。两侧使用同一原始坐标与坐标范围；0为仓库，灰线为全部归档路线，蓝线突出闭合客户组{focus}。仅对解释中使用的客户标注编号。交叉线不表示新增路口或客户。',
            'focused_routes':f'{name}的闭合客户组{focus}。两侧展示同一客户集合的全部原有路线，箭头为原有向访问顺序，M/A编号对应routes.csv。视窗缩放至该客户组及仓库，原始坐标值保持。颜色在各侧仅区分路线，不表示跨方法配对的车辆。',
            'outcome_decomposition':f'{name}两方法的原始总净效益、等价损失费用分解和车辆数。费用分解包括品质价值损失、距离费用和制冷费用；距离系数为1 U/km。车辆启用费用在当前模型中为0。',
            'difference_accounting':f'{name}的MASKCO-base−ALNS净效益差会计分解。三个分量分别为−Δ品质价值损失、−Δ距离费用、−Δ制冷费用，其和等于Δ净效益；正值有利于MASKCO-base。',
            'archived_timing':f'{name}选定客户的归档时刻。彩线从本车出库延伸至该客户服务完成；圆点依次标记出库、到达、服务开始与完成，重合点表示记录时刻相同。黑段仅表示该客户处等待；出库至该客户到达区间还包含前序行驶、等待与服务。标注货龄为本车出库至完成之差，q为归档完成品质。时间为模型min，不转换实际钟点。'}
        for figure,text in texts.items():index.append(dict(case=name,figure=figure,caption=text,
            source_tables=[f'{name}/metrics.csv',f'{name}/routes.csv',f'{name}/customer_schedule.csv',f'{name}/customer_pairs.csv',f'{name}/route_components.csv'],
            files=[f'{name}/{figure}.{extension}' for extension in ('pdf','svg','png')]))
    save(out/'figure_index.json',index)
    (out/'figure_captions.md').write_text('\n\n'.join(f"**{r['case']}/{r['figure']}**\n\n{r['caption']}" for r in index)+'\n',encoding='utf-8')


def concise_text(cases,out):
    lookup={r['case']:r for r in cases}
    p=lookup['r105'];n=lookup['r101'];t=lookup['r205']
    def customer(case,i):return next(r for r in case['customer_pairs'] if r['customer']==i)
    c=customer(p,22);g=next(r for r in n['components'] if r['component_id']==n['focused_component'])
    c17=customer(n,17)
    text=['# 论文案例段落','',
        '为解释固定冷链适配的方案差异，从同一v3开发批次的47个已审计MASKCO-base与ALNS配对中，分别选取全体差值、正差子集和非正差子集的中位数附近实例r205、r105和r101。两方法在每例使用相同原始100客户数据、main_Product1动力学、80%品质下限、名义货值和60 s在线预算；神经方法使用单GPU与单CPU，ALNS使用同服务器单CPU。选例规则保留不占优表现，属于结果可见后的描述性案例分析。',
        '',f"在正差典型r105中，MASKCO-base相对ALNS的品质价值损失减少{-p['delta_MASKCO_minus_ALNS']['quality_loss_value_U']:.3f} U，同时增加距离费用{p['delta_MASKCO_minus_ALNS']['distance_km']:.3f} U和制冷费用{p['delta_MASKCO_minus_ALNS']['refrigeration_cost_U']:.3f} U，最终净效益提高{p['delta_MASKCO_minus_ALNS']['net_benefit_U']:.3f} U。客户22由ALNS的0→72→75→22→41→0改为MASKCO-base的0→22→41→74→0；其服务完成时刻从{c['ALNS_completion_min']:.3f} min延后至{c['MASKCO_completion_min']:.3f} min，但车辆出库从{c['ALNS_departure_min']:.3f} min延后至{c['MASKCO_departure_min']:.3f} min，运输货龄因而从{c['ALNS_transport_age_min']:.3f} min缩短至{c['MASKCO_transport_age_min']:.3f} min，品质由{c['ALNS_quality']:.6f}升至{c['MASKCO_quality']:.6f}。该直接观察说明，在当前以各车出库为货龄起点的模型中，绝对服务完成更晚仍可对应更高品质。",
        '',f"总体中位表现r205呈现相反的经济取舍：MASKCO-base获得{-t['delta_MASKCO_minus_ALNS']['quality_loss_value_U']:.3f} U品质价值收益，但额外距离与制冷费用合计{t['delta_MASKCO_minus_ALNS']['distance_km']+t['delta_MASKCO_minus_ALNS']['refrigeration_cost_U']:.3f} U，净效益低于ALNS {abs(t['delta_MASKCO_minus_ALNS']['net_benefit_U']):.3f} U。其差额最大的24客户闭合组在两方案下均无客户等待，但分组与访问顺序不同，表明此处差距不能归为等待减少。",
        '',f"在不占优典型r101中，MASKCO-base净效益低于ALNS {abs(n['delta_MASKCO_minus_ALNS']['net_benefit_U']):.3f} U。差额绝对值最大的九客户闭合组贡献{g['delta_net_benefit_U']:.3f} U；两方案均使用三条路线，MASKCO-base在该组却同时承担更高的品质损失、距离与制冷费用。客户17在两方案中的服务完成时刻相同，MASKCO-base车辆出库更早，其运输货龄为{c17['MASKCO_transport_age_min']:.3f} min，高于ALNS的{c17['ALNS_transport_age_min']:.3f} min，品质相应为{c17['MASKCO_quality']:.6f}和{c17['ALNS_quality']:.6f}。",
        '', '这些差额可由归档路线与逐客排程精确对应：品质变化与本车货龄、距离变化与访问安排、制冷变化与各车出库至回仓时长一致。路线分组及访问顺序可能是搜索产生这些差异的机制，但终态记录无法单独识别热图或某次修复动作的因果贡献。案例基于公开数值基准的既有解，不代表企业实车观测；未归档的交通、温度扰动和反事实时刻不作补造。']
    (out/'paper_ready_text.md').write_text('\n'.join(text)+'\n',encoding='utf-8')


def write_text(cases,out,selected,candidates):
    lines=['# 归档配送路线案例分析','',
        '案例来自同一v3跨折开发登记批次的原100客户公开基准路线，使用冻结的main_Product1、最低品质0.8、名义货值以及60秒在线预算。三个选例均属于fold1/R几何；MASKCO-base训练与搜索种子为1000，ALNS搜索种子为1000。神经与经典算法分别由该批次登记的dev20、dev14进程执行，硬件为同服务器单CPU加单RTX5090与单CPU。原运行编号及硬件差异随案例保留。这些是已审计数值基准方案，不是实际企业订单或实车运行观测。',
        '', '选例使用全部47个完整配对：分别取全体差值中位数附近、12个正差中位数附近和35个非正差中位数附近的实例；不按最大收益挑选。选例是结果可见后的描述性分析，具体规则与完整候选表见`selection.md`和`selection_candidates.csv`。',
        '', '|案例|选例角色|MASKCO−ALNS净效益U|品质损失差U|距离差km|制冷差U|车辆数差|','|---|---|---:|---:|---:|---:|---:|']
    roles={'overall_median':'总体中位表现','positive_median':'正差典型表现','nonpositive_median':'不占优典型表现'}
    for d in cases:
        delta=d['delta_MASKCO_minus_ALNS']
        lines.append('|'+d['case']+'|'+roles[d['selection']['selection']]+'|'+'|'.join(f'{delta[k]:+.6f}' for k in ['net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles'])+'|')
    for d in cases:
        case=d['case'];delta=d['delta_MASKCO_minus_ALNS'];focus=d['components'][0]
        totals={r['method']:r for r in d['metrics']};m,a=totals['MASKCO-base'],totals['ALNS']
        lines+=['',f"## {case}：{roles[d['selection']['selection']]}",'',
            f"MASKCO-base和ALNS的总净效益分别为{m['net_benefit_U']:.6f} U和{a['net_benefit_U']:.6f} U，使用{m['used_vehicles']}和{a['used_vehicles']}辆车。MASKCO-base的品质价值损失减少{-delta['quality_loss_value_U']:.6f} U，但距离费用增加{delta['distance_km']:.6f} U、制冷费用增加{delta['refrigeration_cost_U']:.6f} U，三项相抵得到净效益差{delta['net_benefit_U']:+.6f} U。车辆数本身没有另行计费；它通过已记录的行驶、在途品质和车辆制冷时长影响目标。",
            '',f"**直接观察。** 将两种方法共同涉及的客户按完整路线闭合分组后，差额绝对值最大的组为{focus['component_id']}，覆盖{focus['n_customers']}位客户。该组在MASKCO-base中由{', '.join(focus['MASKCO_routes'])}服务，在ALNS中由{', '.join(focus['ALNS_routes'])}服务，净效益差为{focus['delta_net_benefit_U']:+.6f} U；品质价值项贡献{focus['quality_contribution_U']:+.6f} U，距离项{focus['distance_contribution_U']:+.6f} U，制冷项{focus['cold_contribution_U']:+.6f} U。这是同一完整客户集合的会计分解，不将不同载货集合的单条路线直接相减。"]
        for customer in d['illustrated_customers']:
            r=next(r for r in d['customer_pairs'] if r['customer']==customer)
            lines+=['',f"客户{customer}的需求为{r['demand_kg']:.0f} kg。MASKCO-base路线为0→"+'→'.join(map(str,r['MASKCO_route_sequence']))+'→0，ALNS路线为0→'+'→'.join(map(str,r['ALNS_route_sequence']))+f"→0。两种方案的出库时刻为{r['MASKCO_departure_min']:.6f}/{r['ALNS_departure_min']:.6f} min，服务完成时刻为{r['MASKCO_completion_min']:.6f}/{r['ALNS_completion_min']:.6f} min，因而本车出库至完成的货龄为{r['MASKCO_transport_age_min']:.6f}/{r['ALNS_transport_age_min']:.6f} min，完成品质为{r['MASKCO_quality']:.9f}/{r['ALNS_quality']:.9f}。该客户品质价值差为{r['quality_value_gain_U']:+.6f} U，客户处等待为{r['MASKCO_waiting_min']:.6f}/{r['ALNS_waiting_min']:.6f} min。"]
        if case=='r105':
            explanation='客户22在MASKCO-base中绝对完成时刻更晚，但其车辆也更晚出库，因此在途货龄更短、品质更高；客户79在两种方案中的绝对完成时刻相同，品质差异同样来自其各自车辆出库时刻。该记录说明，仅比较绝对送达早晚或总等待不足以解释品质。'
        elif case=='r205':
            explanation='该例总体品质价值收益未能抵消额外距离与制冷费用，属于品质与运输成本之间的实际取舍。差额最大的客户组中，两种方法的客户等待均为零，因而不能将该组差距解释为减少等待；路线分组和顺序形成的出库及在途时间差才是需要同时查看的记录。'
        else:
            route=next(r for r in d['routes'] if r['method']=='MASKCO-base' and r['sequence']==[0,36,47,46,17,0])
            explanation=f"差额最大的客户组使用相同数量的路线，MASKCO-base却同时出现较高品质损失、距离和制冷费用。其0→36→47→46→17→0路线累计等待{route['waiting_min']:.6f} min，而ALNS的同客户闭合集合采用三条不同分组路线；该组的路线总等待差需要连同不同出库时刻、前序服务和行驶一起解释，不能只据某客户的零等待判断货龄。"
        lines+=['',f'**模型内解释与原因推测。** {explanation} 品质与货龄的联系、费用加总是冻结模型下可直接核对的关系。分组与顺序更合理可能是这些终态差异的搜索层原因，但终态路线不能证明热图、某次移除或修复操作单独造成了收益；本案例不把这种机制推测当成已识别的因果效应。',
                '',f"图：[{case}全部路线]({case}/all_routes.png)、[{case}闭合客户组]({case}/focused_routes.png)、[{case}结果分解]({case}/outcome_decomposition.png)、[{case}差额构成]({case}/difference_accounting.png)、[{case}归档时刻]({case}/archived_timing.png)。详细有向序列见`{case}/routes.csv`，全部100位客户的成对时刻见`{case}/customer_pairs.csv`。"]
    lines+=['','## 数据与解释范围','',
        '所有出库、到达、服务开始、完成、等待和品质均取自已存在的独立审计明细。货龄、品质价值差、闭合客户组差额及金额加总由这些记录做算术派生；没有补排程或重新评价、求解路线。图中0为原仓库，M/A编号仅表示归档路线在本案例中的序号，不是实车标识。原始坐标直接绘制，箭头遵循归档的有向访问顺序。',
        '', '这些min时刻是模型时间轴，原记录没有实际日历时分、交通拥堵、门开温升或车载传感器记录；不能解释为实测配送日，也不能把品质价值差解释为实际市场利润。共同固定项、车辆启用成本均不在冻结目标中。',
        '', '当前资料能将总差额精确定位到完整客户组、具体路线与客户的品质记录，但不能提供保持其他安排不变的反事实比较，也不能估计换一路线后的独立因果效应。单开发种子的选例不替代重复评估或统计检验。']
    (out/'paper_case_analysis.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--summary-run',type=Path,default=HERE.parent/'runs/delivery_01')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();out=args.out.resolve()
    if not out.is_relative_to(HERE):raise ValueError('Output must stay under case_studies')
    out.mkdir(parents=True,exist_ok=False)
    os.environ['MPLCONFIGDIR']=str(out/'matplotlib_cache')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.labelsize':8,'axes.titlesize':9,
                         'xtick.labelsize':7,'ytick.labelsize':7,'axes.spines.top':False,'axes.spines.right':False,
                         'svg.fonttype':'none','pdf.fonttype':42})
    tables=read(args.summary_run/'tables.json')
    candidates,selected=select_candidates(tables)
    details=read(CROSS/'independent_route_details.json')
    config=read(EXT/'configs/static_delivery/publication_model_v1.json')
    checks=defaultdict(int)
    cases=[extract_case(s['case'],s,tables,details,config,out,checks) for s in selected]
    candidates.sort(key=lambda r:(r['delta_net_benefit_U'],r['instance']))
    csvout(out/'selection_candidates.csv',[dict(rank=i+1,case=r['instance'],fold=r['fold'],delta_U=r['delta_net_benefit_U'],
             selected_roles=[s['selection'] for s in selected if s['case']==r['instance']],raw_paths=r['raw_paths']) for i,r in enumerate(candidates)])
    save(out/'selection.json',dict(panel='crossfold_v3_development',candidates=len(candidates),
             rule='nearest median of all, strictly-positive (>1e-7 U), and nonpositive subsets; ties at 8-decimal distance use lexicographic case ID',
             result_visible_selection=True,selected=selected))
    rows=['# 选例规则','',
          '候选范围为已有v3跨折开发面板的47个已审计MASKCO-base−ALNS配对。相同实例、模型、条件、种子和在线预算必须一致；原登记将两种方法进程纳入同一批次，来源运行编号仍分别保留。repeat03不作为候选。',
          '', '采用三个固定角色：全体差值的中位表现、正差子集的中位表现、非正差子集的中位表现。取最接近相应中位差值的实例；距离在小数点后8位相同，则取实例编号字典序较小者。该规则在本次案例解释时制定，属于结果可见后的描述性选例。',
          '', '|角色|子集数量|子集中位差U|选中实例|选中差U|','|---|---:|---:|---|---:|']
    for s in selected:rows.append(f"|{s['selection']}|{s['subset_n']}|{s['subset_median_delta_U']:.9f}|{s['case']}|{s['delta_U']:.9f}|")
    rows+=['','路线解释以完整客户集合为单位。将两方案中同车的客户连接，得到彼此不重叠的闭合客户组；每组在两种方案下都包含完整路线，组间不共享客户。各组ΔU严格加总为总ΔU。按|ΔU|最大的改变组绘制局部图，客户时序图展示该组品质价值增益最大、最小、等待增量最大客户，再加全例品质增益最大客户，去重。未按图形美观或收益最大值换例。']
    (out/'selection.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    write_text(cases,out,selected,candidates)
    concise_text(cases,out)
    captions(cases,out)
    save(out/'validation.json',dict(status='PASS_ARCHIVED_CASE_ACCOUNTING',cases=[c['case'] for c in cases],checks=dict(checks),
               solver_calls=0,schedule_reconstruction_calls=0,route_evaluator_calls=0,coordinate_transform='none',
               archived_routes=sum(len(c['routes']) for c in cases),archived_stops=600,figures=15))
    save(out/'cases.json',cases)
    print(json.dumps(dict(output=str(out),selected=selected,checks=dict(checks)),ensure_ascii=False))


if __name__=='__main__':main()
