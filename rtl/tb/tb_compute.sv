`timescale 1ns/1ps

module tb_compute;
  localparam integer ROWS = 2;
  localparam integer COLS = 3;
  localparam integer DOT = 4;
  localparam integer IN_W = 8;
  localparam integer ACC_W = 32;
  localparam integer LANES = 4;
  localparam integer ELEM_W = 16;
  reg clk = 0;
  reg rst_n = 0;
  reg tcu_valid;
  wire tcu_ready;
  reg [ROWS*DOT*IN_W-1:0] activation;
  reg [COLS*DOT*IN_W-1:0] weight;
  reg accumulate;
  reg [ROWS*COLS*ACC_W-1:0] accumulator;
  wire tcu_out_valid;
  reg tcu_out_ready;
  wire [ROWS*COLS*ACC_W-1:0] tcu_result;
  reg cvu_valid;
  wire cvu_ready;
  reg [2:0] cvu_operation;
  reg [LANES*ELEM_W-1:0] operand_a;
  reg [LANES*ELEM_W-1:0] operand_b;
  wire cvu_out_valid;
  reg cvu_out_ready;
  wire [LANES*ELEM_W-1:0] cvu_result;
  integer index;

  always #5 clk = ~clk;

  tcu_dot_array #(
    .ROWS(ROWS), .COLS(COLS), .DOT(DOT), .IN_W(IN_W), .ACC_W(ACC_W)
  ) u_tcu (
    .clk_i(clk), .rst_ni(rst_n), .valid_i(tcu_valid), .ready_o(tcu_ready),
    .activation_i(activation), .weight_i(weight), .accumulate_i(accumulate),
    .accumulator_i(accumulator), .valid_o(tcu_out_valid), .ready_i(tcu_out_ready),
    .result_o(tcu_result)
  );

  configurable_vector_unit #(
    .LANES(LANES), .ELEM_W(ELEM_W)
  ) u_cvu (
    .clk_i(clk), .rst_ni(rst_n), .valid_i(cvu_valid), .ready_o(cvu_ready),
    .operation_i(cvu_operation), .operand_a_i(operand_a), .operand_b_i(operand_b),
    .valid_o(cvu_out_valid), .ready_i(cvu_out_ready), .result_o(cvu_result)
  );

  task check_tcu;
    input integer row;
    input integer column;
    input integer expected;
    integer signed actual;
    begin
      actual = $signed(tcu_result[(row*COLS+column)*ACC_W +: ACC_W]);
      if (actual != expected)
        $fatal(1, "TCU [%0d,%0d] got %0d expected %0d", row, column, actual, expected);
    end
  endtask

  initial begin
    tcu_valid = 0; activation = 0; weight = 0; accumulate = 0; accumulator = 0;
    tcu_out_ready = 1;
    cvu_valid = 0; cvu_operation = 0; operand_a = 0; operand_b = 0; cvu_out_ready = 1;
    repeat (3) @(posedge clk);
    rst_n = 1;

    activation[0*IN_W +: IN_W] = 1;
    activation[1*IN_W +: IN_W] = 2;
    activation[2*IN_W +: IN_W] = 3;
    activation[3*IN_W +: IN_W] = 4;
    activation[4*IN_W +: IN_W] = -1;
    activation[5*IN_W +: IN_W] = 1;
    activation[6*IN_W +: IN_W] = -1;
    activation[7*IN_W +: IN_W] = 1;
    for (index = 0; index < 4; index = index + 1) begin
      weight[index*IN_W +: IN_W] = 1;
      weight[(4+index)*IN_W +: IN_W] = index + 1;
      weight[(8+index)*IN_W +: IN_W] = -1;
    end
    @(negedge clk); tcu_valid = 1;
    @(posedge clk); #1 tcu_valid = 0;
    if (!tcu_out_valid) $fatal(1, "TCU output not valid");
    check_tcu(0, 0, 10); check_tcu(0, 1, 30); check_tcu(0, 2, -10);
    check_tcu(1, 0, 0); check_tcu(1, 1, 2); check_tcu(1, 2, 0);

    operand_a[0*ELEM_W +: ELEM_W] = 3;
    operand_a[1*ELEM_W +: ELEM_W] = -2;
    operand_a[2*ELEM_W +: ELEM_W] = 7;
    operand_a[3*ELEM_W +: ELEM_W] = 1;
    operand_b[0*ELEM_W +: ELEM_W] = 4;
    operand_b[1*ELEM_W +: ELEM_W] = 5;
    operand_b[2*ELEM_W +: ELEM_W] = -1;
    operand_b[3*ELEM_W +: ELEM_W] = 2;
    cvu_operation = 0;
    @(negedge clk); cvu_valid = 1;
    @(posedge clk); #1 cvu_valid = 0;
    if (!cvu_out_valid) $fatal(1, "CVU add output not valid");
    if ($signed(cvu_result[0*ELEM_W +: ELEM_W]) != 7 ||
        $signed(cvu_result[1*ELEM_W +: ELEM_W]) != 3 ||
        $signed(cvu_result[2*ELEM_W +: ELEM_W]) != 6 ||
        $signed(cvu_result[3*ELEM_W +: ELEM_W]) != 3)
      $fatal(1, "CVU add mismatch");

    cvu_operation = 3;
    @(negedge clk); cvu_valid = 1;
    @(posedge clk); #1 cvu_valid = 0;
    if ($signed(cvu_result[0*ELEM_W +: ELEM_W]) != 3 ||
        $signed(cvu_result[1*ELEM_W +: ELEM_W]) != 0)
      $fatal(1, "CVU ReLU mismatch");

    cvu_operation = 6;
    @(negedge clk); cvu_valid = 1;
    @(posedge clk); #1 cvu_valid = 0;
    if ($signed(cvu_result[0 +: ELEM_W]) != 9)
      $fatal(1, "CVU reduction mismatch: %0d", $signed(cvu_result[0 +: ELEM_W]));
    $display("PASS tb_compute");
    $finish;
  end
endmodule

