`include "include/m100_defs.svh"

module dma_engine #(
  parameter integer ADDR_W = 32,
  parameter integer DATA_W = 256,
  parameter integer LENGTH_W = 24,
  parameter integer INDEX_W = 24,
  parameter integer DATA_BYTES = DATA_W/8
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  cmd_valid_i,
  output wire                                  cmd_ready_o,
  input  wire [1:0]                           cmd_mode_i,
  input  wire [ADDR_W-1:0]                    cmd_src_base_i,
  input  wire [ADDR_W-1:0]                    cmd_dst_base_i,
  input  wire [LENGTH_W-1:0]                  cmd_length_i,
  input  wire [ADDR_W-1:0]                    cmd_src_stride_i,
  input  wire [ADDR_W-1:0]                    cmd_dst_stride_i,
  input  wire [DATA_W-1:0]                    cmd_fill_data_i,
  output wire [LENGTH_W-1:0]                  index_position_o,
  input  wire [INDEX_W-1:0]                   index_i,
  output wire                                  mem_req_valid_o,
  input  wire                                  mem_req_ready_i,
  output wire                                  mem_req_write_o,
  output reg  [ADDR_W-1:0]                    mem_req_addr_o,
  output wire [DATA_W-1:0]                    mem_req_wdata_o,
  input  wire                                  mem_rsp_valid_i,
  input  wire [DATA_W-1:0]                    mem_rsp_rdata_i,
  output reg                                   done_o,
  output wire                                  busy_o
);
  localparam [2:0] STATE_IDLE = 3'd0;
  localparam [2:0] STATE_READ = 3'd1;
  localparam [2:0] STATE_WAIT_READ = 3'd2;
  localparam [2:0] STATE_WRITE = 3'd3;

  reg [2:0] state_q;
  reg [1:0] mode_q;
  reg [ADDR_W-1:0] src_base_q;
  reg [ADDR_W-1:0] dst_base_q;
  reg [ADDR_W-1:0] src_stride_q;
  reg [ADDR_W-1:0] dst_stride_q;
  reg [LENGTH_W-1:0] length_q;
  reg [LENGTH_W-1:0] beat_q;
  reg [DATA_W-1:0] data_q;
  reg [DATA_W-1:0] fill_q;
  wire [ADDR_W-1:0] indexed_offset;

  assign cmd_ready_o = (state_q == STATE_IDLE);
  assign busy_o = (state_q != STATE_IDLE);
  assign index_position_o = beat_q;
  assign indexed_offset = index_i * DATA_BYTES;
  assign mem_req_valid_o = (state_q == STATE_READ) || (state_q == STATE_WRITE);
  assign mem_req_write_o = (state_q == STATE_WRITE);
  assign mem_req_wdata_o = (mode_q == `M100_DMA_FILL) ? fill_q : data_q;

  always @* begin
    if (state_q == STATE_READ) begin
      if (mode_q == `M100_DMA_GATHER)
        mem_req_addr_o = src_base_q + indexed_offset;
      else
        mem_req_addr_o = src_base_q + beat_q * src_stride_q;
    end else begin
      if (mode_q == `M100_DMA_SCATTER)
        mem_req_addr_o = dst_base_q + indexed_offset;
      else
        mem_req_addr_o = dst_base_q + beat_q * dst_stride_q;
    end
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      state_q <= STATE_IDLE;
      mode_q <= `M100_DMA_LINEAR;
      src_base_q <= {ADDR_W{1'b0}};
      dst_base_q <= {ADDR_W{1'b0}};
      src_stride_q <= DATA_BYTES;
      dst_stride_q <= DATA_BYTES;
      length_q <= {LENGTH_W{1'b0}};
      beat_q <= {LENGTH_W{1'b0}};
      data_q <= {DATA_W{1'b0}};
      fill_q <= {DATA_W{1'b0}};
      done_o <= 1'b0;
    end else begin
      done_o <= 1'b0;
      case (state_q)
        STATE_IDLE: begin
          if (cmd_valid_i) begin
            mode_q <= cmd_mode_i;
            src_base_q <= cmd_src_base_i;
            dst_base_q <= cmd_dst_base_i;
            src_stride_q <= cmd_src_stride_i;
            dst_stride_q <= cmd_dst_stride_i;
            length_q <= cmd_length_i;
            beat_q <= {LENGTH_W{1'b0}};
            fill_q <= cmd_fill_data_i;
            if (cmd_length_i == {LENGTH_W{1'b0}}) begin
              done_o <= 1'b1;
              state_q <= STATE_IDLE;
            end else if (cmd_mode_i == `M100_DMA_FILL) begin
              state_q <= STATE_WRITE;
            end else begin
              state_q <= STATE_READ;
            end
          end
        end
        STATE_READ: begin
          if (mem_req_ready_i)
            state_q <= STATE_WAIT_READ;
        end
        STATE_WAIT_READ: begin
          if (mem_rsp_valid_i) begin
            data_q <= mem_rsp_rdata_i;
            state_q <= STATE_WRITE;
          end
        end
        STATE_WRITE: begin
          if (mem_req_ready_i) begin
            if ((beat_q + 1'b1) >= length_q) begin
              state_q <= STATE_IDLE;
              done_o <= 1'b1;
            end else begin
              beat_q <= beat_q + 1'b1;
              state_q <= (mode_q == `M100_DMA_FILL) ? STATE_WRITE : STATE_READ;
            end
          end
        end
        default: state_q <= STATE_IDLE;
      endcase
    end
  end
endmodule

