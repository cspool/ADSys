`include "include/m100_defs.svh"

module shared_service_unit #(
  parameter integer CLIENTS = 4,
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer CLIENT_W = $clog2(CLIENTS)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire [CLIENTS-1:0]                   request_valid_i,
  output reg  [CLIENTS-1:0]                   request_ready_o,
  input  wire [CLIENTS*INSTR_W-1:0]           request_instr_i,
  output reg  [CLIENTS-1:0]                   done_o,
  output wire                                  busy_o
);
  reg busy_q;
  reg [31:0] remaining_q;
  reg [CLIENT_W-1:0] owner_q;
  reg [CLIENT_W-1:0] round_robin_q;
  integer offset;
  integer candidate;
  integer selected;
  reg found;

  assign busy_o = busy_q;

  always @* begin
    request_ready_o = {CLIENTS{1'b0}};
    selected = 0;
    found = 1'b0;
    offset = 0;
    candidate = 0;
    if (!busy_q) begin
      for (offset = 0; offset < CLIENTS; offset = offset + 1) begin
        candidate = (round_robin_q + offset) % CLIENTS;
        if (!found && request_valid_i[candidate]) begin
          found = 1'b1;
          selected = candidate;
          request_ready_o[candidate] = 1'b1;
        end
      end
    end
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      busy_q <= 1'b0;
      remaining_q <= 32'd0;
      owner_q <= {CLIENT_W{1'b0}};
      round_robin_q <= {CLIENT_W{1'b0}};
      done_o <= {CLIENTS{1'b0}};
    end else begin
      done_o <= {CLIENTS{1'b0}};
      if (!busy_q && found) begin
        busy_q <= 1'b1;
        owner_q <= selected[CLIENT_W-1:0];
        remaining_q <= (request_instr_i[selected*INSTR_W + `M100_WORK_LSB +: 32] == 32'd0) ?
                       32'd1 : request_instr_i[selected*INSTR_W + `M100_WORK_LSB +: 32];
        round_robin_q <= (selected == CLIENTS-1) ?
                         {CLIENT_W{1'b0}} : selected + 1'b1;
      end else if (busy_q) begin
        if (remaining_q <= 32'd1) begin
          busy_q <= 1'b0;
          remaining_q <= 32'd0;
          done_o[owner_q] <= 1'b1;
        end else begin
          remaining_q <= remaining_q - 1'b1;
        end
      end
    end
  end
endmodule
