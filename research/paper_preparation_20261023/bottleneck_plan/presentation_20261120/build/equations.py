from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

b=Path(__file__).resolve().parent/'equations'
b.mkdir(exist_ok=True)
plt.rcParams.update({'mathtext.fontset':'stix','svg.fonttype':'path','text.color':'#18334B'})
expressions={
    'objective':r'$\max\ U=\sum_{i=1}^{n}m_iPq_i-c_{\mathrm{d}}\sum_{r\in\mathcal{R}}D_r-c_{\mathrm{f}}\sum_{r\in\mathcal{R}}(t_r^{\mathrm{return}}-t_r^{\mathrm{dep}})$',
    'ce':r'$\mathcal{L}_{\mathrm{CE}}=-\frac{1}{100}\sum_{i=1}^{100}\sum_{j=0}^{100}Y_{ij}\log P_{ij}$',
    'score':r'$S_{ij}=\frac{16}{256}\,z_i^\top z_j,\quad P_{ij}=\mathrm{softmax}_j(S_{ij})$',
}
for name,value in expressions.items():
    fig=plt.figure(figsize=(14,1.3))
    fig.text(.02,.5,value,fontsize=32,va='center')
    fig.savefig(b/(name+'.svg'),transparent=True,bbox_inches='tight',pad_inches=.04)
    plt.close(fig)
print('Saved three vector equations')
