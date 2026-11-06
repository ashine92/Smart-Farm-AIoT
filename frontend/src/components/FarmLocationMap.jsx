import React, { useState, useEffect, useRef, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  MapPin, Check, RotateCcw, AlertTriangle, Info,
  Compass, Navigation, Loader2, Globe, ShieldCheck,
  Sun, Droplets, Wind, Sparkles, RefreshCw
} from 'lucide-react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { cn } from '../lib/utils';
import api from '../lib/api';
import toast from 'react-hot-toast';

// Haversine formula to calculate distance between two coordinates in km
function calculateDistanceKm(lat1, lon1, lat2, lon2) {
  if (lat1 == null || lon1 == null || lat2 == null || lon2 == null) return 0;
  const R = 6371; // Earth radius in km
  const dLat = (lat2 - lat1) * (Math.PI / 180);
  const dLon = (lon2 - lon1) * (Math.PI / 180);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * (Math.PI / 180)) * Math.cos(lat2 * (Math.PI / 180)) *
    Math.sin(dLon / 2) * Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

// Custom modern SVG Marker Pin with radar pulse ring
function createCustomPinIcon(label = 'Farm') {
  return L.divIcon({
    className: 'custom-farm-pin',
    html: `
      <div style="position: relative; width: 36px; height: 36px; display: flex; align-items: center; justify-content: center;">
        <span style="position: absolute; width: 32px; height: 32px; border-radius: 9999px; background-color: rgba(16, 185, 129, 0.4); animation: ping 1.5s cubic-bezier(0, 0, 0.2, 1) infinite;"></span>
        <div style="position: relative; width: 28px; height: 28px; border-radius: 9999px; background: #059669; border: 2.5px solid #ffffff; box-shadow: 0 4px 12px rgba(0,0,0,0.3); display: flex; align-items: center; justify-content: center; color: white;">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"></path>
            <circle cx="12" cy="10" r="3"></circle>
          </svg>
        </div>
      </div>
    `,
    iconSize: [36, 36],
    iconAnchor: [18, 28],
    popupAnchor: [0, -28],
  });
}

// Coordinate presets for quick testing across Vietnam agricultural regions
const LOCATION_PRESETS = [
  { name: 'Tân Lập, Mộc Hóa, Long An (Vùng dứa MD2)', lat: 10.6500, lon: 105.9500 },
  { name: 'Tân Phước, Tiền Giang (Chuyên canh dứa Queen/MD2)', lat: 10.4500, lon: 106.2500 },
  { name: 'Đà Lạt, Lâm Đồng (Nông nghiệp công nghệ cao)', lat: 11.9404, lon: 108.4583 },
  { name: 'Pleiku, Gia Lai (Vùng đất đỏ bazan Tây Nguyên)', lat: 13.9833, lon: 108.0000 },
  { name: 'Cần Thơ (Đồng bằng Sông Cửu Long)', lat: 10.0452, lon: 105.7469 },
  { name: 'TP. Hồ Chí Minh', lat: 10.8231, lon: 106.6297 },
];

export default function FarmLocationMap({
  farm,
  onLocationUpdated,
  currentWeather,
  loadingWeather,
  onRefreshWeather,
}) {
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const markerRef = useRef(null);

  // Initial saved coordinates
  const initialLat = farm?.latitude != null ? Number(farm.latitude) : 10.8231;
  const initialLon = farm?.longitude != null ? Number(farm.longitude) : 106.6297;
  const isOriginallyConfigured = farm?.latitude != null && farm?.longitude != null;

  // Local editing states
  const [latInput, setLatInput] = useState(isOriginallyConfigured ? String(farm.latitude) : '10.8231');
  const [lonInput, setLonInput] = useState(isOriginallyConfigured ? String(farm.longitude) : '106.6297');
  const [locationName, setLocationName] = useState(farm?.location || 'Tân Lập, Mộc Hóa, Long An');
  const [isSaving, setIsSaving] = useState(false);
  const [errors, setErrors] = useState({});

  // Sync state when farm prop changes
  useEffect(() => {
    if (farm) {
      const lat = farm.latitude != null ? String(farm.latitude) : '10.8231';
      const lon = farm.longitude != null ? String(farm.longitude) : '106.6297';
      setLatInput(lat);
      setLonInput(lon);
      setLocationName(farm.location || '');
      setErrors({});

      const numLat = parseFloat(lat);
      const numLon = parseFloat(lon);
      if (!isNaN(numLat) && !isNaN(numLon) && markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([numLat, numLon]);
        mapInstanceRef.current.setView([numLat, numLon], 13);
      }
    }
  }, [farm?.id, farm?.latitude, farm?.longitude]);

  // Numeric parsed values
  const parsedLat = parseFloat(latInput);
  const parsedLon = parseFloat(lonInput);
  const isValidCoords =
    !isNaN(parsedLat) && parsedLat >= -90 && parsedLat <= 90 &&
    !isNaN(parsedLon) && parsedLon >= -180 && parsedLon <= 180;

  // Calculate distance shifted from original
  const distanceShiftedKm = useMemo(() => {
    if (!isOriginallyConfigured || !isValidCoords) return 0;
    return calculateDistanceKm(initialLat, initialLon, parsedLat, parsedLon);
  }, [initialLat, initialLon, parsedLat, parsedLon, isOriginallyConfigured, isValidCoords]);

  // Validate inputs
  const validate = () => {
    const errs = {};
    const lat = parseFloat(latInput);
    const lon = parseFloat(lonInput);

    if (latInput.trim() === '' || isNaN(lat)) {
      errs.latitude = 'Vĩ độ (Latitude) phải là một số thực.';
    } else if (lat < -90 || lat > 90) {
      errs.latitude = 'Vĩ độ phải nằm trong khoảng từ -90.0 đến +90.0 (WGS84).';
    }

    if (lonInput.trim() === '' || isNaN(lon)) {
      errs.longitude = 'Kinh độ (Longitude) phải là một số thực.';
    } else if (lon < -180 || lon > 180) {
      errs.longitude = 'Kinh độ phải nằm trong khoảng từ -180.0 đến +180.0 (WGS84).';
    }

    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  // Initialize and manage Leaflet Map lifecycle
  useEffect(() => {
    const timer = setTimeout(() => {
      if (!mapContainerRef.current) return;

      if (!mapInstanceRef.current) {
        const centerLat = isValidCoords ? parsedLat : initialLat;
        const centerLon = isValidCoords ? parsedLon : initialLon;

        const map = L.map(mapContainerRef.current, {
          center: [centerLat, centerLon],
          zoom: 13,
          zoomControl: true,
          attributionControl: true,
        });

        // OpenStreetMap standard tile layer
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 19,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
        }).addTo(map);

        // Draggable Marker
        const marker = L.marker([centerLat, centerLon], {
          draggable: true,
          icon: createCustomPinIcon(farm?.name),
        }).addTo(map);

        marker.bindPopup(`
          <div style="font-family: inherit; font-size: 12px; line-height: 1.4;">
            <b style="color: #059669; font-size: 13px;">${farm?.name || 'Nông trại'}</b><br/>
            <span style="color: #64748b;">Kéo ghim hoặc click trên bản đồ để đổi vị trí</span>
          </div>
        `).openPopup();

        // Marker dragend event
        marker.on('dragend', () => {
          const pos = marker.getLatLng();
          const newLat = pos.lat.toFixed(6);
          const newLon = pos.lng.toFixed(6);
          setLatInput(newLat);
          setLonInput(newLon);
          marker.getPopup().setContent(`
            <div style="font-family: inherit; font-size: 12px; line-height: 1.4;">
              <b style="color: #059669; font-size: 13px;">${farm?.name || 'Nông trại'}</b><br/>
              <span style="font-family: monospace; font-size: 11px;">${newLat}°B, ${newLon}°Đ</span>
            </div>
          `).openPopup();
        });

        // Map click event
        map.on('click', (e) => {
          const newLat = e.latlng.lat.toFixed(6);
          const newLon = e.latlng.lng.toFixed(6);
          marker.setLatLng(e.latlng);
          setLatInput(newLat);
          setLonInput(newLon);
          marker.getPopup().setContent(`
            <div style="font-family: inherit; font-size: 12px; line-height: 1.4;">
              <b style="color: #059669; font-size: 13px;">${farm?.name || 'Nông trại'}</b><br/>
              <span style="font-family: monospace; font-size: 11px;">${newLat}°B, ${newLon}°Đ</span>
            </div>
          `).openPopup();
        });

        mapInstanceRef.current = map;
        markerRef.current = marker;

        map.invalidateSize();
      } else {
        mapInstanceRef.current.invalidateSize();
      }
    }, 150);

    return () => {
      clearTimeout(timer);
    };
  }, []);

  // Sync marker and map center when input fields change manually
  const handleInputChange = (field, value) => {
    if (field === 'latitude') {
      setLatInput(value);
      const lat = parseFloat(value);
      const lon = parseFloat(lonInput);
      if (!isNaN(lat) && lat >= -90 && lat <= 90 && !isNaN(lon) && markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([lat, lon]);
        mapInstanceRef.current.panTo([lat, lon]);
      }
    } else if (field === 'longitude') {
      setLonInput(value);
      const lat = parseFloat(latInput);
      const lon = parseFloat(value);
      if (!isNaN(lon) && lon >= -180 && lon <= 180 && !isNaN(lat) && markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([lat, lon]);
        mapInstanceRef.current.panTo([lat, lon]);
      }
    }
  };

  // Apply a coordinate preset
  const handleSelectPreset = (preset) => {
    setLatInput(preset.lat.toFixed(6));
    setLonInput(preset.lon.toFixed(6));
    setLocationName(preset.name);
    setErrors({});
    if (markerRef.current && mapInstanceRef.current) {
      markerRef.current.setLatLng([preset.lat, preset.lon]);
      mapInstanceRef.current.setView([preset.lat, preset.lon], 13);
      markerRef.current.getPopup().setContent(`
        <div style="font-family: inherit; font-size: 12px; line-height: 1.4;">
          <b style="color: #059669; font-size: 13px;">${preset.name}</b><br/>
          <span style="font-family: monospace; font-size: 11px;">${preset.lat}°B, ${preset.lon}°Đ</span>
        </div>
      `).openPopup();
    }
    toast.success(`Đã chọn tọa độ ${preset.name}. Bấm "Lưu & Cập nhật API" để đồng bộ dữ liệu thời tiết.`);
  };

  // Browser Geolocation
  const handleGetDeviceLocation = () => {
    if (!navigator.geolocation) {
      toast.error('Trình duyệt không hỗ trợ Geolocation.');
      return;
    }
    toast.loading('Đang lấy tọa độ GPS từ thiết bị...', { id: 'gps-loading' });
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        toast.dismiss('gps-loading');
        const lat = pos.coords.latitude.toFixed(6);
        const lon = pos.coords.longitude.toFixed(6);
        setLatInput(lat);
        setLonInput(lon);
        if (markerRef.current && mapInstanceRef.current) {
          markerRef.current.setLatLng([pos.coords.latitude, pos.coords.longitude]);
          mapInstanceRef.current.setView([pos.coords.latitude, pos.coords.longitude], 14);
        }
        toast.success(`Đã lấy tọa độ GPS: ${lat}°B, ${lon}°Đ`);
      },
      (err) => {
        toast.dismiss('gps-loading');
        toast.error(`Không thể lấy tọa độ GPS: ${err.message}`);
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  };

  // Reset to original saved location
  const handleResetToCurrent = () => {
    if (isOriginallyConfigured) {
      setLatInput(String(initialLat));
      setLonInput(String(initialLon));
      setLocationName(farm?.location || '');
      setErrors({});
      if (markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([initialLat, initialLon]);
        mapInstanceRef.current.setView([initialLat, initialLon], 13);
      }
      toast.success('Đã khôi phục vị trí lưu trữ ban đầu.');
    } else {
      setLatInput('10.8231');
      setLonInput('106.6297');
      if (markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([10.8231, 106.6297]);
        mapInstanceRef.current.setView([10.8231, 106.6297], 13);
      }
    }
  };

  // Save coordinates and trigger API update
  const handleSave = async () => {
    if (!validate()) return;
    if (!farm?.id) {
      toast.error('Thiếu farm_id hợp lệ.');
      return;
    }

    setIsSaving(true);
    try {
      const payload = {
        latitude: parseFloat(latInput),
        longitude: parseFloat(lonInput),
        location_name: locationName.trim() || undefined,
        entity_type: 'farm',
        entity_id: farm.id,
      };

      let res;
      try {
        res = await api.patch(`/farms/${farm.id}/location`, payload);
      } catch {
        res = await api.put(`/farms/${farm.id}/location`, payload);
      }

      toast.success('Tọa độ nông trại đã được lưu & bộ nhớ đệm thời tiết đã làm mới!');

      const updatedFarm = {
        ...farm,
        latitude: payload.latitude,
        longitude: payload.longitude,
        location: payload.location_name || farm.location,
      };

      if (onLocationUpdated) {
        onLocationUpdated(updatedFarm);
      } else if (onRefreshWeather) {
        onRefreshWeather();
      }
    } catch (err) {
      console.error('Failed to update farm location:', err);
      toast.error(err?.response?.data?.detail || 'Lỗi khi cập nhật tọa độ nông trại.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-4">
      {/* ── HEADER & STATUS ─────────────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border/40 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base sm:text-lg font-bold text-foreground flex items-center gap-2">
              <Compass size={20} className="text-emerald-500" />
              <span>Bản đồ Định vị Nông trại & Trạm Khí tượng</span>
            </h2>
            <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20 flex items-center gap-1">
              <Globe size={11} /> WGS84 (EPSG:4326)
            </span>
          </div>
          <p className="text-xs text-muted-foreground mt-0.5">
            Điều chỉnh kinh độ, vĩ độ bằng click/kéo ghim hoặc nhập số để cập nhật tự động dữ liệu dự báo thời tiết Open-Meteo & mô hình FAO-56.
          </p>
        </div>

        {/* Live Weather Snapshot Chip connected to this location */}
        <div className="flex flex-wrap items-center gap-2">
          {currentWeather?.current && (
            <div className="inline-flex items-center gap-3 bg-muted/40 px-3 py-1.5 rounded-xl border border-border/50 text-xs font-mono">
              <span className="flex items-center gap-1 text-amber-500 font-bold">
                <Sun size={13} /> {currentWeather.current.temperature_c}°C
              </span>
              <span className="flex items-center gap-1 text-blue-500 font-bold">
                <Droplets size={13} /> {currentWeather.current.humidity_pct}%
              </span>
              <span className="flex items-center gap-1 text-cyan-500 font-bold">
                <Wind size={13} /> {currentWeather.current.wind_speed_2m_ms} m/s
              </span>
            </div>
          )}

          <button
            type="button"
            onClick={onRefreshWeather}
            disabled={loadingWeather}
            title="Làm mới dữ liệu thời tiết API theo tọa độ này"
            className="p-2 rounded-xl border border-border/60 hover:bg-muted text-muted-foreground hover:text-foreground transition cursor-pointer"
          >
            <RefreshCw size={14} className={cn(loadingWeather && "animate-spin text-primary")} />
          </button>
        </div>
      </div>

      {/* ── MAP CONTAINER & CONTROLS SPLIT ─────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* LEAFLET MAP VIEW */}
        <div className="lg:col-span-8 flex flex-col space-y-2">
          <div className="relative w-full h-[320px] sm:h-[380px] rounded-2xl overflow-hidden border border-border/80 shadow-inner bg-slate-950">
            <div ref={mapContainerRef} className="w-full h-full z-0" />

            {/* Floating Map Help Overlay */}
            <div className="absolute top-3 left-14 z-[400] bg-background/90 dark:bg-slate-900/90 backdrop-blur-md px-3 py-1.5 rounded-xl border border-border/70 shadow-sm text-[11px] font-medium text-foreground flex items-center gap-1.5 pointer-events-none">
              <MapPin size={12} className="text-emerald-500" />
              <span>Click hoặc kéo thả ghim xanh để đặt tọa độ</span>
            </div>

            {/* Center GPS Action Button */}
            <button
              type="button"
              onClick={handleGetDeviceLocation}
              title="Định vị tọa độ thiết bị của bạn"
              className="absolute bottom-3 right-3 z-[400] bg-background/90 hover:bg-background dark:bg-slate-900/90 dark:hover:bg-slate-800 text-foreground px-3 py-2 rounded-xl border border-border shadow-md text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors"
            >
              <Navigation size={13} className="text-primary" />
              <span>Lấy vị trí GPS</span>
            </button>
          </div>

          <div className="flex items-center justify-between text-[11px] text-muted-foreground px-1">
            <span>Leaflet Maps • OpenStreetMap contributors</span>
            <span className="font-mono">
              Đang chọn: {isValidCoords ? `${parsedLat.toFixed(5)}°B, ${parsedLon.toFixed(5)}°Đ` : 'Tọa độ chưa hợp lệ'}
            </span>
          </div>
        </div>

        {/* COORDINATE EDITING PANEL */}
        <div className="lg:col-span-4 flex flex-col justify-between space-y-4 bg-muted/20 rounded-2xl border border-border/60 p-4">
          <div className="space-y-3.5">
            <div>
              <label className="text-xs font-bold text-foreground block mb-1">
                Tên địa danh / Nông trại
              </label>
              <input
                type="text"
                value={locationName}
                onChange={(e) => setLocationName(e.target.value)}
                placeholder="Ví dụ: Nông trường Dứa MD2 Mộc Hóa"
                className="w-full text-xs px-3 py-2 rounded-xl border border-border/80 bg-background text-foreground focus:outline-hidden focus:ring-2 focus:ring-primary/30"
              />
            </div>

            {/* Latitude input */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-bold text-foreground">
                  Vĩ độ (Latitude) <span className="text-rose-500">*</span>
                </label>
                <span className="text-[10px] text-muted-foreground font-mono">[-90° đến +90°]</span>
              </div>
              <input
                type="number"
                step="0.0001"
                value={latInput}
                onChange={(e) => handleInputChange('latitude', e.target.value)}
                placeholder="10.8231"
                className={cn(
                  "w-full text-xs font-mono px-3 py-2 rounded-xl border bg-background text-foreground focus:outline-hidden focus:ring-2 focus:ring-primary/30",
                  errors.latitude ? "border-rose-500" : "border-border/80"
                )}
              />
              {errors.latitude && <p className="text-[10px] text-rose-500 mt-1">{errors.latitude}</p>}
            </div>

            {/* Longitude input */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-bold text-foreground">
                  Kinh độ (Longitude) <span className="text-rose-500">*</span>
                </label>
                <span className="text-[10px] text-muted-foreground font-mono">[-180° đến +180°]</span>
              </div>
              <input
                type="number"
                step="0.0001"
                value={lonInput}
                onChange={(e) => handleInputChange('longitude', e.target.value)}
                placeholder="106.6297"
                className={cn(
                  "w-full text-xs font-mono px-3 py-2 rounded-xl border bg-background text-foreground focus:outline-hidden focus:ring-2 focus:ring-primary/30",
                  errors.longitude ? "border-rose-500" : "border-border/80"
                )}
              />
              {errors.longitude && <p className="text-[10px] text-rose-500 mt-1">{errors.longitude}</p>}
            </div>

            {/* Preset Selector */}
            <div>
              <label className="text-[11px] font-semibold text-muted-foreground block mb-1">
                Vùng nông nghiệp mẫu (Presets)
              </label>
              <select
                onChange={(e) => {
                  const preset = LOCATION_PRESETS.find(p => p.name === e.target.value);
                  if (preset) handleSelectPreset(preset);
                }}
                defaultValue=""
                className="w-full text-xs px-2.5 py-1.5 rounded-xl border border-border/80 bg-background text-foreground focus:outline-hidden focus:ring-2 focus:ring-primary/30"
              >
                <option value="" disabled>-- Chọn vùng canh tác để thử nghiệm API --</option>
                {LOCATION_PRESETS.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name} ({p.lat.toFixed(2)}, {p.lon.toFixed(2)})
                  </option>
                ))}
              </select>
            </div>

            {/* Distance shift alert (>50km) */}
            {distanceShiftedKm > 50 && (
              <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 text-[11px] flex items-start gap-2">
                <AlertTriangle size={15} className="shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold">Độ lệch: ~{distanceShiftedKm.toFixed(1)} km.</span> Dữ liệu khí tượng Open-Meteo và mô hình nước FAO-56 sẽ tự động làm mới theo vị trí mới.
                </div>
              </div>
            )}
          </div>

          {/* Action Buttons */}
          <div className="space-y-2 pt-2 border-t border-border/40">
            <button
              type="button"
              onClick={handleSave}
              disabled={isSaving || !isValidCoords}
              className="w-full py-2.5 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-bold text-xs flex items-center justify-center gap-2 shadow-sm transition-all cursor-pointer"
            >
              {isSaving ? (
                <>
                  <Loader2 size={14} className="animate-spin" />
                  <span>Đang lưu & làm mới API...</span>
                </>
              ) : (
                <>
                  <Check size={14} strokeWidth={2.5} />
                  <span>Lưu tọa độ & Cập nhật API</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleResetToCurrent}
              disabled={isSaving}
              className="w-full py-2 px-3 rounded-xl border border-border/80 hover:bg-muted text-muted-foreground hover:text-foreground text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
            >
              <RotateCcw size={12} />
              <span>Khôi phục vị trí lưu trữ</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
