`timescale 1ns/1ps

module tb_sync_unit;
  localparam integer COUNTERS = 8;
  localparam integer COUNTER_W = 8;
  localparam integer INDEX_W = 3;
  reg clk = 1'b0;
  reg rst_n = 1'b0;
  reg clear_valid;
  reg [INDEX_W-1:0] clear_index;
  reg [1:0] update_valid;
  reg [2*INDEX_W-1:0] update_index;
  reg [2*COUNTER_W-1:0] update_amount;
  reg [1:0] monitor_valid;
  reg [2*INDEX_W-1:0] monitor_index;
  reg [2*COUNTER_W-1:0] monitor_expected;
  wire [1:0] monitor_ready;
  reg [INDEX_W-1:0] debug_index;
  wire [COUNTER_W-1:0] debug_value;
  wire [COUNTERS*COUNTER_W-1:0] counters;

  always #5 clk = ~clk;

  sync_unit #(
    .COUNTERS(COUNTERS),
    .COUNTER_W(COUNTER_W),
    .UPDATE_PORTS(2),
    .MONITOR_PORTS(2)
  ) dut (
    .clk_i(clk),
    .rst_ni(rst_n),
    .clear_valid_i(clear_valid),
    .clear_index_i(clear_index),
    .update_valid_i(update_valid),
    .update_index_i(update_index),
    .update_amount_i(update_amount),
    .monitor_valid_i(monitor_valid),
    .monitor_index_i(monitor_index),
    .monitor_expected_i(monitor_expected),
    .monitor_ready_o(monitor_ready),
    .debug_index_i(debug_index),
    .debug_value_o(debug_value),
    .counters_flat_o(counters)
  );

  initial begin
    clear_valid = 0;
    clear_index = 0;
    update_valid = 0;
    update_index = 0;
    update_amount = 0;
    monitor_valid = 2'b01;
    monitor_index = 0;
    monitor_index[0 +: INDEX_W] = 3;
    monitor_expected = 0;
    monitor_expected[0 +: COUNTER_W] = 3;
    debug_index = 3;
    repeat (3) @(posedge clk);
    rst_n = 1'b1;
    @(negedge clk);
    if (monitor_ready[0]) $fatal(1, "monitor released before updates");

    update_valid = 2'b01;
    update_index[0 +: INDEX_W] = 3;
    update_amount[0 +: COUNTER_W] = 1;
    @(posedge clk);
    #1;
    update_valid = 0;
    if (debug_value != 1) $fatal(1, "single update mismatch: %0d", debug_value);
    if (monitor_ready[0]) $fatal(1, "monitor released at one");

    @(negedge clk);
    update_valid = 2'b11;
    update_index[0 +: INDEX_W] = 3;
    update_index[INDEX_W +: INDEX_W] = 3;
    update_amount[0 +: COUNTER_W] = 1;
    update_amount[COUNTER_W +: COUNTER_W] = 2;
    @(posedge clk);
    #1;
    update_valid = 0;
    if (debug_value != 4) $fatal(1, "multi-port aggregation mismatch: %0d", debug_value);
    if (!monitor_ready[0]) $fatal(1, "monitor did not release");

    @(negedge clk);
    clear_valid = 1;
    clear_index = 3;
    @(posedge clk);
    #1;
    clear_valid = 0;
    if (debug_value != 0) $fatal(1, "clear mismatch: %0d", debug_value);
    $display("PASS tb_sync_unit");
    $finish;
  end
endmodule

