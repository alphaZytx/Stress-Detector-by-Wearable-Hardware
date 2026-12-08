import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  BrainCircuit,
  ChevronRight,
  CircleGauge,
  GitBranch,
  HeartPulse,
  Moon,
  Network,
  Pause,
  Play,
  RotateCcw,
  Sun,
  Thermometer,
  Trees,
  Vote,
  Waves,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { FEATURE_GROUPS } from "@/explain/featureGroups";
import {
  BoostingVisual,
  ForestVisual,
  MlpVisual,
  SvmVisual,
} from "@/explain/ModelVisuals";
import { ProbBar, Spark, clamp01, stressColor } from "@/explain/primitives";
import { usePipelineClock } from "@/explain/usePipelineClock";
import { useSettingsStore } from "@/stores/settingsStore";

type ModelKey = "svm" | "random_forest" | "xgboost" | "mlp";

interface ModelDefinition {
  key: ModelKey;
  short: string;
  name: string;
  role: string;
  structure: string;
  behavior: string;
  icon: LucideIcon;
  visual: (p: number) => JSX.Element;
}

const MODELS: ModelDefinition[] = [
  {
    key: "svm",
    short: "SVM",
    name: "Support Vector Machine",
    role: "Boundary specialist",
    structure: "StandardScaler → RBF SVC (C=1, probability=True)",
    behavior:
      "It places each 18-feature window in a multidimensional space and asks which side of a curved stress boundary it falls on.",
    icon: GitBranch,
    visual: (p) => <SvmVisual p={p} />,
  },
  {
    key: "random_forest",
    short: "RF",
    name: "Random Forest",
    role: "Stable voting specialist",
    structure: "200 independent decision trees → average probability",
    behavior:
      "Each tree sees a slightly different sample and feature subset. Their parallel votes reduce the effect of one unusual sensor reading.",
    icon: Trees,
    visual: (p) => <ForestVisual p={p} />,
  },
  {
    key: "xgboost",
    short: "XGB",
    name: "XGBoost",
    role: "Error-correction specialist",
    structure: "200 sequential trees (depth 3, learning rate 0.05)",
    behavior:
      "Trees are added one after another. Every new tree focuses on patterns the earlier trees handled poorly, refining the score in small steps.",
    icon: Activity,
    visual: (p) => <BoostingVisual p={p} />,
  },
  {
    key: "mlp",
    short: "MLP",
    name: "Neural Network",
    role: "Interaction specialist",
    structure: "StandardScaler → 64 → 32 → 16 neurons → probability",
    behavior:
      "Dense layers combine HR, GSR and temperature patterns repeatedly, learning nonlinear interactions that a single rule may miss.",
    icon: Network,
    visual: (p) => <MlpVisual p={p} />,
  },
];

const FLOW = [
  { label: "Sensors", detail: "1 sample/s", icon: Waves },
  { label: "Window", detail: "last 30 s", icon: CircleGauge },
  { label: "Features", detail: "18 values", icon: Activity },
  { label: "Models", detail: "4 opinions", icon: BrainCircuit },
  { label: "Voting", detail: "equal 25%", icon: Vote },
  { label: "Output", detail: "EMA state", icon: HeartPulse },
];

export function Explain() {
  const clock = usePipelineClock();
  const theme = useSettingsStore((state) => state.theme);
  const toggleTheme = useSettingsStore((state) => state.toggleTheme);
  const [selectedModel, setSelectedModel] = useState<ModelKey>("svm");

  if (clock.state === "loading") return <LoadingState />;
  if (clock.state === "error") return <ErrorState error={clock.error} />;

  const sample = clock.latestSample;
  const prediction = clock.prediction;
  const features = clock.features;
  const probabilities = prediction?.base_probabilities ?? {};
  const modelProbability = (key: ModelKey) => probabilities[key] ?? 0;
  const selected = MODELS.find((model) => model.key === selectedModel) ?? MODELS[0];
  const rawStress = prediction?.raw_proba.stress ?? 0;
  const smoothedStress = prediction
    ? prediction.smoothed_label === "stress"
      ? prediction.smoothed_confidence
      : 1 - prediction.smoothed_confidence
    : 0;
  const votes = MODELS.map((model) => modelProbability(model.key));
  const spread = votes.length ? Math.max(...votes) - Math.min(...votes) : 0;
  const predictionHistory = clock.predictionsSoFar;

  return (
    <div className="min-h-screen bg-clinical-bg pb-28 text-clinical-text">
      <header className="sticky top-0 z-50 border-b-2 border-clinical-border bg-clinical-bg/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-3" aria-label="Stress Monitor home">
            <span className="grid h-10 w-10 place-items-center border-2 border-clinical-border bg-clinical-accent text-white shadow-sm">
              <HeartPulse className="h-5 w-5" aria-hidden />
            </span>
            <span>
              <span className="block font-display text-sm font-bold uppercase tracking-wide">Stress Monitor</span>
              <span className="block font-mono text-[11px] uppercase tracking-wider text-clinical-faint">Interactive model lab</span>
            </span>
          </Link>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-2 border border-clinical-border bg-clinical-surface px-3 py-2 font-mono text-[11px] font-bold uppercase tracking-wider sm:flex">
              <span className="h-2 w-2 animate-pulse bg-clinical-success" />
              Replay live
            </span>
            <button
              onClick={toggleTheme}
              className="grid h-10 w-10 place-items-center border-2 border-clinical-border bg-clinical-surface"
              aria-label={theme === "light" ? "Use dark theme" : "Use light theme"}
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
            <Link to="/live" className="hidden h-10 items-center border-2 border-clinical-border bg-clinical-text px-4 text-sm font-bold text-clinical-bg sm:flex">
              Live dashboard
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden border-b-2 border-clinical-border">
          <div className="pointer-events-none absolute inset-0 opacity-40 [background-image:linear-gradient(var(--clinical-border)_1px,transparent_1px),linear-gradient(90deg,var(--clinical-border)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:linear-gradient(to_bottom,black,transparent)]" />
          <div className="relative mx-auto grid max-w-7xl gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[1.05fr_0.95fr] lg:px-8 lg:py-20">
            <div className="self-center">
              <p className="eyebrow flex items-center gap-2"><span className="h-2 w-2 bg-clinical-accent" />One body window · four model opinions</p>
              <h1 className="mt-5 max-w-3xl font-display text-5xl font-bold leading-[0.95] tracking-[-0.055em] sm:text-6xl">
                Watch live signals become a stress decision.
              </h1>
              <p className="mt-6 max-w-2xl text-lg leading-relaxed text-clinical-muted">
                Move through the replay and see the exact path: BPM, GSR and temperature enter a 30-second window, become 18 features, reach four different models and combine into one stable result.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <StatChip value="3" label="sensor channels" />
                <StatChip value="18" label="model features" />
                <StatChip value="4" label="parallel models" />
                <StatChip value="5 s" label="new decision" />
              </div>
            </div>

            <div className="surface-raised bg-clinical-surface p-6">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="eyebrow">Current final state</p>
                  <p className="mt-2 text-3xl font-bold capitalize">{prediction?.smoothed_label ?? "warming up"}</p>
                </div>
                <div className="grid h-16 w-16 place-items-center border-2 border-clinical-border" style={{ background: `${stressColor(smoothedStress)}22` }}>
                  <HeartPulse className="h-8 w-8" style={{ color: stressColor(smoothedStress) }} />
                </div>
              </div>
              <div className="mt-7">
                <div className="mb-2 flex items-end justify-between">
                  <span className="text-sm font-semibold">Smoothed P(stress)</span>
                  <span className="tnum text-3xl font-bold">{formatPercent(smoothedStress)}</span>
                </div>
                <ProbabilityTrack value={smoothedStress} />
              </div>
              <div className="mt-6 grid grid-cols-3 gap-px border-2 border-clinical-border bg-clinical-border">
                <MiniReading label="BPM" value={formatValue(sample?.bpm, 0)} />
                <MiniReading label="GSR" value={formatValue(sample?.gsr, 3)} />
                <MiniReading label="Temp °C" value={sample?.temp_c == null ? "—" : sample.temp_c.toFixed(1)} />
              </div>
              <p className="mt-4 text-sm leading-relaxed text-clinical-muted"><span className="font-bold text-clinical-text capitalize">{clock.phase}:</span> {clock.narration}</p>
            </div>
          </div>
        </section>

        <section className="border-b-2 border-clinical-border bg-clinical-surface">
          <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
            <p className="eyebrow mb-4">The route one reading follows</p>
            <div className="grid gap-2 md:grid-cols-6">
              {FLOW.map((item, index) => {
                const Icon = item.icon;
                return (
                  <div key={item.label} className="relative flex items-center gap-3 border-2 border-clinical-border bg-clinical-bg p-3">
                    <span className="grid h-9 w-9 shrink-0 place-items-center bg-clinical-accent-soft text-clinical-accent"><Icon className="h-4 w-4" /></span>
                    <div><p className="text-sm font-bold">{item.label}</p><p className="font-mono text-[11px] text-clinical-faint">{item.detail}</p></div>
                    {index < FLOW.length - 1 && <ChevronRight className="absolute -right-[12px] z-10 hidden h-5 w-5 bg-clinical-surface text-clinical-accent md:block" aria-hidden />}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
          <SectionHeading number="01" kicker="Live data behavior" title="All signals move together, but they tell different stories." body="This synchronized replay uses processed wearable samples. The highlighted values and traces change with the timeline below, exactly as a live 1 Hz stream would." />
          <div className="mt-10 grid gap-5 lg:grid-cols-3">
            <SignalCard icon={HeartPulse} title="Heart rate" value={sample?.bpm ?? null} unit="BPM" color="var(--clinical-danger)" series={clock.samplesSoFar.slice(-60).map((row) => row.bpm ?? NaN)} explanation="Fast cardiovascular response. The model uses its level, spread, range, slope and beat-change proxy." />
            <SignalCard icon={Waves} title="Skin conductance" value={sample?.gsr ?? null} unit="GSR" color="var(--clinical-accent)" series={clock.samplesSoFar.slice(-60).map((row) => row.gsr ?? NaN)} explanation="Sweat-gland activity. The model measures its tonic level, movement, area and response peaks." />
            <SignalCard icon={Thermometer} title="Temperature" value={sample?.temp_c ?? null} unit="°C" color="var(--clinical-warning)" series={clock.samplesSoFar.slice(-60).map((row) => row.temp_c == null ? NaN : row.temp_c)} explanation="A slower peripheral signal. Its mean, variation and drift add context to faster HR and GSR changes." />
          </div>
          <div className="mt-5 grid gap-5 border-2 border-clinical-border bg-clinical-surface p-5 lg:grid-cols-[1fr_280px]">
            <div className="min-w-0 overflow-hidden">
              <div className="flex items-center justify-between"><p className="text-sm font-bold">Active 30-second window</p><p className="font-mono text-[12px] text-clinical-faint">{clock.windowSamples.length}/30 samples</p></div>
              <div className="mt-4 h-3 border-2 border-clinical-border bg-clinical-surface-2"><div className="h-full bg-clinical-accent transition-[width] duration-300" style={{ width: `${clock.warmup * 100}%` }} /></div>
              <div className="mt-5 grid gap-3 sm:grid-cols-3">
                <TraceRow label="HR" color="var(--clinical-danger)" values={clock.windowSamples.map((row) => row.bpm ?? NaN)} />
                <TraceRow label="GSR" color="var(--clinical-accent)" values={clock.windowSamples.map((row) => row.gsr ?? NaN)} />
                <TraceRow label="TEMP" color="var(--clinical-warning)" values={clock.windowSamples.map((row) => row.temp_c ?? NaN)} />
              </div>
            </div>
            <div className="border-l-0 border-clinical-border pt-4 lg:border-l-2 lg:pl-5 lg:pt-0">
              <p className="eyebrow">Why a window?</p>
              <p className="mt-3 text-sm leading-relaxed text-clinical-muted">One BPM value can rise from movement or noise. Thirty seconds reveal whether HR, GSR and temperature form a sustained pattern.</p>
              <p className="mt-4 font-mono text-[12px] font-bold text-clinical-accent">Next feature update in {Math.ceil(clock.nextEmitIn)} s</p>
            </div>
          </div>
        </section>

        <section className="border-y-2 border-clinical-border bg-clinical-surface-2">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
            <SectionHeading number="02" kicker="Model input" title="The same 18-feature vector enters every model." body="The models do not receive labels or the final stress result. They receive only these numerical summaries in the canonical order shown below." />
            <div className="mt-10 grid gap-6 xl:grid-cols-[1fr_320px]">
              <div className="grid gap-5 lg:grid-cols-3">
                {FEATURE_GROUPS.map((group, groupIndex) => (
                  <div key={group.title} className="border-2 border-clinical-border bg-clinical-surface p-5">
                    <div className="flex items-center justify-between"><h3 className="text-lg font-bold">{group.title}</h3><span className="font-mono text-[12px] text-clinical-faint">{group.keys.length} features</span></div>
                    <div className="mt-4 space-y-2">
                      {group.keys.map((key, index) => (
                        <div key={key} className="flex items-center justify-between gap-3 border-b border-clinical-border/60 pb-2">
                          <span className="font-mono text-[12px] text-clinical-muted"><span className="mr-2 text-clinical-faint">{String(FEATURE_GROUPS.slice(0, groupIndex).reduce((n, item) => n + item.keys.length, 0) + index + 1).padStart(2, "0")}</span>{key}</span>
                          <span className="tnum text-sm font-bold">{formatFeature(features?.[key as keyof typeof features])}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              <div className="border-2 border-clinical-border bg-clinical-text p-6 text-clinical-bg">
                <p className="font-mono text-[12px] font-bold uppercase tracking-wider text-clinical-bg/60">Fan-out</p>
                <h3 className="mt-3 text-2xl font-bold">One vector, four independent readings</h3>
                <div className="my-7 flex items-center gap-3">
                  <div className="grid h-20 w-20 shrink-0 place-items-center border border-clinical-bg/40 bg-clinical-bg text-clinical-text"><span className="tnum text-3xl font-bold">18</span></div>
                  <div className="h-[2px] flex-1 bg-clinical-bg/40" />
                  <div className="space-y-2">{MODELS.map((model) => <div key={model.key} className="border border-clinical-bg/35 px-3 py-1.5 text-sm font-bold">{model.short}</div>)}</div>
                </div>
                <p className="text-sm leading-relaxed text-clinical-bg/70">Sharing the input makes the comparison fair. Their different learning mechanisms create complementary opinions, which is the point of the ensemble.</p>
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
          <SectionHeading number="03" kicker="Interactive model lab" title="Open each model and see how it thinks." body="Select a model. Its diagram reacts to that model’s real probability for the current replay window. Internal geometry is simplified for clarity; the probability is the actual model output." />
          <div className="mt-10 grid gap-6 lg:grid-cols-[280px_1fr]">
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-1">
              {MODELS.map((model) => {
                const Icon = model.icon;
                const p = modelProbability(model.key);
                const active = selectedModel === model.key;
                return (
                  <button key={model.key} onClick={() => setSelectedModel(model.key)} className={`flex items-center gap-3 border-2 p-4 text-left transition-all ${active ? "border-clinical-accent bg-clinical-accent-soft shadow-card" : "border-clinical-border bg-clinical-surface hover:-translate-y-0.5"}`} aria-pressed={active}>
                    <span className={`grid h-10 w-10 shrink-0 place-items-center ${active ? "bg-clinical-accent text-white" : "bg-clinical-surface-2 text-clinical-muted"}`}><Icon className="h-5 w-5" /></span>
                    <span className="min-w-0 flex-1"><span className="block text-sm font-bold">{model.name}</span><span className="block text-[12px] text-clinical-muted">{model.role}</span></span>
                    <span className="tnum text-sm font-bold" style={{ color: stressColor(p) }}>{formatPercent(p)}</span>
                  </button>
                );
              })}
            </div>

            <div className="surface-raised grid overflow-hidden lg:grid-cols-[1.1fr_0.9fr]">
              <div className="min-w-0 border-b-2 border-clinical-border bg-clinical-surface p-6 sm:p-8 lg:border-b-0 lg:border-r-2">
                <div className="flex items-start justify-between gap-4"><div><p className="eyebrow">{selected.role}</p><h3 className="mt-2 text-3xl font-bold">{selected.name}</h3></div><span className="tnum text-3xl font-bold" style={{ color: stressColor(modelProbability(selected.key)) }}>{formatPercent(modelProbability(selected.key))}</span></div>
                <div className="mt-8 min-h-[180px] border-2 border-clinical-border bg-clinical-bg p-5">{selected.visual(modelProbability(selected.key))}</div>
                <div className="mt-6"><ProbBar label={`${selected.short} P(stress)`} value={modelProbability(selected.key)} sublabel="Actual probability from the replayed model output" emphasis /></div>
              </div>
              <div className="bg-clinical-surface-2 p-6 sm:p-8">
                <DetailBlock label="Its role" text={selected.role} />
                <DetailBlock label="Its structure" text={selected.structure} mono />
                <DetailBlock label="How it behaves" text={selected.behavior} />
                <div className="mt-7 border-l-4 border-clinical-accent bg-clinical-surface p-4">
                  <p className="text-sm font-bold">What this output means now</p>
                  <p className="mt-2 text-sm leading-relaxed text-clinical-muted">For the current 30-second window, {selected.short} assigns <strong className="text-clinical-text">{formatPercent(modelProbability(selected.key))}</strong> probability to stress. It is one opinion, not the final output.</p>
                </div>
              </div>
            </div>
          </div>

          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {MODELS.map((model) => <ModelPulse key={model.key} model={model} value={modelProbability(model.key)} />)}
          </div>
        </section>

        <section className="border-y-2 border-clinical-border bg-clinical-text text-clinical-bg">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
            <SectionHeadingDark number="04" kicker="Soft voting chamber" title="Four probabilities meet. Every model gets one equal vote." body="Soft Voting averages confidence scores rather than counting only hard labels. This preserves how strongly each model feels about the current window." />
            <div className="mt-10 grid gap-6 lg:grid-cols-[1fr_0.8fr]">
              <div className="border border-clinical-bg/30 bg-clinical-bg/[0.06] p-5 sm:p-7">
                <div className="grid gap-3 sm:grid-cols-4">
                  {MODELS.map((model) => (
                    <div key={model.key} className="border border-clinical-bg/30 bg-clinical-text p-4 text-center">
                      <p className="font-mono text-[12px] font-bold text-clinical-bg/60">{model.short} · 25%</p>
                      <p className="tnum mt-3 text-3xl font-bold" style={{ color: stressColor(modelProbability(model.key)) }}>{formatPercent(modelProbability(model.key))}</p>
                      <div className="mx-auto mt-3 h-16 w-2 bg-clinical-bg/15"><div className="w-full transition-[height] duration-500" style={{ height: `${modelProbability(model.key) * 100}%`, background: stressColor(modelProbability(model.key)) }} /></div>
                    </div>
                  ))}
                </div>
                <div className="relative mx-auto my-6 h-12 max-w-2xl" aria-hidden><div className="absolute left-[12.5%] right-[12.5%] top-0 h-px bg-clinical-bg/35" /><div className="absolute left-1/2 top-0 h-12 w-px bg-clinical-bg/35" /></div>
                <div className="mx-auto max-w-2xl border-2 border-clinical-bg bg-clinical-bg p-5 text-clinical-text">
                  <p className="font-mono text-[12px] font-bold uppercase tracking-wider text-clinical-faint">Equal-weight formula</p>
                  <p className="tnum mt-3 overflow-x-auto whitespace-nowrap text-lg font-bold">({votes.map((p) => p.toFixed(3)).join(" + ")}) ÷ 4 = {rawStress.toFixed(3)}</p>
                  <div className="mt-5"><ProbabilityTrack value={rawStress} /></div>
                </div>
              </div>
              <div className="space-y-4">
                <VoteMetric label="Combined P(stress)" value={formatPercent(rawStress)} note="The average of all four live model probabilities." />
                <VoteMetric label="Model disagreement" value={formatPercent(spread)} note={spread < 0.2 ? "The models are currently fairly aligned." : "The models see the current window differently; averaging limits overconfidence."} />
                <VoteMetric label="Decision threshold" value="50.0%" note="Above this line the raw ensemble labels the window as stress." />
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
          <SectionHeading number="05" kicker="Stable final output" title="The vote is smoothed before the interface reacts." body="A single noisy window should not flip the user experience. Exponential moving average carries some recent history forward, producing a calmer and more usable final state." />
          <div className="mt-10 grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
            <div className="border-2 border-clinical-border bg-clinical-surface p-6">
              <div className="flex flex-wrap items-center justify-between gap-4"><div><p className="eyebrow">Probability history</p><h3 className="mt-2 text-xl font-bold">Raw vote versus smoothed output</h3></div><div className="flex gap-4 text-[12px]"><span className="flex items-center gap-2"><span className="h-2 w-5 bg-clinical-accent" />Raw</span><span className="flex items-center gap-2"><span className="h-2 w-5 bg-clinical-danger" />EMA</span></div></div>
              <div className="mt-8 grid gap-6 sm:grid-cols-2">
                <TracePanel label="Raw ensemble probability" value={rawStress} values={predictionHistory.map((item) => item.raw_proba.stress)} color="var(--clinical-accent)" />
                <TracePanel label="Smoothed probability" value={smoothedStress} values={predictionHistory.map((item) => item.smoothed_label === "stress" ? item.smoothed_confidence : 1 - item.smoothed_confidence)} color={stressColor(smoothedStress)} />
              </div>
              <div className="mt-8 border-t-2 border-clinical-border pt-5"><p className="font-mono text-[13px] text-clinical-muted">EMA<sub>now</sub> = α × current vote + (1 − α) × previous EMA</p></div>
            </div>
            <div className="border-2 border-clinical-border p-6" style={{ background: `${stressColor(smoothedStress)}18` }}>
              <p className="eyebrow">What the user receives</p>
              <div className="mt-8 flex items-center gap-5"><span className="grid h-20 w-20 place-items-center border-2 border-clinical-border bg-clinical-surface"><HeartPulse className="h-9 w-9" style={{ color: stressColor(smoothedStress) }} /></span><div><p className="text-sm text-clinical-muted">Current state</p><p className="text-4xl font-bold capitalize">{prediction?.smoothed_label ?? "waiting"}</p></div></div>
              <div className="mt-8 grid grid-cols-2 gap-3"><OutputCell label="Confidence" value={prediction ? formatPercent(prediction.smoothed_confidence) : "—"} /><OutputCell label="Updated" value={`t = ${Math.floor(clock.t)} s`} /><OutputCell label="Model path" value="Soft Voting" /><OutputCell label="Calibration" value={prediction?.calibration_applied ? "Applied" : "Fallback"} /></div>
              <p className="mt-6 text-sm leading-relaxed text-clinical-muted">This is the value consumed by the live dashboard, session history and stress-alert logic.</p>
            </div>
          </div>
          <div className="mt-12 border-2 border-clinical-border bg-clinical-surface-2 p-5 text-sm leading-relaxed text-clinical-muted"><strong className="text-clinical-text">Path shown here:</strong> this lab explains the repository’s four-model Soft Voting path, which is also the safe fallback when personal calibration is unavailable. The calibrated deployment path can use Personalized Extra Trees; both paths receive the same canonical 18 features.</div>
        </section>
      </main>

      <ReplayDock clock={clock} />
    </div>
  );
}

function ReplayDock({ clock }: { clock: ReturnType<typeof usePipelineClock> }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-50 border-t-2 border-clinical-border bg-clinical-surface/95 shadow-[0_-8px_30px_rgba(0,0,0,0.12)] backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <button onClick={() => clock.setPlaying(!clock.playing)} className="grid h-10 w-10 shrink-0 place-items-center border-2 border-clinical-border bg-clinical-text text-clinical-bg" aria-label={clock.playing ? "Pause replay" : "Play replay"}>{clock.playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}</button>
        <button onClick={clock.restart} className="grid h-10 w-10 shrink-0 place-items-center border-2 border-clinical-border bg-clinical-bg" aria-label="Restart replay"><RotateCcw className="h-4 w-4" /></button>
        <span className="tnum hidden w-14 text-sm font-bold sm:block">{formatClock(clock.t)}</span>
        <input aria-label="Replay position" type="range" min="0" max={clock.durationS} step="0.1" value={clock.t} onChange={(event) => clock.seek(Number(event.target.value))} className="min-w-0 flex-1 accent-clinical-accent" />
        <span className="tnum hidden text-sm text-clinical-faint sm:block">{formatClock(clock.durationS)}</span>
        <div className="hidden items-center gap-1 md:flex">{[1, 2, 4].map((speed) => <button key={speed} onClick={() => clock.setSpeed(speed)} className={`h-8 border px-2 font-mono text-[12px] font-bold ${clock.speed === speed ? "border-clinical-accent bg-clinical-accent text-white" : "border-clinical-border bg-clinical-bg"}`}>{speed}×</button>)}</div>
        <div className="hidden min-w-[130px] text-right lg:block"><p className="text-sm font-bold capitalize">{clock.phase}</p><p className="font-mono text-[10px] text-clinical-faint">next model run {Math.ceil(clock.nextEmitIn)} s</p></div>
      </div>
    </div>
  );
}

function SectionHeading({ number, kicker, title, body }: { number: string; kicker: string; title: string; body: string }) {
  return <div className="grid gap-5 lg:grid-cols-[150px_1fr_0.8fr] lg:items-start"><p className="font-mono text-sm font-bold text-clinical-accent">{number} / {kicker}</p><h2 className="text-4xl font-bold leading-tight sm:text-5xl">{title}</h2><p className="text-base leading-relaxed text-clinical-muted">{body}</p></div>;
}

function SectionHeadingDark({ number, kicker, title, body }: { number: string; kicker: string; title: string; body: string }) {
  return <div className="grid gap-5 lg:grid-cols-[150px_1fr_0.8fr] lg:items-start"><p className="font-mono text-sm font-bold text-clinical-bg/60">{number} / {kicker}</p><h2 className="text-4xl font-bold leading-tight sm:text-5xl">{title}</h2><p className="text-base leading-relaxed text-clinical-bg/70">{body}</p></div>;
}

function StatChip({ value, label }: { value: string; label: string }) { return <div className="border-2 border-clinical-border bg-clinical-surface px-4 py-3"><span className="tnum text-lg font-bold">{value}</span><span className="ml-2 text-sm text-clinical-muted">{label}</span></div>; }
function MiniReading({ label, value }: { label: string; value: string }) { return <div className="bg-clinical-surface-2 p-3"><p className="font-mono text-[10px] text-clinical-faint">{label}</p><p className="tnum mt-1 text-lg font-bold">{value}</p></div>; }

function SignalCard({ icon: Icon, title, value, unit, color, series, explanation }: { icon: LucideIcon; title: string; value: number | null; unit: string; color: string; series: number[]; explanation: string }) {
  return <article className="surface-card min-w-0 overflow-hidden p-5"><div className="flex items-start justify-between"><span className="grid h-11 w-11 place-items-center bg-clinical-surface-2"><Icon className="h-5 w-5" style={{ color }} /></span><span className="h-2 w-2 animate-pulse" style={{ background: color }} /></div><p className="mt-5 text-sm font-bold">{title}</p><p className="tnum mt-1 text-4xl font-bold">{value == null ? "—" : value.toFixed(unit === "GSR" ? 3 : 1)} <span className="text-sm text-clinical-faint">{unit}</span></p><div className="mt-5 overflow-hidden border-y border-clinical-border py-3"><Spark values={series} width={280} height={58} color={color} /></div><p className="mt-4 text-sm leading-relaxed text-clinical-muted">{explanation}</p></article>;
}

function TraceRow({ label, values, color }: { label: string; values: number[]; color: string }) { return <div className="overflow-hidden border border-clinical-border bg-clinical-bg p-3"><p className="mb-2 font-mono text-[11px] font-bold" style={{ color }}>{label}</p><Spark values={values} width={220} height={46} color={color} /></div>; }

function DetailBlock({ label, text, mono = false }: { label: string; text: string; mono?: boolean }) { return <div className="mb-6"><p className="eyebrow">{label}</p><p className={`mt-2 leading-relaxed ${mono ? "font-mono text-[13px]" : "text-sm"}`}>{text}</p></div>; }

function ModelPulse({ model, value }: { model: ModelDefinition; value: number }) { const Icon = model.icon; return <div className="border-2 border-clinical-border bg-clinical-surface p-4"><div className="flex items-center justify-between"><span className="flex items-center gap-2 text-sm font-bold"><Icon className="h-4 w-4" />{model.short}</span><span className="tnum font-bold" style={{ color: stressColor(value) }}>{formatPercent(value)}</span></div><div className="mt-4"><ProbabilityTrack value={value} /></div></div>; }

function ProbabilityTrack({ value }: { value: number }) { return <div className="relative h-3 border-2 border-clinical-border bg-clinical-surface-2"><div className="absolute inset-y-0 left-0 transition-[width] duration-500" style={{ width: `${clamp01(value) * 100}%`, background: stressColor(value) }} /><div className="absolute inset-y-0 left-1/2 w-[2px] bg-clinical-border" /></div>; }

function VoteMetric({ label, value, note }: { label: string; value: string; note: string }) { return <div className="border border-clinical-bg/30 bg-clinical-bg/[0.06] p-5"><p className="font-mono text-[12px] font-bold uppercase tracking-wider text-clinical-bg/60">{label}</p><p className="tnum mt-2 text-4xl font-bold">{value}</p><p className="mt-3 text-sm leading-relaxed text-clinical-bg/70">{note}</p></div>; }

function TracePanel({ label, value, values, color }: { label: string; value: number; values: number[]; color: string }) { return <div className="min-w-0 overflow-hidden border-2 border-clinical-border bg-clinical-bg p-4"><div className="flex items-center justify-between"><p className="text-sm font-bold">{label}</p><p className="tnum text-xl font-bold" style={{ color }}>{formatPercent(value)}</p></div><div className="mt-5 overflow-hidden"><Spark values={values} width={300} height={80} color={color} /></div></div>; }
function OutputCell({ label, value }: { label: string; value: string }) { return <div className="border border-clinical-border bg-clinical-surface p-3"><p className="font-mono text-[10px] uppercase text-clinical-faint">{label}</p><p className="mt-1 text-sm font-bold">{value}</p></div>; }

function LoadingState() { return <div className="grid min-h-screen place-items-center bg-clinical-bg text-clinical-text"><div className="text-center"><BrainCircuit className="mx-auto h-10 w-10 animate-pulse text-clinical-accent" /><p className="mt-4 font-bold">Loading the model replay…</p></div></div>; }
function ErrorState({ error }: { error: string | null }) { return <div className="grid min-h-screen place-items-center bg-clinical-bg p-6 text-clinical-text"><div className="surface-card max-w-lg p-8 text-center"><h1 className="text-2xl font-bold">The replay service is unavailable</h1><p className="mt-3 text-clinical-muted">Start the backend and reload this page. {error}</p><Link to="/" className="mt-6 inline-flex border-2 border-clinical-border bg-clinical-text px-4 py-2 font-bold text-clinical-bg">Return home</Link></div></div>; }

function formatPercent(value: number) { return `${(clamp01(value) * 100).toFixed(1)}%`; }
function formatValue(value: number | null | undefined, digits: number) { return value == null || !Number.isFinite(value) ? "—" : value.toFixed(digits); }
function formatFeature(value: unknown) { return typeof value === "number" && Number.isFinite(value) ? (Math.abs(value) >= 100 ? value.toFixed(1) : value.toFixed(3)) : "—"; }
function formatClock(seconds: number) { const whole = Math.max(0, Math.floor(seconds)); return `${String(Math.floor(whole / 60)).padStart(2, "0")}:${String(whole % 60).padStart(2, "0")}`; }
