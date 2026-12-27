# red_pitaya.xdc - pins of the STEMlab 125-14 (Z7010) and the 125-14 PRO Z7020 Gen 2.
# Both boards use the same pins for everything in here.

# 125 MHz clock from the ADC, a differential pair.
# There is no create_clock here on purpose: the Clocking Wizard already defines this clock
# (8 ns, with its jitter), and a second definition would replace it.
set_property IOSTANDARD DIFF_HSTL_I_18 [get_ports {adc_clk_p_i adc_clk_n_i}]
set_property PACKAGE_PIN U18 [get_ports adc_clk_p_i]
set_property PACKAGE_PIN U19 [get_ports adc_clk_n_i]

# LEDs: slow edges and a weak driver are enough, and their delay does not matter
set_property IOSTANDARD LVCMOS33 [get_ports {led_o[*]}]
set_property SLEW SLOW [get_ports {led_o[*]}]
set_property DRIVE 4 [get_ports {led_o[*]}]
set_property PACKAGE_PIN F16 [get_ports {led_o[0]}]
set_property PACKAGE_PIN F17 [get_ports {led_o[1]}]
set_property PACKAGE_PIN G15 [get_ports {led_o[2]}]
set_property PACKAGE_PIN H15 [get_ports {led_o[3]}]
set_property PACKAGE_PIN K14 [get_ports {led_o[4]}]
set_property PACKAGE_PIN G14 [get_ports {led_o[5]}]
set_property PACKAGE_PIN J15 [get_ports {led_o[6]}]
set_property PACKAGE_PIN J14 [get_ports {led_o[7]}]
set_false_path -to [get_ports {led_o[*]}]

# DIO: fast slew and strong drive
set_property IOSTANDARD LVCMOS33 [get_ports {dio_o[*]}]
set_property SLEW FAST [get_ports {dio_o[*]}]
set_property DRIVE 8 [get_ports {dio_o[*]}]
set_property IOB TRUE [get_ports {dio_o[*]}]
set_property PACKAGE_PIN G18 [get_ports {dio_o[0]}]
set_property PACKAGE_PIN H17 [get_ports {dio_o[1]}]
set_property PACKAGE_PIN H18 [get_ports {dio_o[2]}]
set_property PACKAGE_PIN K18 [get_ports {dio_o[3]}]
set_property PACKAGE_PIN L15 [get_ports {dio_o[4]}]
set_property PACKAGE_PIN L17 [get_ports {dio_o[5]}]
set_property PACKAGE_PIN J16 [get_ports {dio_o[6]}]
set_property PACKAGE_PIN M15 [get_ports {dio_o[7]}]
set_false_path -to [get_ports {dio_o[*]}]
