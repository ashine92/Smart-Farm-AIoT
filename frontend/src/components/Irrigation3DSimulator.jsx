import React, { useState, useEffect, useRef, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  X, Play, Pause, RotateCcw, Droplets, Sun, Wind, CloudRain, 
  Activity, ShieldAlert, CheckCircle2, AlertTriangle, Layers, Info, Sliders, Cpu,
  Compass, Eye, ChevronRight, Sparkles, RefreshCw, Sunset, Cloud
} from 'lucide-react';
import * as THREE from 'three';
import api from '../lib/api';

/**
 * Irrigation3DSimulator — High-End 3D Visual Digital Twin & Environmental Landscape
 * Features:
 * - Full outdoor landscape: peripheral lush grass meadow, 450+ wind-swaying grass blades,
 *   wildflowers, perimeter farm fence, distant orchard windbreak trees.
 * - Dynamic Sun & Atmospheric Sky: Glowing 3D Sun sphere with corona halo.
 * - Dynamic Weather Switcher: ☀️ Nắng ấm (Sunny) | 🌧️ Mưa rào (Rainy with 1,200+ falling streaks) | 🌅 Hoàng hôn (Sunset Golden Hour).
 * - MD2 Pineapple crops on PE mulch raised beds with subterranean root zone moisture strata.
 * - Drip irrigation tubing, brass emitters, falling droplets, water splash ripples.
 * - Double-Bezel modal architecture with high-contrast scientific telemetry cards.
 */
export default function Irrigation3DSimulator({ isOpen, onClose, farmId, farmName, initialRecommendation }) {
  const mountRef = useRef(null);
  const sceneRef = useRef(null);
  const rendererRef = useRef(null);
  const cameraRef = useRef(null);
  const frameIdRef = useRef(null);

  // Dynamic mesh & material refs for real-time scenario & weather updates
  const soilMatRef = useRef(null);
  const rootZoneMatRef = useRef(null);
  const waterParticlesRef = useRef(null);
  const splashRingsRef = useRef([]);
  const wetSpotsMatRef = useRef(null);
  const plantsGroupRef = useRef(null);

  // Environmental refs
  const sunGroupRef = useRef(null);
  const sunLightRef = useRef(null);
  const ambientLightRef = useRef(null);
  const rimLightRef = useRef(null);
  const bounceLightRef = useRef(null);
  const rainSystemRef = useRef(null);
  const dustMotesRef = useRef(null);
  const grassMeshRef = useRef(null);
  const grassDataRef = useRef([]);

  // State
  const [activeScenario, setActiveScenario] = useState('B_FAO56_RECOMMENDED');
  const [weatherMode, setWeatherMode] = useState('sunny'); // 'sunny' | 'rainy' | 'sunset'
  const [isPlaying, setIsPlaying] = useState(true);
  const [cameraPreset, setCameraPreset] = useState('perspective'); // 'perspective' | 'root_zone' | 'top_down'
  const [customDepth, setCustomDepth] = useState(15.0);
  const [customDuration, setCustomDuration] = useState(30);
  const [scenarioData, setScenarioData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [hasWebGL, setHasWebGL] = useState(true);

  // Camera Orbit state (custom zero-dependency smooth orbit with inertia)
  const orbitRef = useRef({
    isDragging: false,
    prevX: 0,
    prevY: 0,
    targetTheta: 0.75, // Horizontal angle (radians)
    targetPhi: 0.58,   // Vertical angle (radians)
    currentTheta: 0.75,
    currentPhi: 0.58,
    targetRadius: 14.5,
    currentRadius: 14.5,
  });

  // Fetch scenario projections from backend
  const fetchScenarios = useCallback(async (depth, duration) => {
    if (!farmId) return;
    setLoading(true);
    try {
      const res = await api.post('/irrigation/scenarios', {
        farm_id: farmId,
        custom_water_depth_mm: depth,
        custom_duration_minutes: duration,
      });
      if (res?.data) {
        setScenarioData(res.data);
      }
    } catch (err) {
      console.error('Lỗi khi tải kịch bản mô phỏng:', err);
    } finally {
      setLoading(false);
    }
  }, [farmId]);

  useEffect(() => {
    if (isOpen && farmId) {
      fetchScenarios(customDepth, customDuration);
    }
  }, [isOpen, farmId, fetchScenarios]);

  const handleCustomDepthChange = (val) => {
    setCustomDepth(val);
    if (activeScenario === 'C_CUSTOM') {
      fetchScenarios(val, customDuration);
    }
  };

  // Get current active scenario result
  const currentScenarioResult = scenarioData?.scenarios?.find(s => s.scenario_id === activeScenario) || 
    (activeScenario === 'A_NO_IRRIGATION' ? {
      title: "Kịch bản A — Không tưới",
      applied_water_mm: 0,
      final_depletion_dr_mm: initialRecommendation?.soil_water_deficit_mm || 18.5,
      water_stress_ks: 0.75,
      deep_percolation_mm: 0,
      status_label: "Chịu hạn stress nước",
      status_color: "rose"
    } : activeScenario === 'B_FAO56_RECOMMENDED' ? {
      title: "Kịch bản B — Tưới theo FAO-56",
      applied_water_mm: initialRecommendation?.gross_irrigation_mm || 22.0,
      final_depletion_dr_mm: 0,
      water_stress_ks: 1.0,
      deep_percolation_mm: 0,
      status_label: "Tối ưu sinh trưởng",
      status_color: "emerald"
    } : {
      title: "Kịch bản C — Tưới tùy chỉnh",
      applied_water_mm: customDepth,
      final_depletion_dr_mm: Math.max(0, (initialRecommendation?.soil_water_deficit_mm || 18.5) - customDepth * 0.85),
      water_stress_ks: 1.0,
      deep_percolation_mm: Math.max(0, customDepth * 0.85 - (initialRecommendation?.soil_water_deficit_mm || 18.5)),
      status_label: customDepth > 28 ? "Dư thừa ngập úng" : "Tùy biến",
      status_color: "amber"
    });

  // Switch camera viewpoint preset
  const handleCameraPreset = (preset) => {
    setCameraPreset(preset);
    const orbit = orbitRef.current;
    if (preset === 'perspective') {
      orbit.targetTheta = 0.8;
      orbit.targetPhi = 0.62;
      orbit.targetRadius = 14.5;
    } else if (preset === 'root_zone') {
      orbit.targetTheta = 0.05;
      orbit.targetPhi = 0.22; // low angle right into soil cross section
      orbit.targetRadius = 9.8;
    } else if (preset === 'top_down') {
      orbit.targetTheta = 0;
      orbit.targetPhi = 1.45; // top down bird's eye
      orbit.targetRadius = 15.5;
    }
  };

  // --------------------------------------------------------------------------
  // Three.js 3D Scene Setup & Animation
  // --------------------------------------------------------------------------
  useEffect(() => {
    if (!isOpen || !mountRef.current) return;

    // WebGL support verification
    try {
      const testCanvas = document.createElement('canvas');
      const gl = testCanvas.getContext('webgl') || testCanvas.getContext('experimental-webgl');
      if (!gl) {
        setHasWebGL(false);
        return;
      }
    } catch (e) {
      setHasWebGL(false);
      return;
    }

    const container = mountRef.current;
    const width = container.clientWidth;
    const height = container.clientHeight;

    // 1. Scene with atmospheric fog
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x060913); // Deep OLED navy black
    const sceneFog = new THREE.FogExp2(0x060913, 0.032);
    scene.fog = sceneFog;
    sceneRef.current = scene;

    // 2. Camera
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    cameraRef.current = camera;

    // 3. Renderer with soft PBR shadows
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    container.innerHTML = '';
    container.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    // 4. Studio & Architectural Agricultural Lighting
    // Ambient fill (cool skylight)
    const ambientLight = new THREE.AmbientLight(0xdbeafe, 1.15);
    scene.add(ambientLight);
    ambientLightRef.current = ambientLight;

    // Key directional light (warm golden sun at morning angle)
    const sunLight = new THREE.DirectionalLight(0xffedd5, 2.7);
    sunLight.position.set(11, 17, 12);
    sunLight.castShadow = true;
    sunLight.shadow.mapSize.width = 2048;
    sunLight.shadow.mapSize.height = 2048;
    sunLight.shadow.camera.near = 0.5;
    sunLight.shadow.camera.far = 45;
    sunLight.shadow.camera.left = -12;
    sunLight.shadow.camera.right = 12;
    sunLight.shadow.camera.top = 12;
    sunLight.shadow.camera.bottom = -12;
    sunLight.shadow.bias = -0.0004;
    scene.add(sunLight);
    sunLightRef.current = sunLight;

    // Rim backlight (cyan agronomy accent highlighting plant silhouettes)
    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.9);
    rimLight.position.set(-10, 7, -10);
    scene.add(rimLight);
    rimLightRef.current = rimLight;

    // Ground bounce light (soft chlorophyll emerald bounce from below)
    const bounceLight = new THREE.DirectionalLight(0x10b981, 0.5);
    bounceLight.position.set(0, -6, 0);
    scene.add(bounceLight);
    bounceLightRef.current = bounceLight;

    // ── 5. CELESTIAL SUN & CORONA GLOW SPHERE ──────────────────────────────
    const sunGroup = new THREE.Group();
    sunGroup.position.set(-10, 11, -12); // Positioned in background sky directly visible in default camera FOV

    // Blazing Core Sphere
    const sunCoreGeo = new THREE.SphereGeometry(1.4, 24, 24);
    const sunCoreMat = new THREE.MeshBasicMaterial({ color: 0xfff7ed });
    const sunCore = new THREE.Mesh(sunCoreGeo, sunCoreMat);
    sunGroup.add(sunCore);

    // Inner Radiant Corona
    const sunCoronaGeo = new THREE.SphereGeometry(2.2, 24, 24);
    const sunCoronaMat = new THREE.MeshBasicMaterial({
      color: 0xf59e0b,
      transparent: true,
      opacity: 0.45,
      side: THREE.BackSide,
    });
    const sunCorona = new THREE.Mesh(sunCoronaGeo, sunCoronaMat);
    sunGroup.add(sunCorona);

    // Outer Atmospheric Soft Halo Disc
    const sunHaloGeo = new THREE.RingGeometry(1.5, 4.8, 32);
    const sunHaloMat = new THREE.MeshBasicMaterial({
      color: 0xfbbf24,
      transparent: true,
      opacity: 0.22,
      side: THREE.DoubleSide,
    });
    const sunHalo = new THREE.Mesh(sunHaloGeo, sunHaloMat);
    sunGroup.add(sunHalo);

    scene.add(sunGroup);
    sunGroupRef.current = { group: sunGroup, core: sunCoreMat, corona: sunCoronaMat, halo: sunHaloMat };

    // ── 6. OUTDOOR PERIPHERAL MEADOW & TERRAIN ────────────────────────────
    // Expansive peripheral grass plain surrounding the farm
    const meadowGeo = new THREE.BoxGeometry(28, 0.5, 24);
    const meadowMat = new THREE.MeshStandardMaterial({
      color: 0x142b17, // Natural deep meadow pasture green
      roughness: 0.9,
      metalness: 0.05,
    });
    const meadow = new THREE.Mesh(meadowGeo, meadowMat);
    meadow.position.set(0, -0.85, 0);
    meadow.receiveShadow = true;
    scene.add(meadow);

    // Raised Farm Platform Base (Subsoil deep stratum for central beds)
    const baseBedGeo = new THREE.BoxGeometry(11.2, 1.4, 9.2);
    const baseBedMat = new THREE.MeshStandardMaterial({
      color: 0x181e26, // Subsoil deep dark brown/grey
      roughness: 0.9,
      metalness: 0.1,
    });
    const baseBed = new THREE.Mesh(baseBedGeo, baseBedMat);
    baseBed.position.set(0, -0.65, 0);
    baseBed.receiveShadow = true;
    scene.add(baseBed);

    // Root Zone Active Layer (FAO-56 Zr = 0.30m moisture layer)
    const rootZoneGeo = new THREE.BoxGeometry(10.8, 0.65, 8.8);
    const rootZoneMat = new THREE.MeshStandardMaterial({
      color: 0x10b981, // Glowing emerald optimal moisture by default
      roughness: 0.3,
      metalness: 0.1,
      transparent: true,
      opacity: 0.6,
      wireframe: false,
    });
    const rootZoneMesh = new THREE.Mesh(rootZoneGeo, rootZoneMat);
    rootZoneMesh.position.set(0, -0.38, 0);
    scene.add(rootZoneMesh);
    rootZoneMatRef.current = rootZoneMat;

    // ── 7. PERIPHERAL GRASS BLADES & WILDFLOWERS (InstancedMesh) ───────────
    const grassCount = 420;
    const grassBladeGeo = new THREE.ConeGeometry(0.055, 0.38, 3);
    const grassBladeMat = new THREE.MeshStandardMaterial({
      color: 0x16a34a, // Vibrant lush grass green
      roughness: 0.6,
      metalness: 0.05,
    });
    const grassInstanced = new THREE.InstancedMesh(grassBladeGeo, grassBladeMat, grassCount);
    grassInstanced.receiveShadow = true;
    grassInstanced.castShadow = true;

    const dummy = new THREE.Object3D();
    const grassPositions = [];

    let gIdx = 0;
    while (gIdx < grassCount) {
      // Scatter in perimeter zone (outside central pineapple beds |X| > 4.6 or |Z| > 4.0)
      const gx = (Math.random() - 0.5) * 25.0;
      const gz = (Math.random() - 0.5) * 21.0;
      if (Math.abs(gx) > 4.8 || Math.abs(gz) > 4.2) {
        dummy.position.set(gx, -0.42, gz);
        const scaleY = 0.75 + Math.random() * 0.7;
        const scaleXZ = 0.8 + Math.random() * 0.5;
        dummy.scale.set(scaleXZ, scaleY, scaleXZ);
        dummy.rotation.y = Math.random() * Math.PI * 2;
        dummy.rotation.x = (Math.random() - 0.5) * 0.25;
        dummy.rotation.z = (Math.random() - 0.5) * 0.25;
        dummy.updateMatrix();
        grassInstanced.setMatrixAt(gIdx, dummy.matrix);
        grassPositions.push({ x: gx, z: gz, baseRotX: dummy.rotation.x, baseRotZ: dummy.rotation.z });
        gIdx++;
      }
    }
    grassInstanced.instanceMatrix.needsUpdate = true;
    scene.add(grassInstanced);
    grassMeshRef.current = grassInstanced;
    grassDataRef.current = grassPositions;

    // Scattered Wildflower Accents (Buttercups & Chamomiles)
    const flowerCount = 50;
    const flowerGeo = new THREE.SphereGeometry(0.045, 6, 6);
    const flowerMatYellow = new THREE.MeshBasicMaterial({ color: 0xfacc15 });
    const flowersMesh = new THREE.InstancedMesh(flowerGeo, flowerMatYellow, flowerCount);
    for (let f = 0; f < flowerCount; f++) {
      const fx = (Math.random() - 0.5) * 24.0;
      const fz = (Math.random() - 0.5) * 20.0;
      if (Math.abs(fx) > 5.0 || Math.abs(fz) > 4.5) {
        dummy.position.set(fx, -0.36, fz);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        flowersMesh.setMatrixAt(f, dummy.matrix);
      }
    }
    flowersMesh.instanceMatrix.needsUpdate = true;
    scene.add(flowersMesh);

    // ── 8. FARM PERIMETER FENCE & DISTANT WINDBREAK TREES ──────────────────
    const fenceGroup = new THREE.Group();
    const fencePostMat = new THREE.MeshStandardMaterial({ color: 0x573e27, roughness: 0.85 }); // Rustic timber
    const fenceWireMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.8, roughness: 0.3 });

    // Perimeter boundary coordinates
    const fxMin = -6.2, fxMax = 6.2, fzMin = -5.0, fzMax = 5.0;
    const postCoords = [
      { x: fxMin, z: fzMin }, { x: 0, z: fzMin }, { x: fxMax, z: fzMin },
      { x: fxMax, z: 0 }, { x: fxMax, z: fzMax }, { x: 0, z: fzMax },
      { x: fxMin, z: fzMax }, { x: fxMin, z: 0 },
    ];

    postCoords.forEach(c => {
      const postGeo = new THREE.CylinderGeometry(0.045, 0.05, 0.75, 8);
      const post = new THREE.Mesh(postGeo, fencePostMat);
      post.position.set(c.x, -0.25, c.z);
      post.castShadow = true;
      fenceGroup.add(post);
    });

    // Boundary Tension Wires
    const wireGeoX = new THREE.CylinderGeometry(0.008, 0.008, fxMax - fxMin, 6);
    const wire1 = new THREE.Mesh(wireGeoX, fenceWireMat);
    wire1.rotation.z = Math.PI / 2;
    wire1.position.set(0, 0.0, fzMin);
    fenceGroup.add(wire1);

    const wire2 = new THREE.Mesh(wireGeoX, fenceWireMat);
    wire2.rotation.z = Math.PI / 2;
    wire2.position.set(0, 0.0, fzMax);
    fenceGroup.add(wire2);

    scene.add(fenceGroup);

    // Distant Stylized Orchard Windbreak Trees along Horizon
    const treeTrunkMat = new THREE.MeshStandardMaterial({ color: 0x3e2723, roughness: 0.9 });
    const treeFoliageMat1 = new THREE.MeshStandardMaterial({ color: 0x166534, roughness: 0.5 });
    const treeFoliageMat2 = new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.5 });

    const treePositions = [
      { x: -11.5, z: -9.5, s: 1.2 }, { x: -7.5, z: -10.2, s: 1.0 },
      { x: 7.5, z: -10.0, s: 1.1 }, { x: 11.2, z: -9.2, s: 1.3 },
      { x: -12.0, z: 8.5, s: 1.0 }, { x: 11.8, z: 8.8, s: 1.15 }
    ];

    treePositions.forEach(tp => {
      const tree = new THREE.Group();
      tree.position.set(tp.x, -0.65, tp.z);
      tree.scale.set(tp.s, tp.s, tp.s);

      // Trunk
      const trunkGeo = new THREE.CylinderGeometry(0.12, 0.18, 1.8, 8);
      const trunk = new THREE.Mesh(trunkGeo, treeTrunkMat);
      trunk.position.y = 0.9;
      trunk.castShadow = true;
      tree.add(trunk);

      // Foliage Canopy
      const f1Geo = new THREE.IcosahedronGeometry(0.85, 1);
      const f1 = new THREE.Mesh(f1Geo, treeFoliageMat1);
      f1.position.y = 2.1;
      f1.castShadow = true;
      tree.add(f1);

      const f2Geo = new THREE.IcosahedronGeometry(0.65, 1);
      const f2 = new THREE.Mesh(f2Geo, treeFoliageMat2);
      f2.position.set(0.25, 2.5, 0.15);
      f2.castShadow = true;
      tree.add(f2);

      scene.add(tree);
    });

    // ── 9. RAISED GARDEN BEDS (MD2 Pineapple Mulch Beds) ──────────────────
    const bedCount = 3;
    const bedWidth = 2.4;
    const bedLength = 8.0;
    const bedHeight = 0.35;
    const bedSpacing = 2.9;

    const mulchMat = new THREE.MeshStandardMaterial({
      color: 0x222a36, // Silver-black PE agricultural film with realistic sheen
      roughness: 0.28,  // Clean specular highlight under sunlight
      metalness: 0.35,
    });
    soilMatRef.current = mulchMat;

    const wetSpotsMat = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0.35,
    });
    wetSpotsMatRef.current = wetSpotsMat;

    const bedsGroup = new THREE.Group();
    const plantLocations = [];

    for (let b = 0; b < bedCount; b++) {
      const bx = (b - (bedCount - 1) / 2) * bedSpacing;

      // Raised bed mound
      const moundGeo = new THREE.BoxGeometry(bedWidth, bedHeight, bedLength);
      const moundMesh = new THREE.Mesh(moundGeo, mulchMat);
      moundMesh.position.set(bx, bedHeight / 2, 0);
      moundMesh.receiveShadow = true;
      moundMesh.castShadow = true;
      bedsGroup.add(moundMesh);

      // Black Drip Lateral Tube running down bed spine
      const dripTubeGeo = new THREE.CylinderGeometry(0.038, 0.038, bedLength - 0.2, 12);
      const dripTubeMat = new THREE.MeshStandardMaterial({
        color: 0x09090b,
        roughness: 0.2,
        metalness: 0.4
      });
      const dripTube = new THREE.Mesh(dripTubeGeo, dripTubeMat);
      dripTube.rotation.x = Math.PI / 2;
      dripTube.position.set(bx, bedHeight + 0.04, 0);
      dripTube.castShadow = true;
      bedsGroup.add(dripTube);

      // Plants per bed (MD2 Pineapple dual-row configuration)
      const plantsPerBed = 4;
      for (let p = 0; p < plantsPerBed; p++) {
        const pz = (p - (plantsPerBed - 1) / 2) * 1.75;
        const rowOffset = (p % 2 === 0 ? 0.35 : -0.35);
        const px = bx + rowOffset;
        plantLocations.push({ x: px, y: bedHeight, z: pz, bx });

        // Mulch Planting Hole Ring
        const holeGeo = new THREE.RingGeometry(0.18, 0.24, 16);
        const holeMat = new THREE.MeshBasicMaterial({ color: 0x050505, side: THREE.DoubleSide });
        const hole = new THREE.Mesh(holeGeo, holeMat);
        hole.rotation.x = -Math.PI / 2;
        hole.position.set(px, bedHeight + 0.005, pz);
        bedsGroup.add(hole);

        // Soil Wet Spot Halo under plant
        const wetSpotGeo = new THREE.CircleGeometry(0.42, 16);
        const wetSpot = new THREE.Mesh(wetSpotGeo, wetSpotsMat);
        wetSpot.rotation.x = -Math.PI / 2;
        wetSpot.position.set(px, bedHeight + 0.008, pz);
        bedsGroup.add(wetSpot);

        // Brass Drip Emitter nozzle on tube
        const emitterGeo = new THREE.CylinderGeometry(0.03, 0.03, 0.06, 8);
        const emitterMat = new THREE.MeshStandardMaterial({ color: 0xd97706, metalness: 0.8, roughness: 0.3 });
        const emitter = new THREE.Mesh(emitterGeo, emitterMat);
        emitter.position.set(bx, bedHeight + 0.06, pz);
        emitter.castShadow = true;
        bedsGroup.add(emitter);
      }
    }
    scene.add(bedsGroup);

    // ── 10. MD2 PINEAPPLE CROP MESHES ──────────────────────────────────────
    const plantsGroup = new THREE.Group();
    plantsGroupRef.current = plantsGroup;

    const leafMatMature = new THREE.MeshStandardMaterial({
      color: 0x15803d, // Deep rich MD2 forest green
      roughness: 0.38,
      metalness: 0.05,
    });
    const leafMatFresh = new THREE.MeshStandardMaterial({
      color: 0x22c55e, // Fresh vibrant green
      roughness: 0.35,
      metalness: 0.05,
    });
    const fruitMat = new THREE.MeshStandardMaterial({
      color: 0xf59e0b, // Golden honey ripe MD2 fruit
      roughness: 0.55,
      metalness: 0.1,
    });
    const fruitCrownMat = new THREE.MeshStandardMaterial({
      color: 0x16a34a,
      roughness: 0.4,
    });

    plantLocations.forEach((loc, index) => {
      const plant = new THREE.Group();
      plant.position.set(loc.x, loc.y, loc.z);

      const seed = index * 1.33;
      const scale = 0.92 + (index % 3) * 0.07;
      plant.scale.set(scale, scale, scale);
      plant.rotation.y = (seed * 2.1) % (Math.PI * 2);

      // Outer arching rosette leaves (12 leaves curving down to mulch)
      for (let i = 0; i < 12; i++) {
        const angle = (i / 12) * Math.PI * 2 + 0.1;
        const leafGeo = new THREE.ConeGeometry(0.08, 0.72, 4);
        const leaf = new THREE.Mesh(leafGeo, leafMatMature);
        leaf.position.set(Math.cos(angle) * 0.22, 0.22, Math.sin(angle) * 0.22);
        leaf.rotation.z = Math.cos(angle) * 1.1;
        leaf.rotation.x = Math.sin(angle) * 1.1;
        leaf.castShadow = true;
        plant.add(leaf);
      }

      // Mid-level upright curved leaves (8 leaves)
      for (let j = 0; j < 8; j++) {
        const mAngle = (j / 8) * Math.PI * 2 + 0.35;
        const mLeafGeo = new THREE.ConeGeometry(0.07, 0.58, 4);
        const mLeaf = new THREE.Mesh(mLeafGeo, leafMatFresh);
        mLeaf.position.set(Math.cos(mAngle) * 0.14, 0.28, Math.sin(mAngle) * 0.14);
        mLeaf.rotation.z = Math.cos(mAngle) * 0.65;
        mLeaf.rotation.x = Math.sin(mAngle) * 0.65;
        mLeaf.castShadow = true;
        plant.add(mLeaf);
      }

      // Central Stalk & MD2 Pineapple Golden Fruit
      const fruitGeo = new THREE.CylinderGeometry(0.19, 0.16, 0.52, 10);
      const fruit = new THREE.Mesh(fruitGeo, fruitMat);
      fruit.position.set(0, 0.42, 0);
      fruit.castShadow = true;
      plant.add(fruit);

      // Crown Tuft Leaves on Top of Fruit
      for (let k = 0; k < 7; k++) {
        const cAngle = (k / 7) * Math.PI * 2;
        const cLeafGeo = new THREE.ConeGeometry(0.05, 0.3, 4);
        const cLeaf = new THREE.Mesh(cLeafGeo, fruitCrownMat);
        cLeaf.position.set(Math.cos(cAngle) * 0.06, 0.76, Math.sin(cAngle) * 0.06);
        cLeaf.rotation.z = Math.cos(cAngle) * 0.38;
        cLeaf.rotation.x = Math.sin(cAngle) * 0.38;
        plant.add(cLeaf);
      }

      plantsGroup.add(plant);
    });
    scene.add(plantsGroup);

    // ── 11. IoT SOIL SENSOR PROBE ──────────────────────────────────────────
    const probeSpikeGeo = new THREE.CylinderGeometry(0.04, 0.04, 1.1, 16);
    const probeSpikeMat = new THREE.MeshStandardMaterial({
      color: 0xd4d4d8,
      metalness: 0.9,
      roughness: 0.15
    });
    const probe = new THREE.Mesh(probeSpikeGeo, probeSpikeMat);
    probe.position.set(-0.25, 0.25, 0.5);
    probe.castShadow = true;
    scene.add(probe);

    const probeHeadGeo = new THREE.BoxGeometry(0.18, 0.22, 0.14);
    const probeHeadMat = new THREE.MeshStandardMaterial({
      color: 0x0284c7,
      metalness: 0.3,
      roughness: 0.3
    });
    const probeHead = new THREE.Mesh(probeHeadGeo, probeHeadMat);
    probeHead.position.set(-0.25, 0.88, 0.5);
    scene.add(probeHead);

    const antennaGeo = new THREE.CylinderGeometry(0.008, 0.008, 0.35, 8);
    const antennaMat = new THREE.MeshStandardMaterial({ color: 0x0f172a });
    const antenna = new THREE.Mesh(antennaGeo, antennaMat);
    antenna.position.set(-0.25, 1.15, 0.5);
    scene.add(antenna);

    const probeLedGeo = new THREE.SphereGeometry(0.04, 12, 12);
    const probeLedMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8 });
    const probeLed = new THREE.Mesh(probeLedGeo, probeLedMat);
    probeLed.position.set(-0.25, 0.92, 0.58);
    scene.add(probeLed);

    // ── 12. DRIP IRRIGATION WATER DROPS & SPLASH RIPPLES ────────────────────
    const dropCount = 140;
    const dropGeo = new THREE.BufferGeometry();
    const dropPositions = new Float32Array(dropCount * 3);
    const dropVelocities = new Float32Array(dropCount);

    plantLocations.forEach((loc, i) => {
      for (let d = 0; d < Math.floor(dropCount / plantLocations.length); d++) {
        const idx = (i * 10 + d) % dropCount;
        dropPositions[idx * 3] = loc.bx + (Math.random() - 0.5) * 0.04;
        dropPositions[idx * 3 + 1] = bedHeight + 0.06 + Math.random() * 0.45;
        dropPositions[idx * 3 + 2] = loc.z + (Math.random() - 0.5) * 0.1;
        dropVelocities[idx] = 0.015 + Math.random() * 0.025;
      }
    });

    dropGeo.setAttribute('position', new THREE.BufferAttribute(dropPositions, 3));
    const dropMat = new THREE.PointsMaterial({
      color: 0x38bdf8,
      size: 0.11,
      transparent: true,
      opacity: 0.9,
    });
    const waterDrops = new THREE.Points(dropGeo, dropMat);
    scene.add(waterDrops);
    waterParticlesRef.current = { points: waterDrops, speeds: dropVelocities };

    const rippleCount = 12;
    const ripples = [];
    const rippleMat = new THREE.MeshBasicMaterial({
      color: 0x7dd3fc,
      transparent: true,
      opacity: 0.45,
      side: THREE.DoubleSide,
    });

    for (let r = 0; r < rippleCount; r++) {
      const ringGeo = new THREE.RingGeometry(0.03, 0.065, 16);
      const ring = new THREE.Mesh(ringGeo, rippleMat.clone());
      ring.rotation.x = -Math.PI / 2;
      const targetPlant = plantLocations[r % plantLocations.length];
      ring.position.set(targetPlant.bx, bedHeight + 0.01, targetPlant.z);
      ring.visible = false;
      scene.add(ring);
      ripples.push({ mesh: ring, life: 0, maxLife: 40 + Math.random() * 30 });
    }
    splashRingsRef.current = ripples;

    // ── 13. NATURAL ATMOSPHERIC RAIN SYSTEM (1,200 Particles) ─────────────
    const rainCount = 1200;
    const rainGeo = new THREE.BufferGeometry();
    const rainPos = new Float32Array(rainCount * 3);
    const rainSpeed = new Float32Array(rainCount);

    for (let i = 0; i < rainCount; i++) {
      rainPos[i * 3] = (Math.random() - 0.5) * 26.0;
      rainPos[i * 3 + 1] = Math.random() * 16.0;
      rainPos[i * 3 + 2] = (Math.random() - 0.5) * 22.0;
      rainSpeed[i] = 0.32 + Math.random() * 0.22; // High terminal velocity
    }

    rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPos, 3));
    const rainMat = new THREE.PointsMaterial({
      color: 0x93c5fd,
      size: 0.07,
      transparent: true,
      opacity: 0.7,
    });
    const rainPoints = new THREE.Points(rainGeo, rainMat);
    rainPoints.visible = false; // toggled via weatherMode
    scene.add(rainPoints);
    rainSystemRef.current = { points: rainPoints, geo: rainGeo, speeds: rainSpeed };

    // ── 14. FLOATING SUN DUST MOTES (Sunny & Sunset Ambience) ───────────────
    const moteCount = 90;
    const moteGeo = new THREE.BufferGeometry();
    const motePos = new Float32Array(moteCount * 3);

    for (let i = 0; i < moteCount; i++) {
      motePos[i * 3] = (Math.random() - 0.5) * 14.0;
      motePos[i * 3 + 1] = 0.5 + Math.random() * 3.5;
      motePos[i * 3 + 2] = (Math.random() - 0.5) * 12.0;
    }
    moteGeo.setAttribute('position', new THREE.BufferAttribute(motePos, 3));
    const moteMat = new THREE.PointsMaterial({
      color: 0xfef08a,
      size: 0.05,
      transparent: true,
      opacity: 0.55,
    });
    const dustMotes = new THREE.Points(moteGeo, moteMat);
    scene.add(dustMotes);
    dustMotesRef.current = { points: dustMotes, geo: moteGeo };

    // ── 15. POINTER ORBIT DRAG CONTROLS ────────────────────────────────────
    const orbit = orbitRef.current;

    const onPointerDown = (e) => {
      orbit.isDragging = true;
      orbit.prevX = e.clientX;
      orbit.prevY = e.clientY;
    };

    const onPointerMove = (e) => {
      if (!orbit.isDragging) return;
      const deltaX = e.clientX - orbit.prevX;
      const deltaY = e.clientY - orbit.prevY;
      orbit.prevX = e.clientX;
      orbit.prevY = e.clientY;

      orbit.targetTheta -= deltaX * 0.008;
      orbit.targetPhi = Math.max(0.12, Math.min(1.48, orbit.targetPhi + deltaY * 0.008));
    };

    const onPointerUp = () => {
      orbit.isDragging = false;
    };

    const onWheel = (e) => {
      e.preventDefault();
      orbit.targetRadius = Math.max(7.0, Math.min(24.0, orbit.targetRadius + e.deltaY * 0.015));
    };

    const domElement = renderer.domElement;
    domElement.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    domElement.addEventListener('wheel', onWheel, { passive: false });

    // ── 16. ANIMATION & ENVIRONMENTAL PHYSICS LOOP ─────────────────────────
    let lastTime = performance.now();

    const animate = () => {
      frameIdRef.current = requestAnimationFrame(animate);

      const now = performance.now();
      const delta = (now - lastTime) / 1000;
      lastTime = now;
      const t = now * 0.0015;

      // 1. Camera Orbit Damping
      if (isPlaying && !orbit.isDragging && cameraPreset === 'perspective') {
        orbit.targetTheta += 0.002;
      }

      orbit.currentTheta += (orbit.targetTheta - orbit.currentTheta) * 0.08;
      orbit.currentPhi += (orbit.targetPhi - orbit.currentPhi) * 0.08;
      orbit.currentRadius += (orbit.targetRadius - orbit.currentRadius) * 0.08;

      camera.position.x = orbit.currentRadius * Math.sin(orbit.currentPhi) * Math.sin(orbit.currentTheta);
      camera.position.y = orbit.currentRadius * Math.cos(orbit.currentPhi);
      camera.position.z = orbit.currentRadius * Math.sin(orbit.currentPhi) * Math.cos(orbit.currentTheta);
      camera.lookAt(0, 0.25, 0);

      // Make Sun Halo always billboard face the camera
      if (sunGroupRef.current) {
        sunGroup.lookAt(camera.position);
      }

      // 2. Wind wave animation for grass blades
      if (grassMeshRef.current && grassDataRef.current.length > 0) {
        const dummyMatrix = new THREE.Object3D();
        const gList = grassDataRef.current;
        for (let i = 0; i < gList.length; i++) {
          const g = gList[i];
          const sway = Math.sin(t * 3.0 + g.x * 0.4 + g.z * 0.4) * 0.14;
          dummyMatrix.position.set(g.x, -0.42, g.z);
          dummyMatrix.rotation.set(g.baseRotX + sway, 0, g.baseRotZ + sway * 0.5);
          dummyMatrix.scale.set(1, 1, 1);
          dummyMatrix.updateMatrix();
          grassMeshRef.current.setMatrixAt(i, dummyMatrix.matrix);
        }
        grassMeshRef.current.instanceMatrix.needsUpdate = true;
      }

      // 3. Environmental Weather Dynamic Transitions
      if (weatherMode === 'rainy') {
        // Rainy Atmosphere
        scene.fog.color.setHex(0x0f172a);
        scene.fog.density = 0.042;
        renderer.setClearColor(0x0f172a);
        sunLight.color.setHex(0x94a3b8);
        sunLight.intensity = 1.0;
        ambientLight.color.setHex(0x64748b);
        ambientLight.intensity = 0.85;

        // Dim the sun
        sunGroup.visible = false;

        // Falling Rain streaks
        if (rainSystemRef.current) {
          rainPoints.visible = true;
          const pos = rainGeo.attributes.position.array;
          const speeds = rainSystemRef.current.speeds;
          for (let i = 0; i < rainCount; i++) {
            pos[i * 3 + 1] -= speeds[i];
            pos[i * 3] -= 0.03; // slight wind slant
            if (pos[i * 3 + 1] <= -0.5) {
              pos[i * 3 + 1] = 16.0;
              pos[i * 3] = (Math.random() - 0.5) * 26.0;
            }
          }
          rainGeo.attributes.position.needsUpdate = true;
        }

        // Hide sun motes
        dustMotes.visible = false;
      } else if (weatherMode === 'sunset') {
        // Sunset Golden Hour
        scene.fog.color.setHex(0x1a0f1e);
        scene.fog.density = 0.034;
        renderer.setClearColor(0x1a0f1e);
        sunLight.color.setHex(0xfb923c);
        sunLight.intensity = 2.4;
        sunLight.position.set(-14, 5.5, -10);
        ambientLight.color.setHex(0x581c87);
        ambientLight.intensity = 0.95;

        // Sunset Sun positioning & color (Directly visible near horizon)
        sunGroup.visible = true;
        sunGroup.position.set(-13, 3.8, -10);
        sunCoreMat.color.setHex(0xf97316);
        sunCoronaMat.color.setHex(0xef4444);
        sunHaloMat.color.setHex(0xf43f5e);

        rainPoints.visible = false;
        dustMotes.visible = true;
      } else {
        // Bright Sunny Day
        scene.fog.color.setHex(0x060913);
        scene.fog.density = 0.032;
        renderer.setClearColor(0x060913);
        sunLight.color.setHex(0xffedd5);
        sunLight.intensity = 2.7;
        sunLight.position.set(-11, 15, -12);
        ambientLight.color.setHex(0xdbeafe);
        ambientLight.intensity = 1.15;

        // Sun (Directly visible in upper sky)
        sunGroup.visible = true;
        sunGroup.position.set(-10, 11, -12);
        sunCoreMat.color.setHex(0xfff7ed);
        sunCoronaMat.color.setHex(0xf59e0b);
        sunHaloMat.color.setHex(0xfbbf24);

        rainPoints.visible = false;
        dustMotes.visible = true;
      }

      // 4. Floating Sun Dust Motes
      if (dustMotes.visible) {
        const mPos = moteGeo.attributes.position.array;
        for (let i = 0; i < moteCount; i++) {
          mPos[i * 3 + 1] += Math.sin(t * 1.5 + i) * 0.003;
        }
        moteGeo.attributes.position.needsUpdate = true;
      }

      // 5. Drip Irrigation Physics
      const shouldDrip = activeScenario !== 'A_NO_IRRIGATION';
      waterDrops.visible = shouldDrip;

      if (shouldDrip && waterParticlesRef.current) {
        const positions = dropGeo.attributes.position.array;
        const velocities = waterParticlesRef.current.speeds;

        for (let i = 0; i < dropCount; i++) {
          positions[i * 3 + 1] -= velocities[i];
          if (positions[i * 3 + 1] <= bedHeight + 0.01) {
            positions[i * 3 + 1] = bedHeight + 0.38 + Math.random() * 0.2;
          }
        }
        dropGeo.attributes.position.needsUpdate = true;

        // Splash ripples
        ripples.forEach((rip) => {
          if (!rip.visible && Math.random() < 0.045) {
            rip.visible = true;
            rip.life = 0;
            rip.mesh.scale.set(0.2, 0.2, 0.2);
            rip.mesh.material.opacity = 0.45;
          }

          if (rip.visible) {
            rip.life += 1;
            const progress = rip.life / rip.maxLife;
            const scale = 0.2 + progress * 1.9;
            rip.mesh.scale.set(scale, scale, scale);
            rip.mesh.material.opacity = 0.45 * (1 - progress);

            if (progress >= 1.0) {
              rip.visible = false;
            }
          }
        });
      } else {
        ripples.forEach(rip => { rip.visible = false; });
      }

      // 6. Soil & Root Zone moisture feedback
      if (rootZoneMatRef.current && soilMatRef.current) {
        if (activeScenario === 'A_NO_IRRIGATION') {
          rootZoneMatRef.current.color.setHex(0xef4444);
          rootZoneMatRef.current.opacity = 0.35;
          soilMatRef.current.color.setHex(0x27272a);
          if (wetSpotsMatRef.current) wetSpotsMatRef.current.opacity = 0.05;
        } else if (activeScenario === 'B_FAO56_RECOMMENDED') {
          rootZoneMatRef.current.color.setHex(0x10b981);
          rootZoneMatRef.current.opacity = 0.65;
          soilMatRef.current.color.setHex(0x222a36);
          if (wetSpotsMatRef.current) wetSpotsMatRef.current.opacity = 0.35;
        } else {
          if (customDepth > 28) {
            rootZoneMatRef.current.color.setHex(0x3b82f6);
            rootZoneMatRef.current.opacity = 0.85;
            soilMatRef.current.color.setHex(0x0f172a);
            if (wetSpotsMatRef.current) wetSpotsMatRef.current.opacity = 0.65;
          } else {
            rootZoneMatRef.current.color.setHex(0x10b981);
            rootZoneMatRef.current.opacity = 0.55;
            soilMatRef.current.color.setHex(0x222a36);
            if (wetSpotsMatRef.current) wetSpotsMatRef.current.opacity = 0.25;
          }
        }
      }

      // Pulse probe status LED
      const blink = (Math.sin(now * 0.004) + 1) * 0.5;
      probeLedMat.color.setRGB(0.1 + blink * 0.2, 0.6 + blink * 0.3, 0.95);

      renderer.render(scene, camera);
    };

    animate();

    // 17. Resize Listener
    const handleResize = () => {
      if (!container || !renderer || !camera) return;
      const newW = container.clientWidth;
      const newH = container.clientHeight;
      camera.aspect = newW / newH;
      camera.updateProjectionMatrix();
      renderer.setSize(newW, newH);
    };
    window.addEventListener('resize', handleResize);

    // Cleanup
    return () => {
      window.removeEventListener('resize', handleResize);
      domElement.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      domElement.removeEventListener('wheel', onWheel);

      if (frameIdRef.current) {
        cancelAnimationFrame(frameIdRef.current);
      }
      if (renderer.domElement && container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
      renderer.dispose();
      sunCoreGeo.dispose();
      sunCoreMat.dispose();
      sunCoronaGeo.dispose();
      sunCoronaMat.dispose();
      meadowGeo.dispose();
      meadowMat.dispose();
      baseBedGeo.dispose();
      baseBedMat.dispose();
      rootZoneGeo.dispose();
      rootZoneMat.dispose();
      grassBladeGeo.dispose();
      grassBladeMat.dispose();
      rainGeo.dispose();
      rainMat.dispose();
      dropGeo.dispose();
      dropMat.dispose();
    };
  }, [isOpen, activeScenario, isPlaying, customDepth, cameraPreset, weatherMode]);

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 md:p-8 bg-slate-950/85 backdrop-blur-xl">
        
        {/* Double-Bezel Architecture Outer Shell */}
        <motion.div 
          initial={{ opacity: 0, scale: 0.96, y: 15 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: 15 }}
          transition={{ duration: 0.35, ease: [0.32, 0.72, 0, 1] }}
          className="relative w-full max-w-[1540px] h-[94vh] doppel-shell flex flex-col overflow-hidden text-slate-100"
        >
          {/* Double-Bezel Inner Core */}
          <div className="doppel-core w-full h-full flex flex-col overflow-hidden bg-slate-950/95">
            
            {/* ── 1. MODAL TOP BAR ──────────────────────────────────────────────── */}
            <header className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08] bg-slate-900/80 backdrop-blur-md z-30 shrink-0">
              <div className="flex items-center gap-3.5">
                <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 flex items-center justify-center shadow-inner">
                  <Layers size={20} />
                </div>
                <div>
                  <div className="flex items-center gap-2.5">
                    <h2 className="text-lg md:text-xl font-bold tracking-tight text-white font-sans">
                      Mô Phỏng 3D Cân Bằng Ẩm & Quyết Định Tưới
                    </h2>
                    <span className="text-[10px] font-semibold px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 tabular-nums">
                      FAO-56 DUAL KC
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5 flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    <span>Vùng trồng: <strong className="text-slate-200 font-semibold">{farmName || 'Nông trại dứa MD2'}</strong></span>
                    <span className="text-slate-600">/</span>
                    <span>Cây trồng: <strong className="text-emerald-400 font-medium">Dứa MD2 (Cơ chế CAM)</strong></span>
                    <span className="text-slate-600">/</span>
                    <span>Mô hình: <strong className="text-slate-300 font-medium">Penman-Monteith ASCE</strong></span>
                  </div>
                </div>
              </div>

              {/* Guardrail Safety Badge & Close Pill */}
              <div className="flex items-center gap-3">
                <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-full bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs font-medium">
                  <ShieldAlert size={14} className="shrink-0 text-amber-400" />
                  <span>Sandbox ảo: Tuyệt đối không điều khiển máy bơm vật lý</span>
                </div>

                <button 
                  onClick={onClose}
                  className="w-9 h-9 rounded-full bg-white/5 hover:bg-white/10 text-slate-400 hover:text-white border border-white/10 flex items-center justify-center transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer"
                  title="Đóng mô phỏng"
                >
                  <X size={18} />
                </button>
              </div>
            </header>

            {/* ── 2. MAIN SPLIT INTERFACE ──────────────────────────────────────── */}
            <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 overflow-hidden relative">
              
              {/* LEFT: 3D DIGITAL TWIN VIEWPORT (7 Cols) */}
              <div className="lg:col-span-7 h-[380px] lg:h-full relative bg-slate-950 flex flex-col border-b lg:border-b-0 lg:border-r border-white/[0.08]">
                
                {hasWebGL ? (
                  <div 
                    ref={mountRef} 
                    className="w-full h-full cursor-grab active:cursor-grabbing select-none" 
                    title="Kéo chuột để xoay 3D, cuộn để phóng to/thu nhỏ"
                  />
                ) : (
                  /* High-end 2D Cross-section Fallback */
                  <div className="w-full h-full flex flex-col items-center justify-center p-8 bg-slate-950 text-center">
                    <div className="w-16 h-16 rounded-2xl bg-primary/10 border border-primary/20 flex items-center justify-center text-primary mb-4">
                      <Activity size={32} />
                    </div>
                    <h4 className="text-base font-bold text-white mb-2">Đồ họa 2D Mô phỏng Tầng rễ</h4>
                    <p className="text-xs text-slate-400 max-w-sm mb-6 leading-relaxed">
                      Thiết bị không kích hoạt WebGL 3D. Dữ liệu tính toán khoa học đất và nước FAO-56 vẫn được bảo toàn nguyên vẹn.
                    </p>
                    <div className="w-full max-w-md bg-slate-900/90 p-4 rounded-xl border border-white/10 text-left space-y-2.5 text-xs">
                      <div className="flex justify-between">
                        <span className="text-slate-400">Độ sâu tầng rễ (Zr):</span>
                        <span className="font-mono text-emerald-400 font-bold tabular-nums">0.30 m (30 cm)</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Trạng thái rễ:</span>
                        <span className="font-semibold text-white">{currentScenarioResult.status_label}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Lượng cấp nước:</span>
                        <span className="font-mono font-bold text-sky-400 tabular-nums">{currentScenarioResult.applied_water_mm} mm</span>
                      </div>
                    </div>
                  </div>
                )}

                {/* Top Floating Viewport Control Bar */}
                <div className="absolute top-4 left-4 z-20 flex flex-wrap items-center gap-2 bg-slate-900/85 backdrop-blur-xl px-3 py-1.5 rounded-full border border-white/10 shadow-2xl">
                  {/* Play/Pause Rotation */}
                  <button
                    onClick={() => setIsPlaying(!isPlaying)}
                    className="p-1.5 hover:bg-white/10 rounded-full text-slate-300 hover:text-white transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer"
                    title={isPlaying ? "Dừng tự động xoay" : "Bật tự động xoay"}
                  >
                    {isPlaying ? <Pause size={14} /> : <Play size={14} />}
                  </button>

                  <div className="h-3.5 w-px bg-white/10" />

                  {/* Camera Angle Presets */}
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => handleCameraPreset('perspective')}
                      className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer ${
                        cameraPreset === 'perspective'
                          ? 'bg-white/15 text-white font-semibold shadow-sm'
                          : 'text-slate-400 hover:text-white hover:bg-white/5'
                      }`}
                    >
                      3D Phối cảnh
                    </button>
                    <button
                      onClick={() => handleCameraPreset('root_zone')}
                      className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer ${
                        cameraPreset === 'root_zone'
                          ? 'bg-emerald-500/20 text-emerald-300 font-semibold border border-emerald-500/30'
                          : 'text-slate-400 hover:text-white hover:bg-white/5'
                      }`}
                    >
                      Tầng rễ (0-30cm)
                    </button>
                    <button
                      onClick={() => handleCameraPreset('top_down')}
                      className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer ${
                        cameraPreset === 'top_down'
                          ? 'bg-white/15 text-white font-semibold shadow-sm'
                          : 'text-slate-400 hover:text-white hover:bg-white/5'
                      }`}
                    >
                      Mặt bằng
                    </button>
                  </div>

                  <div className="h-3.5 w-px bg-white/10" />

                  {/* Dynamic Weather & Atmospheric Scenery Selector */}
                  <div className="flex items-center gap-1 bg-black/20 p-0.5 rounded-full border border-white/5">
                    <button
                      onClick={() => setWeatherMode('sunny')}
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold flex items-center gap-1 transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer ${
                        weatherMode === 'sunny'
                          ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30 shadow-sm'
                          : 'text-slate-400 hover:text-slate-200'
                      }`}
                      title="Nắng ấm ban mai (Mặt trời & ánh sáng rạng rỡ)"
                    >
                      <Sun size={12} className="text-amber-400" />
                      <span>Nắng</span>
                    </button>

                    <button
                      onClick={() => setWeatherMode('rainy')}
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold flex items-center gap-1 transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer ${
                        weatherMode === 'rainy'
                          ? 'bg-sky-500/20 text-sky-300 border border-sky-500/30 shadow-sm'
                          : 'text-slate-400 hover:text-slate-200'
                      }`}
                      title="Mưa tự nhiên (1,200 hạt mưa rơi & sóng nước lan tỏa)"
                    >
                      <CloudRain size={12} className="text-sky-400" />
                      <span>Mưa</span>
                    </button>

                    <button
                      onClick={() => setWeatherMode('sunset')}
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold flex items-center gap-1 transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer ${
                        weatherMode === 'sunset'
                          ? 'bg-orange-500/20 text-orange-300 border border-orange-500/30 shadow-sm'
                          : 'text-slate-400 hover:text-slate-200'
                      }`}
                      title="Hoàng hôn Golden Hour (Bầu trời tím hổ phách)"
                    >
                      <Sunset size={12} className="text-orange-400" />
                      <span>Hoàng hôn</span>
                    </button>
                  </div>

                  <div className="h-3.5 w-px bg-white/10" />

                  {/* Active Scenario Indicator */}
                  <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                    activeScenario === 'A_NO_IRRIGATION' ? 'text-rose-400 bg-rose-500/10' :
                    activeScenario === 'B_FAO56_RECOMMENDED' ? 'text-emerald-400 bg-emerald-500/10' :
                    'text-amber-400 bg-amber-500/10'
                  }`}>
                    {activeScenario === 'A_NO_IRRIGATION' ? '0 mm (Chịu hạn)' :
                     activeScenario === 'B_FAO56_RECOMMENDED' ? `${currentScenarioResult.applied_water_mm} mm (Chuẩn FAO)` :
                     `${customDepth} mm (Tùy biến)`}
                  </span>
                </div>

                {/* Subterranean & Landscape Legend (Bottom Left) */}
                <div className="absolute bottom-12 left-4 z-20 hidden sm:flex flex-wrap items-center gap-3 bg-slate-900/85 backdrop-blur-md px-3.5 py-1.5 rounded-xl border border-white/10 text-[10px] text-slate-300 font-medium shadow-md">
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-amber-400 shadow-sm" />
                    <span>Mặt trời 3D</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-500" />
                    <span>Đồi cỏ & Cây xanh</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-sky-400" />
                    <span>Hạt mưa & Tưới giọt</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-slate-800 border border-slate-600" />
                    <span>Màng phủ PE</span>
                  </div>
                </div>

                {/* Scientific Disclaimer Pill (Bottom Edge) */}
                <div className="absolute bottom-3 inset-x-4 z-20 bg-slate-900/85 backdrop-blur-md px-3.5 py-2 rounded-xl border border-white/10 text-[11px] text-slate-400 flex items-center justify-between gap-2 shadow-lg">
                  <div className="flex items-center gap-2 truncate">
                    <Info size={14} className="text-sky-400 shrink-0" />
                    <span className="truncate">
                      Mô phỏng minh họa dựa trên cân bằng ẩm FAO-56 Penman–Monteith tích hợp cảnh quan tự nhiên (Nắng, Mưa, Gió).
                    </span>
                  </div>
                  <span className="text-[10px] text-slate-400 font-mono shrink-0 hidden md:inline flex items-center gap-1">
                    <Wind size={11} className="text-emerald-400" /> Kéo chuột để xoay 3D
                  </span>
                </div>
              </div>

              {/* RIGHT: SCIENTIFIC TELEMETRY & DECISION CONTROL PANEL (5 Cols) */}
              <div className="lg:col-span-5 h-full overflow-y-auto p-5 md:p-6 space-y-5 bg-slate-900/90 border-l border-white/10 backdrop-blur-md">
                
                {/* 1. SCENARIO SELECTOR SWITCH (High-end segmented buttons) */}
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <label className="text-[11px] font-bold text-slate-300 flex items-center gap-1.5">
                      <Sparkles size={13} className="text-emerald-400" />
                      Kịch bản mô phỏng đối chứng
                    </label>
                    <span className="text-[10px] text-slate-400 font-mono">3 Kịch bản sẵn có</span>
                  </div>

                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      onClick={() => setActiveScenario('A_NO_IRRIGATION')}
                      className={`group p-2.5 rounded-xl text-left border transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer relative overflow-hidden ${
                        activeScenario === 'A_NO_IRRIGATION'
                          ? 'bg-rose-500/20 border-rose-500/60 text-white shadow-md ring-1 ring-rose-500/30'
                          : 'bg-slate-800/70 hover:bg-slate-800 border-white/10 text-slate-300 hover:text-white'
                      }`}
                    >
                      <div className="text-[10px] font-bold text-rose-400">Kịch bản A</div>
                      <div className="text-xs font-bold mt-0.5 truncate text-white">Không tưới</div>
                      <div className="text-[10px] text-rose-300/80 font-mono mt-1 font-semibold">0.0 mm</div>
                    </button>

                    <button
                      type="button"
                      onClick={() => setActiveScenario('B_FAO56_RECOMMENDED')}
                      className={`group p-2.5 rounded-xl text-left border transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer relative overflow-hidden ${
                        activeScenario === 'B_FAO56_RECOMMENDED'
                          ? 'bg-emerald-500/20 border-emerald-500/60 text-white shadow-md ring-1 ring-emerald-500/30'
                          : 'bg-slate-800/70 hover:bg-slate-800 border-white/10 text-slate-300 hover:text-white'
                      }`}
                    >
                      <div className="text-[10px] font-bold text-emerald-400 flex items-center gap-1">
                        Kịch bản B <CheckCircle2 size={10} />
                      </div>
                      <div className="text-xs font-bold mt-0.5 truncate text-white">Chuẩn FAO-56</div>
                      <div className="text-[10px] text-emerald-300 font-mono mt-1 font-bold">
                        {initialRecommendation?.gross_irrigation_mm || 22.0} mm
                      </div>
                    </button>

                    <button
                      type="button"
                      onClick={() => setActiveScenario('C_CUSTOM')}
                      className={`group p-2.5 rounded-xl text-left border transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500 focus-visible:outline-none cursor-pointer relative overflow-hidden ${
                        activeScenario === 'C_CUSTOM'
                          ? 'bg-amber-500/20 border-amber-500/60 text-white shadow-md ring-1 ring-amber-500/30'
                          : 'bg-slate-800/70 hover:bg-slate-800 border-white/10 text-slate-300 hover:text-white'
                      }`}
                    >
                      <div className="text-[10px] font-bold text-amber-400">Kịch bản C</div>
                      <div className="text-xs font-bold mt-0.5 truncate text-white">Tùy chỉnh</div>
                      <div className="text-[10px] text-amber-300 font-mono mt-1 font-bold">{customDepth} mm</div>
                    </button>
                  </div>
                </div>

                {/* 2. CUSTOM SLIDERS (Scenario C Only) */}
                {activeScenario === 'C_CUSTOM' && (
                  <motion.div 
                    initial={{ opacity: 0, height: 0 }}
                    animate={{ opacity: 1, height: 'auto' }}
                    exit={{ opacity: 0, height: 0 }}
                    transition={{ duration: 0.25 }}
                    className="p-4 rounded-2xl bg-slate-800/90 border border-amber-500/40 space-y-3"
                  >
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span className="flex items-center gap-1.5 text-slate-200">
                        <Sliders size={13} className="text-amber-400" />
                        Độ sâu nước cấp mô phỏng (In):
                      </span>
                      <span className="font-mono text-amber-400 text-sm font-bold tabular-nums">
                        {customDepth.toFixed(1)} mm
                      </span>
                    </div>
                    <input
                      type="range"
                      min="0"
                      max="45"
                      step="1"
                      value={customDepth}
                      onChange={(e) => handleCustomDepthChange(parseFloat(e.target.value))}
                      className="w-full h-1.5 bg-slate-700 rounded-lg appearance-none cursor-pointer accent-amber-500"
                    />
                    <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                      <span>0 mm (Khô hạn)</span>
                      <span>22 mm (Cân bằng)</span>
                      <span>45 mm (Ngập úng)</span>
                    </div>
                  </motion.div>
                )}

                {/* 3. SCIENTIFIC WATER BALANCE METRIC TILES */}
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="p-3 rounded-xl bg-slate-800/80 border border-white/10 space-y-1">
                    <span className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5">
                      <Sun size={12} className="text-amber-400" /> ET₀ Tham chiếu
                    </span>
                    <div className="text-base font-bold text-white font-mono tabular-nums">
                      {initialRecommendation?.et0_mm_day || 3.8} <span className="text-xs font-normal text-slate-400">mm/ngày</span>
                    </div>
                    <span className="text-[10px] text-slate-400">Penman-Monteith ASCE</span>
                  </div>

                  <div className="p-3 rounded-xl bg-slate-800/80 border border-white/10 space-y-1">
                    <span className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5">
                      <Droplets size={12} className="text-emerald-400" /> ETc Dứa MD2
                    </span>
                    <div className="text-base font-bold text-emerald-400 font-mono tabular-nums">
                      {initialRecommendation?.etc_mm_day || 1.9} <span className="text-xs font-normal text-slate-400">mm/ngày</span>
                    </div>
                    <span className="text-[10px] text-slate-400">Kc = 0.35-0.50 (CAM)</span>
                  </div>

                  <div className="p-3 rounded-xl bg-slate-800/80 border border-white/10 space-y-1">
                    <span className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5">
                      <Activity size={12} className="text-sky-400" /> Thiếu hụt ẩm (Dr)
                    </span>
                    <div className="text-base font-bold text-sky-400 font-mono tabular-nums">
                      {initialRecommendation?.soil_water_deficit_mm || 18.5} <span className="text-xs font-normal text-slate-400">mm</span>
                    </div>
                    <span className="text-[10px] text-slate-400">Ngưỡng RAW: 22.5 mm</span>
                  </div>

                  <div className="p-3 rounded-xl bg-slate-800/80 border border-white/10 space-y-1">
                    <span className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5">
                      <CloudRain size={12} className="text-blue-400" /> Mưa hiệu quả (Pe)
                    </span>
                    <div className="text-base font-bold text-blue-400 font-mono tabular-nums">
                      {initialRecommendation?.effective_rainfall_mm || 0.0} <span className="text-xs font-normal text-slate-400">mm</span>
                    </div>
                    <span className="text-[10px] text-slate-400">
                      {weatherMode === 'rainy' ? 'Đang có mưa tự nhiên' : 'Thấm qua màng phủ'}
                    </span>
                  </div>
                </div>

                {/* 4. CURRENT SCENARIO OUTCOME REPORT CARD */}
                <div className="p-4 rounded-2xl bg-slate-800/85 border border-white/10 space-y-3 shadow-md">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-white flex items-center gap-2">
                      <Cpu size={14} className="text-emerald-400" />
                      Kết quả dự phóng kịch bản:
                    </span>
                    <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border tabular-nums ${
                      currentScenarioResult.status_color === 'emerald'
                        ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30'
                        : currentScenarioResult.status_color === 'rose'
                        ? 'bg-rose-500/20 text-rose-300 border-rose-500/30'
                        : 'bg-amber-500/20 text-amber-300 border-amber-500/30'
                    }`}>
                      {currentScenarioResult.status_label}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs pt-1 border-t border-white/10">
                    <div>
                      <span className="text-slate-300 text-[11px] font-medium">Nước tưới cấp (In):</span>
                      <p className="font-mono font-bold text-sm text-white tabular-nums mt-0.5">
                        {currentScenarioResult.applied_water_mm} mm
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-300 text-[11px] font-medium">Thiếu hụt rễ còn lại (Dr):</span>
                      <p className="font-mono font-bold text-sm text-white tabular-nums mt-0.5">
                        {currentScenarioResult.final_depletion_dr_mm} mm
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-300 text-[11px] font-medium">Hệ số stress (Ks):</span>
                      <p className="font-mono font-bold text-sm text-emerald-400 tabular-nums mt-0.5">
                        {currentScenarioResult.water_stress_ks}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-300 text-[11px] font-medium">Thất thoát thấm sâu (DP):</span>
                      <p className="font-mono font-bold text-sm text-amber-400 tabular-nums mt-0.5">
                        {currentScenarioResult.deep_percolation_mm} mm
                      </p>
                    </div>
                  </div>

                  {currentScenarioResult.warning && (
                    <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs flex items-start gap-2">
                      <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                      <span>{currentScenarioResult.warning}</span>
                    </div>
                  )}
                </div>

                {/* 5. COMPARISON MATRIX (3 Scenarios Side-by-Side) */}
                <div>
                  <h4 className="text-[11px] font-bold text-slate-300 mb-2">
                    Đối chiếu 3 kịch bản vận hành
                  </h4>
                  <div className="overflow-hidden rounded-xl border border-white/10 bg-slate-800/80 shadow-md">
                    <table className="w-full text-left text-xs border-collapse">
                      <thead>
                        <tr className="bg-slate-700/50 text-slate-200 border-b border-white/10">
                          <th className="py-2 px-3 font-semibold">Chỉ số FAO-56</th>
                          <th className="py-2 px-2 font-semibold text-rose-400">A (Không tưới)</th>
                          <th className="py-2 px-2 font-semibold text-emerald-400">B (FAO-56)</th>
                          <th className="py-2 px-2 font-semibold text-amber-400">C (Tùy biến)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/5 font-mono text-[11px] tabular-nums">
                        <tr className="hover:bg-white/[0.02]">
                          <td className="py-2 px-3 text-slate-400 font-sans">Nước tưới (mm)</td>
                          <td className="py-2 px-2 text-slate-300">0.0</td>
                          <td className="py-2 px-2 text-emerald-400 font-bold">{initialRecommendation?.gross_irrigation_mm || 22.0}</td>
                          <td className="py-2 px-2 text-amber-400 font-bold">{customDepth}</td>
                        </tr>
                        <tr className="hover:bg-white/[0.02]">
                          <td className="py-2 px-3 text-slate-400 font-sans">Thiếu hụt rễ Dr (mm)</td>
                          <td className="py-2 px-2 text-rose-400 font-bold">&gt; 18.5</td>
                          <td className="py-2 px-2 text-emerald-400 font-bold">0.0</td>
                          <td className="py-2 px-2 text-slate-300">{Math.max(0, 18.5 - customDepth * 0.85).toFixed(1)}</td>
                        </tr>
                        <tr className="hover:bg-white/[0.02]">
                          <td className="py-2 px-3 text-slate-400 font-sans">Hệ số stress Ks</td>
                          <td className="py-2 px-2 text-rose-400">&lt; 0.80</td>
                          <td className="py-2 px-2 text-emerald-400 font-bold">1.00</td>
                          <td className="py-2 px-2 text-slate-300">1.00</td>
                        </tr>
                        <tr className="hover:bg-white/[0.02]">
                          <td className="py-2 px-3 text-slate-400 font-sans">Đánh giá</td>
                          <td className="py-2 px-2 text-rose-400 font-sans font-medium">Chịu hạn</td>
                          <td className="py-2 px-2 text-emerald-400 font-sans font-medium">Tối ưu</td>
                          <td className="py-2 px-2 text-amber-400 font-sans font-medium">
                            {customDepth > 28 ? 'Dư thừa' : 'Phù hợp'}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>

              </div>

            </div>

          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
