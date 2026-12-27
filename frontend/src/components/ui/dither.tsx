"use client";

import { useEffect, useRef } from "react";

import { cn } from "@/lib/utils";

export type DitherPattern = "horizon" | "dots" | "checker";

interface DitherProps {
  /** Shader pattern. Default "horizon". */
  pattern?: DitherPattern;
  /** [low, mid, high] colors as CSS colors or var(--name) references. */
  colors?: [string, string, string];
  className?: string;
}

const DEFAULT_COLORS: [string, string, string] = ["#EFF6FF", "#BFDBFE", "#60A5FA"];

const VERTEX_SHADER = `
attribute vec2 p;
varying vec2 vUv;
void main() {
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

const FRAGMENT_SHADER = `
precision highp float;
varying vec2 vUv;
uniform vec2 uRes;
uniform float uTime;
uniform int uPattern;
uniform vec3 uLow;
uniform vec3 uMid;
uniform vec3 uHigh;

float bayer2(vec2 p) {
  vec2 ip = floor(mod(p, 2.0));
  if (ip.x < 0.5 && ip.y < 0.5) return 0.0;
  if (ip.x > 0.5 && ip.y < 0.5) return 2.0;
  if (ip.x < 0.5 && ip.y > 0.5) return 3.0;
  return 1.0;
}

float bayer(vec2 p) {
  vec2 ip = floor(mod(p, 4.0));
  vec2 quadrant = floor(ip / 2.0);
  float offset = 0.0;
  if (quadrant.x > 0.5 && quadrant.y < 0.5) offset = 2.0;
  else if (quadrant.x < 0.5 && quadrant.y > 0.5) offset = 3.0;
  else if (quadrant.x > 0.5 && quadrant.y > 0.5) offset = 1.0;
  return (4.0 * offset + bayer2(ip)) / 16.0;
}

float patternValue(vec2 uv) {
  float drift = 0.05 * sin(uv.x * 18.0 + uTime * 0.35)
              + 0.03 * sin(uv.x * 47.0 - uTime * 0.22);
  float v = 1.18 - uv.y * 1.3 + drift;
  if (uPattern == 1) {
    vec2 grid = uv * vec2(uRes.x / uRes.y, 1.0) * 30.0;
    float r = length(fract(grid) - 0.5);
    v -= r * 0.45;
  } else if (uPattern == 2) {
    vec2 cells = floor(uv * vec2(uRes.x / uRes.y, 1.0) * 26.0);
    float checker = mod(cells.x + cells.y, 2.0);
    v *= 0.6 + 0.4 * checker;
  }
  return clamp(pow(max(v, 0.0), 1.35), 0.0, 1.0);
}

void main() {
  float v = patternValue(vUv);
  float b = bayer(gl_FragCoord.xy / 2.0);
  float level = clamp(floor(v * 2.0 + (b - 0.5) * 0.85), 0.0, 2.0);
  vec3 color = level < 0.5 ? uLow : (level < 1.5 ? uMid : uHigh);
  gl_FragColor = vec4(color, 1.0);
}
`;

function patternIndex(pattern: DitherPattern): number {
  if (pattern === "dots") return 1;
  if (pattern === "checker") return 2;
  return 0;
}

function parseColor(raw: string, el: HTMLElement): [number, number, number] {
  let value = raw.trim();
  const varMatch = /^var\((--[a-zA-Z0-9-_]+)\)$/.exec(value);
  if (varMatch) {
    value = getComputedStyle(el).getPropertyValue(varMatch[1]).trim();
  }
  if (value.startsWith("#")) {
    const hex = value.slice(1);
    const full =
      hex.length === 3
        ? hex
            .split("")
            .map((c) => c + c)
            .join("")
        : hex;
    const n = parseInt(full, 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }
  const rgb = /rgba?\(([^)]+)\)/.exec(value);
  if (rgb) {
    const parts = rgb[1].split(",").map((part) => parseFloat(part));
    return [(parts[0] ?? 0) / 255, (parts[1] ?? 0) / 255, (parts[2] ?? 0) / 255];
  }
  return [1, 1, 1];
}

function compile(gl: WebGLRenderingContext, type: number, source: string): WebGLShader {
  const shader = gl.createShader(type);
  if (!shader) throw new Error("Could not create shader");
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    throw new Error(gl.getShaderInfoLog(shader) ?? "Shader compile failed");
  }
  return shader;
}

/**
 * Dither — an ordered-dither WebGL background.
 * Colors default to the API Sentinel blue palette; pass CSS colors or
 * var(--name) references (resolved against computed styles).
 */
export function Dither({ pattern = "horizon", colors = DEFAULT_COLORS, className }: DitherProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  // Stabilize the effect against inline array props (new identity per render).
  const colorsKey = colors.join(",");

  useEffect(() => {
    const parsedColors = colorsKey.split(",") as [string, string, string];
    const canvas = canvasRef.current;
    if (!canvas) return;
    const gl = canvas.getContext("webgl", { antialias: false, alpha: false });
    if (!gl) return;

    let program: WebGLProgram | null = null;
    let raf = 0;
    let observer: ResizeObserver | null = null;
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    try {
      const vertex = compile(gl, gl.VERTEX_SHADER, VERTEX_SHADER);
      const fragment = compile(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER);
      program = gl.createProgram();
      if (!program) return;
      gl.attachShader(program, vertex);
      gl.attachShader(program, fragment);
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
      gl.useProgram(program);

      const buffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(
        gl.ARRAY_BUFFER,
        new Float32Array([-1, -1, 3, -1, -1, 3]),
        gl.STATIC_DRAW,
      );
      const location = gl.getAttribLocation(program, "p");
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, 2, gl.FLOAT, false, 0, 0);

      const [low, mid, high] = parsedColors.map((c) => parseColor(c, canvas));
      gl.uniform3fv(gl.getUniformLocation(program, "uLow"), low);
      gl.uniform3fv(gl.getUniformLocation(program, "uMid"), mid);
      gl.uniform3fv(gl.getUniformLocation(program, "uHigh"), high);
      gl.uniform1i(gl.getUniformLocation(program, "uPattern"), patternIndex(pattern));
    } catch {
      return;
    }

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = Math.max(1, Math.floor(canvas.clientWidth * dpr));
      const height = Math.max(1, Math.floor(canvas.clientHeight * dpr));
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
        gl.viewport(0, 0, width, height);
        gl.uniform2f(gl.getUniformLocation(program!, "uRes"), width, height);
      }
    };

    const timeLocation = gl.getUniformLocation(program, "uTime");
    let start = performance.now();
    const draw = (now: number) => {
      resize();
      gl.uniform1f(timeLocation, (now - start) / 1000);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (!reduceMotion) raf = requestAnimationFrame(draw);
    };

    resize();
    raf = requestAnimationFrame(draw);
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(() => {
        start = performance.now();
        resize();
        if (reduceMotion) draw(performance.now());
      });
      observer.observe(canvas);
    }

    return () => {
      cancelAnimationFrame(raf);
      observer?.disconnect();
      // Do not loseContext(): React may reuse this canvas on re-render,
      // and a lost context cannot be recovered by a later effect run.
      start = 0;
    };
  }, [colorsKey, pattern]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={cn("absolute inset-0 h-full w-full", className)}
    />
  );
}
