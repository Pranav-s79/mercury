current_design uart
set clk_period 10.0
create_clock -name core_clock -period $clk_period [get_ports clk]
set non_clock_inputs [delete_from_list [all_inputs] [get_ports clk]]
set_input_delay  [expr $clk_period * 0.2] -clock core_clock $non_clock_inputs
set_output_delay [expr $clk_period * 0.2] -clock core_clock [all_outputs]
# rx is asynchronous to clk and goes through a 2-flop synchronizer
set_false_path -from [get_ports rx]
