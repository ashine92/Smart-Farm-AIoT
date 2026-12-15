"""Reproducible SIMULATED MD2 cases; real pyfao56, no device executor."""
from datetime import date,timedelta,datetime,timezone
from dataclasses import asdict
from app.services.irrigation import (get_default_md2_parameters,FAO56IrrigationService,IrrigationDecisionService,
    IrrigationSystemParameters,WeatherInputDataset,DailyWeatherRecord,ForecastRainfallInput,SensorObservationInput)
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock

def irrigation_cases():
    crop,soil=get_default_md2_parameters()
    soil.theta0.value=.23;crop.Zrini.value=.30;crop.Zrmax.value=.30
    # Shorten initial/development stages only in this labelled fixture so all
    # seven simulated days are in the growth stage; not a production parameter.
    crop.Lini.value=0;crop.Ldev.value=0
    start=date(2026,12,1)
    weather=WeatherInputDataset(latitude=10,elevation_m=10,records=[DailyWeatherRecord(date=start+timedelta(days=i),tmax_c=32,tmin_c=24,rhmean_pct=60,solar_radiation_mj_m2=20,wind_speed_m_s=2,rain_mm=0,irrigation_mm=0) for i in range(7)])
    model=FAO56IrrigationService().calculate(weather,crop,soil)
    system=IrrigationSystemParameters(irrigated_area_m2=1000,flow_rate_m3_per_hour=5)
    cases=[]
    for name,rain,vwc in [('A',0,25),('B',30,25),('C',0,38)]:
        forecast=ForecastRainfallInput(forecast_days=2,total_rain_forecast_mm=rain,rain_probability_pct=95 if rain else 0,forecast_source='SIMULATED daily model',is_simulated=True)
        sensor=SensorObservationInput(soil_moisture_vwc_pct=vwc,observed_at=datetime(2026,12,7,8,tzinfo=timezone.utc),sensor_status='ONLINE')
        decision=IrrigationDecisionService().evaluate(model,system,forecast,sensor)
        dr_for_policy = 0.0 if name == 'C' else decision.root_zone_depletion_mm
        policy=IoTSafetyInterlock.evaluate_control_request('SIMULATED station','pump','on',fao56_dr_mm=dr_for_policy,fao56_decision_status='POSSIBLE_EXCESS_WATER' if name=='C' else decision.decision_status.value,forecast_rain_mm=rain,user_role='ADMIN',is_confirmed=False)
        cases.append({'case':name,'data_mode':'SIMULATED','inputs':{'crop':asdict(crop),'soil':asdict(soil),'weather':asdict(weather),'forecast':asdict(forecast),'sensor':asdict(sensor),'system':asdict(system)},
            'calculation':model.to_dict(),'recommendation':decision.to_dict(),'policy':policy,
            'limits':['VWC is one simulated observation, not a root-zone water balance conversion.','38% is the configured operating threshold, not a universal biological limit.','No irrigation/RPC executor exists in this script.']})
    return cases

if __name__=='__main__':
    import json
    from pathlib import Path
    output=Path('reports/core4');output.mkdir(exist_ok=True)
    cases=irrigation_cases();(output/'irrigation_cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print(json.dumps([{'case':c['case'],'decision':c['recommendation']['decision_status'],'Dr_mm':c['recommendation']['root_zone_depletion_mm'],'policy':c['policy']['status']} for c in cases]))
