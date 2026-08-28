module {
  func.func @attention_projection(
      %queries: tensor<900x256xf16>,
      %weights: tensor<256x256xf16>) -> tensor<900x256xf16> {
    %0 = stablehlo.dot_general %queries, %weights
      : (tensor<900x256xf16>, tensor<256x256xf16>) -> tensor<900x256xf16>
    %1 = stablehlo.tanh %0 : tensor<900x256xf16>
    return %1 : tensor<900x256xf16>
  }
}
