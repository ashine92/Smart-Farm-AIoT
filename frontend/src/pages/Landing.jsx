import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { motion, useInView, AnimatePresence } from 'framer-motion';
import {
  Cpu, Cloud, Leaf, BarChart3, MessageSquare, Thermometer,
  Droplets, Sun, Wind, ShieldAlert, BrainCircuit, Satellite,
  ArrowRight, Menu, X, ChevronRight, Zap, Database,
  Activity, Eye, HelpCircle, Sprout
} from 'lucide-react';
import { cn } from '../lib/utils';

/* ================================================================
   ANIMATION HELPERS
   ================================================================ */
const ease = [0.32, 0.72, 0, 1];

const fadeUp = {
  hidden: { opacity: 0, y: 40 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.7, ease } },
};

const staggerContainer = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.12 } },
};

function Reveal({ children, className, delay = 0 }) {
  const ref = useRef(null);
  const inView = useInView(ref, { once: true, margin: '-60px' });
  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 40 }}
      animate={inView ? { opacity: 1, y: 0 } : {}}
      transition={{ duration: 0.7, ease, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/* ================================================================
   SECTION 1 — NAVBAR
   ================================================================ */
function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (mobileOpen) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = '';
    }
    return () => { document.body.style.overflow = ''; };
  }, [mobileOpen]);

  const navLinks = [
    { label: 'Platform', href: '#platform' },
    { label: 'AI Agent', href: '#ai-agent' },
    { label: 'Smart Farm', href: '#smart-farm' },
    { label: 'Technology', href: '#technology' },
    { label: 'About', href: '#use-cases' },
  ];

  return (
    <>
      <nav
        className={cn(
          'fixed top-0 left-0 right-0 z-50 transition-all duration-500',
          scrolled
            ? 'bg-white/80 dark:bg-[#080808]/80 backdrop-blur-xl border-b border-black/[0.04] dark:border-white/[0.06]'
            : 'bg-transparent'
        )}
        role="navigation"
        aria-label="Main navigation"
      >
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          {/* Logo */}
          <Link to="/" className="flex items-center gap-2.5 group" aria-label="Farm AI Home">
            <div className="w-8 h-8 rounded-lg bg-emerald-600 flex items-center justify-center transition-transform duration-300 group-hover:scale-105">
              <Leaf size={16} className="text-white" strokeWidth={2.5} />
            </div>
            <span className="text-lg font-bold tracking-tight text-[#1a1a1a] dark:text-white">
              Farm AI
            </span>
          </Link>

          {/* Desktop Nav */}
          <div className="hidden md:flex items-center gap-8">
            {navLinks.map((link) => (
              <a
                key={link.label}
                href={link.href}
                className="text-sm font-medium text-[#666] dark:text-[#999] hover:text-[#1a1a1a] dark:hover:text-white transition-colors duration-200"
              >
                {link.label}
              </a>
            ))}
          </div>

          {/* Desktop CTA */}
          <div className="hidden md:flex items-center gap-3">
            <Link
              to="/login"
              className="text-sm font-medium text-[#666] dark:text-[#999] hover:text-[#1a1a1a] dark:hover:text-white transition-colors duration-200 px-4 py-2"
            >
              Sign in
            </Link>
            <Link
              to="/login"
              className="clip-corner group inline-flex items-center gap-2 bg-[#1a1a1a] dark:bg-white text-white dark:text-[#1a1a1a] font-mono text-[10px] uppercase tracking-widest font-bold px-6 py-3 hover:bg-[#333] dark:hover:bg-gray-100 transition-all duration-300 active:scale-[0.97]"
            >
              Get Started
              <span className="w-5 h-5 rounded-full bg-white/20 dark:bg-black/10 flex items-center justify-center transition-transform duration-300 group-hover:translate-x-0.5">
                <ArrowRight size={11} />
              </span>
            </Link>
          </div>

          {/* Mobile Hamburger */}
          <button
            className="md:hidden p-2 text-[#1a1a1a] dark:text-white"
            onClick={() => setMobileOpen(!mobileOpen)}
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
        </div>
      </nav>

      {/* Mobile Menu Overlay */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3 }}
            className="fixed inset-0 z-40 bg-white/95 dark:bg-[#080808]/95 backdrop-blur-2xl flex flex-col items-center justify-center gap-6"
          >
            {navLinks.map((link, i) => (
              <motion.a
                key={link.label}
                href={link.href}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.1 + i * 0.06, ease }}
                className="text-2xl font-semibold text-[#1a1a1a] dark:text-white"
                onClick={() => setMobileOpen(false)}
              >
                {link.label}
              </motion.a>
            ))}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.45, ease }}
            >
              <Link
                to="/login"
                className="inline-flex items-center gap-2 bg-[#1a1a1a] dark:bg-white text-white dark:text-[#1a1a1a] text-base font-semibold px-8 py-3 rounded-full mt-4"
                onClick={() => setMobileOpen(false)}
              >
                Get Started <ArrowRight size={16} />
              </Link>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}

/* ================================================================
   SECTION 2 — HERO
   ================================================================ */
function Hero() {
  return (
    <section className="relative min-h-[100dvh] bg-[#080808] overflow-hidden flex items-center">
      {/* Background ambient glow */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute top-[20%] left-[10%] w-[500px] h-[500px] bg-emerald-500/8 rounded-full blur-[120px]" />
        <div className="absolute bottom-[10%] right-[15%] w-[400px] h-[400px] bg-emerald-600/6 rounded-full blur-[100px]" />
      </div>

      {/* Tactical overlays */}
      <div className="pointer-events-none absolute inset-0 z-[2] overflow-hidden opacity-50">
        <div className="mission-grid absolute inset-0"></div>
        <div className="mission-scan absolute inset-x-0"></div>
        <span className="mission-corner mission-corner--tl"></span>
        <span className="mission-corner mission-corner--tr"></span>
        <span className="mission-corner mission-corner--bl"></span>
        <span className="mission-corner mission-corner--br"></span>
        <div className="absolute left-4 top-4 md:left-6 md:top-24 flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-white/50">
          <span className="h-px w-5 bg-emerald-500/70"></span>FARM AI / V1.0
        </div>
        <div className="absolute bottom-4 right-4 md:bottom-8 md:right-8 flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-white/50">
          <span className="w-1.5 h-1.5 bg-emerald-500 animate-pulse"></span>SYSTEM ACTIVE
        </div>
        <div className="mission-reticle absolute left-1/2 top-1/2 h-20 w-20 md:h-28 md:w-28 -translate-x-1/2 -translate-y-1/2">
          <span className="absolute left-1/2 top-0 h-4 w-px -translate-x-1/2 bg-white/20"></span>
          <span className="absolute bottom-0 left-1/2 h-4 w-px -translate-x-1/2 bg-white/20"></span>
          <span className="absolute left-0 top-1/2 h-px w-4 -translate-y-1/2 bg-white/20"></span>
          <span className="absolute right-0 top-1/2 h-px w-4 -translate-y-1/2 bg-white/20"></span>
          <span className="absolute left-1/2 top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 border border-emerald-500/70"></span>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-6 pt-24 pb-20 md:pt-32 md:pb-28 w-full relative z-10">
        <div className="grid lg:grid-cols-2 gap-16 lg:gap-12 items-center">
          {/* Left — Copy */}
          <div>
            {/* Eyebrow */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, ease }}
            >
              <div className="inline-flex items-center gap-2 px-3.5 py-1.5 bg-white/[0.03] border border-white/[0.08] text-emerald-400 font-mono text-[10px] uppercase tracking-[0.2em] mb-8">
                <span className="w-1.5 h-1.5 bg-emerald-400 animate-pulse" />
                AI-powered agriculture
              </div>
            </motion.div>

            <motion.h1
              initial={{ opacity: 0, y: 30 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, ease, delay: 0.1 }}
              className="text-5xl sm:text-6xl lg:text-7xl font-bold tracking-[-0.04em] text-white leading-[1.05] mb-6"
            >
              Intelligence for
              <br />
              the Future of
              <br />
              <span className="text-emerald-400">Agriculture.</span>
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.7, ease, delay: 0.25 }}
              className="text-lg text-[#999] leading-relaxed max-w-[48ch] mb-10"
            >
              Farm AI combines artificial intelligence, IoT sensors, agricultural knowledge and real-time data to help farmers make smarter decisions.
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, ease, delay: 0.4 }}
              className="flex flex-wrap gap-4"
            >
              <Link
                to="/login"
                className="clip-corner group inline-flex items-center gap-2.5 bg-emerald-500 hover:bg-emerald-400 text-[#080808] text-sm font-bold px-7 py-3.5 transition-all duration-300 active:scale-[0.97] shadow-[0_0_30px_rgba(16,185,129,0.2)] hover:shadow-[0_0_40px_rgba(16,185,129,0.4)] uppercase tracking-widest"
              >
                Explore Farm AI
                <ArrowRight size={16} />
              </Link>
              <Link
                to="/app/dashboard"
                className="clip-corner inline-flex items-center gap-2 bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.1] text-white text-sm font-bold px-7 py-3.5 transition-all duration-300 active:scale-[0.97] uppercase tracking-widest"
              >
                View Platform
              </Link>
            </motion.div>
          </div>

          {/* Right — Product Visualization */}
          <motion.div
            initial={{ opacity: 0, x: 40 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 1, ease, delay: 0.3 }}
            className="hidden lg:block relative"
          >
            <div className="relative p-1.5 rounded-[1.5rem] bg-white/[0.04] border border-white/[0.06]">
              <div className="rounded-[calc(1.5rem-6px)] bg-[#111] border border-white/[0.04] p-6 shadow-[inset_0_1px_1px_rgba(255,255,255,0.06)]">
                {/* Mock Dashboard Header */}
                <div className="flex items-center justify-between mb-6">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-emerald-500/20 flex items-center justify-center">
                      <Activity size={14} className="text-emerald-400" />
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-white/80">Farm Dashboard</div>
                      <div className="text-[10px] text-white/40">Real-time monitoring</div>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                    <span className="text-[10px] text-emerald-400 font-medium">Live</span>
                  </div>
                </div>

                {/* Mock Sensor Grid */}
                <div className="grid grid-cols-3 gap-3 mb-5">
                  {[
                    { label: 'Temperature', value: '24.5°C', icon: Thermometer, color: 'text-rose-400' },
                    { label: 'Humidity', value: '67.2%', icon: Droplets, color: 'text-blue-400' },
                    { label: 'Light', value: '12,500 lx', icon: Sun, color: 'text-amber-400' },
                  ].map((s) => (
                    <div key={s.label} className="bg-white/[0.03] border border-white/[0.05] rounded-xl p-3">
                      <s.icon size={14} className={cn(s.color, 'mb-2')} />
                      <div className="text-sm font-bold text-white/90">{s.value}</div>
                      <div className="text-[10px] text-white/40 mt-0.5">{s.label}</div>
                    </div>
                  ))}
                </div>

                {/* Mock Chart Area */}
                <div className="bg-white/[0.02] border border-white/[0.04] rounded-xl p-4 mb-5">
                  <div className="text-[10px] text-white/40 mb-3 font-medium">Environment Trend</div>
                  <svg viewBox="0 0 300 60" className="w-full h-auto" aria-hidden="true">
                    <defs>
                      <linearGradient id="heroGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#10B981" stopOpacity="0.3" />
                        <stop offset="100%" stopColor="#10B981" stopOpacity="0" />
                      </linearGradient>
                    </defs>
                    <path d="M0 45 Q30 40 60 35 T120 25 T180 30 T240 20 T300 15 V60 H0Z" fill="url(#heroGrad)" />
                    <path d="M0 45 Q30 40 60 35 T120 25 T180 30 T240 20 T300 15" fill="none" stroke="#10B981" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                </div>

                {/* Mock AI Insight */}
                <div className="flex items-start gap-3 bg-emerald-500/[0.08] border border-emerald-500/20 rounded-xl p-3.5">
                  <div className="w-7 h-7 rounded-lg bg-emerald-500/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <BrainCircuit size={13} className="text-emerald-400" />
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold text-emerald-400 mb-0.5">AI Recommendation</div>
                    <div className="text-[11px] text-white/50 leading-relaxed">
                      Conditions optimal for pineapple growth. Schedule nutrient irrigation at 14:00.
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 3 — TRUST METRICS
   ================================================================ */
function TrustMetrics() {
  const metrics = [
    { icon: BrainCircuit, label: 'AI-powered insights', desc: 'Intelligent agricultural analysis' },
    { icon: Satellite, label: 'Real-time IoT data', desc: 'Continuous sensor monitoring' },
    { icon: Database, label: 'Agricultural knowledge', desc: 'RAG-based expert system' },
    { icon: ShieldAlert, label: 'Smart decision support', desc: 'Data-driven recommendations' },
  ];

  return (
    <section className="py-16 bg-[#fafaf9] dark:bg-[#0a0a0a] border-y border-black/[0.04] dark:border-white/[0.04]">
      <div className="max-w-7xl mx-auto px-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-8 md:gap-12">
          {metrics.map((m, i) => (
            <Reveal key={m.label} delay={i * 0.08}>
              <div className="flex flex-col items-start gap-3">
                <div className="clip-corner-sm w-10 h-10 bg-emerald-500/10 dark:bg-emerald-500/[0.08] flex items-center justify-center">
                  <m.icon size={18} className="text-emerald-600 dark:text-emerald-400" />
                </div>
                <div>
                  <div className="text-sm font-semibold text-[#1a1a1a] dark:text-white">{m.label}</div>
                  <div className="text-xs text-[#888] dark:text-[#666] mt-0.5">{m.desc}</div>
                </div>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 4 — PROBLEM → SOLUTION
   ================================================================ */
function ProblemSolution() {
  const problems = [
    { text: 'Fragmented agricultural information across multiple sources', icon: Database },
    { text: 'Manual and time-consuming environmental monitoring', icon: Thermometer },
    { text: 'Reactive decision-making without predictive insights', icon: BarChart3 },
    { text: 'Lack of contextual, crop-specific knowledge', icon: HelpCircle },
    { text: 'Delayed response to emerging crop problems', icon: ShieldAlert },
  ];

  return (
    <section className="py-16 md:py-24 bg-white dark:bg-[#080808]" id="platform">
      <div className="max-w-7xl mx-auto px-6">
        {/* Problem — Grid layout */}
        <div className="grid lg:grid-cols-2 gap-12 lg:gap-16 items-center mb-20 md:mb-24">
          {/* Left copy */}
          <div>
            <Reveal>
              <div className="inline-block px-3 py-1.5 bg-[#f5f5f5] dark:bg-white/[0.03] border border-black/[0.04] dark:border-white/[0.08] font-mono text-[10px] uppercase tracking-[0.2em] text-[#888] dark:text-[#888] mb-6">
                The challenge
              </div>
            </Reveal>
            <Reveal delay={0.08}>
              <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mb-8">
                Agriculture is becoming
                <br />
                data-driven.
              </h2>
            </Reveal>
            <motion.ul
              variants={staggerContainer}
              initial="hidden"
              whileInView="visible"
              viewport={{ once: true, margin: '-40px' }}
              className="space-y-4"
            >
              {problems.map((p) => (
                <motion.li key={p.text} variants={fadeUp} className="flex items-start gap-3">
                  <span className="w-1.5 h-1.5 rounded-full bg-red-400/60 dark:bg-red-400/50 mt-2.5 flex-shrink-0" />
                  <span className="text-base text-[#666] dark:text-[#888] leading-relaxed">{p.text}</span>
                </motion.li>
              ))}
            </motion.ul>
          </div>

          {/* Right — Fragmented data visual */}
          <Reveal delay={0.15}>
            <div className="grid grid-cols-2 gap-3">
              {problems.map((p, i) => (
                <div
                  key={i}
                  className={cn(
                    'clip-corner-sm p-4 border border-red-200/40 dark:border-red-500/10 bg-red-50/50 dark:bg-red-500/[0.03]',
                    i === 4 ? 'col-span-2' : ''
                  )}
                >
                  <div className="flex items-center gap-2.5 mb-2">
                    <div className="w-7 h-7 rounded-lg bg-red-100 dark:bg-red-500/10 flex items-center justify-center">
                      <p.icon size={13} className="text-red-400 dark:text-red-400/70" />
                    </div>
                    <div className="h-px flex-1 bg-red-200/50 dark:bg-red-500/10" />
                    <X size={12} className="text-red-300 dark:text-red-500/30" />
                  </div>
                  <div className="text-xs text-red-600/60 dark:text-red-400/40 font-medium leading-relaxed">{p.text}</div>
                </div>
              ))}
            </div>
          </Reveal>
        </div>

        {/* Solution — Grid layout */}
        <div className="grid lg:grid-cols-2 gap-12 lg:gap-16 items-center">
          {/* Left copy */}
          <div>
            <Reveal>
              <div className="inline-block px-3 py-1.5 bg-emerald-50 dark:bg-emerald-500/[0.06] border border-emerald-200/60 dark:border-emerald-500/20 font-mono text-[10px] uppercase tracking-[0.2em] text-emerald-600 dark:text-emerald-400 mb-6">
                The solution
              </div>
            </Reveal>
            <Reveal delay={0.08}>
              <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mb-6">
                One intelligent platform.
              </h2>
            </Reveal>
            <Reveal delay={0.16}>
              <p className="text-lg text-[#666] dark:text-[#888] leading-relaxed mb-8 max-w-[54ch]">
                Farm AI unifies artificial intelligence, IoT sensor data, weather intelligence, and agricultural knowledge into a single decision-support platform designed for modern farming.
              </p>
            </Reveal>
            <Reveal delay={0.24}>
              <div className="flex flex-wrap gap-3">
                {['AI', 'IoT', 'Weather', 'Agricultural Knowledge'].map((tag) => (
                  <span key={tag} className="px-4 py-2 rounded-full bg-[#f5f5f5] dark:bg-white/[0.04] border border-black/[0.04] dark:border-white/[0.06] text-sm font-medium text-[#555] dark:text-[#aaa]">
                    {tag}
                  </span>
                ))}
              </div>
            </Reveal>
          </div>

          {/* Right — Unified platform visual */}
          <Reveal delay={0.15}>
            <div className="p-1.5 clip-corner bg-emerald-50/50 dark:bg-emerald-500/[0.03] border border-emerald-200/40 dark:border-emerald-500/10">
              <div className="clip-corner-sm bg-white dark:bg-[#111] p-5 border border-transparent dark:border-white/[0.03]">
                {/* Center hub */}
                <div className="flex items-center justify-center gap-3 mb-5 py-3 px-4 clip-corner-sm bg-emerald-50 dark:bg-emerald-500/[0.06] border border-emerald-200/60 dark:border-emerald-500/15">
                  <div className="w-8 h-8 clip-corner-sm bg-emerald-500/20 flex items-center justify-center">
                    <BrainCircuit size={16} className="text-emerald-600 dark:text-emerald-400" />
                  </div>
                  <span className="text-sm font-semibold text-emerald-700 dark:text-emerald-400">Farm AI Platform</span>
                </div>

                {/* Connected modules */}
                <div className="grid grid-cols-2 gap-3">
                  {[
                    { icon: BrainCircuit, label: 'AI Agent', desc: 'Natural language Q&A' },
                    { icon: Cpu, label: 'IoT Sensors', desc: 'Real-time telemetry' },
                    { icon: Cloud, label: 'Weather', desc: 'Forecast & conditions' },
                    { icon: Database, label: 'Knowledge', desc: 'RAG documents' },
                  ].map((mod) => (
                    <div key={mod.label} className="p-3 clip-corner-sm bg-[#fafaf9] dark:bg-white/[0.02] border border-black/[0.04] dark:border-white/[0.04]">
                      <div className="flex items-center gap-2 mb-1.5">
                        <div className="w-6 h-6 clip-corner-sm bg-emerald-500/10 dark:bg-emerald-500/[0.08] flex items-center justify-center">
                          <mod.icon size={12} className="text-emerald-600 dark:text-emerald-400" />
                        </div>
                        <span className="text-xs font-semibold text-[#1a1a1a] dark:text-white">{mod.label}</span>
                      </div>
                      <div className="text-[11px] text-[#888] dark:text-[#666]">{mod.desc}</div>
                    </div>
                  ))}
                </div>

                {/* Output */}
                <div className="mt-4 flex items-center gap-3 py-2.5 px-4 clip-corner-sm bg-[#fafaf9] dark:bg-white/[0.02] border border-black/[0.04] dark:border-white/[0.04]">
                  <Zap size={14} className="text-amber-500" />
                  <span className="text-xs font-medium text-[#555] dark:text-[#aaa]">Actionable insights, alerts, and recommendations</span>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 5 — CORE PLATFORM FEATURES
   ================================================================ */
function CorePlatform() {
  const features = [
    { icon: BrainCircuit, title: 'AI Agricultural Agent', desc: 'Specialized AI assistant trained on agricultural knowledge. Answers crop questions, analyzes conditions, and provides evidence-based recommendations.', span: 'md:col-span-2' },
    { icon: Thermometer, title: 'Real-time IoT Monitoring', desc: 'Track temperature, humidity, soil moisture, light intensity, pH, and EC through connected IoT sensors in real time.' },
    { icon: Cloud, title: 'Weather Intelligence', desc: 'Current conditions, forecasts, and weather-aware farming recommendations integrated directly into decision workflows.' },
    { icon: Database, title: 'Agricultural Knowledge Base', desc: 'RAG-based system with curated agricultural documents, research papers, and farming best practices for contextual answers.' },
    { icon: ShieldAlert, title: 'Smart Alerts', desc: 'Automated detection of abnormal conditions — temperature spikes, humidity drops, soil stress — with instant notifications.' },
    { icon: BarChart3, title: 'Decision Support', desc: 'Transform raw sensor data and environmental conditions into actionable agricultural insights and irrigation schedules.', span: 'md:col-span-2' },
  ];

  return (
    <section className="py-16 md:py-24 bg-[#fafaf9] dark:bg-[#0a0a0a]">
      <div className="max-w-7xl mx-auto px-6">
        <div className="text-center mb-16 md:mb-20">
          <Reveal>
            <div className="inline-block px-3 py-1.5 bg-white dark:bg-white/[0.05] border border-black/[0.04] dark:border-white/[0.06] font-mono text-[10px] uppercase tracking-[0.2em] text-[#888] dark:text-[#888] mb-6">
              Platform
            </div>
          </Reveal>
          <Reveal delay={0.08}>
            <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mb-4 mx-auto max-w-2xl">
              Everything your farm needs, in one intelligent platform.
            </h2>
          </Reveal>
        </div>

        <motion.div
          variants={staggerContainer}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: '-40px' }}
          className="grid md:grid-cols-4 gap-4"
        >
          {features.map((f) => (
            <motion.div
              key={f.title}
              variants={fadeUp}
              className={cn(
                'group p-1.5 clip-corner bg-white dark:bg-white/[0.02] border border-black/[0.04] dark:border-white/[0.05] transition-all duration-500 hover:-translate-y-1',
                f.span || ''
              )}
            >
              <div className="clip-corner-sm bg-white dark:bg-[#111] p-6 h-full border border-transparent dark:border-white/[0.03] shadow-[inset_0_1px_0_rgba(255,255,255,0.8)] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
                <div className="w-10 h-10 clip-corner-sm bg-emerald-500/10 dark:bg-emerald-500/[0.08] flex items-center justify-center mb-5">
                  <f.icon size={18} className="text-emerald-600 dark:text-emerald-400" />
                </div>
                <h3 className="text-base font-semibold text-[#1a1a1a] dark:text-white mb-2">{f.title}</h3>
                <p className="text-sm text-[#777] dark:text-[#777] leading-relaxed">{f.desc}</p>
              </div>
            </motion.div>
          ))}
        </motion.div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 6 — AI AGENT SHOWCASE
   ================================================================ */
function AIShowcase() {
  return (
    <section className="py-16 md:py-24 bg-white dark:bg-[#080808]" id="ai-agent">
      <div className="max-w-7xl mx-auto px-6">
        <div className="grid lg:grid-cols-2 gap-16 items-center">
          {/* Left copy */}
          <div>
            <Reveal>
              <div className="inline-block px-3 py-1.5 bg-emerald-50 dark:bg-emerald-500/[0.06] border border-emerald-200/60 dark:border-emerald-500/20 font-mono text-[10px] uppercase tracking-[0.2em] text-emerald-600 dark:text-emerald-400 mb-6">
                AI Agent
              </div>
            </Reveal>
            <Reveal delay={0.08}>
              <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mb-6">
                Your farm has an
                <br />
                AI expert.
              </h2>
            </Reveal>
            <Reveal delay={0.16}>
              <p className="text-lg text-[#666] dark:text-[#888] leading-relaxed mb-8 max-w-[48ch]">
                Ask questions in natural language. The AI agent retrieves relevant agricultural knowledge, checks real-time sensor data, and provides evidence-based answers with source citations.
              </p>
            </Reveal>
            <Reveal delay={0.24}>
              <div className="flex flex-col gap-3">
                {['Multi-step reasoning with tool calling', 'RAG-based knowledge retrieval', 'Real-time sensor data integration', 'Evidence-grounded answers with citations'].map((item) => (
                  <div key={item} className="flex items-center gap-3">
                    <div className="w-5 h-5 rounded-full bg-emerald-500/10 dark:bg-emerald-500/[0.08] flex items-center justify-center flex-shrink-0">
                      <ChevronRight size={11} className="text-emerald-600 dark:text-emerald-400" />
                    </div>
                    <span className="text-sm text-[#555] dark:text-[#aaa]">{item}</span>
                  </div>
                ))}
              </div>
            </Reveal>
          </div>

          {/* Right — Chat Mockup */}
          <Reveal delay={0.12}>
            <div className="p-1.5 clip-corner bg-[#f5f5f5] dark:bg-white/[0.03] border border-black/[0.04] dark:border-white/[0.05]">
              <div className="clip-corner-sm bg-white dark:bg-[#111] border border-transparent dark:border-white/[0.03] overflow-hidden shadow-[inset_0_1px_0_rgba(255,255,255,0.8)] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
                {/* Chat Header */}
                <div className="flex items-center gap-3 px-5 py-3.5 border-b border-black/[0.04] dark:border-white/[0.05]">
                  <div className="w-7 h-7 rounded-lg bg-emerald-500/15 flex items-center justify-center">
                    <BrainCircuit size={13} className="text-emerald-500" />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-[#1a1a1a] dark:text-white">Farm AI Agent</div>
                    <div className="text-[10px] text-[#999]">Agricultural Intelligence</div>
                  </div>
                  <div className="ml-auto flex items-center gap-1.5">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-medium">Online</span>
                  </div>
                </div>

                {/* Chat Messages */}
                <div className="p-5 space-y-4">
                  {/* User message */}
                  <div className="flex justify-end">
                    <div className="max-w-[85%] bg-emerald-500 text-white text-sm px-4 py-2.5 rounded-2xl rounded-br-md leading-relaxed">
                      Lá dứa có dấu hiệu vàng ở mép, độ ẩm đất đang cao. Tôi nên kiểm tra gì?
                    </div>
                  </div>

                  {/* AI response */}
                  <div className="flex items-start gap-2.5">
                    <div className="w-6 h-6 clip-corner-sm bg-emerald-500/10 flex items-center justify-center flex-shrink-0 mt-0.5">
                      <Leaf size={11} className="text-emerald-500" />
                    </div>
                    <div className="max-w-[85%]">
                      <div className="bg-[#f8f8f8] dark:bg-white/[0.04] text-sm px-4 py-3 clip-corner-sm text-[#333] dark:text-[#ccc] leading-relaxed">
                        Dựa trên điều kiện hiện tại (độ ẩm đất cao, lá vàng mép), bạn nên kiểm tra:
                        <br /><br />
                        <strong className="text-[#1a1a1a] dark:text-white">1. Hệ thống thoát nước</strong> — Độ ẩm đất cao kéo dài có thể gây thối rễ.
                        <br />
                        <strong className="text-[#1a1a1a] dark:text-white">2. Mức pH đất</strong> — Kiểm tra pH (dứa cần 4.5–5.5).
                      </div>
                      {/* Source tag */}
                      <div className="flex items-center gap-2 mt-2 ml-1">
                        <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-500/[0.06] text-emerald-600 dark:text-emerald-400 font-medium border border-emerald-200/60 dark:border-emerald-500/20">
                          RAG Source: Pineapple MD2 Guide
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 7 — IoT / SMART FARM VISUALIZATION
   ================================================================ */
function SmartFarm() {
  const flow = [
    { icon: Sprout, label: 'Farm', desc: 'Crop fields and growing environments' },
    { icon: Cpu, label: 'IoT Sensors', desc: 'Temperature, humidity, soil, light' },
    { icon: Activity, label: 'Data Pipeline', desc: 'Real-time collection and processing' },
    { icon: BrainCircuit, label: 'Farm AI', desc: 'Analysis, RAG, and reasoning' },
    { icon: Eye, label: 'Insights', desc: 'Alerts, trends, and recommendations' },
    { icon: Zap, label: 'Decision', desc: 'Actionable farming operations' },
  ];

  return (
    <section className="py-16 md:py-24 bg-[#fafaf9] dark:bg-[#0a0a0a]" id="smart-farm">
      <div className="max-w-7xl mx-auto px-6">
        <div className="text-center mb-16 md:mb-20">
          <Reveal>
            <div className="inline-block px-3 py-1.5 bg-white dark:bg-white/[0.05] border border-black/[0.04] dark:border-white/[0.06] font-mono text-[10px] uppercase tracking-[0.2em] text-[#888] dark:text-[#888] mb-6">
              Smart Farm
            </div>
          </Reveal>
          <Reveal delay={0.08}>
            <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mx-auto max-w-2xl">
              From sensor to decision, in seconds.
            </h2>
          </Reveal>
        </div>

        {/* Flow Diagram */}
        <div className="max-w-4xl mx-auto">
          <motion.div
            variants={staggerContainer}
            initial="hidden"
            whileInView="visible"
            viewport={{ once: true, margin: '-40px' }}
            className="grid sm:grid-cols-2 gap-4 md:gap-6"
          >
            {flow.map((step, i) => (
              <motion.div key={step.label} variants={fadeUp}>
                <div className="flex items-start gap-4 md:gap-5 p-5 md:p-6 clip-corner bg-white dark:bg-white/[0.02] border border-black/[0.04] dark:border-white/[0.04] h-full group hover:border-black/[0.08] dark:hover:border-white/[0.08] transition-colors">
                  <div className={cn(
                    'w-10 h-10 md:w-12 md:h-12 clip-corner-sm flex items-center justify-center flex-shrink-0 border transition-colors',
                    i === 3
                      ? 'bg-emerald-500/10 border-emerald-500/20 dark:bg-emerald-500/[0.08] dark:border-emerald-500/20'
                      : 'bg-[#fafaf9] dark:bg-white/[0.03] border-black/[0.04] dark:border-white/[0.05] group-hover:bg-black/[0.02] dark:group-hover:bg-white/[0.05]'
                  )}>
                    <step.icon size={18} className={i === 3 ? 'text-emerald-600 dark:text-emerald-400' : 'text-[#888] dark:text-[#666]'} />
                  </div>
                  <div className="flex-1 pt-0.5">
                    <div className="flex items-center justify-between mb-1.5">
                      <div className={cn(
                        'text-sm font-bold',
                        i === 3 ? 'text-emerald-600 dark:text-emerald-400' : 'text-[#1a1a1a] dark:text-white'
                      )}>
                        {step.label}
                      </div>
                      <div className="text-[10px] font-mono text-[#ccc] dark:text-[#555]">
                        {String(i + 1).padStart(2, '0')}
                      </div>
                    </div>
                    <div className="text-xs md:text-sm text-[#666] dark:text-[#888] leading-relaxed">{step.desc}</div>
                  </div>
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 8 — TECHNOLOGY
   ================================================================ */
function Technology() {
  const layers = [
    { 
      level: 'Data Layer', 
      items: [
        { name: 'IoT Sensors', icon: Cpu },
        { name: 'Weather API', icon: Cloud },
        { name: 'Farm Telemetry', icon: Activity }
      ], 
      color: 'border-blue-500/20 bg-blue-50 dark:bg-blue-500/[0.04]', 
      accent: 'text-blue-600 dark:text-blue-400',
      icon: Database
    },
    { 
      level: 'Intelligence Layer', 
      items: [
        { name: 'LLM (GPT / Qwen)', icon: BrainCircuit },
        { name: 'RAG + Vector Search', icon: Database },
        { name: 'Agricultural Knowledge', icon: Leaf }
      ], 
      color: 'border-emerald-500/20 bg-emerald-50 dark:bg-emerald-500/[0.04]', 
      accent: 'text-emerald-600 dark:text-emerald-400',
      icon: BrainCircuit
    },
    { 
      level: 'Decision Layer', 
      items: [
        { name: 'Smart Alerts', icon: ShieldAlert },
        { name: 'Recommendations', icon: MessageSquare },
        { name: 'Actionable Insights', icon: Zap }
      ], 
      color: 'border-amber-500/20 bg-amber-50 dark:bg-amber-500/[0.04]', 
      accent: 'text-amber-600 dark:text-amber-400',
      icon: Zap
    },
  ];

  return (
    <section className="py-16 md:py-24 bg-white dark:bg-[#080808]" id="technology">
      <div className="max-w-7xl mx-auto px-6">
        <div className="text-center mb-16 md:mb-20">
          <Reveal>
            <div className="inline-block px-3 py-1.5 bg-[#f5f5f5] dark:bg-white/[0.05] border border-black/[0.04] dark:border-white/[0.06] font-mono text-[10px] uppercase tracking-[0.2em] text-[#888] dark:text-[#888] mb-6">
              Technology
            </div>
          </Reveal>
          <Reveal delay={0.08}>
            <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mx-auto max-w-2xl">
              Built on modern AI infrastructure.
            </h2>
          </Reveal>
        </div>

        <motion.div
          variants={staggerContainer}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: '-40px' }}
          className="max-w-3xl mx-auto space-y-4"
        >
          {layers.map((layer, i) => (
            <motion.div key={layer.level} variants={fadeUp}>
              <div className={cn('p-1.5 clip-corner border', layer.color)}>
                <div className="clip-corner-sm bg-white dark:bg-[#111] p-6 lg:p-8 border border-transparent dark:border-white/[0.03] flex flex-col items-center text-center">
                  <div className={cn('flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] font-bold mb-6', layer.accent)}>
                    <layer.icon size={14} strokeWidth={2.5} />
                    {layer.level}
                  </div>
                  <div className="flex flex-wrap justify-center gap-3">
                    {layer.items.map((item) => (
                      <div key={item.name} className="flex items-center gap-2 px-4 py-2.5 clip-corner-sm bg-[#f8f8f8] dark:bg-white/[0.04] border border-black/[0.03] dark:border-white/[0.05] text-sm font-medium text-[#444] dark:text-[#ccc]">
                        <item.icon size={16} className={cn('opacity-80', layer.accent)} />
                        {item.name}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
              {i < layers.length - 1 && (
                <div className="flex justify-center py-2">
                  <div className="w-px h-6 bg-black/[0.06] dark:bg-white/[0.06]" />
                </div>
              )}
            </motion.div>
          ))}
        </motion.div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 9 — USE CASES
   ================================================================ */
function UseCases() {
  const cases = [
    { icon: Sprout, title: 'Crop monitoring', desc: 'Track growing conditions and crop health indicators in real time.' },
    { icon: Eye, title: 'Disease and problem analysis', desc: 'AI-assisted diagnosis of crop symptoms with knowledge-backed recommendations.' },
    { icon: Thermometer, title: 'Environmental monitoring', desc: 'Continuous IoT tracking of temperature, humidity, soil, and atmospheric data.' },
    { icon: Cloud, title: 'Weather-aware decisions', desc: 'Combine weather forecasts with farm data for timing-sensitive operations.' },
    { icon: HelpCircle, title: 'Agricultural Q&A', desc: 'Natural language queries answered by the AI agent using curated knowledge.' },
    { icon: BarChart3, title: 'Farm decision support', desc: 'Data-driven insights for irrigation, fertilization, and crop management.' },
  ];

  return (
    <section className="py-16 md:py-24 bg-[#fafaf9] dark:bg-[#0a0a0a]" id="use-cases">
      <div className="max-w-7xl mx-auto px-6">
        <div className="text-center mb-16 md:mb-20">
          <Reveal>
            <div className="inline-block px-3 py-1.5 bg-white dark:bg-white/[0.05] border border-black/[0.04] dark:border-white/[0.06] font-mono text-[10px] uppercase tracking-[0.2em] text-[#888] dark:text-[#888] mb-6">
              Use cases
            </div>
          </Reveal>
          <Reveal delay={0.08}>
            <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mx-auto max-w-2xl">
              Intelligence across the farm.
            </h2>
          </Reveal>
        </div>

        <motion.div
          variants={staggerContainer}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: '-40px' }}
          className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4"
        >
          {cases.map((c) => (
            <motion.div key={c.title} variants={fadeUp} className="group p-1.5 clip-corner bg-white dark:bg-white/[0.02] border border-black/[0.04] dark:border-white/[0.05] transition-all duration-500 hover:-translate-y-1">
              <div className="clip-corner-sm bg-white dark:bg-[#111] p-6 h-full border border-transparent dark:border-white/[0.03] shadow-[inset_0_1px_0_rgba(255,255,255,0.8)] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
                <div className="w-10 h-10 clip-corner-sm bg-[#f5f5f5] dark:bg-white/[0.05] border border-black/[0.04] dark:border-white/[0.06] flex items-center justify-center mb-5">
                  <c.icon size={18} className="text-[#888] dark:text-[#888]" />
                </div>
                <h3 className="text-base font-semibold text-[#1a1a1a] dark:text-white mb-2">{c.title}</h3>
                <p className="text-sm text-[#777] dark:text-[#777] leading-relaxed">{c.desc}</p>
              </div>
            </motion.div>
          ))}
        </motion.div>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 10 — PRODUCT PREVIEW
   ================================================================ */
function ProductPreview() {
  return (
    <section className="py-16 md:py-24 bg-white dark:bg-[#080808]">
      <div className="max-w-7xl mx-auto px-6">
        <div className="text-center mb-12 md:mb-16">
          <Reveal>
            <div className="inline-block px-3 py-1.5 bg-[#f5f5f5] dark:bg-white/[0.05] border border-black/[0.04] dark:border-white/[0.06] font-mono text-[10px] uppercase tracking-[0.2em] text-[#888] dark:text-[#888] mb-6">
              Product
            </div>
          </Reveal>
          <Reveal delay={0.08}>
            <h2 className="text-4xl md:text-5xl font-bold tracking-[-0.03em] text-[#1a1a1a] dark:text-white mx-auto max-w-2xl mb-4">
              See the platform in action.
            </h2>
          </Reveal>
          <Reveal delay={0.16}>
            <p className="text-base text-[#888] dark:text-[#888] max-w-lg mx-auto">
              Dashboard, AI assistant, sensor monitoring, weather integration, and alerts — all in one interface.
            </p>
          </Reveal>
        </div>

        <Reveal delay={0.2}>
          <div className="p-2 clip-corner bg-[#f0f0f0] dark:bg-white/[0.03] border border-black/[0.04] dark:border-white/[0.05]">
            <div className="clip-corner-sm bg-[#1a1a1a] overflow-hidden border border-white/[0.04] shadow-[inset_0_1px_1px_rgba(255,255,255,0.06)]">
              {/* Mock Window Chrome */}
              <div className="flex items-center gap-2 px-5 py-3 bg-[#111] border-b border-white/[0.04]">
                <div className="flex gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500/60" />
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-500/60" />
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500/60" />
                </div>
                <div className="flex-1 flex justify-center">
                  <div className="px-4 py-1 rounded-md bg-white/[0.04] border border-white/[0.06] text-[10px] text-white/40 font-mono">
                    farm-ai.app/dashboard
                  </div>
                </div>
              </div>

              {/* Mock Dashboard Content */}
              <div className="p-6 grid grid-cols-12 gap-4 min-h-[320px] md:min-h-[400px]">
                {/* Sidebar */}
                <div className="col-span-3 hidden md:flex flex-col gap-2">
                  {['Dashboard', 'AI Chat', 'Devices', 'Analytics', 'Knowledge'].map((item, i) => (
                    <div key={item} className={cn(
                      'px-3 py-2 rounded-lg text-[11px] font-medium',
                      i === 0 ? 'bg-emerald-500/15 text-emerald-400' : 'text-white/30 hover:text-white/50'
                    )}>
                      {item}
                    </div>
                  ))}
                </div>

                {/* Main content */}
                <div className="col-span-12 md:col-span-9 space-y-4">
                  {/* KPI Row */}
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    {[
                      { label: 'Temp', value: '24.5°C', c: 'text-rose-400' },
                      { label: 'Humidity', value: '67.2%', c: 'text-blue-400' },
                      { label: 'Soil', value: '52.0%', c: 'text-emerald-400' },
                      { label: 'Light', value: '12.5k lx', c: 'text-amber-400' },
                    ].map((kpi) => (
                      <div key={kpi.label} className="bg-white/[0.03] border border-white/[0.04] rounded-xl p-3">
                        <div className="text-[10px] text-white/40 mb-1">{kpi.label}</div>
                        <div className={cn('text-sm font-bold', kpi.c)}>{kpi.value}</div>
                      </div>
                    ))}
                  </div>

                  {/* Chart placeholder */}
                  <div className="bg-white/[0.02] border border-white/[0.04] rounded-xl p-4 h-36 md:h-48">
                    <div className="text-[10px] text-white/40 mb-3">Environment Trend — Last 6 hours</div>
                    <svg viewBox="0 0 500 80" className="w-full h-full" aria-hidden="true" preserveAspectRatio="none">
                      <defs>
                        <linearGradient id="prevGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#10B981" stopOpacity="0.2" />
                          <stop offset="100%" stopColor="#10B981" stopOpacity="0" />
                        </linearGradient>
                      </defs>
                      <path d="M0 60 Q50 55 100 45 T200 35 T300 40 T400 25 T500 20 V80 H0Z" fill="url(#prevGrad)" />
                      <path d="M0 60 Q50 55 100 45 T200 35 T300 40 T400 25 T500 20" fill="none" stroke="#10B981" strokeWidth="1.5" />
                      <path d="M0 50 Q50 52 100 55 T200 48 T300 50 T400 45 T500 42" fill="none" stroke="#3B82F6" strokeWidth="1.5" strokeDasharray="4 4" />
                    </svg>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 11 — FINAL CTA
   ================================================================ */
function FinalCTA() {
  return (
    <section className="relative py-20 md:py-28 bg-[#080808] overflow-hidden">
      {/* Ambient glow */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[300px] bg-emerald-500/[0.06] rounded-full blur-[100px]" />
      </div>

      <div className="max-w-7xl mx-auto px-6 text-center relative z-10">
        <Reveal>
          <h2 className="text-4xl sm:text-5xl md:text-6xl font-bold tracking-[-0.04em] text-white mb-6">
            Make agriculture smarter.
          </h2>
        </Reveal>
        <Reveal delay={0.08}>
          <p className="text-lg text-[#888] max-w-lg mx-auto mb-10 leading-relaxed">
            Turn farm data into actionable intelligence with Farm AI.
          </p>
        </Reveal>
        <Reveal delay={0.16}>
          <div className="flex flex-wrap justify-center gap-4">
            <Link
              to="/login"
              className="clip-corner group inline-flex items-center gap-2.5 bg-emerald-500 hover:bg-emerald-400 text-[#080808] font-bold px-8 py-4 transition-all duration-300 active:scale-[0.97] shadow-[0_0_40px_rgba(16,185,129,0.3)] font-mono text-[10px] uppercase tracking-widest"
            >
              Explore Farm AI
              <ArrowRight size={16} />
            </Link>
            <a
              href="#platform"
              className="clip-corner inline-flex items-center gap-2 bg-white/[0.06] hover:bg-white/[0.1] border border-white/[0.1] text-white font-bold px-8 py-4 transition-all duration-300 active:scale-[0.97] font-mono text-[10px] uppercase tracking-widest"
            >
              Learn More
            </a>
          </div>
        </Reveal>
      </div>
    </section>
  );
}

/* ================================================================
   SECTION 12 — FOOTER
   ================================================================ */
function Footer() {
  return (
    <footer className="py-16 bg-[#050505] border-t border-white/[0.04]" role="contentinfo">
      <div className="max-w-7xl mx-auto px-6">
        <div className="grid sm:grid-cols-2 md:grid-cols-4 gap-10 mb-12">
          {/* Brand */}
          <div className="sm:col-span-2 md:col-span-1">
            <div className="flex items-center gap-2.5 mb-4">
              <div className="w-7 h-7 rounded-md bg-emerald-600 flex items-center justify-center">
                <Leaf size={13} className="text-white" strokeWidth={2.5} />
              </div>
              <span className="text-base font-bold text-white tracking-tight">Farm AI</span>
            </div>
            <p className="text-sm text-[#666] leading-relaxed max-w-[28ch]">
              AI-powered smart agriculture platform for data-driven farming decisions.
            </p>
          </div>

          {/* Platform */}
          <div>
            <div className="text-xs uppercase tracking-[0.15em] font-semibold text-[#555] mb-4">Platform</div>
            <div className="space-y-2.5">
              {['Dashboard', 'AI Agent', 'IoT Monitoring', 'Knowledge Base'].map((link) => (
                <a key={link} href="#platform" className="block text-sm text-[#777] hover:text-white transition-colors duration-200">{link}</a>
              ))}
            </div>
          </div>

          {/* Technology */}
          <div>
            <div className="text-xs uppercase tracking-[0.15em] font-semibold text-[#555] mb-4">Technology</div>
            <div className="space-y-2.5">
              {['AI Infrastructure', 'RAG System', 'Sensor Integration', 'Weather API'].map((link) => (
                <a key={link} href="#technology" className="block text-sm text-[#777] hover:text-white transition-colors duration-200">{link}</a>
              ))}
            </div>
          </div>

          {/* Company */}
          <div>
            <div className="text-xs uppercase tracking-[0.15em] font-semibold text-[#555] mb-4">Company</div>
            <div className="space-y-2.5">
              {['About', 'Contact', 'Privacy Policy', 'Terms of Service'].map((link) => (
                <a key={link} href="#use-cases" className="block text-sm text-[#777] hover:text-white transition-colors duration-200">{link}</a>
              ))}
            </div>
          </div>
        </div>

        <div className="pt-8 border-t border-white/[0.04] flex flex-col sm:flex-row justify-between items-center gap-4">
          <div className="text-xs text-[#555]">
            &copy; {new Date().getFullYear()} Farm AI. All rights reserved.
          </div>
          <div className="text-xs text-[#555]">
            Built with AI, IoT, and agricultural expertise.
          </div>
        </div>
      </div>
    </footer>
  );
}

/* ================================================================
   MAIN LANDING PAGE COMPONENT
   ================================================================ */
export default function Landing() {
  useEffect(() => {
    document.documentElement.classList.add('dark');
    window.scrollTo(0, 0);
  }, []);

  return (
    <div className="min-h-screen">
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[100] focus:bg-white focus:px-4 focus:py-2 focus:rounded-md focus:text-sm focus:font-medium focus:shadow-lg">
        Skip to content
      </a>
      <Navbar />
      <main id="main-content">
        <Hero />
        <TrustMetrics />
        <ProblemSolution />
        <CorePlatform />
        <AIShowcase />
        <SmartFarm />
        <Technology />
        <UseCases />
        <ProductPreview />
        <FinalCTA />
      </main>
      <Footer />
    </div>
  );
}
