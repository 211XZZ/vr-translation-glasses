/*
 * Verta glasses — OLED bring-up test
 * Board:   ESP32-S3 Dev Module
 * Wiring:  OLED VCC -> 3V3
 *          OLED GND -> GND
 *          OLED SDA -> GPIO4
 *          OLED SCL -> GPIO5
 * Library: Adafruit SSD1306 + Adafruit GFX
 *
 * Serial monitor: 115200 baud
 */

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define SCREEN_W 128
#define SCREEN_H 64
#define I2C_SDA  4
#define I2C_SCL  5

// Some modules use 0x3D instead of 0x3C; the sketch probes both.
Adafruit_SSD1306 display(SCREEN_W, SCREEN_H, &Wire, -1);

static bool oled_begin() {
  const uint8_t addrs[] = {0x3C, 0x3D};
  for (uint8_t addr : addrs) {
    // 4th arg false = do not call Wire.begin() again (we set the pins above).
    if (display.begin(SSD1306_SWITCHCAPVCC, addr, true, false)) {
      Serial.printf("OLED found at 0x%02X\n", addr);
      return true;
    }
    Serial.printf("No OLED at 0x%02X\n", addr);
  }
  return false;
}

static void scan_i2c() {
  Serial.println("Scanning I2C bus...");
  uint8_t found = 0;
  for (uint8_t addr = 1; addr < 127; ++addr) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  device at 0x%02X\n", addr);
      ++found;
    }
  }
  if (!found) Serial.println("  nothing found - check SDA/SCL/power");
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\nVerta OLED test");

  Wire.begin(I2C_SDA, I2C_SCL);
  Wire.setClock(400000);

  if (!oled_begin()) {
    scan_i2c();
    Serial.println("OLED init failed. Code stays here; fix wiring and press RST.");
    while (true) delay(1000);
  }

  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1);
  display.setCursor(0, 0);
  display.println("AI Translator");
  display.println("Ready");
  display.println();
  display.println("SDA=4  SCL=5");
  display.println("128x64 SSD1306");
  display.display();

  Serial.println("Display OK: 'AI Translator Ready'");
}

void loop() {
  // Heartbeat so you can tell the board is alive without touching the OLED.
  static uint32_t last = 0;
  if (millis() - last > 5000) {
    last = millis();
    Serial.printf("alive, heap=%u\n", (unsigned)ESP.getFreeHeap());
  }
  delay(50);
}
