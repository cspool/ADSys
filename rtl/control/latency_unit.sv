`include "include/m100_defs.svh"

module latency_unit #(
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer COUNTER_INDEX_W = 6,
  parameter integer COUNTER_W = `M100_COUNTER_W
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  issue_valid_i,
  output wire                                  issue_ready_o,
  input  wire [INSTR_W-1:0]                   issue_instr_i,
  output reg                                   done_o,
  output reg                                   update_enable_o,
  output reg  [COUNTER_INDEX_W-1:0]           update_index_o,
  output reg  [COUNTER_W-1:0]                 update_amount_o,
  output wire                                  busy_o
);
  reg [31:0] remaining_q;
  reg busy_q;

  assign issue_ready_o = !busy_q;
  assign busy_o = busy_q;

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      remaining_q <= 32'd0;
      busy_q <= 1'b0;
      done_o <= 1'b0;
      update_enable_o <= 1'b0;
      update_index_o <= {COUNTER_INDEX_W{1'b0}};
      update_amount_o <= {COUNTER_W{1'b0}};
    end else begin
      done_o <= 1'b0;
      if (issue_valid_i && issue_ready_o) begin
        busy_q <= 1'b1;
        remaining_q <= (issue_instr_i[`M100_WORK_MSB:`M100_WORK_LSB] == 32'd0) ?
                       32'd1 : issue_instr_i[`M100_WORK_MSB:`M100_WORK_LSB];
        update_enable_o <= issue_instr_i[`M100_UPDATE_ENABLE_BIT];
        update_index_o <= issue_instr_i[`M100_UPDATE_IDX_MSB:`M100_UPDATE_IDX_LSB];
        update_amount_o <= issue_instr_i[`M100_UPDATE_AMOUNT_MSB:`M100_UPDATE_AMOUNT_LSB];
      end else if (busy_q) begin
        if (remaining_q <= 32'd1) begin
          busy_q <= 1'b0;
          remaining_q <= 32'd0;
          done_o <= 1'b1;
        end else begin
          remaining_q <= remaining_q - 1'b1;
        end
      end
    end
  end
endmodule

