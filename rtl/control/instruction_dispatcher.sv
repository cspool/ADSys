`include "include/m100_defs.svh"

module instruction_dispatcher #(
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer DEPTH = 16,
  parameter integer UNITS = 6,
  parameter integer COUNTERS = `M100_COUNTERS,
  parameter integer COUNTER_W = `M100_COUNTER_W,
  parameter integer COUNT_W = $clog2(DEPTH + 1),
  parameter integer PER_UNIT_DEPTH = (DEPTH + UNITS - 1)/UNITS,
  parameter integer PER_COUNT_W = $clog2(PER_UNIT_DEPTH + 1)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  instr_valid_i,
  output reg                                   instr_ready_o,
  input  wire [INSTR_W-1:0]                   instr_i,
  input  wire [UNITS-1:0]                     unit_ready_i,
  input  wire [COUNTERS*COUNTER_W-1:0]        counters_i,
  output reg  [UNITS-1:0]                     issue_valid_o,
  output reg  [UNITS*INSTR_W-1:0]             issue_instr_o,
  output wire [COUNT_W-1:0]                   queue_count_o
);
  reg [INSTR_W-1:0] queue_q [0:UNITS*PER_UNIT_DEPTH-1];
  reg [INSTR_W-1:0] queue_d [0:UNITS*PER_UNIT_DEPTH-1];
  reg [PER_COUNT_W-1:0] count_q [0:UNITS-1];
  reg [PER_COUNT_W-1:0] count_d [0:UNITS-1];
  reg [COUNT_W-1:0] total_count;
  integer unit_index;
  integer slot;
  integer selected_unit;
  integer append_slot;
  reg [`M100_COUNTER_W-1:0] counter_value;
  reg [`M100_COUNTER_W-1:0] expected_value;
  reg [$clog2(COUNTERS)-1:0] monitor_index;
  reg dependency_ready;

  assign queue_count_o = total_count;

  always @* begin
    issue_valid_o = {UNITS{1'b0}};
    issue_instr_o = {(UNITS*INSTR_W){1'b0}};
    total_count = {COUNT_W{1'b0}};
    append_slot = 0;
    counter_value = {COUNTER_W{1'b0}};
    expected_value = {COUNTER_W{1'b0}};
    monitor_index = {$clog2(COUNTERS){1'b0}};
    dependency_ready = 1'b0;

    for (unit_index = 0; unit_index < UNITS; unit_index = unit_index + 1) begin
      total_count = total_count + count_q[unit_index];
      if (count_q[unit_index] != 0) begin
        monitor_index = queue_q[unit_index*PER_UNIT_DEPTH][
          `M100_MONITOR_IDX_MSB:`M100_MONITOR_IDX_LSB
        ];
        expected_value = queue_q[unit_index*PER_UNIT_DEPTH][
          `M100_EXPECTED_MSB:`M100_EXPECTED_LSB
        ];
        counter_value = counters_i[monitor_index*COUNTER_W +: COUNTER_W];
        dependency_ready = !queue_q[unit_index*PER_UNIT_DEPTH][
          `M100_MONITOR_ENABLE_BIT
        ] || (counter_value >= expected_value);
        if (dependency_ready && unit_ready_i[unit_index]) begin
          issue_valid_o[unit_index] = 1'b1;
          issue_instr_o[unit_index*INSTR_W +: INSTR_W] =
            queue_q[unit_index*PER_UNIT_DEPTH];
        end
      end
    end

    selected_unit = instr_i[`M100_UNIT_MSB:`M100_UNIT_LSB];
    instr_ready_o = 1'b0;
    if (selected_unit < UNITS)
      instr_ready_o =
        (count_q[selected_unit] - issue_valid_o[selected_unit]) < PER_UNIT_DEPTH;

    for (unit_index = 0; unit_index < UNITS; unit_index = unit_index + 1) begin
      count_d[unit_index] = count_q[unit_index];
      for (slot = 0; slot < PER_UNIT_DEPTH; slot = slot + 1)
        queue_d[unit_index*PER_UNIT_DEPTH + slot] =
          queue_q[unit_index*PER_UNIT_DEPTH + slot];

      if (issue_valid_o[unit_index]) begin
        for (slot = 0; slot < PER_UNIT_DEPTH-1; slot = slot + 1)
          queue_d[unit_index*PER_UNIT_DEPTH + slot] =
            queue_q[unit_index*PER_UNIT_DEPTH + slot + 1];
        queue_d[unit_index*PER_UNIT_DEPTH + PER_UNIT_DEPTH-1] = {INSTR_W{1'b0}};
        count_d[unit_index] = count_q[unit_index] - 1'b1;
      end
    end

    if (instr_valid_i && instr_ready_o) begin
      append_slot = count_q[selected_unit] - issue_valid_o[selected_unit];
      queue_d[selected_unit*PER_UNIT_DEPTH + append_slot] = instr_i;
      count_d[selected_unit] = count_d[selected_unit] + 1'b1;
    end
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      for (unit_index = 0; unit_index < UNITS; unit_index = unit_index + 1) begin
        count_q[unit_index] <= {PER_COUNT_W{1'b0}};
        for (slot = 0; slot < PER_UNIT_DEPTH; slot = slot + 1)
          queue_q[unit_index*PER_UNIT_DEPTH + slot] <= {INSTR_W{1'b0}};
      end
    end else begin
      for (unit_index = 0; unit_index < UNITS; unit_index = unit_index + 1) begin
        count_q[unit_index] <= count_d[unit_index];
        for (slot = 0; slot < PER_UNIT_DEPTH; slot = slot + 1)
          queue_q[unit_index*PER_UNIT_DEPTH + slot] <=
            queue_d[unit_index*PER_UNIT_DEPTH + slot];
      end
    end
  end
endmodule
