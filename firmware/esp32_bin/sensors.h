#pragma once

#include <Arduino.h>
#include <DHT.h>
#include <math.h>
#include "config.h"

struct SensorSnapshot {
  bool distanceValid;
  float distanceCm;
  float diagnosticFillPct;

  bool mq2Valid;
  int mq2Raw;

  bool tempValid;
  float tempC;

  bool humidityValid;
  float humidityPct;
};

inline void sortFloatArray(float* arr, int len) {
  for (int i = 1; i < len; ++i) {
    float key = arr[i];
    int j = i - 1;
    while (j >= 0 && arr[j] > key) {
      arr[j + 1] = arr[j];
      --j;
    }
    arr[j + 1] = key;
  }
}

inline bool readSingleUltrasonicCm(float& outCm) {
  digitalWrite(PIN_US_TRIG, LOW);
  delayMicroseconds(3);
  digitalWrite(PIN_US_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_US_TRIG, LOW);

  unsigned long durationUs = pulseIn(PIN_US_ECHO, HIGH, US_TIMEOUT_US);
  if (durationUs == 0) {
    return false;
  }

  // Speed of sound ~ 343 m/s -> 0.0343 cm/us (round trip / 2)
  float cm = (static_cast<float>(durationUs) * 0.0343f) * 0.5f;
  if (cm < US_MIN_VALID_CM || cm > US_MAX_VALID_CM) {
    return false;
  }

  outCm = cm;
  return true;
}

inline bool readUltrasonicMedianCm(float& outCm) {
  float samples[US_SAMPLE_COUNT];
  int validCount = 0;

  for (int i = 0; i < US_SAMPLE_COUNT; ++i) {
    float reading = 0.0f;
    if (readSingleUltrasonicCm(reading)) {
      samples[validCount++] = reading;
    }
    if (i + 1 < US_SAMPLE_COUNT) {
      delay(US_SAMPLE_DELAY_MS);
    }
  }

  if (validCount == 0) {
    return false;
  }

  sortFloatArray(samples, validCount);
  if (validCount % 2 == 1) {
    outCm = samples[validCount / 2];
  } else {
    outCm = 0.5f * (samples[(validCount / 2) - 1] + samples[validCount / 2]);
  }
  return true;
}

inline float calculateDiagnosticFillPercent(float distanceCm) {
  if (US_EMPTY_CM <= US_FULL_CM) {
    return 0.0f;
  }
  float pct = 100.0f * (US_EMPTY_CM - distanceCm) / (US_EMPTY_CM - US_FULL_CM);
  if (pct < 0.0f) return 0.0f;
  if (pct > 100.0f) return 100.0f;
  return pct;
}

inline bool readGasRawAveraged(int& outRaw) {
  long sum = 0;
  int maxAdc = (1 << GAS_ADC_BITS) - 1;

  for (int i = 0; i < GAS_SAMPLE_COUNT; ++i) {
    int sample = analogRead(PIN_GAS_AO);
    if (sample < 0 || sample > maxAdc) {
      return false;
    }
    sum += sample;
    if (i + 1 < GAS_SAMPLE_COUNT) {
      delay(GAS_SAMPLE_DELAY_MS);
    }
  }

  outRaw = static_cast<int>(sum / GAS_SAMPLE_COUNT);
  return true;
}

inline SensorSnapshot acquireAllSensors(DHT& dht) {
  SensorSnapshot snap;

  // 1. Ultrasonic distance (median filtered)
  snap.distanceValid = readUltrasonicMedianCm(snap.distanceCm);
  snap.diagnosticFillPct =
      snap.distanceValid ? calculateDiagnosticFillPercent(snap.distanceCm) : 0.0f;

  // 2. MQ135 raw 12-bit ADC (20-sample average, 5 ms spacing)
  snap.mq2Valid = readGasRawAveraged(snap.mq2Raw);

  // 3. DHT11 temperature and humidity (validated independently; never substitute 0)
  float t = dht.readTemperature();
  float h = dht.readHumidity();

  snap.tempValid =
      !isnan(t) && isfinite(t) && t >= DHT_MIN_TEMP_C && t <= DHT_MAX_TEMP_C;
  snap.tempC = snap.tempValid ? t : 0.0f;

  snap.humidityValid =
      !isnan(h) && isfinite(h) && h >= DHT_MIN_HUM_PCT && h <= DHT_MAX_HUM_PCT;
  snap.humidityPct = snap.humidityValid ? h : 0.0f;

  return snap;
}
