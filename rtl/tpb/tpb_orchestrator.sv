`include "include/m100_defs.svh"

module tpb_orchestrator #(
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer QUEUE_DEPTH = 16,
  parameter integer UNITS = 6,
  parameter integer COUNTERS = `M100_COUNTERS,
  parameter integer COUNTER_W = `M100_COUNTER_W,
  parameter integer COUNTER_INDEX_W = $clog2(COUNTERS)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  instr_valid_i,
  output wire                                  instr_ready_o,
  input  wire [INSTR_W-1:0]                   instr_i,
  output wire                                  csu_request_valid_o,
  input  wire                                  csu_request_ready_i,
  output wire [INSTR_W-1:0]                   csu_request_instr_o,
  input  wire                                  csu_done_i,
  input  wire                                  clear_counter_valid_i,
  input  wire [COUNTER_INDEX_W-1:0]           clear_counter_index_i,
  output wire [UNITS-1:0]                     issue_mask_o,
  output wire [UNITS-1:0]                     done_mask_o,
  output wire                                  busy_o,
  output wire [$clog2(QUEUE_DEPTH+1)-1:0]      queue_count_o,
  output wire [COUNTERS*COUNTER_W-1:0]        counters_o
);
  wire [UNITS-1:0] issue_valid;
  wire [UNITS*INSTR_W-1:0] issue_instr;
  wire [UNITS-1:0] unit_ready;
  wire [UNITS-1:0] unit_done;
  wire [UNITS-1:0] unit_busy;
  wire [UNITS-1:0] update_enable;
  wire [UNITS*COUNTER_INDEX_W-1:0] update_index;
  wire [UNITS*COUNTER_W-1:0] update_amount;
  wire monitor_unused;
  wire [COUNTER_W-1:0] debug_unused;
  reg csu_waiting_q;
  reg csu_inflight_q;
  reg [INSTR_W-1:0] csu_instruction_q;
  reg csu_update_enable_q;
  reg [COUNTER_INDEX_W-1:0] csu_update_index_q;
  reg [COUNTER_W-1:0] csu_update_amount_q;
  integer unit_index;

  instruction_dispatcher #(
    .INSTR_W(INSTR_W),
    .DEPTH(QUEUE_DEPTH),
    .UNITS(UNITS),
    .COUNTERS(COUNTERS),
    .COUNTER_W(COUNTER_W)
  ) u_dispatcher (
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .instr_valid_i(instr_valid_i),
    .instr_ready_o(instr_ready_o),
    .instr_i(instr_i),
    .unit_ready_i(unit_ready),
    .counters_i(counters_o),
    .issue_valid_o(issue_valid),
    .issue_instr_o(issue_instr),
    .queue_count_o(queue_count_o)
  );

  generate
    genvar generated_unit;
    for (generated_unit = 0; generated_unit < UNITS; generated_unit = generated_unit + 1) begin : g_unit
      if (generated_unit == `M100_UNIT_CSU) begin : g_external_csu
        assign unit_ready[generated_unit] = !csu_waiting_q && !csu_inflight_q;
        assign unit_busy[generated_unit] = csu_waiting_q || csu_inflight_q;
        assign unit_done[generated_unit] = csu_done_i;
        assign update_enable[generated_unit] = csu_update_enable_q;
        assign update_index[generated_unit*COUNTER_INDEX_W +: COUNTER_INDEX_W] =
          csu_update_index_q;
        assign update_amount[generated_unit*COUNTER_W +: COUNTER_W] =
          csu_update_amount_q;
      end else begin : g_local_unit
        latency_unit #(
          .INSTR_W(INSTR_W),
          .COUNTER_INDEX_W(COUNTER_INDEX_W),
          .COUNTER_W(COUNTER_W)
        ) u_latency_unit (
          .clk_i(clk_i),
          .rst_ni(rst_ni),
          .issue_valid_i(issue_valid[generated_unit]),
          .issue_ready_o(unit_ready[generated_unit]),
          .issue_instr_i(issue_instr[generated_unit*INSTR_W +: INSTR_W]),
          .done_o(unit_done[generated_unit]),
          .update_enable_o(update_enable[generated_unit]),
          .update_index_o(update_index[generated_unit*COUNTER_INDEX_W +: COUNTER_INDEX_W]),
          .update_amount_o(update_amount[generated_unit*COUNTER_W +: COUNTER_W]),
          .busy_o(unit_busy[generated_unit])
        );
      end
    end
  endgenerate

  sync_unit #(
    .COUNTERS(COUNTERS),
    .COUNTER_W(COUNTER_W),
    .UPDATE_PORTS(UNITS),
    .MONITOR_PORTS(1)
  ) u_sync_unit (
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .clear_valid_i(clear_counter_valid_i),
    .clear_index_i(clear_counter_index_i),
    .update_valid_i(unit_done & update_enable),
    .update_index_i(update_index),
    .update_amount_i(update_amount),
    .monitor_valid_i(1'b0),
    .monitor_index_i({COUNTER_INDEX_W{1'b0}}),
    .monitor_expected_i({COUNTER_W{1'b0}}),
    .monitor_ready_o(monitor_unused),
    .debug_index_i({COUNTER_INDEX_W{1'b0}}),
    .debug_value_o(debug_unused),
    .counters_flat_o(counters_o)
  );

  assign csu_request_valid_o = csu_waiting_q;
  assign csu_request_instr_o = csu_instruction_q;
  assign issue_mask_o = issue_valid;
  assign done_mask_o = unit_done;
  assign busy_o = (queue_count_o != 0) || (|unit_busy);

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      csu_waiting_q <= 1'b0;
      csu_inflight_q <= 1'b0;
      csu_instruction_q <= {INSTR_W{1'b0}};
      csu_update_enable_q <= 1'b0;
      csu_update_index_q <= {COUNTER_INDEX_W{1'b0}};
      csu_update_amount_q <= {COUNTER_W{1'b0}};
    end else begin
      if (issue_valid[`M100_UNIT_CSU] && unit_ready[`M100_UNIT_CSU]) begin
        csu_waiting_q <= 1'b1;
        csu_instruction_q <= issue_instr[`M100_UNIT_CSU*INSTR_W +: INSTR_W];
        csu_update_enable_q <=
          issue_instr[`M100_UNIT_CSU*INSTR_W + `M100_UPDATE_ENABLE_BIT];
        csu_update_index_q <= issue_instr[
          `M100_UNIT_CSU*INSTR_W + `M100_UPDATE_IDX_LSB +: COUNTER_INDEX_W
        ];
        csu_update_amount_q <= issue_instr[
          `M100_UNIT_CSU*INSTR_W + `M100_UPDATE_AMOUNT_LSB +: COUNTER_W
        ];
      end
      if (csu_request_valid_o && csu_request_ready_i) begin
        csu_waiting_q <= 1'b0;
        csu_inflight_q <= 1'b1;
      end
      if (csu_done_i)
        csu_inflight_q <= 1'b0;
    end
  end
endmodule
