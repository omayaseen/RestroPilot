/**
 * Centralized tactile spring physics & motion tokens for RestroPilot.
 *
 * Calibrated from the showcase reference (`spring 0.30 · damping 0.86`):
 * fast, responsive, near-critically-damped with just a hint of elasticity.
 */
export const SPRING_CONTROLS = {
  type: "spring" as const,
  visualDuration: 0.3,
  bounce: 0.14,
};

export const SPRING_SNAPPY = {
  type: "spring" as const,
  stiffness: 480,
  damping: 34,
  mass: 0.85,
};

export const SPRING_SMOOTH = {
  type: "spring" as const,
  stiffness: 320,
  damping: 30,
  mass: 0.9,
};

export const SPRING_BOUNCY = {
  type: "spring" as const,
  stiffness: 440,
  damping: 22,
};

export const EASE_OUT_EXPO = [0.22, 1, 0.36, 1] as const;
