module sync_unit #(
  parameter integer COUNTERS = 64,
  parameter integer COUNTER_W = 16,
  parameter integer UPDATE_PORTS = 6,
  parameter integer MONITOR_PORTS = 8,
  parameter integer INDEX_W = $clog2(COUNTERS)
) (
  input  wire                                      clk_i,
  input  wire                                      rst_ni,
  input  wire                                      clear_valid_i,
  input  wire [INDEX_W-1:0]                       clear_index_i,
  input  wire [UPDATE_PORTS-1:0]                  update_valid_i,
  input  wire [UPDATE_PORTS*INDEX_W-1:0]          update_index_i,
  input  wire [UPDATE_PORTS*COUNTER_W-1:0]        update_amount_i,
  input  wire [MONITOR_PORTS-1:0]                 monitor_valid_i,
  input  wire [MONITOR_PORTS*INDEX_W-1:0]         monitor_index_i,
  input  wire [MONITOR_PORTS*COUNTER_W-1:0]       monitor_expected_i,
  output reg  [MONITOR_PORTS-1:0]                 monitor_ready_o,
  input  wire [INDEX_W-1:0]                       debug_index_i,
  output wire [COUNTER_W-1:0]                     debug_value_o,
  output wire [COUNTERS*COUNTER_W-1:0]            counters_flat_o
);
  reg [COUNTER_W-1:0] counter_q [0:COUNTERS-1];
  reg [COUNTER_W-1:0] counter_d [0:COUNTERS-1];
  integer counter_index;
  integer port_index;
  reg [INDEX_W-1:0] selected_index;
  reg [COUNTER_W-1:0] selected_amount;

  always @* begin
    for (counter_index = 0; counter_index < COUNTERS; counter_index = counter_index + 1)
      counter_d[counter_index] = counter_q[counter_index];

    if (clear_valid_i)
      counter_d[clear_index_i] = {COUNTER_W{1'b0}};

    for (port_index = 0; port_index < UPDATE_PORTS; port_index = port_index + 1) begin
      selected_index = update_index_i[port_index*INDEX_W +: INDEX_W];
      selected_amount = update_amount_i[port_index*COUNTER_W +: COUNTER_W];
      if (update_valid_i[port_index])
        counter_d[selected_index] = counter_d[selected_index] + selected_amount;
    end

    monitor_ready_o = {MONITOR_PORTS{1'b0}};
    for (port_index = 0; port_index < MONITOR_PORTS; port_index = port_index + 1) begin
      selected_index = monitor_index_i[port_index*INDEX_W +: INDEX_W];
      selected_amount = monitor_expected_i[port_index*COUNTER_W +: COUNTER_W];
      monitor_ready_o[port_index] = !monitor_valid_i[port_index] ||
                                    (counter_q[selected_index] >= selected_amount);
    end
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      for (counter_index = 0; counter_index < COUNTERS; counter_index = counter_index + 1)
        counter_q[counter_index] <= {COUNTER_W{1'b0}};
    end else begin
      for (counter_index = 0; counter_index < COUNTERS; counter_index = counter_index + 1)
        counter_q[counter_index] <= counter_d[counter_index];
    end
  end

  assign debug_value_o = counter_q[debug_index_i];
  generate
    genvar flatten_index;
    for (flatten_index = 0; flatten_index < COUNTERS; flatten_index = flatten_index + 1) begin : g_flatten
      assign counters_flat_o[flatten_index*COUNTER_W +: COUNTER_W] = counter_q[flatten_index];
    end
  endgenerate
endmodule

