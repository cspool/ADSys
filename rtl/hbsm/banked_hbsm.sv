module banked_hbsm #(
`ifdef ADSYS_SYNTH_SMALL
  parameter integer TOTAL_BYTES = 256,
  parameter integer BANKS = 4,
  parameter integer REQUESTERS = 2,
  parameter integer DATA_W = 32,
`else
  parameter integer TOTAL_BYTES = 2*1024*1024,
  parameter integer BANKS = 32,
  parameter integer REQUESTERS = 8,
  parameter integer DATA_W = 256,
`endif
  parameter integer ADDR_W = 32,
  parameter integer DATA_BYTES = DATA_W/8,
  parameter integer LINE_SHIFT = $clog2(DATA_BYTES),
  parameter integer BANK_W = $clog2(BANKS),
  parameter integer REQUESTER_W = $clog2(REQUESTERS),
  parameter integer TOTAL_LINES = TOTAL_BYTES/DATA_BYTES
) (
  input  wire                                      clk_i,
  input  wire                                      rst_ni,
  input  wire [REQUESTERS-1:0]                    req_valid_i,
  input  wire [REQUESTERS-1:0]                    req_write_i,
  input  wire [REQUESTERS*ADDR_W-1:0]             req_addr_i,
  input  wire [REQUESTERS*DATA_W-1:0]             req_wdata_i,
  input  wire [REQUESTERS*DATA_BYTES-1:0]         req_wstrb_i,
  output reg  [REQUESTERS-1:0]                    req_ready_o,
  output wire [REQUESTERS-1:0]                    rsp_valid_o,
  input  wire [REQUESTERS-1:0]                    rsp_ready_i,
  output wire [REQUESTERS*DATA_W-1:0]             rsp_rdata_o
);
  reg [DATA_W-1:0] memory [0:TOTAL_LINES-1];
  reg [REQUESTER_W-1:0] round_robin_q [0:BANKS-1];
  reg [REQUESTERS-1:0] response_valid_q;
  reg [DATA_W-1:0] response_data_q [0:REQUESTERS-1];
  reg [BANKS-1:0] grant_valid;
  integer grant_requester [0:BANKS-1];
  integer bank;
  integer offset;
  integer candidate;
  integer requester;
  integer byte_index;
  integer line_index;
  reg [ADDR_W-1:0] candidate_address;
  reg candidate_can_accept;

  assign rsp_valid_o = response_valid_q;
  generate
    genvar response_index;
    for (response_index = 0; response_index < REQUESTERS; response_index = response_index + 1) begin : g_response
      assign rsp_rdata_o[response_index*DATA_W +: DATA_W] = response_data_q[response_index];
    end
  endgenerate

  always @* begin
    req_ready_o = {REQUESTERS{1'b0}};
    grant_valid = {BANKS{1'b0}};
    for (bank = 0; bank < BANKS; bank = bank + 1) begin
      grant_requester[bank] = 0;
      for (offset = 0; offset < REQUESTERS; offset = offset + 1) begin
        candidate = (round_robin_q[bank] + offset) % REQUESTERS;
        candidate_address = req_addr_i[candidate*ADDR_W +: ADDR_W];
        candidate_can_accept = req_write_i[candidate] || !response_valid_q[candidate] ||
                               rsp_ready_i[candidate];
        if (!grant_valid[bank] && req_valid_i[candidate] && candidate_can_accept &&
            (candidate_address[LINE_SHIFT +: BANK_W] == bank[BANK_W-1:0])) begin
          grant_valid[bank] = 1'b1;
          grant_requester[bank] = candidate;
          req_ready_o[candidate] = 1'b1;
        end
      end
    end
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      response_valid_q <= {REQUESTERS{1'b0}};
      for (bank = 0; bank < BANKS; bank = bank + 1)
        round_robin_q[bank] <= {REQUESTER_W{1'b0}};
      for (requester = 0; requester < REQUESTERS; requester = requester + 1)
        response_data_q[requester] <= {DATA_W{1'b0}};
    end else begin
      for (requester = 0; requester < REQUESTERS; requester = requester + 1)
        if (response_valid_q[requester] && rsp_ready_i[requester])
          response_valid_q[requester] <= 1'b0;

      for (bank = 0; bank < BANKS; bank = bank + 1) begin
        if (grant_valid[bank]) begin
          requester = grant_requester[bank];
          line_index = req_addr_i[requester*ADDR_W +: ADDR_W] >> LINE_SHIFT;
          round_robin_q[bank] = (requester == REQUESTERS-1) ?
                                {REQUESTER_W{1'b0}} : requester + 1'b1;
          if (req_write_i[requester]) begin
            for (byte_index = 0; byte_index < DATA_BYTES; byte_index = byte_index + 1)
              if (req_wstrb_i[requester*DATA_BYTES + byte_index])
                memory[line_index][byte_index*8 +: 8] =
                  req_wdata_i[requester*DATA_W + byte_index*8 +: 8];
          end else begin
            response_data_q[requester] = memory[line_index];
            response_valid_q[requester] <= 1'b1;
          end
        end
      end
    end
  end
endmodule
