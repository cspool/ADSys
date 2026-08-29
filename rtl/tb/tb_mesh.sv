`timescale 1ns/1ps

module tb_mesh;
  localparam integer PORTS = 4;
  localparam integer DATA_W = 32;
  localparam integer DEST_W = 2;
  reg clk = 0;
  reg rst_n = 0;
  reg [PORTS-1:0] valid_in;
  wire [PORTS-1:0] ready_out;
  reg [PORTS*DEST_W-1:0] destination;
  reg [PORTS*DATA_W-1:0] data_in;
  wire [PORTS-1:0] valid_out;
  reg [PORTS-1:0] ready_in;
  wire [PORTS*DATA_W-1:0] data_out;
  integer accepted;
  integer cycles;

  always #5 clk = ~clk;

  mesh_crossbar #(.PORTS(PORTS), .DATA_W(DATA_W)) dut (
    .clk_i(clk), .rst_ni(rst_n), .valid_i(valid_in), .ready_o(ready_out),
    .destination_i(destination), .data_i(data_in), .valid_o(valid_out),
    .ready_i(ready_in), .data_o(data_out)
  );

  initial begin
    valid_in = 0; destination = 0; data_in = 0; ready_in = 4'hf;
    repeat (3) @(posedge clk); rst_n = 1;
    @(negedge clk);
    valid_in = 4'b0111;
    destination[0*DEST_W +: DEST_W] = 2;
    destination[1*DEST_W +: DEST_W] = 2;
    destination[2*DEST_W +: DEST_W] = 3;
    data_in[0*DATA_W +: DATA_W] = 32'haaaa0000;
    data_in[1*DATA_W +: DATA_W] = 32'hbbbb0001;
    data_in[2*DATA_W +: DATA_W] = 32'hcccc0002;
    #1;
    if (!valid_out[2] || data_out[2*DATA_W +: DATA_W] != 32'haaaa0000)
      $fatal(1, "mesh first arbitration mismatch");
    if (!valid_out[3] || data_out[3*DATA_W +: DATA_W] != 32'hcccc0002)
      $fatal(1, "mesh independent output mismatch");
    accepted = 0;
    cycles = 0;
    while (accepted != 3'b111 && cycles < 4) begin
      @(posedge clk); #1 accepted = accepted | ready_out[2:0];
      @(negedge clk); valid_in[2:0] = valid_in[2:0] & ~accepted[2:0];
      cycles = cycles + 1;
    end
    if (accepted != 3'b111) $fatal(1, "mesh arbitration did not drain inputs");
    $display("PASS tb_mesh");
    $finish;
  end
endmodule

