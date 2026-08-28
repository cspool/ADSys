# UniAD source note

Primary public repository: <https://github.com/OpenDriveLab/UniAD>

Paper: Hu et al., “Planning-oriented Autonomous Driving,” CVPR 2023. UniAD provides a unified graph spanning tracking, mapping, motion forecasting, occupancy prediction, and planning. The M100 paper replaces its ResNet-101 backbone with RegNet and evaluates six 1024×1536 RGB cameras.

The reproduction pins UniAD v1.0.1 commit `7903eadbcf5a5592b90990c02ab9ff15ba332129` during bootstrap and records source hashes in generated metadata. Legacy OpenMMLab dependencies are optional: the simulator consumes ONNX or textual StableHLO directly, while a source adapter executes the import-free configuration and extracts the `forward_test` stage order from Python AST. The generated structural ONNX fixture is not a trained accuracy model; performance-scale demand remains anchored to the M100 paper's Table II and the public source structure.
