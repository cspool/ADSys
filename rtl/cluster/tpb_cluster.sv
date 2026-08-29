`include "include/m100_defs.svh"

module tpb_cluster #(
  parameter integer TPBS = 4,
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer QUEUE_DEPTH = 16,
  parameter integer COUNTERS = `M100_COUNTERS,
  parameter integer COUNTER_W = `M100_COUNTER_W,
`ifdef ADSYS_SYNTH_SMALL
  parameter integer HBSM_BYTES_PER_TPB = 4096,
`else
  parameter integer HBSM_BYTES_PER_TPB = 2*1024*1024,
`endif
  parameter integer ENABLE_DATAPATH = 1
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  instr_valid_i,
  output wire                                  instr_ready_o,
  input  wire [INSTR_W-1:0]                   instr_i,
  input  wire [TPBS-1:0]                     destination_i,
  input  wire                                  clear_counter_valid_i,
  input  wire [$clog2(COUNTERS)-1:0]          clear_counter_index_i,
  output wire [TPBS-1:0]                     tpb_busy_o,
  output wire [TPBS*6-1:0]                   issue_mask_o,
  output wire [TPBS*6-1:0]                   done_mask_o,
  output wire                                  cluster_idle_o
);
  wire [TPBS-1:0] tpb_instr_ready;
  wire [TPBS-1:0] tpb_instr_valid;
  wire [TPBS-1:0] csu_request_valid;
  wire [TPBS-1:0] csu_request_ready;
  wire [TPBS*INSTR_W-1:0] csu_request_instr;
  wire [TPBS-1:0] csu_done;
  wire shared_cpu_busy;
  wire cluster_accept;

  assign instr_ready_o = &(~destination_i | tpb_instr_ready);
  assign cluster_accept = instr_valid_i && instr_ready_o;
  assign tpb_instr_valid = destination_i & {TPBS{cluster_accept}};
  assign cluster_idle_o = ~(|tpb_busy_o) && !shared_cpu_busy;

  shared_service_unit #(
    .CLIENTS(TPBS),
    .INSTR_W(INSTR_W)
  ) u_shared_cpu (
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .request_valid_i(csu_request_valid),
    .request_ready_o(csu_request_ready),
    .request_instr_i(csu_request_instr),
    .done_o(csu_done),
    .busy_o(shared_cpu_busy)
  );

  generate
    genvar tpb_index;
    for (tpb_index = 0; tpb_index < TPBS; tpb_index = tpb_index + 1) begin : g_tpb
      wire [$clog2(QUEUE_DEPTH+1)-1:0] queue_count_unused;
      wire [COUNTERS*COUNTER_W-1:0] counters_unused;
      wire [7:0] hbsm_ready_unused;
      wire [7:0] hbsm_rsp_valid_unused;
      wire [8*256-1:0] hbsm_rsp_data_unused;
      wire twu_ready_unused;
      wire twu_address_valid_unused;
      wire [31:0] twu_address_unused;
      wire twu_buffer_unused;
      wire twu_done_unused;

      tensor_processing_block #(
        .INSTR_W(INSTR_W),
        .QUEUE_DEPTH(QUEUE_DEPTH),
        .COUNTERS(COUNTERS),
        .COUNTER_W(COUNTER_W),
        .HBSM_BYTES(HBSM_BYTES_PER_TPB),
        .ENABLE_DATAPATH(ENABLE_DATAPATH)
      ) u_tpb (
        .clk_i(clk_i),
        .rst_ni(rst_ni),
        .instr_valid_i(tpb_instr_valid[tpb_index]),
        .instr_ready_o(tpb_instr_ready[tpb_index]),
        .instr_i(instr_i),
        .csu_request_valid_o(csu_request_valid[tpb_index]),
        .csu_request_ready_i(csu_request_ready[tpb_index]),
        .csu_request_instr_o(csu_request_instr[tpb_index*INSTR_W +: INSTR_W]),
        .csu_done_i(csu_done[tpb_index]),
        .clear_counter_valid_i(clear_counter_valid_i),
        .clear_counter_index_i(clear_counter_index_i),
        .issue_mask_o(issue_mask_o[tpb_index*6 +: 6]),
        .done_mask_o(done_mask_o[tpb_index*6 +: 6]),
        .busy_o(tpb_busy_o[tpb_index]),
        .queue_count_o(queue_count_unused),
        .counters_o(counters_unused),
        .hbsm_req_valid_i(8'd0),
        .hbsm_req_write_i(8'd0),
        .hbsm_req_addr_i(256'd0),
        .hbsm_req_wdata_i(2048'd0),
        .hbsm_req_wstrb_i(256'd0),
        .hbsm_req_ready_o(hbsm_ready_unused),
        .hbsm_rsp_valid_o(hbsm_rsp_valid_unused),
        .hbsm_rsp_ready_i(8'hff),
        .hbsm_rsp_rdata_o(hbsm_rsp_data_unused),
        .twu_start_i(1'b0),
        .twu_ready_o(twu_ready_unused),
        .twu_level_count_i(3'd0),
        .twu_initial_i(128'd0),
        .twu_step_i(128'd0),
        .twu_final_i(128'd0),
        .twu_base_i(32'd0),
        .twu_double_buffer_i(1'b0),
        .twu_buffer_offset_i(32'd0),
        .twu_repeat_count_i(16'd0),
        .twu_address_valid_o(twu_address_valid_unused),
        .twu_address_ready_i(1'b1),
        .twu_address_o(twu_address_unused),
        .twu_buffer_select_o(twu_buffer_unused),
        .twu_done_o(twu_done_unused)
      );
    end
  endgenerate
endmodule
