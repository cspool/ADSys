`timescale 1ns/1ps

module tb_interconnect;
  reg clk = 0;
  reg rst_n = 0;
  reg instr_valid;
  wire instr_ready;
  reg [255:0] instr_in;
  wire flit_valid;
  wire flit_ready;
  wire [63:0] flit;
  wire flit_last;
  wire recv_valid;
  reg recv_ready;
  wire [255:0] instr_out;
  reg drb_valid;
  wire drb_ready;
  reg [3:0] drb_destination;
  reg [31:0] drb_data;
  wire [3:0] drb_valid_out;
  reg [3:0] drb_ready_in;
  wire [4*32-1:0] drb_data_out;
  integer received_count [0:3];
  integer target;

  always #5 clk = ~clk;

  ccb_icb_serializer u_serializer (
    .clk_i(clk), .rst_ni(rst_n), .instr_valid_i(instr_valid),
    .instr_ready_o(instr_ready), .instr_i(instr_in),
    .flit_valid_o(flit_valid), .flit_ready_i(flit_ready),
    .flit_o(flit), .flit_last_o(flit_last), .done_o()
  );
  icb_receiver u_receiver (
    .clk_i(clk), .rst_ni(rst_n), .flit_valid_i(flit_valid),
    .flit_ready_o(flit_ready), .flit_i(flit), .flit_last_i(flit_last),
    .instr_valid_o(recv_valid), .instr_ready_i(recv_ready), .instr_o(instr_out)
  );
  drb_broadcast #(.TARGETS(4), .DATA_W(32)) u_drb (
    .clk_i(clk), .rst_ni(rst_n), .valid_i(drb_valid), .ready_o(drb_ready),
    .destination_i(drb_destination), .data_i(drb_data), .valid_o(drb_valid_out),
    .ready_i(drb_ready_in), .data_o(drb_data_out)
  );

  always @(posedge clk) begin
    for (target = 0; target < 4; target = target + 1)
      if (drb_valid_out[target] && drb_ready_in[target]) begin
        received_count[target] = received_count[target] + 1;
        if (drb_data_out[target*32 +: 32] != 32'h1234abcd)
          $fatal(1, "DRB data mismatch target %0d", target);
      end
  end

  initial begin
    instr_valid = 0; instr_in = 0; recv_ready = 0;
    drb_valid = 0; drb_destination = 0; drb_data = 0; drb_ready_in = 0;
    for (target = 0; target < 4; target = target + 1) received_count[target] = 0;
    repeat (3) @(posedge clk); rst_n = 1;

    instr_in = 256'hfedcba9876543210_0123456789abcdef_deadbeefcafef00d_1122334455667788;
    @(negedge clk); instr_valid = 1;
    @(posedge clk); #1 instr_valid = 0;
    repeat (2) @(posedge clk);
    recv_ready = 1;
    while (!recv_valid) @(posedge clk);
    #1;
    if (instr_out !== instr_in) $fatal(1, "ICB serializer/receiver mismatch");
    @(posedge clk);

    @(negedge clk);
    drb_destination = 4'b1011;
    drb_data = 32'h1234abcd;
    drb_valid = 1;
    @(posedge clk); #1 drb_valid = 0;
    @(negedge clk); drb_ready_in = 4'b0001;
    while (received_count[0] == 0) @(posedge clk);
    @(negedge clk); drb_ready_in = 4'b0011;
    while (received_count[1] == 0) @(posedge clk);
    @(negedge clk); drb_ready_in = 4'b1111;
    while (received_count[3] == 0) @(posedge clk);
    @(negedge clk);
    if (received_count[0] != 1 || received_count[1] != 1 ||
        received_count[2] != 0 || received_count[3] != 1)
      $fatal(1, "DRB delivery counts %0d %0d %0d %0d",
             received_count[0], received_count[1], received_count[2], received_count[3]);
    $display("PASS tb_interconnect");
    $finish;
  end
endmodule
