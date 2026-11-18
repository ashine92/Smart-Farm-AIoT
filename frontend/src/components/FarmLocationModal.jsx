import React, { useState, useEffect, useRef, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  MapPin, X, Check, RotateCcw, AlertTriangle, Info,
  Compass, Navigation, Loader2, Globe, ShieldCheck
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
        <span style="position: absolute; width: 32px; height: 32px; border-radius: 9999px; background-color: rgba(16, 185, 129, 0.35); animation: ping 1.5s cubic-bezier(0, 0, 0.2, 1) infinite;"></span>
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

export default function FarmLocationModal({
  isOpen,
  onClose,
  farm,
  onLocationUpdated,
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

  // Reset local state when modal opens or farm changes
  useEffect(() => {
    if (isOpen && farm) {
      const lat = farm.latitude != null ? String(farm.latitude) : '10.8231';
      const lon = farm.longitude != null ? String(farm.longitude) : '106.6297';
      setLatInput(lat);
      setLonInput(lon);
      setLocationName(farm.location || '');
      setErrors({});
    }
  }, [isOpen, farm]);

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
      errs.latitude = 'Vĩ độ phải nằm trong khoảng từ -90.0 đến +90.0.';
    }

    if (lonInput.trim() === '' || isNaN(lon)) {
      errs.longitude = 'Kinh độ (Longitude) phải là một số thực.';
    } else if (lon < -180 || lon > 180) {
      errs.longitude = 'Kinh độ phải nằm trong khoảng từ -180.0 đến +180.0.';
    }

    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  // Initialize and manage Leaflet Map lifecycle
  useEffect(() => {
    if (!isOpen) {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
        markerRef.current = null;
      }
      return;
    }

    // Delay slightly to ensure modal DOM is mounted and sized
    const timer = setTimeout(() => {
      if (!mapContainerRef.current) return;

      if (!mapInstanceRef.current) {
        const centerLat = isValidCoords ? parsedLat : initialLat;
        const centerLon = isValidCoords ? parsedLon : initialLon;

        const map = L.map(mapContainerRef.current, {
          center: [centerLat, centerLon],
          zoom: 14,
          zoomControl: true,
        });

        // Esri World Imagery Satellite tile layer (High availability, satellite view)
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
          subdomains: 'abc',
          maxZoom: 19,
          attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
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

        // Force map resize check
        map.invalidateSize();
      } else {
        mapInstanceRef.current.invalidateSize();
      }
    }, 150);

    return () => {
      clearTimeout(timer);
    };
  }, [isOpen]);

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

  // Reset to original saved location
  const handleResetToCurrent = () => {
    if (isOriginallyConfigured) {
      setLatInput(String(initialLat));
      setLonInput(String(initialLon));
      setLocationName(farm?.location || '');
      setErrors({});
      if (markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([initialLat, initialLon]);
        mapInstanceRef.current.setView([initialLat, initialLon], 14);
      }
      toast.success('Đã khôi phục vị trí đã lưu.');
    } else {
      setLatInput('10.8231');
      setLonInput('106.6297');
      if (markerRef.current && mapInstanceRef.current) {
        markerRef.current.setLatLng([10.8231, 106.6297]);
        mapInstanceRef.current.setView([10.8231, 106.6297], 14);
      }
    }
  };

  // Save coordinates to backend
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

      const res = await api.patch(`/farms/${farm.id}/location`, payload);
      const updatedData = res?.data || res;

      toast.success('Tọa độ nông trại đã được lưu thành công!');
      if (onLocationUpdated) {
        onLocationUpdated({
          ...farm,
          latitude: payload.latitude,
          longitude: payload.longitude,
          location: payload.location_name || farm.location,
        });
      }
      onClose();
    } catch (err) {
      console.error('Failed to update farm location:', err);
      // Fallback: try PUT if PATCH returned 405
      try {
        const payload = {
          latitude: parseFloat(latInput),
          longitude: parseFloat(lonInput),
          location_name: locationName.trim() || undefined,
        };
        const res = await api.put(`/farms/${farm.id}/location`, payload);
        toast.success('Tọa độ nông trại đã được cập nhật thành công!');
        if (onLocationUpdated) {
          onLocationUpdated({
            ...farm,
            latitude: payload.latitude,
            longitude: payload.longitude,
            location: payload.location_name || farm.location,
          });
        }
        onClose();
      } catch (putErr) {
        const msg = putErr.response?.data?.detail || putErr.message || 'Không thể lưu tọa độ.';
        toast.error(`Lỗi cập nhật: ${msg}`);
      }
    } finally {
      setIsSaving(false);
    }
  };

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-black/60 backdrop-blur-sm animate-in fade-in duration-200">
        <motion.div
          initial={{ opacity: 0, scale: 0.96, y: 10 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: 10 }}
          transition={{ duration: 0.2 }}
          className="relative w-full max-w-4xl bg-card border border-border rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]"
        >
          {/* ── Modal Header ── */}
          <div className="flex items-center justify-between px-5 py-4 border-b border-border/80 bg-muted/30">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shadow-inner">
                <MapPin size={20} />
              </div>
              <div>
                <h3 className="text-base font-bold text-foreground flex items-center gap-2">
                  <span>Chỉnh sửa vị trí Nông trại (GIS Location)</span>
                  {isOriginallyConfigured ? (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20 flex items-center gap-1">
                      <ShieldCheck size={11} />
                      Đã cấu hình GPS
                    </span>
                  ) : (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20">
                      Chưa cấu hình tọa độ
                    </span>
                  )}
                </h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Đối tượng: <span className="font-semibold text-foreground">{farm?.name || 'Nông trại'}</span> (UUID: <span className="font-mono text-[11px]">{farm?.id ? `${farm.id.slice(0, 8)}...` : 'N/A'}</span>)
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="p-2 rounded-xl text-muted-foreground hover:text-foreground hover:bg-muted transition cursor-pointer"
            >
              <X size={18} />
            </button>
          </div>

          {/* ── Modal Body (Grid: Map on Left, Inputs on Right) ── */}
          <div className="grid grid-cols-1 lg:grid-cols-12 flex-1 overflow-y-auto">
            {/* Map Container (7 cols) */}
            <div className="lg:col-span-7 h-72 sm:h-96 lg:h-auto min-h-[300px] relative border-b lg:border-b-0 lg:border-r border-border bg-slate-900">
              <div ref={mapContainerRef} className="w-full h-full z-10" />

              {/* Map Floating Control Helper */}
              <div className="absolute top-3 right-3 z-[400] bg-background/90 backdrop-blur-md px-3 py-1.5 rounded-xl border border-border/80 shadow-md text-[11px] text-foreground font-medium flex items-center gap-1.5 pointer-events-none">
                <Navigation size={12} className="text-primary animate-pulse" />
                <span>Kéo marker hoặc bấm lên bản đồ để chọn</span>
              </div>
            </div>

            {/* Inputs & Form Panel (5 cols) */}
            <div className="lg:col-span-5 p-5 flex flex-col justify-between space-y-4 bg-card/60">
              <div className="space-y-4">
                {/* Notice Box */}
                <div className="p-3 rounded-xl border border-blue-500/20 bg-blue-500/5 text-blue-700 dark:text-blue-300 text-xs flex items-start gap-2.5">
                  <Info size={16} className="text-blue-500 shrink-0 mt-0.5" />
                  <div className="space-y-1">
                    <p className="font-semibold">Hệ tọa độ địa lý GPS (EPSG:4326)</p>
                    <p className="text-[11px] text-muted-foreground leading-relaxed">
                      Tọa độ này đại diện cho tâm điểm địa lý của nông trại, được dùng để kết nối dữ liệu dự báo thời tiết Open-Meteo và phương trình bốc thoát hơi nước FAO-56.
                    </p>
                  </div>
                </div>

                {/* Latitude Input */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-bold text-foreground flex items-center gap-1.5">
                      <Compass size={14} className="text-amber-500" />
                      <span>Vĩ độ (Latitude)</span>
                    </label>
                    <span className="text-[10px] text-muted-foreground font-mono">[-90° đến +90°]</span>
                  </div>
                  <input
                    type="number"
                    step="any"
                    value={latInput}
                    onChange={(e) => handleInputChange('latitude', e.target.value)}
                    placeholder="VD: 10.823099"
                    className={cn(
                      "w-full h-10 px-3 rounded-xl border bg-background font-mono text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 transition",
                      errors.latitude ? "border-rose-500 focus:ring-rose-500/30" : "border-border"
                    )}
                  />
                  {errors.latitude && (
                    <p className="text-[11px] text-rose-500 font-medium">{errors.latitude}</p>
                  )}
                </div>

                {/* Longitude Input */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-bold text-foreground flex items-center gap-1.5">
                      <Globe size={14} className="text-blue-500" />
                      <span>Kinh độ (Longitude)</span>
                    </label>
                    <span className="text-[10px] text-muted-foreground font-mono">[-180° đến +180°]</span>
                  </div>
                  <input
                    type="number"
                    step="any"
                    value={lonInput}
                    onChange={(e) => handleInputChange('longitude', e.target.value)}
                    placeholder="VD: 106.629664"
                    className={cn(
                      "w-full h-10 px-3 rounded-xl border bg-background font-mono text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 transition",
                      errors.longitude ? "border-rose-500 focus:ring-rose-500/30" : "border-border"
                    )}
                  />
                  {errors.longitude && (
                    <p className="text-[11px] text-rose-500 font-medium">{errors.longitude}</p>
                  )}
                </div>

                {/* Location Name / Address Input */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-foreground">
                    Tên địa danh / Địa chỉ hành chính
                  </label>
                  <input
                    type="text"
                    value={locationName}
                    onChange={(e) => setLocationName(e.target.value)}
                    placeholder="VD: Xã Tân Lập, Huyện Mộc Hóa, Tỉnh Long An"
                    className="w-full h-10 px-3 rounded-xl border border-border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 transition"
                  />
                </div>

                {/* Distance Shift Warning (If > 50km) */}
                {distanceShiftedKm > 50 && (
                  <div className="p-3 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-200 text-xs flex items-start gap-2.5 animate-in fade-in">
                    <AlertTriangle size={16} className="text-amber-500 shrink-0 mt-0.5" />
                    <div className="space-y-0.5">
                      <p className="font-bold">Lưu ý thay đổi vùng vi khí hậu ({distanceShiftedKm.toFixed(1)} km)</p>
                      <p className="text-[11px] opacity-90 leading-relaxed">
                        Tọa độ mới cách vị trí đã lưu hơn 50km. Sau khi lưu, bộ nhớ đệm thời tiết Open-Meteo sẽ tự động làm mới để cập nhật dự báo mưa và bốc thoát hơi nước FAO-56 theo tọa độ mới.
                      </p>
                    </div>
                  </div>
                )}
              </div>

              {/* Isolation Notice */}
              <div className="pt-2 text-[11px] text-muted-foreground border-t border-border/50">
                🔒 Thao tác an toàn: Cập nhật tọa độ nông trại không làm thay đổi ID phần cứng cảm biến và không chuyển dịch dữ liệu đo đạc lịch sử.
              </div>
            </div>
          </div>

          {/* ── Modal Footer ── */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 px-5 py-3.5 border-t border-border/80 bg-muted/20">
            <button
              type="button"
              onClick={handleResetToCurrent}
              disabled={isSaving}
              className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold text-muted-foreground hover:text-foreground hover:bg-muted border border-border/60 transition cursor-pointer"
            >
              <RotateCcw size={14} />
              <span>Đặt lại vị trí gốc</span>
            </button>

            <div className="w-full sm:w-auto flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={onClose}
                disabled={isSaving}
                className="w-full sm:w-auto px-4 py-2 rounded-xl text-xs font-semibold text-muted-foreground hover:text-foreground hover:bg-muted transition cursor-pointer"
              >
                Hủy
              </button>
              <button
                type="button"
                onClick={handleSave}
                disabled={isSaving || !isValidCoords}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2 rounded-xl text-xs font-bold bg-primary hover:bg-primary/90 text-primary-foreground shadow-sm transition disabled:opacity-50 cursor-pointer"
              >
                {isSaving ? (
                  <>
                    <Loader2 size={14} className="animate-spin" />
                    <span>Đang lưu...</span>
                  </>
                ) : (
                  <>
                    <Check size={14} />
                    <span>Lưu vị trí</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
