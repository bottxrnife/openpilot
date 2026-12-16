# Original comma three Panda firmware

This is a bench port for the internal DOS STM32F413. It has only been cross-compiled and checked offline. Do not use it on a vehicle. It requires independent review and validation on an isolated test bench.

The application, hardware health format, USB protocol and safety hooks come from [NotAutopilot/panda 5d86342](https://github.com/NotAutopilot/panda/tree/5d86342e8a504974cb19c1861b1c8a42af3b822f). The DOS board, STM32F4 peripheral definitions, CMSIS headers, timer strobes and bxCAN driver were adapted from [MagZu/panda 13412ca](https://github.com/MagZu/panda/tree/13412caa7d62795f74adf2abdb08213ab38cdc26/F4/f4_base/board). Upstream license notices are retained. Both builds use the same unmodified safety registry from [NotAutopilot/opendbc 9908716](https://github.com/NotAutopilot/opendbc/tree/990871660fedbb6c4ee36ce42b192051d2284c76/opendbc/safety). The board-specific register selections follow ST's [TIM5 input mapping](https://github.com/STMicroelectronics/stm32f4xx-hal-driver/blob/master/Inc/stm32f4xx_hal_tim_ex.h) and [ADC calibration and channel definitions](https://github.com/STMicroelectronics/stm32f4xx-hal-driver/blob/master/Inc/stm32f4xx_ll_adc.h).

The F4 serial conversion follows the [legacy Panda DFU mapping](https://github.com/xnor-tech/panda/blob/67eb2f14303e8c594daf73cdc7a2c87bdfa4d10c/python/dfu.py). A three-byte packet version response from old DOS firmware cannot validate the current packet formats. The host rejects health and CAN operations until the expected eight-byte response is present.

## Offline build

From this directory, with the pinned opendbc importable and the ARM GCC toolchain available, run the following commands. They build the debug images without connecting to a board.

```sh
scons -j4 board/obj/panda.bin.signed board/obj/bootstub.panda.bin \
  board/obj/panda_h7.bin.signed board/obj/bootstub.panda_h7.bin
python3 tests/dos/verify_build.py
```

## Scope and limits

* Only USB hardware ID 6 selects the F4 image. It uses classic CAN up to eight bytes, the original TIM1 camera strobes and the DOS USB transport. The F4 app starts at 0x08004000. The original bootloader handoff word stays at 0x2001FFFC.
* F4 uses the shared MPU safety region, stack guard, redundant safety state, watchdog, clock checks, register tracking, relay readback, CPU and FPU checks, flash CRC and RAM tests. Its clock check uses TIM5 input 4 and its internal voltage reference uses ADC1.
* The F413 has a single ADC. It cannot independently compare SBU readings using ADC2. It also lacks the H7 ECC monitors and the H7 sound and SPI DMA paths. Those H7-specific diagnostics remain in the H7 build. F4 hardware diagnostics are not equivalent to the H7 set.
* Offline validation cannot establish boot compatibility with the installed bootstub, working USB enumeration, the correctness of CAN timing, watchdog and fault behavior, fan and temperature readings, or relay and harness behavior. Verify all of them on isolated hardware before considering any further integration.
