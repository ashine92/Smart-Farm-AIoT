# Irrigation Guide for Lettuce

## Water Requirements

### General Requirements
- Total water need: 300-500mm per crop cycle
- Peak demand: 4-6 L/m²/day during active growth
- Minimum soil moisture: 60% field capacity
- Maximum soil moisture: 85% field capacity (avoid waterlogging)

### Stage-Specific Requirements
| Growth Stage | Water Need (L/m²/day) | Soil Moisture Target (%) | Irrigation Frequency |
|-------------|----------------------|--------------------------|---------------------|
| Germination | 1-2 | 70-80 | 4-6x daily (mist) |
| Seedling | 2-3 | 65-75 | 3-4x daily |
| Vegetative | 3-5 | 60-75 | 2-4x daily |
| Head Formation | 4-6 | 60-70 | 2-3x daily |
| Pre-harvest | 2-3 | 55-65 | 1-2x daily |

## Irrigation Methods

### Drip Irrigation (Recommended)
- **Advantages**: Water efficiency 90-95%, reduced disease pressure, precise fertilizer delivery
- **Setup**: 
  - Emitter spacing: 20-30cm
  - Flow rate: 1-2 L/h per emitter
  - Lateral spacing: 30-40cm (match row spacing)
  - Operating pressure: 0.5-1.5 bar
- **Schedule**: 
  - Morning (06:00): Primary irrigation
  - Midday (12:00): Supplemental if soil moisture < threshold
  - Evening (17:00): Light irrigation

### Sprinkler Irrigation
- **Advantages**: Good coverage, cooling effect
- **Disadvantages**: Disease risk, water loss to evaporation
- **Use**: Only during establishment, avoid during heading
- **Schedule**: Early morning only, allow foliage to dry before noon

### Sub-irrigation (Ebb and Flow)
- **Advantages**: No foliar wetting, uniform moisture
- **Setup**: Flood benches to 2-3cm depth for 10-15 minutes
- **Frequency**: 2-4x daily based on substrate moisture

## Smart Irrigation Decision Rules

### Rule 1: Soil Moisture Based
```
IF soil_moisture < 60% THEN
    START irrigation
    DURATION: until soil_moisture reaches 75%
ENDIF

IF soil_moisture > 85% THEN
    STOP irrigation
    ALERT: "Soil moisture too high - check drainage"
ENDIF
```

### Rule 2: Temperature Adjusted
```
IF temperature > 28°C THEN
    INCREASE irrigation frequency by 50%
    ADD mist cooling cycle every 2 hours
ENDIF

IF temperature < 10°C THEN
    REDUCE irrigation frequency by 50%
    AVOID irrigation during night
ENDIF
```

### Rule 3: Weather Forecast Integration
```
IF forecast_rain_probability > 70% AND forecast_rain_amount > 5mm THEN
    SKIP next scheduled irrigation
    MONITOR soil moisture closely
ENDIF

IF forecast_temperature > 35°C THEN
    PRE-IRRIGATE in early morning
    SCHEDULE additional cooling mist
ENDIF
```

### Rule 4: EC/pH Monitoring
```
IF drainage_EC > 2.5 mS/cm THEN
    FLUSH with plain water (2x normal volume)
    REDUCE nutrient concentration by 20%
ENDIF

IF drainage_pH < 5.5 OR drainage_pH > 7.0 THEN
    ADJUST pH of irrigation solution
    ALERT: "pH out of range"
ENDIF
```

## Water Quality Requirements
- pH: 5.5-6.5 (adjust with phosphoric acid or potassium hydroxide)
- EC: < 0.5 mS/cm (source water)
- Hardness: < 150 ppm CaCO₃
- Sodium: < 50 ppm
- Chloride: < 100 ppm
- Bicarbonate: < 120 ppm
- Iron: < 1 ppm
- Manganese: < 0.5 ppm

## Water Conservation Strategies
1. Mulch soil surface to reduce evaporation (30-50% water savings)
2. Irrigate during early morning to minimize evaporative loss
3. Use soil moisture sensors for precision scheduling
4. Collect and recirculate drainage water (with UV treatment)
5. Monitor weather data to adjust irrigation in real-time
6. Install rain sensors to pause irrigation during rainfall
