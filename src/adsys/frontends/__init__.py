from .onnx_frontend import load_onnx
from .stablehlo_frontend import load_stablehlo

__all__ = ["load_onnx", "load_stablehlo"]
