# TikZ 原生图示

选择 diagram_engine=tikz 时，在已授权的本地 TeX 环境中绘制可编辑矢量图。单项任务交付独立源码及用户选定的格式。整篇论文优先沿用论文导言区、版心和字体。无需选择 HTML 或 DrawIO 模板。

1. 先确定这张图要说明的机制、控制条件或数据流。对照真实计算依赖，标清输入、输出、单位、反馈延迟和决策边界。不要把未来观测画成在线输入。
2. 在论文导言区声明 \usepackage{tikz} 和 \usetikzlibrary{positioning,arrows.meta}。下列是可改写的最小结构示例。节点文字必须替换为本题内容。

~~~tex
\begin{tikzpicture}[node distance=8mm, every node/.style={font=\small},
  step/.style={draw,rounded corners=1pt,align=center,inner sep=4pt}]
  \node[step] (obs) {已到达的观测};
  \node[step,right=of obs] (decision) {本期决策};
  \node[step,right=of decision] (next) {下一期状态};
  \draw[-{Stealth}] (obs) -- (decision);
  \draw[-{Stealth}] (decision) -- (next);
\end{tikzpicture}
~~~

3. 本地编译后，按最终栏宽检查文字、线宽、箭头端点和遮挡。超宽时分行排节点或缩短标签。不要把整图缩到字不可读。保留源文件，核对引用和图注。用户选用宿主目检时直接查看本地渲染，不擅自上传。缺失宏包时说明依赖与实际交付状态。
