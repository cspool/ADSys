module tcu_dot_array #(
  parameter integer ROWS = 8,
  parameter integer COLS = 64,
  parameter integer DOT = 4,
  parameter integer IN_W = 8,
  parameter integer ACC_W = 32
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  valid_i,
  output wire                                  ready_o,
  input  wire [ROWS*DOT*IN_W-1:0]             activation_i,
  input  wire [COLS*DOT*IN_W-1:0]             weight_i,
  input  wire                                  accumulate_i,
  input  wire [ROWS*COLS*ACC_W-1:0]           accumulator_i,
  output reg                                   valid_o,
  input  wire                                  ready_i,
  output reg  [ROWS*COLS*ACC_W-1:0]           result_o
);
  integer row;
  integer column;
  integer dot_index;
  integer signed accumulation;
  reg signed [IN_W-1:0] activation_value;
  reg signed [IN_W-1:0] weight_value;

  assign ready_o = !valid_o || ready_i;

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      valid_o <= 1'b0;
      result_o <= {(ROWS*COLS*ACC_W){1'b0}};
    end else if (ready_o) begin
      valid_o <= valid_i;
      if (valid_i) begin
        for (row = 0; row < ROWS; row = row + 1) begin
          for (column = 0; column < COLS; column = column + 1) begin
            accumulation = accumulate_i ?
              $signed(accumulator_i[(row*COLS+column)*ACC_W +: ACC_W]) : 0;
            for (dot_index = 0; dot_index < DOT; dot_index = dot_index + 1) begin
              activation_value = $signed(
                activation_i[(row*DOT+dot_index)*IN_W +: IN_W]
              );
              weight_value = $signed(
                weight_i[(column*DOT+dot_index)*IN_W +: IN_W]
              );
              accumulation = accumulation + activation_value * weight_value;
            end
            result_o[(row*COLS+column)*ACC_W +: ACC_W] <= accumulation[ACC_W-1:0];
          end
        end
      end
    end
  end
endmodule

