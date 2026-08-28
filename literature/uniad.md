# UniAD source note

Primary public repository: <https://github.com/OpenDriveLab/UniAD>

Paper: Hu et al., “Planning-oriented Autonomous Driving,” CVPR 2023. UniAD provides a unified graph spanning tracking, mapping, motion forecasting, occupancy prediction, and planning. The M100 paper replaces its ResNet-101 backbone with RegNet and evaluates six 1024×1536 RGB cameras.

The reproduction pins an upstream revision during bootstrap and records the commit in generated metadata. Legacy OpenMMLab dependencies are optional: the simulator can consume ONNX or textual StableHLO directly, while a source adapter extracts the stage DAG and configuration from the pinned UniAD checkout.

