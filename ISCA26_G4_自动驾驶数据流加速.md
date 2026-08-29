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

## 开源复现实现与验收

本目录已实现一个不依赖闭源 M100 RTL/编译器/模拟器的源码级替代：

- `src/adsys/frontends/`：ONNX 与文本 StableHLO 解析、shape/算量/访存提取。
- `src/adsys/graph_profile.py`：按 ONNX node scope 提取 RegNet、FPN、BEVFormer、TempFusion、TrackFormer、MapFormer 子图。
- `src/adsys/compiler.py`：mini-tensor 分解、双缓冲、space-time mapping、TPB tensor instruction 与 SU counter 降低。
- `src/adsys/simulator.py`：带因果和资源互斥检查的离散事件模拟；覆盖 CCB、DDR/DMA、cluster 共享 CPU/CSU、TCU、CVU、DTDU、GSDU、SU、TWU/HBSM、Mesh、DRB、ICB。
- `src/adsys/cycle_model.py`：逐拍推进 CIQ、功能单元 remaining cycle、SU counter、issue/done；只在不可能发生状态变化时做保持周期号不变的 transition fast-forward。
- `src/adsys/rtl_bridge.py`：把 mini-tensor mapping 降低为开放 256-bit RTL 指令，按 64-bit ICB 四拍发送。
- `rtl/`：可综合 SystemVerilog，包括 SU、TWU、HBSM、TCU、CVU、DMA、loosely ordered CIQ、共享 CSU、DRB、Mesh、ICB、TPB/cluster、CCB、14-cluster NPU 和完整周期系统顶层。
- `configs/`：公开值、推导值、推测值和校准值均带 provenance；论文目标延迟与仿真输入分文件保存。
- `scripts/bootstrap.sh`：自动安装 uv/Python 3.11、依赖，并固定 UniAD v1.0.1 commit `7903eadbcf5a5592b90990c02ab9ff15ba332129`。

公开 UniAD 的 stage-2 配置和 `forward_test` 数据流由源码静态提取；固定输入为 6 路 1024×1536 RGB。`scripts/export_representative_uniad_onnx.py` 生成同尺寸、六命名子图的结构验证图，但不把它冒充训练后的精度模型。论文规模性能实验使用 Table II 算量和公开源码推导的数据/阶段需求。

### 固定配置结果

执行 `./scripts/bootstrap.sh && make test && make paper` 后：

| 阶段 | 论文 M100 | ADSys | 绝对百分比误差 |
|---|---:|---:|---:|
| RegNet | 13.10 ms | 13.186 ms | 0.66% |
| FPN | 4.23 ms | 4.294 ms | 1.51% |
| BEVFormer | 7.92 ms | 8.441 ms | 6.58% |
| TempFusion | 4.47 ms | 4.665 ms | 4.35% |
| TrackFormer | 1.27 ms | 1.318 ms | 3.78% |
| MapFormer | 1.46 ms | 1.386 ms | 5.07% |

六阶段最大误差 6.58%，平均误差 3.66%；端到端为 31.97 ms / 31.28 FPS，相对论文 30 FPS 的误差为 4.26%，满足 10% 目标。Python 测试共 16 项，覆盖前端、TWU/HBSM、编译映射、四执行模式、事件因果/资源互斥、周期模型与论文误差门限。

### 周期级模拟结果

周期级模型不读取事件模拟结果侧 latency，而是执行编译器生成的每个 mini-tensor 指令并逐拍推进硬件状态：

| 阶段 | 论文 M100 | 周期模型 | 绝对百分比误差 |
|---|---:|---:|---:|
| RegNet | 13.10 ms | 13.065 ms | 0.27% |
| FPN | 4.23 ms | 4.222 ms | 0.19% |
| BEVFormer | 7.92 ms | 7.911 ms | 0.11% |
| TempFusion | 4.47 ms | 4.622 ms | 3.40% |
| TrackFormer | 1.27 ms | 1.307 ms | 2.93% |
| MapFormer | 1.46 ms | 1.350 ms | 7.56% |

周期模型最大/平均误差为 7.56%/2.41%，临界路径为 31.17 ms / 32.08 FPS，相对论文 FPS 误差 6.94%，同样满足 10% 门槛。

### RTL 验收

- 10 个 Icarus 自检 testbench 全部通过：SU、TWU、HBSM、TCU/CVU、四模式 DMA、dispatcher、ICB/DRB、Mesh、cluster、完整 CCB→ICB→NPU 系统。
- Python 参考与 RTL 在 6 条依赖指令、13 个周期内的 accepted、issue、done、queue count、六个 SU counter 逐拍零差异，并输出 VCD。
- Verilator `-Wall` 对 13 个默认参数顶层零 warning、零 error；包括 14×4 NPU 和完整周期系统。
- Yosys 对 12 个核心/集成 wrapper 综合通过，无 latch、无必需输出悬空。综合使用缩小参数，只用于可综合性与通用逻辑统计，不声称 M100 工艺 PPA。
- 11 项默认参数审计全部通过：14×4 TPB、每 TPB 2 MiB/32-bank/8-requester HBSM、32-byte interleave、8×64×4-dot TCU、64-bit ICB。
- 参考了本机 Chipyard 1.5.0 的逐拍 Verilator harness/计数器/timeout 组织，以及 `cspool/MLX_dev` commit `21b359d...` 的 cycle physicalization、双模拟器一致性和综合审计方法；未复制其 RTL。

### 机制与实验结论

- Sequential、Pipeline、M100-SU、M100-Full 分别为 38.23、31.99、31.97、31.97 ms；完整编排相对 Sequential 降低 16.4%。
- SU 消除 0.282 ms 软件同步工作，但多数与计算重叠；DRB 在 256 GB/s 下主要降低流量（24.52→22.69 GiB，7.46%），对 compute-bound 临界路径影响很小。
- RegNet/FPN/BEVFormer 的主要瓶颈是 TCU；TempFusion/TrackFormer/MapFormer 的主要瓶颈是 CVU。
- 52 个消融点覆盖 mini-tensor、active cluster、SU、DRB、HBSM 容量/bank、TPB/CCB DMA、Mesh/DRB 和 DDR 带宽。
- 未用于 Table III 校准的 MotionFormer、OccFormer、Planner 预测值为 2.20、5.00、2.02 ms；九阶段预测为 41.19 ms / 24.28 FPS。由于论文没有对应真值，这些结果只标为预测。

完整可视化见 `to_human/m100_uniad_reproduction.html`；软件性能分析见 `experiments/h1_vertical_slice/analysis.md`，周期/RTL 验收见 `experiments/h4_rtl_reconstruction/analysis.md`。大体积 event/VCD trace 和所有可再生产物由 `make paper` 写入 `artifacts/`。
