/*
 * I2C scanner for ESP32-S3.
 * Wiring: SDA -> GPIO4, SCL -> GPIO5, VCC -> 3V3, GND -> GND.
 * Open Serial Monitor at 115200. A healthy SSD1306 shows 0x3C (or 0x3D).
 */

#include <Wire.h>

#define I2C_SDA 4
#define I2C_SCL 5

void setup() {
  Serial.begin(115200);
  delay(500);
  Wire.begin(I2C_SDA, I2C_SCL);
  Wire.setClock(100000);
  Serial.println("\nI2C scanner: SDA=4 SCL=5");
}

void loop() {
  uint8_t count = 0;
  Serial.println("scan...");
  for (uint8_t addr = 1; addr < 127; ++addr) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  found 0x%02X\n", addr);
      ++count;
    }
  }
  Serial.printf("done: %u device(s)\n\n", (unsigned)count);
  delay(3000);
}
