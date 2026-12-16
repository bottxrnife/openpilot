#include "lladc_declarations.h"

void register_set(volatile uint32_t *addr, uint32_t val, uint32_t mask);

void adc_init(ADC_TypeDef *adc) {
  register_set(&(ADC->CCR), ADC_CCR_TSVREFE, 0xC30000U);
  register_set(&(adc->CR2), ADC_CR2_ADON, 0xFF7F0F03U);
}

static uint16_t adc_get_raw(const adc_signal_t *signal) {
  // sample time
  if (signal->channel < 10U) {
    signal->adc->SMPR2 = ((uint32_t) signal->sample_time << (signal->channel * 3U));
  } else {
    signal->adc->SMPR1 = ((uint32_t) signal->sample_time << ((signal->channel - 10U) * 3U));
  }

  // select channel
  signal->adc->JSQR = ((uint32_t) signal->channel << 15U);

  // start conversion
  signal->adc->SR &= ~(ADC_SR_JEOC);
  signal->adc->CR2 |= ADC_CR2_JSWSTART;
  while (!(signal->adc->SR & ADC_SR_JEOC));

  return signal->adc->JDR1;
}

uint16_t adc_get_mV(const adc_signal_t *signal) {
  return (adc_get_raw(signal) * current_board->avdd_mV) / 4095U;
}

// F413 VREFINT factory calibration is measured at VDDA = 3300 mV.
// Serialize the conversion with the SBU reads on the same ADC.
void adc_check(uint32_t expected_avdd_mV) {
  const uint16_t calibration = *(const uint16_t *)0x1FFF7A2AU;
  ENTER_CRITICAL();
  uint16_t raw = adc_get_raw(&(const adc_signal_t) ADC_CHANNEL_DEFAULT(ADC1, 17));
  uint32_t avdd_mV = (raw == 0U) ? 0U : ((3300U * calibration) / raw);
  if ((avdd_mV <= ((expected_avdd_mV * 9U) / 10U)) || (avdd_mV >= ((expected_avdd_mV * 11U) / 10U))) {
    fault_occurred_value(FAULT_ADC, avdd_mV);
  }
  EXIT_CRITICAL();
}

#ifndef BOOTSTUB
// On the F413 channel 18 selects temperature when VBATE is off. The factory
// samples at 30 and 110 C use the nominal 3.3 V supply checked above.
static float dts_get_temperature(void) {
  int32_t cal30 = *(const uint16_t *)0x1FFF7A2CU;
  int32_t cal110 = *(const uint16_t *)0x1FFF7A2EU;
  int32_t raw = adc_get_raw(&(const adc_signal_t) ADC_CHANNEL_DEFAULT(ADC1, 18));
  if ((cal30 == cal110) || (cal30 > 4095) || (cal110 > 4095)) {
    fault_occurred_value(FAULT_ADC, raw);
    return 215.0f;
  }
  return 30.0f + ((float)(raw - cal30) * 80.0f / (float)(cal110 - cal30));
}
#endif
