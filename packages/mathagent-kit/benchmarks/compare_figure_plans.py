"""Replay the identical named-figure prompts on a kit selected by --kit.

Writes a decision trace and Matplotlib renderings on the same measurements.
The plots are adaptations of the returned families. Run render_gallery.py for
independent verification of the actual bundled recipes and all their examples.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

# Scope of each task is frozen independently of the recipe names and ranking.
CASES = {
    "power": ("预测区间的覆盖率随时刻变化", {"kind":"time_series","has_intervals":True,"irregular_time":False},
              "prediction", "逐时区间与留出观测"),
    "factory": ("产线质量分类的概率校准", {"kind":"classification","has_probabilities":True},
                "calibration", "分箱频率与概率偏差"),
    "thermal": ("沿传感器阵列的热量时空传播", {"kind":"field"},
                "spacetime", "传播时滞与前沿位置"),
    "logistics": ("多目标决策方案在四项指标上的冲突", {"kind":"optimization","objectives":4},
                  "parallel", "全部四维目标冲突"),
    "design": ("两个设计参数的交互响应面", {"kind":"sensitivity","ranges_justified":True},
               "surface", "单独扰动与联合效应"),
    "pollution": ("稀疏区和高排放区的个体响应与平均 partial dependence",
                  {"kind":"explanation","causal_design":False}, "pdp", "局部差异与样本支撑"),
    "materials": ("原始点是否有极端值", {"kind":"distribution","min_group_n":5},
                  "beeswarm", "原始观测"),
    "sensor": ("连续读数的趋势与峰值", {"kind":"time_series","irregular_time":True,"has_intervals":False},
               "line", "原始时间与峰值"),
    "sorting": ("无概率输出时识别错分去向", {"kind":"classification","has_probabilities":False},
                "confusion", "错分类别与频数"),
    "economics": ("价格与收益的相关结构", {"kind":"matrix"},
                  "corr", "成对相关尺度和方向"),
}


def render(case, group, out):
    import matplotlib.pyplot as plt
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import confusion_matrix, roc_curve
    from sklearn.calibration import calibration_curve
    from sklearn.model_selection import train_test_split

    rng = np.random.default_rng(240531)
    primary, accent, ink = "#005E85", "#A93F18", "#1E2E3B"
    plt.rcParams.update({"font.size":10, "text.color":ink, "axes.spines.top":False,
                         "axes.spines.right": False, "axes.labelcolor":ink, "pdf.fonttype":42})
    fig, ax = plt.subplots(figsize=(5.4,3.2), layout="constrained")
    if case == "power":
        x = np.arange(36)
        mean = 19 + 2.1*np.sin(x/3)
        sd = 0.4 + .03*x
        y = mean + rng.normal(0,sd)
        y[24:29] += 3
        lo, hi = mean - 1.645*sd, mean + 1.645*sd
        data = [x, y, mean, lo, hi]
        ax.plot(x,mean,c=primary,label="Forecast")
        ax.plot(x,y,c=ink,ls=":",marker=".",label="Observed")
        if group=="prediction":
            ax.fill_between(x,lo,hi,color=primary,alpha=.16,label="90% interval")
            miss = (y<lo)|(y>hi)
            ax.scatter(x[miss],y[miss],facecolors='none',edgecolors=accent,s=55,zorder=5)
        ax.set(xlabel="Forecast hour",ylabel="Load (MW)")
        ax.legend(loc="lower left",ncol=3,fontsize=9,frameon=False)
    elif case in {"factory","sorting"}:
        x = rng.normal(size=(2600,3))
        y = (x[:,0] + x[:,1]*.45 + rng.normal(size=len(x)) > 1.35).astype(int)
        train,test,yt,truth = train_test_split(x,y,test_size=.45,random_state=31)
        raw = LogisticRegression().fit(train,yt).decision_function(test)
        prob = 1 / (1 + np.exp(-1.8*raw))
        data = [truth,prob]
        if group == "roc":
            a,b,_=roc_curve(truth, prob)
            ax.plot(a,b,c=primary)
            ax.plot([0,1],[0,1],"--",c=ink)
            ax.set(xlabel="False positive rate",ylabel="True positive rate")
        elif group=="calibration":
            y,x=calibration_curve(truth,prob,n_bins=8)
            ax.plot([0,1],[0,1],"--",c=ink,label="Perfect")
            ax.plot(x,y,"o-",c=primary,label="Held-out frequency")
            ax.set(xlabel="Predicted probability",ylabel="Observed fraction")
            ax.legend(frameon=False)
        else:
            mat=confusion_matrix(truth,prob>.5)
            ax.imshow(mat,cmap="Blues")
            for i,j in np.ndindex(2,2):
                ax.text(j,i,str(mat[i,j]),color="white" if mat[i,j]>mat.max()*.6 else ink,ha="center",va="center")
            ax.set(xlabel="Predicted",ylabel="Observed",xticks=[0,1],yticks=[0,1])
    elif case=="thermal":
        t = np.arange(28)
        x = np.linspace(0,60,32)
        data = 15 + np.exp(-((x[None,:]-2*t[:,None])**2)/64)*18
        im = ax.imshow(data,origin="lower",extent=(-x[1]/2,60+x[1]/2,-.5,27.5),
                       aspect="auto",interpolation="nearest", cmap="inferno")
        if group=="spacetime":
            ax.plot(x[data.argmax(axis=1)],t,"o",ms=3,c="black",label="Peak location")
            ax.legend(frameon=True)
        fig.colorbar(im,ax=ax,label="Temperature (°C)")
        ax.set(xlabel="Distance (mm)",ylabel="Elapsed time (s)")
    elif case=="logistics":
        x=rng.random(15)
        data=np.array([x,1-x+.1*rng.random(15),x**2+.1*rng.random(15),rng.random(15)])
        if group=="parallel":
            for i,row in enumerate(data.T):
                ax.plot(range(4),row,c=accent if row[3]<.15 else primary,alpha=.8 if row[3]<.15 else .35,marker=".")
            ax.set(xticks=range(4),xticklabels=["Cost","Delay","Disturbance","Wear"],ylabel="Scaled cost (lower is better)")
        else:
            ax.remove()
            ax=fig.add_subplot(111,projection="3d")
            ax.scatter(*data[:3],c=primary)
            ax.set(xlabel="Cost",ylabel="Delay",zlabel="Disturbance")
    elif case=="design":
        x=np.linspace(-1,1,21)
        a,b=np.meshgrid(x,x)
        data=(a+b)**2 + .12*(a-b)**2 + .4*a - .3*b
        if group=="surface":
            lines=ax.contour(a,b,data,levels=7, cmap="viridis")
            ax.clabel(lines, colors=ink)
            ax.set(xlabel="Phase offset (rad)",ylabel="Angle (rad)")
        else:
            ax.barh([0,1],[data[0,10],data[10,0]],.32,color=primary,label="Low")
            ax.barh([.36,1.36],[data[-1,10],data[10,-1]],.32,color=accent,label="High")
            ax.set(yticks=[.2,1.2],yticklabels=["Angle","Offset"],xlabel="Change in objective")
            ax.legend(frameon=False)
    elif case=="pollution":
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.inspection import permutation_importance
        x = rng.gamma(1.6, size=(240,3))
        y = x[:,0]**1.3 - x[:,1]*x[:,0]+.1*rng.normal(size=240)
        train,test,yt,truth = train_test_split(x,y,test_size=.35,random_state=31)
        model=RandomForestRegressor(n_estimators=60,random_state=7).fit(train,yt)
        data=np.column_stack((x,y))
        if group=="pdp":
            v=np.linspace(test[:,0].min(),test[:,0].max(),40)
            ice=[]
            for point in v:
                query=test.copy()
                query[:,0]=point
                ice.append(model.predict(query))
            ax.plot(v,ice,color=primary,alpha=.09)
            ax.plot(v,np.mean(ice,axis=1),color=accent,label="Mean response")
            ax.plot(test[:,0],np.full(len(test),.012),"|",transform=ax.get_xaxis_transform(),clip_on=True,c=ink)
            ax.set(xlabel="Concentration (scaled)",ylabel="Predicted response")
            ax.legend(frameon=False)
        else:
            effects=permutation_importance(model,test,truth,random_state=27)
            ax.barh(["Concentration","Flow","Temperature"],effects.importances_mean,xerr=effects.importances_std,color=primary)
            ax.set(xlabel="Permutation loss in R²")
    elif case=="materials":
        data=rng.normal((1,1.25,1.5),.2,size=(5,3))
        for i,row in enumerate(data.T):
            ax.scatter(i+np.linspace(-.09,.09,5),row,color=primary)
        ax.set(xticks=range(3),xticklabels=["A","B","C"],ylabel="Stress (MPa)")
    elif case=="sensor":
        x=np.cumsum(rng.integers(1,6,size=19))
        y=rng.normal(18,size=x.size)
        y[11]+=4
        data=[x,y]
        ax.plot(x,y,"o-",c=primary)
        ax.set(xlabel="Time (s)",ylabel="Pressure (kPa)")
    elif case=="economics":
        z=rng.normal(size=(4,180))
        z[1] += z[0]*.8
        z[2] -= z[1]
        data=np.corrcoef(z)
        settings={"vmin":-1,"vmax":1,"cmap":"RdBu_r"} if group=="corr" else {"cmap":"viridis"}
        fig.colorbar(ax.imshow(data,**settings),ax=ax,label="Pearson r")
        ax.set(xticks=range(4),yticks=range(4),xticklabels=list("ABCD"),yticklabels=list("ABCD"))
    np.savetxt(out/(case+".csv"),np.asarray(data),delimiter=",")
    margin=.42 if ax.name=="3d" else .15
    fig.savefig(out/(case+".pdf"), bbox_inches="tight", pad_inches=margin)
    fig.savefig(out/(case+".png"),dpi=145, bbox_inches="tight", pad_inches=margin)
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    root=args.kit.resolve()
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(root/"src"))
    os.environ.update(MATHAGENT_KIT_ROOT=str(root),MATHAGENT_ASSETS_DIR=str(root/"assets"),MPLBACKEND="Agg")
    from mathagent_kit import assets
    results={}
    for key,(query,profile,expected,question) in CASES.items():
        with tempfile.TemporaryDirectory() as workspace:
            ws=Path(workspace)
            (ws/".mh").mkdir()
            intake={"confirmed":True,"figure_reference":"none","figures":{
                "fig_out":{"variants":1,"types":["auto"],"purpose":query,"data_profile":profile}}}
            (ws/".mh/writing_spec.json").write_text(json.dumps({"intake":intake}),encoding="utf8")
            plan=assets.plan_figure_pack(query,workspace=ws,figure_name="fig_out")
            if not plan["ok"] or len(plan["recipes"])!=1:
                raise RuntimeError((key,plan.get("error"),plan.get("recipes")))
            row=plan["recipes"][0]
            design=plan.get("design_comparison",{}).get("candidates",plan["recipes"])
            results[key]={"query":query,"profile":profile,"criterion":question,"expected":expected,
                          "returned":row["group"],"recipe":row["recipe"],"candidates":[r["group"] for r in design],
                          "matched":row["group"]==expected,"render_count":len(plan["recipes"])}
            render(key,row["group"],out)
    (out/"trace.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
