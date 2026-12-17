/*
 * ESP8266 LoRa USB-Serial Gateway Firmware (GW_01)
 *
 * Radio  : LoRa Ra-02 SX1278 @ 433.92 MHz
 *          SCK=GPIO14(D5), MISO=GPIO12(D6), MOSI=GPIO13(D7),
 *          NSS=GPIO5(D1), RST=GPIO16(D0), DIO0=GPIO4(D2)
 * Output : Framed serial lines at 115200 baud:
 *          - GATEWAY_READY gateway_id=GW_01
 *          - TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":...,"snr_db":...,"payload":{...}}
 *          - [DIAG] / [WARN] / [ERR] diagnostic lines
 * Scope  : No Wi-Fi, no MQTT, no simulated bin telemetry.
 */

#include <Arduino.h>
#include <LoRa.h>
#include <SPI.h>
#include <math.h>

#include "config.h"

static bool loraReady = false;

static bool isSafeSingleLineJsonObject(const char* buf, size_t len) {
  if (len < 2 || buf[0] != '{' || buf[len - 1] != '}') {
    return false;
  }

  int braceDepth = 0;
  bool inString = false;
  bool escaped = false;

  for (size_t i = 0; i < len; ++i) {
    unsigned char ch = static_cast<unsigned char>(buf[i]);
    // Reject control characters (including CR/LF) that would corrupt line framing
    if (ch < 0x20 || ch == 0x7F) {
      return false;
    }

    if (escaped) {
      escaped = false;
      continue;
    }
    if (ch == '\\' && inString) {
      escaped = true;
      continue;
    }
    if (ch == '"') {
      inString = !inString;
      continue;
    }
    if (!inString) {
      if (ch == '{') {
        ++braceDepth;
      } else if (ch == '}') {
        --braceDepth;
        if (braceDepth < 0) {
          return false;
        }
      }
    }
  }

  if (inString || braceDepth != 0) {
    return false;
  }

  return strstr(buf, "\"v\"") != nullptr && strstr(buf, "\"id\"") != nullptr;
}

static bool initLoRaReceiver() {
  SPI.begin();
  LoRa.setPins(PIN_LORA_NSS, PIN_LORA_RST, PIN_LORA_DIO0);

  if (!LoRa.begin(LORA_FREQ_HZ)) {
    return false;
  }

  LoRa.setSpreadingFactor(LORA_SPREADING_FACTOR);
  LoRa.setSignalBandwidth(LORA_BANDWIDTH_HZ);
  LoRa.setCodingRate4(LORA_CODING_RATE);
  LoRa.setSyncWord(LORA_SYNC_WORD);
  LoRa.enableCrc();
  return true;
}

void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  delay(200);
  Serial.println();
  Serial.println(F("[DIAG] Initializing ESP8266 LoRa Gateway..."));

  loraReady = initLoRaReceiver();
  if (!loraReady) {
    Serial.println(F("[ERR] LoRa Ra-02 initialization failed. Check 3.3V power, SPI wiring, and antenna."));
    return;
  }

  Serial.println(F("[DIAG] LoRa Ra-02 RX ready at 433.92 MHz (SF7, BW125k, CR4/5, CRC=ON)."));
  Serial.print(F("GATEWAY_READY gateway_id="));
  Serial.println(GATEWAY_ID);
}

void loop() {
  if (!loraReady) {
    delay(1000);
    return;
  }

  int packetSize = LoRa.parsePacket();
  if (packetSize <= 0) {
    yield();
    return;
  }

  if (packetSize > MAX_LORA_PAYLOAD_BYTES) {
    while (LoRa.available()) {
      LoRa.read();
    }
    Serial.print(F("[WARN] Dropped oversized LoRa packet: bytes="));
    Serial.println(packetSize);
    return;
  }

  char payload[MAX_LORA_PAYLOAD_BYTES + 1];
  size_t idx = 0;
  while (LoRa.available() && idx < MAX_LORA_PAYLOAD_BYTES) {
    int b = LoRa.read();
    if (b >= 0) {
      payload[idx++] = static_cast<char>(b);
    }
  }
  payload[idx] = '\0';

  if (!isSafeSingleLineJsonObject(payload, idx)) {
    Serial.print(F("[WARN] Dropped malformed LoRa payload: bytes="));
    Serial.println(idx);
    return;
  }

  long rssiDbm = LoRa.packetRssi();
  float snrDb = LoRa.packetSnr();

  Serial.print(F("TELEMETRY:{\"gateway_id\":\""));
  Serial.print(GATEWAY_ID);
  Serial.print(F("\",\"rssi_dbm\":"));
  Serial.print(rssiDbm);
  Serial.print(F(",\"snr_db\":"));
  if (!isnan(snrDb) && isfinite(snrDb)) {
    Serial.print(snrDb, 2);
  } else {
    Serial.print(F("null"));
  }
  Serial.print(F(",\"payload\":"));
  Serial.print(payload);
  Serial.println(F("}"));
}
