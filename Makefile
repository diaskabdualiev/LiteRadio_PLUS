# GCC build of BETAFPV LiteRadio_PLUS, target LiteRadio_Plus_CC2500 (LiteRadio 2 SE V2 CC2500)
TC ?= $(wildcard toolchain/arm-gnu-toolchain-*/bin)
CC = $(TC)/arm-none-eabi-gcc
OBJCOPY = $(TC)/arm-none-eabi-objcopy
SIZE = $(TC)/arm-none-eabi-size
OPT ?= -Os
B = build
DEFS = -DUSE_HAL_DRIVER -DSTM32F103xB -DLiteRadio_Plus_CC2500 $(EXTRA_DEFS)
INCS = -IInc -IDrivers/STM32F1xx_HAL_Driver/Inc -IDrivers/STM32F1xx_HAL_Driver/Inc/Legacy -IMiddlewares/Third_Party/FreeRTOS/Source/include -IMiddlewares/Third_Party/FreeRTOS/Source/CMSIS_RTOS -IMiddlewares/ST/STM32_USB_Device_Library/Core/Inc -IDrivers/CMSIS/Device/ST/STM32F1xx/Include -IDrivers/CMSIS/Include -IUSER/Drivers -IUSER/Hardware -IMiddlewares/ST/STM32_USB_Device_Library/Class/CustomHID/Inc -IUSER/protocol -Igcc-port
CFLAGS = -MMD -MP -mcpu=cortex-m3 -mthumb $(OPT) -g -std=gnu99 -ffunction-sections -fdata-sections -fno-common -Wall -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function -Wno-pointer-sign -Wno-error=implicit-function-declaration -Wno-error=incompatible-pointer-types -Wno-error=int-conversion $(DEFS) $(INCS)
LDFLAGS = -mcpu=cortex-m3 -mthumb -specs=nano.specs -specs=nosys.specs -Tgcc-port/STM32F103CB_app_0x8000.ld -Wl,--gc-sections -Wl,-Map=$(B)/app.map -Wl,--print-memory-usage
SRCS = Src/main.c Src/gpio.c Src/freertos.c Src/adc.c Src/dma.c Src/iwdg.c Src/spi.c Src/tim.c Src/usart.c Src/usb_device.c Src/usbd_conf.c Src/usbd_desc.c Src/usbd_custom_hid_if.c Src/stm32f1xx_it.c Src/stm32f1xx_hal_msp.c Src/stm32f1xx_hal_timebase_tim.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_gpio_ex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_pcd.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_pcd_ex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_ll_usb.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_rcc.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_rcc_ex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_gpio.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_dma.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_cortex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_pwr.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_flash.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_flash_ex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_exti.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_adc.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_adc_ex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_iwdg.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_spi.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_tim.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_tim_ex.c Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_uart.c Src/system_stm32f1xx.c Middlewares/Third_Party/FreeRTOS/Source/croutine.c Middlewares/Third_Party/FreeRTOS/Source/event_groups.c Middlewares/Third_Party/FreeRTOS/Source/list.c Middlewares/Third_Party/FreeRTOS/Source/queue.c Middlewares/Third_Party/FreeRTOS/Source/stream_buffer.c Middlewares/Third_Party/FreeRTOS/Source/tasks.c Middlewares/Third_Party/FreeRTOS/Source/timers.c Middlewares/Third_Party/FreeRTOS/Source/CMSIS_RTOS/cmsis_os.c Middlewares/Third_Party/FreeRTOS/Source/portable/MemMang/heap_4.c Middlewares/ST/STM32_USB_Device_Library/Core/Src/usbd_core.c Middlewares/ST/STM32_USB_Device_Library/Core/Src/usbd_ctlreq.c Middlewares/ST/STM32_USB_Device_Library/Core/Src/usbd_ioreq.c Middlewares/ST/STM32_USB_Device_Library/Class/CustomHID/Src/usbd_customhid.c USER/Drivers/stmflash.c USER/Drivers/joystick.c USER/Drivers/mixes.c USER/Drivers/radiolink.c USER/Drivers/function.c USER/Drivers/status.c USER/Hardware/gimbal.c USER/Hardware/switches.c USER/Hardware/buzzer.c USER/Hardware/key.c USER/Hardware/cc2500.c USER/Hardware/rgb.c USER/Drivers/delay.c USER/protocol/frsky_d16.c USER/protocol/frsky_d8.c USER/protocol/s_fhss.c USER/protocol/crsf.c USER/Drivers/pc_control.c gcc-port/port.c
OBJS = $(patsubst %.c,$(B)/%.o,$(SRCS)) $(B)/startup.o
all: $(B)/app.bin
$(B)/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@
$(B)/startup.o: gcc-port/startup_stm32f103xb.s
	@mkdir -p $(B)
	$(CC) -mcpu=cortex-m3 -mthumb -c $< -o $@
$(B)/app.elf: $(OBJS)
	$(CC) $(OBJS) $(LDFLAGS) -o $@
	$(SIZE) $@
$(B)/app.bin: $(B)/app.elf
	$(OBJCOPY) -O binary $< $@
	@ls -l $@
-include $(OBJS:.o=.d)
clean:
	rm -rf $(B)
.PHONY: all clean
