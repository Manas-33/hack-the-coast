"use client";

import * as React from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import * as THREE from "three";

const PRIMARY = "#2fa6a0";
const ACCENT = "#f2a76a";
const ACCENT_2 = "#8fb6a8";

type NetworkNode = {
  pos: [number, number, number];
  scale: number;
  color: string;
};

function OrbitingNetwork({
  radius = 2.4,
  count = 8,
}: {
  radius?: number;
  count?: number;
}) {
  const group = React.useRef<THREE.Group>(null!);
  useFrame((_, dt) => {
    if (group.current) group.current.rotation.y += dt * 0.18;
  });

  const nodes = React.useMemo<NetworkNode[]>(() => {
    const arr: NetworkNode[] = [];
    for (let i = 0; i < count; i++) {
      const theta = (i / count) * Math.PI * 2;
      const y = Math.sin(theta * 1.7) * 0.7;
      arr.push({
        pos: [Math.cos(theta) * radius, y, Math.sin(theta) * radius],
        scale: 0.17 + ((i * 37) % 100) / 1200,
        color: i % 2 === 0 ? ACCENT : PRIMARY,
      });
    }
    return arr;
  }, [radius, count]);

  // Build a single Line object containing all ring segments. This avoids the
  // TypeScript collision between R3F's <line> intrinsic and the SVG <line>.
  const ringLine = React.useMemo(() => {
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      const b = nodes[(i + 1) % nodes.length];
      pts.push(new THREE.Vector3(...a.pos));
      pts.push(new THREE.Vector3(...b.pos));
    }
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const mat = new THREE.LineBasicMaterial({
      color: ACCENT_2,
      transparent: true,
      opacity: 0.45,
    });
    return new THREE.LineSegments(geo, mat);
  }, [nodes]);

  return (
    <group ref={group}>
      {nodes.map((n, i) => (
        <BobbingNode key={`n${i}`} pos={n.pos} scale={n.scale} color={n.color} seed={i} />
      ))}
      <primitive object={ringLine} />
    </group>
  );
}

function BobbingNode({
  pos,
  scale,
  color,
  seed,
}: {
  pos: [number, number, number];
  scale: number;
  color: string;
  seed: number;
}) {
  const ref = React.useRef<THREE.Mesh>(null!);
  useFrame((state) => {
    if (!ref.current) return;
    const t = state.clock.elapsedTime + seed;
    ref.current.position.y = pos[1] + Math.sin(t * 1.2) * 0.08;
    ref.current.rotation.x = t * 0.3;
    ref.current.rotation.y = t * 0.4;
  });
  return (
    <mesh ref={ref} position={pos}>
      <boxGeometry args={[scale, scale, scale]} />
      <meshStandardMaterial
        color={color}
        emissive={color}
        emissiveIntensity={0.45}
        metalness={0.4}
        roughness={0.3}
      />
    </mesh>
  );
}

function Core() {
  const ref = React.useRef<THREE.Mesh>(null!);
  useFrame((state, dt) => {
    if (!ref.current) return;
    ref.current.rotation.x += dt * 0.18;
    ref.current.rotation.y += dt * 0.22;
    ref.current.position.y = Math.sin(state.clock.elapsedTime * 0.8) * 0.1;
  });
  return (
    <mesh ref={ref}>
      <icosahedronGeometry args={[1.2, 2]} />
      <meshStandardMaterial
        color={PRIMARY}
        emissive={PRIMARY}
        emissiveIntensity={0.28}
        metalness={0.55}
        roughness={0.22}
        flatShading
      />
    </mesh>
  );
}

function Scene() {
  return (
    <>
      <ambientLight intensity={0.6} />
      <directionalLight position={[4, 6, 3]} intensity={1.2} color="#ffffff" />
      <pointLight position={[-4, -2, -2]} intensity={1.2} color={ACCENT} />
      <pointLight position={[3, 2, 4]} intensity={1.0} color={PRIMARY} />
      <Core />
      <OrbitingNetwork />
    </>
  );
}

function Hero3DInner({ className }: { className?: string }) {
  return (
    <div className={className}>
      <Canvas
        dpr={[1, 2]}
        frameloop="always"
        camera={{ position: [0, 0.4, 5.2], fov: 45 }}
        gl={{
          antialias: true,
          alpha: true,
          premultipliedAlpha: false,
          powerPreference: "high-performance",
        }}
      >
        <Scene />
      </Canvas>
    </div>
  );
}

// Memoised so parent re-renders (theme toggle, framer-motion variants, etc.)
// never cause the <Canvas> to unmount and remount.
export const Hero3D = React.memo(Hero3DInner);
