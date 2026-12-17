import LineWaves from './LineWaves'

export function Backdrop() {
  return (
    <div aria-hidden className="backdrop pointer-events-none fixed inset-0 -z-10">
      <LineWaves
        color1="#1b3dff"
        color2="#3b66ff"
        color3="#7f9dff"
        speed={0.25}
        lineCount={64}
        lineWidth={1.1}
        glow={0.5}
        brightness={0.8}
        highlight={1}
        warpIntensity={1}
        rotation={-33}
        edgeFade={0.15}
        opacity={0.75}
        enableMouseInteraction
      />
      <div className="absolute inset-y-0 left-1/2 w-full max-w-6xl -translate-x-1/2 border-x border-white/[0.06]" />
    </div>
  )
}
