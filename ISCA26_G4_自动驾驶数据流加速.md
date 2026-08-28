# G4：自动驾驶数据流系统加速

## 方向

以 M100 的 orchestrated dataflow 为参考，研究自动驾驶感知、跟踪、地图与规划子图在单 SoC NPU 上的 mini-tensor 流水和显式数据搬移。公开自动驾驶模型是主 workload。

## 参考资料

- M100 全文：/data3/paper_analysis/paper_secs/paper_isca26_full/M100 An Orchestrated Dataflow Architecture Powering General AI Computing/
- M100 PDF：/data3/paper_analysis/papers_pdf/paper_isca26/M100 An Orchestrated Dataflow Architecture Powering General AI Computing.pdf
- 编译器整理：/data3/paper_analysis/repos/repo_paper_isca26_full/experiment_repo/实验_编译框架.md
- 硬件整理：/data3/paper_analysis/repos/repo_paper_isca26_full/experiment_repo/实验_硬件架构.md
- UniAD：<https://github.com/OpenDriveLab/UniAD>
- 模拟基础：SCALE-Sim v3、BookSim2、Ramulator2、CACTI/Accelergy。

## 实现内容和目标

实现内容：

- 从 ONNX/StableHLO 图提取 RegNet、FPN、BEVFormer、TrackFormer 和 MapFormer 等子图。
- 将 tensor 分解为 mini-tensor，生成 space-time mapping 和 TPB event trace。
- 模拟 CCB、TPB cluster、TCU、CVU、DTDU、GSDU、SU、TWU、HBSM 和 DDR。
- 模拟 Mesh 点对点、DRB 广播与 ICB 指令链。
- 实现 Sequential、Pipeline、M100-SU 和 M100-Full 四种执行模式。

实现目标：

- 建立公开自动驾驶 pipeline 的端到端数据流竖切片。
- 能从单算子周期解释到整条 pipeline 的 latency 和 utilization。
- 重建 M100 核心机制，不声称拥有官方 RTL、模拟器或 MindVLA。

## 实验内容和目标

实验内容：

- 运行公开 UniAD 及其主要子图，固定输入尺寸和传感器配置。
- 比较 Sequential、Pipeline、M100-SU 和 M100-Full。
- 消融 mini-tensor 大小、active cluster 数、SU、DRB、HBSM 容量/bank、DMA 和 DDR 带宽。
- 输出各阶段 latency、FPS、TCU/CVU/DMA 利用率、NoC 流量、同步等待和端到端时间线。

实验目标：

- 量化 orchestrated dataflow 对自动驾驶多分支 pipeline 的重叠与利用率收益。
- 找出感知、BEV、跟踪、地图和规划阶段的计算、内存及通信瓶颈。
- M100/Thor-U 数据只作有限校准；未参与校准的 workload 才用于预测。
