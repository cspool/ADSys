`include "include/m100_defs.svh"

package m100_pkg;
  localparam int INSTR_W = `M100_INSTR_W;
  localparam int DEST_W = `M100_DEST_W;
  localparam int COUNTERS = `M100_COUNTERS;
  localparam int COUNTER_W = `M100_COUNTER_W;

  typedef enum logic [2:0] {
    UNIT_TCU  = `M100_UNIT_TCU,
    UNIT_CVU  = `M100_UNIT_CVU,
    UNIT_DTDU = `M100_UNIT_DTDU,
    UNIT_GSDU = `M100_UNIT_GSDU,
    UNIT_CSU  = `M100_UNIT_CSU,
    UNIT_SU   = `M100_UNIT_SU
  } unit_e;

  typedef logic [INSTR_W-1:0] instruction_t;

  function automatic unit_e instruction_unit(input instruction_t instruction);
    instruction_unit = unit_e'(instruction[`M100_UNIT_MSB:`M100_UNIT_LSB]);
  endfunction

  function automatic logic [31:0] instruction_work(input instruction_t instruction);
    instruction_work = instruction[`M100_WORK_MSB:`M100_WORK_LSB];
  endfunction

  function automatic logic [DEST_W-1:0] instruction_dest(input instruction_t instruction);
    instruction_dest = instruction[`M100_DEST_MSB:`M100_DEST_LSB];
  endfunction
endpackage

