module configurable_vector_unit #(
  parameter integer LANES = 16,
  parameter integer ELEM_W = 16,
  parameter integer OP_W = 3
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  valid_i,
  output wire                                  ready_o,
  input  wire [OP_W-1:0]                      operation_i,
  input  wire [LANES*ELEM_W-1:0]             operand_a_i,
  input  wire [LANES*ELEM_W-1:0]             operand_b_i,
  output reg                                   valid_o,
  input  wire                                  ready_i,
  output reg  [LANES*ELEM_W-1:0]             result_o
);
  localparam [OP_W-1:0] OP_ADD = 3'd0;
  localparam [OP_W-1:0] OP_MUL = 3'd1;
  localparam [OP_W-1:0] OP_MAX = 3'd2;
  localparam [OP_W-1:0] OP_RELU = 3'd3;
  localparam [OP_W-1:0] OP_MIN = 3'd4;
  localparam [OP_W-1:0] OP_ABS = 3'd5;
  localparam [OP_W-1:0] OP_REDUCE_ADD = 3'd6;
  localparam [OP_W-1:0] OP_PASS = 3'd7;
  integer lane;
  integer signed reduction;
  reg signed [ELEM_W-1:0] value_a;
  reg signed [ELEM_W-1:0] value_b;
  reg signed [2*ELEM_W-1:0] product;

  assign ready_o = !valid_o || ready_i;

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      valid_o <= 1'b0;
      result_o <= {(LANES*ELEM_W){1'b0}};
    end else if (ready_o) begin
      valid_o <= valid_i;
      if (valid_i) begin
        result_o <= {(LANES*ELEM_W){1'b0}};
        reduction = 0;
        for (lane = 0; lane < LANES; lane = lane + 1) begin
          value_a = $signed(operand_a_i[lane*ELEM_W +: ELEM_W]);
          value_b = $signed(operand_b_i[lane*ELEM_W +: ELEM_W]);
          product = value_a * value_b;
          case (operation_i)
            OP_ADD: result_o[lane*ELEM_W +: ELEM_W] <= value_a + value_b;
            OP_MUL: result_o[lane*ELEM_W +: ELEM_W] <= product[ELEM_W-1:0];
            OP_MAX: result_o[lane*ELEM_W +: ELEM_W] <=
                      (value_a > value_b) ? value_a : value_b;
            OP_RELU: result_o[lane*ELEM_W +: ELEM_W] <=
                       value_a[ELEM_W-1] ? {ELEM_W{1'b0}} : value_a;
            OP_MIN: result_o[lane*ELEM_W +: ELEM_W] <=
                      (value_a < value_b) ? value_a : value_b;
            OP_ABS: result_o[lane*ELEM_W +: ELEM_W] <=
                      value_a[ELEM_W-1] ? -value_a : value_a;
            OP_REDUCE_ADD: reduction = reduction + value_a;
            OP_PASS: result_o[lane*ELEM_W +: ELEM_W] <= value_a;
            default: result_o[lane*ELEM_W +: ELEM_W] <= {ELEM_W{1'b0}};
          endcase
        end
        if (operation_i == OP_REDUCE_ADD)
          result_o[0 +: ELEM_W] <= reduction[ELEM_W-1:0];
      end
    end
  end
endmodule

