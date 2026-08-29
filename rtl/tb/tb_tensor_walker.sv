`timescale 1ns/1ps

module tb_tensor_walker;
  localparam integer LEVELS = 3;
  localparam integer ADDR_W = 16;
  reg clk = 1'b0;
  reg rst_n = 1'b0;
  reg start;
  wire ready;
  reg [1:0] level_count;
  reg [LEVELS*ADDR_W-1:0] initial_values;
  reg [LEVELS*ADDR_W-1:0] step_values;
  reg [LEVELS*ADDR_W-1:0] final_values;
  reg [ADDR_W-1:0] base;
  reg double_buffer;
  reg [ADDR_W-1:0] buffer_offset;
  reg [15:0] repeat_count;
  wire address_valid;
  reg address_ready;
  wire [ADDR_W-1:0] address;
  wire buffer_select;
  wire done;
  integer count;
  integer repetition;
  integer remainder;
  integer expected;

  always #5 clk = ~clk;

  tensor_walker #(
    .LEVELS(LEVELS),
    .ADDR_W(ADDR_W)
  ) dut (
    .clk_i(clk),
    .rst_ni(rst_n),
    .start_i(start),
    .ready_o(ready),
    .level_count_i(level_count),
    .initial_i(initial_values),
    .step_i(step_values),
    .final_i(final_values),
    .base_i(base),
    .double_buffer_i(double_buffer),
    .buffer_offset_i(buffer_offset),
    .repeat_count_i(repeat_count),
    .address_valid_o(address_valid),
    .address_ready_i(address_ready),
    .address_o(address),
    .buffer_select_o(buffer_select),
    .done_o(done)
  );

  initial begin
    start = 0;
    level_count = 3;
    initial_values = 0;
    step_values = 0;
    final_values = 0;
    step_values[0*ADDR_W +: ADDR_W] = 5;
    step_values[1*ADDR_W +: ADDR_W] = 2;
    step_values[2*ADDR_W +: ADDR_W] = 1;
    final_values[0*ADDR_W +: ADDR_W] = 10;
    final_values[1*ADDR_W +: ADDR_W] = 4;
    final_values[2*ADDR_W +: ADDR_W] = 2;
    base = 1000;
    double_buffer = 1;
    buffer_offset = 100;
    repeat_count = 2;
    address_ready = 1;
    count = 0;
    repeat (3) @(posedge clk);
    rst_n = 1;
    @(negedge clk);
    start = 1;
    @(posedge clk);
    #1 start = 0;

    while (count < 54) begin
      @(negedge clk);
      if (address_valid) begin
        repetition = count / 27;
        remainder = count % 27;
        expected = 1000 + repetition*100 + (remainder/9)*5 +
                   ((remainder%9)/3)*2 + (remainder%3);
        if (address !== expected[ADDR_W-1:0])
          $fatal(1, "address %0d mismatch: got %0d expected %0d", count, address, expected);
        if (buffer_select !== repetition[0])
          $fatal(1, "buffer select mismatch at %0d", count);
        count = count + 1;
      end
    end
    @(posedge clk);
    #1;
    if (!done) $fatal(1, "walker did not assert done");
    if (address_valid) $fatal(1, "walker remained valid after completion");
    $display("PASS tb_tensor_walker");
    $finish;
  end
endmodule

