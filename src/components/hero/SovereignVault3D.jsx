import React, { useEffect, useId, useRef } from 'react';

const TURN = Math.PI * 2;
const ORBITS = [
  { radius: 2.96, tilt: 1.02, roll: -0.52, width: 0.036, color: '#C59A4B', phase: 0.58 },
  { radius: 3.56, tilt: 1.13, roll: 0.90, width: 0.029, color: '#3F7862', phase: 2.38 },
  { radius: 4.18, tilt: 1.05, roll: 0.24, width: 0.023, color: '#B59B69', phase: 4.45 }
];
const FACE_YAW = -0.30;
const FACE_PITCH = 0.14;
const CHAMPAGNE_GOLD = '#CFA24E';

// Draw the matching opening composition while WebGL initializes, when reduced-motion is preferred, or when WebGL is unavailable.
function MedallionStill() {
  const id = useId().replace(/:/g, '');
  const paint = (name) => `url(#${id}${name})`;
  const orbitHalf = (front) =>
    ORBITS.map((o, i) => {
      const radius = o.radius * 44;
      const height = radius * Math.cos(o.tilt);
      const a = o.phase + (front === (Math.sin(o.phase) > 0) ? 0 : Math.PI);
      return (
        <g key={i} transform={`rotate(${(-o.roll * 360) / TURN})`}>
          <path
            d={`M ${-radius} 0 A ${radius} ${height} 0 0 ${front ? 1 : 0} ${radius} 0`}
            fill="none"
            stroke={o.color}
            strokeWidth={o.width * 92}
            strokeLinecap="round"
            opacity={front ? 0.94 : 0.42}
          />
          <circle
            cx={Math.cos(a) * radius}
            cy={-Math.sin(a) * height}
            r={i === 0 ? 5.6 : 4.4}
            fill={paint(i === 1 ? 'green' : 'gold')}
            stroke={i === 1 ? '#87B5A1' : '#FBF0C9'}
            strokeWidth="0.7"
          />
        </g>
      );
    });

  return (
    <svg viewBox="-240 -196 480 392" className="pointer-events-none absolute inset-0 h-full w-full" focusable="false">
      <defs>
        <linearGradient id={`${id}gold`} x1="0" y1="0" x2="0.88" y2="1">
          <stop offset="0%" stopColor="#F8E7B4" />
          <stop offset="28%" stopColor="#C8A25E" />
          <stop offset="56%" stopColor="#F3DC9F" />
          <stop offset="100%" stopColor="#8E6C3B" />
        </linearGradient>
        <radialGradient id={`${id}dial`} cx="38%" cy="32%" r="72%">
          <stop offset="0%" stopColor="#267358" />
          <stop offset="55%" stopColor="#176B50" />
          <stop offset="100%" stopColor="#0E4231" />
        </radialGradient>
        <linearGradient id={`${id}green`} x1="0" y1="0" x2="0.75" y2="1">
          <stop offset="0%" stopColor="#2E755B" />
          <stop offset="48%" stopColor="#145640" />
          <stop offset="100%" stopColor="#0C3829" />
        </linearGradient>
      </defs>
      {orbitHalf(false)}
      <g transform="rotate(-5) scale(0.95 0.99)">
        <circle cx="8" cy="4" r="108" fill="#8C6E3E" opacity="0.9" />
        <circle r="109" fill={paint('gold')} />
        <circle r="103" fill={paint('dial')} />
        {Array.from({ length: 96 }, (_, i) => (
          <path
            key={i}
            transform={`rotate(${i * 3.75})`}
            d={i % 4 ? 'M0 -97v3.2' : 'M0 -97v6.8'}
            stroke={i % 4 ? '#9BB8A8' : '#E3CE96'}
            opacity={i % 4 ? 0.55 : 0.85}
            strokeWidth={i % 4 ? '1' : '1.4'}
          />
        ))}
        <circle r="80" fill="none" stroke="#6E9985" strokeWidth="2.2" opacity="0.85" />
        <circle r="60" fill="#0B2E22" opacity="0.28" />
        <path
          d="M-23 -55H23L55 -23V23L23 55H-23L-55 23V-23Z"
          fill={paint('green')}
          stroke="#9FC0AE"
          strokeWidth="2"
        />
        <path d="M0 -34L28 0 0 34 -28 0Z" fill={paint('gold')} />
        <path d="M0 -34L2 -2 -28 0Z" fill="#FFF0C2" opacity="0.92" />
        <path d="M2 -2L28 0 0 34Z" fill="#9E7940" opacity="0.85" />
      </g>
      {orbitHalf(true)}
    </svg>
  );
}

function enamelDial(THREE) {
  const size = 512;
  const surface = document.createElement('canvas');
  surface.width = surface.height = size;
  const ctx = surface.getContext('2d');
  const center = size / 2;

  // Deep sovereign emerald radial gradient
  const bg = ctx.createRadialGradient(center * 0.85, center * 0.78, 16, center, center, 256);
  bg.addColorStop(0, '#1F7054');
  bg.addColorStop(0.54, '#155C45');
  bg.addColorStop(1, '#0D402F');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, size, size);

  // Recessed ambient occlusion shadow under the inner collar and octagonal seal
  const collarShadow = ctx.createRadialGradient(center, center, 92, center, center, 178);
  collarShadow.addColorStop(0, 'rgba(6, 26, 19, 0.52)');
  collarShadow.addColorStop(0.5, 'rgba(6, 26, 19, 0.16)');
  collarShadow.addColorStop(1, 'rgba(6, 26, 19, 0)');
  ctx.fillStyle = collarShadow;
  ctx.beginPath();
  ctx.arc(center, center, 178, 0, TURN);
  ctx.fill();

  // Precision chapter ring ticks
  ctx.save();
  ctx.translate(center, center);
  ctx.strokeStyle = 'rgba(222, 192, 122, 0.34)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(0, 0, 214, 0, TURN);
  ctx.stroke();

  for (let i = 0; i < 96; i++) {
    ctx.save();
    ctx.rotate((i * TURN) / 96);
    const isMajor = i % 4 === 0;
    ctx.fillStyle = isMajor ? 'rgba(235, 206, 138, 0.92)' : 'rgba(170, 202, 184, 0.58)';
    ctx.fillRect(isMajor ? -1.4 : -0.9, -240, isMajor ? 2.8 : 1.8, isMajor ? 15 : 7);
    ctx.restore();
  }
  ctx.restore();

  const texture = new THREE.CanvasTexture(surface);
  texture.encoding = THREE.sRGBEncoding;
  texture.anisotropy = 4;
  return texture;
}

// High-contrast warm studio reflection map so brushed gold reads rich and luminous without washing out greens.
function studioReflection(THREE) {
  const palette = [
    ['#FFF2CB', '#D8B467', '#5E4721'], // +x warm key
    ['#E8DFC5', '#92A599', '#243C31'], // -x soft sage shadow
    ['#FFF9E3', '#ECCE82', '#9A783C'], // +y overhead warm softbox
    ['#4E432C', '#2E3A33', '#15251E'], // -y grounded dark bounce
    ['#FFF4D2', '#DFBE70', '#695229'], // +z front champagne fill
    ['#D9C594', '#708479', '#1D3329']  // -z rear rim
  ];

  const faces = palette.map(([top, mid, bottom]) => {
    const panel = document.createElement('canvas');
    panel.width = panel.height = 128;
    const ctx = panel.getContext('2d');
    const grad = ctx.createLinearGradient(0, 0, 96, 128);
    grad.addColorStop(0, top);
    grad.addColorStop(0.46, mid);
    grad.addColorStop(1, bottom);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 128, 128);
    return panel;
  });

  const texture = new THREE.CubeTexture(faces);
  texture.encoding = THREE.sRGBEncoding;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.needsUpdate = true;
  return texture;
}

function brushedFinish(THREE) {
  // Fine directional grain along the torus rim and coin collar.
  const width = 64;
  const height = 32;
  const values = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const grain = Math.sin(y * 2.9 + 0.32 * Math.sin((TURN * x) / width));
      const channel = Math.round(128 + 38 * grain);
      values.set([channel, channel, channel, 255], (y * width + x) * 4);
    }
  }
  const texture = new THREE.DataTexture(values, width, height, THREE.RGBAFormat);
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.minFilter = texture.magFilter = THREE.LinearFilter;
  texture.repeat.set(6, 2);
  texture.needsUpdate = true;
  return texture;
}

function srgb(THREE, hex) {
  return new THREE.Color(hex).convertSRGBToLinear();
}

export function SovereignVault3D() {
  const hostRef = useRef(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;
    const still = host.querySelector('svg');
    const THREE = window.THREE; // Loaded via index.html script tag (Three.js r125)
    if (!THREE) return undefined;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: 'low-power'
      });
    } catch {
      return undefined; // Keep MedallionStill SVG visible when WebGL is unavailable.
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(28, 1, 0.1, 80);
    renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.98;

    const canvas = renderer.domElement;
    canvas.className = 'pointer-events-none absolute inset-0 h-full w-full';
    host.appendChild(canvas);

    const studio = studioReflection(THREE);
    const dial = enamelDial(THREE);
    const grain = brushedFinish(THREE);

    const brushedBrass = new THREE.MeshStandardMaterial({
      color: srgb(THREE, CHAMPAGNE_GOLD),
      metalness: 0.86,
      roughness: 0.26,
      envMap: studio,
      envMapIntensity: 1.25,
      bumpMap: grain,
      bumpScale: 0.008
    });

    const jewelGold = new THREE.MeshStandardMaterial({
      color: srgb(THREE, '#E0B458'),
      metalness: 0.88,
      roughness: 0.18,
      envMap: studio,
      envMapIntensity: 1.38,
      flatShading: true
    });

    const jade = new THREE.MeshStandardMaterial({
      color: srgb(THREE, '#176B50'),
      metalness: 0.16,
      roughness: 0.42,
      envMap: studio,
      envMapIntensity: 0.42
    });

    const deepSealJade = new THREE.MeshStandardMaterial({
      color: srgb(THREE, '#135942'),
      metalness: 0.18,
      roughness: 0.36,
      envMap: studio,
      envMapIntensity: 0.48
    });

    const face = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      map: dial,
      metalness: 0.12,
      roughness: 0.44,
      envMap: studio,
      envMapIntensity: 0.34
    });

    function mesh(parent, geometry, surface) {
      const object = new THREE.Mesh(geometry, surface);
      parent.add(object);
      return object;
    }

    // Balanced three-point studio illumination preserving deep emerald saturation and crisp gold highlights
    scene.add(new THREE.HemisphereLight(0xfff6e0, 0x3b5448, 0.72));

    const key = new THREE.DirectionalLight(0xfff0cc, 1.18);
    key.position.set(-4.5, 6.0, 7.5);
    scene.add(key);

    const fill = new THREE.DirectionalLight(0xdceddf, 0.34);
    fill.position.set(5.5, -2.5, 4.5);
    scene.add(fill);

    const rimLight = new THREE.DirectionalLight(0xffe19c, 0.88);
    rimLight.position.set(4.5, 3.0, -3.5);
    scene.add(rimLight);

    const vault = new THREE.Group();
    scene.add(vault);

    // Central coin body: gold rim edge, emerald enamel front dial, satin jade reverse
    const coin = mesh(vault, new THREE.CylinderGeometry(2.35, 2.35, 0.44, 96), [brushedBrass, face, jade]);
    coin.rotation.x = Math.PI / 2;

    // Chamfered champagne-gold front rim
    const rim = mesh(vault, new THREE.TorusGeometry(2.33, 0.082, 20, 128), brushedBrass);
    rim.position.z = 0.205;

    // Inner jade chapter collar
    const innerRim = mesh(vault, new THREE.TorusGeometry(1.78, 0.044, 16, 108), jade);
    innerRim.position.z = 0.235;

    // Central octagonal sovereign seal (thetaStart=PI/8 aligns flat edges symmetrically with the diamond)
    const seal = mesh(
      vault,
      new THREE.CylinderGeometry(1.14, 1.24, 0.20, 8, 1, false, Math.PI / 8),
      deepSealJade
    );
    seal.rotation.x = Math.PI / 2;
    seal.position.z = 0.31;

    // Faceted champagne-gold central diamond jewel
    const jewel = mesh(vault, new THREE.OctahedronGeometry(0.68, 0), jewelGold);
    jewel.scale.set(0.86, 1.06, 0.56);
    jewel.position.z = 0.51;

    // Smooth three orbital rings & six satellites
    const sphere = new THREE.SphereGeometry(1, 24, 18);
    const orbitMaterials = ORBITS.map((spec) =>
      new THREE.MeshStandardMaterial({
        color: srgb(THREE, spec.color),
        metalness: 0.78,
        roughness: 0.26,
        envMap: studio,
        envMapIntensity: 1.15
      })
    );

    const orbits = ORBITS.map((spec, index) => {
      const axis = new THREE.Group();
      axis.rotation.order = 'ZXY';
      scene.add(axis);
      mesh(axis, new THREE.TorusGeometry(spec.radius, spec.width, 20, 140), orbitMaterials[index]);
      const nodes = [0, 1].map(() => {
        const node = mesh(axis, sphere, index === 1 ? jade : jewelGold);
        node.scale.setScalar(index === 0 ? 0.13 : 0.102);
        return node;
      });
      return { spec, axis, nodes };
    });

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    const pointer = window.matchMedia('(hover: hover) and (pointer: fine)');
    let targetX = 0;
    let targetY = 0;
    let tiltX = 0;
    let tiltY = 0;
    let time = 0;
    let previous = null;
    let frame = 0;
    let visible = true;
    let lost = false;

    function draw() {
      const phase = (time * TURN) / 42;
      vault.rotation.set(
        FACE_PITCH + Math.cos(phase * 0.7) * 0.025 + tiltY,
        FACE_YAW + Math.sin(phase) * 0.08 + tiltX,
        0.08
      );
      for (const { spec, axis, nodes } of orbits) {
        axis.rotation.set(
          spec.tilt + Math.sin(phase) * 0.065,
          tiltX * 0.35,
          spec.roll + Math.sin(phase * 0.85) * 0.08
        );
        nodes.forEach((node, i) => {
          const angle = spec.phase + phase + i * Math.PI;
          node.position.set(spec.radius * Math.cos(angle), spec.radius * Math.sin(angle), 0);
        });
      }
      renderer.render(scene, camera);
      if (still) still.style.visibility = 'hidden';
    }

    function tick(now) {
      const delta = previous === null ? 0 : Math.min((now - previous) / 1000, 0.1);
      previous = now;
      time += delta;
      const ease = 1 - Math.exp(-5.5 * delta);
      tiltX += (targetX - tiltX) * ease;
      tiltY += (targetY - tiltY) * ease;
      draw();
      frame = requestAnimationFrame(tick);
    }

    function sync() {
      cancelAnimationFrame(frame);
      previous = null;
      if (lost || document.hidden || !visible) return;
      if (reduced.matches) {
        time = 0;
        targetX = 0;
        targetY = 0;
        tiltX = 0;
        tiltY = 0;
        draw();
      } else {
        frame = requestAnimationFrame(tick);
      }
    }

    function resize() {
      const w = host.clientWidth;
      const h = host.clientHeight;
      if (!w || !h || lost) return;
      camera.aspect = w / h;
      const span = Math.max(8.4, 9.8 / camera.aspect);
      camera.position.z = span / (2 * Math.tan((camera.fov * Math.PI) / 360));
      camera.updateProjectionMatrix();
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, w < 480 ? 1.5 : 2));
      renderer.setSize(w, h, false);
      sync();
    }

    function steer(e) {
      if (reduced.matches || !pointer.matches || e.pointerType === 'touch') return;
      const rect = host.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const offset = (value, start, size) => Math.max(-1, Math.min(1, (2 * (value - start)) / size - 1));
      targetX = offset(e.clientX, rect.left, rect.width) * 0.085;
      targetY = offset(e.clientY, rect.top, rect.height) * 0.05;
    }

    function resetPointer() {
      targetX = 0;
      targetY = 0;
    }

    function contextLost(e) {
      e.preventDefault();
      lost = true;
      if (still) still.style.visibility = 'visible';
      canvas.style.visibility = 'hidden';
      sync();
    }

    function restored() {
      lost = false;
      canvas.style.visibility = 'visible';
      resize();
    }

    const sizeObserver = new ResizeObserver(resize);
    sizeObserver.observe(host);
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    observer.observe(host);

    reduced.addEventListener('change', sync);
    document.addEventListener('visibilitychange', sync);
    host.addEventListener('pointermove', steer, { passive: true });
    host.addEventListener('pointerleave', resetPointer, { passive: true });
    canvas.addEventListener('webglcontextlost', contextLost);
    canvas.addEventListener('webglcontextrestored', restored);
    resize();

    return () => {
      cancelAnimationFrame(frame);
      sizeObserver.disconnect();
      observer.disconnect();
      reduced.removeEventListener('change', sync);
      document.removeEventListener('visibilitychange', sync);
      host.removeEventListener('pointermove', steer);
      host.removeEventListener('pointerleave', resetPointer);
      canvas.removeEventListener('webglcontextlost', contextLost);
      canvas.removeEventListener('webglcontextrestored', restored);

      const resources = new Set([studio, dial, grain]);
      scene.traverse((object) => {
        if (!object.isMesh) return;
        resources.add(object.geometry);
        for (const item of [].concat(object.material)) {
          resources.add(item);
        }
      });
      for (const resource of resources) {
        resource.dispose();
      }
      renderer.dispose();
      canvas.remove();
      if (still) still.style.visibility = 'visible';
    };
  }, []);

  return (
    <div ref={hostRef} data-medallion="" aria-hidden="true" className="absolute inset-0 select-none">
      <MedallionStill />
    </div>
  );
}
