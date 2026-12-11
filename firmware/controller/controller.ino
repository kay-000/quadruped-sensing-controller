const int PIN_FWD = 25;
const int PIN_BACK = 26;
const int PIN_STAND = 27;
#include "driver/gpio.h"
#include "driver/rtc_io.h"

const int PIN_LDR = 32;
const int PIN_LED = 2;

const unsigned long PERIOD_US = 10000;
unsigned long nextSample = 0;
int state = 0;
unsigned long blinkAt = 0;

void applyState(int s) {
  state = s;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_FWD, INPUT_PULLUP);
  pinMode(PIN_BACK, INPUT_PULLUP);
  pinMode(PIN_STAND, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_LDR, ADC_11db);
  analogRead(PIN_LDR);
  gpio_pullup_en((gpio_num_t)PIN_LDR);
  rtc_gpio_pullup_en((gpio_num_t)PIN_LDR);
  nextSample = micros();
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c >= '0' && c <= '3') applyState(c - '0');
  }

  unsigned long now = micros();
  if ((long)(now - nextSample) >= 0) {
    nextSample += PERIOD_US;
    int ldr = 0;
    for (int i = 0; i < 8; i++) ldr += analogRead(PIN_LDR);
    ldr = 4095 - ldr / 8;
    Serial.print("D,");
    Serial.print(millis());
    Serial.print(',');
    Serial.print(!digitalRead(PIN_FWD));
    Serial.print(',');
    Serial.print(!digitalRead(PIN_BACK));
    Serial.print(',');
    Serial.print(!digitalRead(PIN_STAND));
    Serial.print(',');
    Serial.println(ldr);
  }

  unsigned long ms = millis();
  bool on = false;
  if (state == 0) on = false;
  if (state == 1) on = (ms % 2000) < 100;
  if (state == 2) on = true;
  if (state == 3) on = (ms / 100) % 2;
  digitalWrite(PIN_LED, on);
}
