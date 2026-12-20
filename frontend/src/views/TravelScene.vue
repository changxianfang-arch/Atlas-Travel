<template>
  <svg
    viewBox="0 0 800 222"
    preserveAspectRatio="xMidYMid slice"
    aria-hidden="true"
  >
    <rect width="800" height="222" fill="#e6f3ee" />
    <circle cx="534" cy="94" r="51" fill="#ffd18a" />
    <path
      fill="#fff"
      opacity=".82"
      d="M380 83h104q-9-10-25-9c-9-30-43-21-47-7q-23-5-32 16M649 59h90q-6-10-21-8c-10-19-34-19-42-3q-20-1-27 11"
    />
    <path
      fill="#b9dcd2"
      d="M0 129q98-14 159 4t141-15q35-18 83 2t102-1q42-16 94 4t130-20l91-9v85H0"
    />
    <path
      fill="#83bcb0"
      d="M0 142q71-19 166 1t174-10q45-11 93 8t127-2q55-29 108-22l132 18v51H0"
    />
    <path fill="#4f9e95" d="M0 153H800V222H0z" />
    <path
      d="M340 165h85m23-5h60m34 6h50m-90 17h84m-290-5h112m-4 28h117m-30-8h30m32-5h22"
      stroke="#baded0"
      stroke-width="2"
      stroke-linecap="round"
    />
    <path
      fill="#ffdfa5"
      d="M497 154h70l-42 5h-18l56 5h-58l43 6h-30l25 4h-24l12 7z"
    />
    <g transform="translate(455 137)">
      <path fill="#fffbec" d="M0 34h23V0zM27 12v22h12z" />
      <path fill="#154f49" d="M-4 37h49l-8 7H4z" />
    </g>
    <path
      fill="#306f66"
      d="M0 150l47-4 62 14 64-8 39 9 60 6 52 17 52 2 39 36H0zM565 181l52-30 45-4 43-27 54-11 41-12v125H631z"
    />
    <g transform="translate(645 62)">
      <path fill="#fff6d9" d="M-9 21h19l6 67h-33z" />
      <path fill="#e28954" d="M-11 36h22l1 15h-25zM-14 66h28l2 15h-32z" />
      <path
        fill="#164e48"
        d="M-15 9L0-3 15 9zM-13 9h26v13h-26zM-16 21h32v4h-32zM-2 54h4v8h-4z"
      />
      <path fill="#ffcf83" d="M-8 11h16v8H-8z" />
      <path fill="#fff4d9" d="M15 68h40v20H15z" />
      <path fill="#dc8250" d="M11 68l11-12h26l10 12z" />
      <path fill="#204f46" d="M23 75h6v13h-6zM38 75h8v7h-8z" />
    </g>
    <path
      fill="#134f46"
      d="M0 182q57-33 137-6l25 8 79-3 39 8 62 33H0zM578 222l-25-19 46-23 45-1 26-22 51-18 36-34 43 4v113z"
    />
    <path
      fill="none"
      stroke="#25645c"
      stroke-width="2"
      stroke-linecap="round"
      d="M557 50q7-2 11 4 4-8 11-8m-2 19q6-1 9 4 4-6 10-7m-72-30q6 1 9 6 5-6 11-5"
    />
    <g v-if="moving">
      <path
        class="trail"
        d="M39 198Q134 139 208 181T366 112"
        stroke="#ffda94"
        stroke-dasharray="5 6"
        stroke-width="2.5"
        fill="none"
      />
      <g class="plane">
        <path fill="#155e54" d="M350 105l41-13-16 38-6-17z" />
        <path fill="#fff8d6" d="M369 113l22-21-25 19z" />
      </g>
    </g>
  </svg>
</template>
<script setup lang="ts">
defineProps<{ moving?: boolean }>();
</script>
<style scoped>
svg {
  display: block;
  width: 100%;
  height: 100%;
}
@media (prefers-reduced-motion: no-preference) {
  .trail {
    animation: drift 1.2s linear infinite;
  }
  .plane {
    animation: float 3s ease-in-out infinite;
  }
}
@keyframes drift {
  to {
    stroke-dashoffset: -22;
  }
}
@keyframes float {
  50% {
    transform: translate(3px, -4px);
  }
}
</style>
