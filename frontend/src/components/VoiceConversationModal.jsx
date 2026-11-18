import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Mic,
  MicOff,
  X,
  Volume2,
  Sparkles,
  AlertTriangle,
  Check,
  Square,
  MessageSquare,
  ChevronDown,
  Radio,
  Zap,
} from 'lucide-react';
import { useRealtimeVoice } from '../hooks/useRealtimeVoice';

const NANO_VOICES = [
  { id: 'Minh Quân', name: 'Minh Quân (Nam · Bắc · 24 kHz · Chuẩn)' },
  { id: 'Ái Hân', name: 'Ái Hân (Nữ · Nam · Tin tức · 24 kHz)' },
  { id: 'Adam', name: 'Adam (Nam · Nam · Tự nhiên · 24 kHz)' },
  { id: 'Mỹ Duyên', name: 'Mỹ Duyên (Nữ · Bắc · Đọc truyện · 24 kHz)' },
  { id: 'Đức Trí', name: 'Đức Trí (Nam · Bắc · Đọc truyện · 24 kHz)' },
  { id: 'Hữu Quân', name: 'Hữu Quân (Nam · Bắc · Tin tức · 24 kHz)' },
  { id: 'Xuân Tiên', name: 'Xuân Tiên (Nữ · Bắc · Tin tức · 24 kHz)' },
  { id: 'Mai Anh', name: 'Mai Anh (Nữ · Bắc · Tin tức · 24 kHz)' },
  { id: 'Trúc Ly', name: 'Trúc Ly (Nữ · Bắc · Tự nhiên · 24 kHz)' },
  { id: 'Anh Khôi', name: 'Anh Khôi (Nam · Bắc · Kể chuyện · 24 kHz)' },
  { id: 'Mạnh Dũng', name: 'Mạnh Dũng (Nam · Bắc · Tự nhiên · 24 kHz)' },
];

export default function VoiceConversationModal({
  isOpen,
  onClose,
  farmId,
  initialVoice = 'Minh Quân',
  onActionExecuted,
}) {
  const [selectedVoice, setSelectedVoice] = useState(initialVoice);
  const [showVoiceDropdown, setShowVoiceDropdown] = useState(false);

  const {
    connectionStatus,
    agentState,
    isMuted,
    error,
    userVolume,
    assistantVolume,
    transcripts,
    pendingAction,
    connect,
    disconnect,
    toggleMute,
    interrupt,
    confirmAction,
    rejectAction,
    changeVoice,
  } = useRealtimeVoice({
    farmId,
    voiceId: selectedVoice,
    onActionExecuted,
  });

  // Connect on modal open, disconnect on close
  useEffect(() => {
    if (isOpen) {
      connect();
    }
    return () => {
      disconnect();
    };
  }, [isOpen]);

  const handleVoiceSelect = (voiceId) => {
    setSelectedVoice(voiceId);
    changeVoice(voiceId);
    setShowVoiceDropdown(false);
  };

  // Get active volume for visualizer
  const activeVolume = agentState === 'SPEAKING' ? assistantVolume : userVolume;
  const orbScale = 1 + (activeVolume / 100) * 0.45;

  // Last user & assistant messages for subtitles
  const lastUserMsg = [...transcripts].reverse().find((t) => t.role === 'user');
  const lastAssistantMsg = [...transcripts].reverse().find((t) => t.role === 'assistant');

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-slate-950/85 backdrop-blur-2xl text-white select-none overflow-hidden">
        {/* Ambient Radial Background Glow */}
        <div className="absolute inset-0 pointer-events-none overflow-hidden">
          <div
            className={`absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] rounded-full blur-[140px] opacity-25 transition-all duration-700 ${
              agentState === 'SPEAKING'
                ? 'bg-cyan-500'
                : agentState === 'THINKING'
                ? 'bg-indigo-600'
                : agentState === 'LISTENING'
                ? 'bg-emerald-500'
                : 'bg-emerald-800'
            }`}
          />
        </div>

        {/* Modal Main Container */}
        <div className="relative z-10 w-full max-w-2xl h-[90vh] max-h-[780px] flex flex-col justify-between items-center rounded-3xl bg-slate-900/60 border border-slate-800/80 shadow-2xl p-6 sm:p-8 backdrop-blur-xl">
          {/* Top Bar */}
          <div className="w-full flex items-center justify-between">
            {/* Status Pill */}
            <div className="flex items-center space-x-2 px-3 py-1.5 rounded-full bg-slate-800/70 border border-slate-700/60 text-xs sm:text-sm">
              <span className="relative flex h-2.5 w-2.5">
                <span
                  className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${
                    agentState === 'SPEAKING'
                      ? 'bg-cyan-400'
                      : agentState === 'THINKING'
                      ? 'bg-indigo-400'
                      : agentState === 'LISTENING'
                      ? 'bg-emerald-400'
                      : 'bg-slate-400'
                  }`}
                />
                <span
                  className={`relative inline-flex rounded-full h-2.5 w-2.5 ${
                    agentState === 'SPEAKING'
                      ? 'bg-cyan-500'
                      : agentState === 'THINKING'
                      ? 'bg-indigo-500'
                      : agentState === 'LISTENING'
                      ? 'bg-emerald-500'
                      : 'bg-slate-400'
                  }`}
                />
              </span>
              <span className="font-medium text-slate-200">
                {agentState === 'SPEAKING' && 'Đang trả lời...'}
                {agentState === 'THINKING' && 'Đang suy nghĩ...'}
                {agentState === 'LISTENING' && (isMuted ? 'Mic đang tắt' : 'Đang lắng nghe bạn...')}
                {agentState === 'IDLE' && 'Sẵn sàng'}
              </span>
            </div>

            {/* Voice Selection & Close */}
            <div className="flex items-center space-x-2">
              {/* Voice Selector */}
              <div className="relative">
                <button
                  onClick={() => setShowVoiceDropdown(!showVoiceDropdown)}
                  className="flex items-center space-x-1.5 px-3 py-1.5 rounded-full bg-slate-800/70 hover:bg-slate-800 border border-slate-700/60 text-xs text-slate-300 transition-colors"
                >
                  <Radio className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="max-w-[100px] truncate">{selectedVoice}</span>
                  <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                </button>

                {showVoiceDropdown && (
                  <div className="absolute right-0 mt-2 w-64 max-h-64 overflow-y-auto rounded-2xl bg-slate-800/95 border border-slate-700 shadow-xl backdrop-blur-xl py-1 z-30">
                    <div className="px-3 py-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider border-b border-slate-700/50">
                      Giọng đọc VieNeu-TTS Nano
                    </div>
                    {NANO_VOICES.map((v) => (
                      <button
                        key={v.id}
                        onClick={() => handleVoiceSelect(v.id)}
                        className={`w-full text-left px-3 py-2 text-xs transition-colors flex items-center justify-between ${
                          selectedVoice === v.id
                            ? 'bg-emerald-500/20 text-emerald-300 font-medium'
                            : 'text-slate-300 hover:bg-slate-700/50'
                        }`}
                      >
                        <span className="truncate">{v.name}</span>
                        {selectedVoice === v.id && <Check className="w-3.5 h-3.5 text-emerald-400 shrink-0 ml-1" />}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Close Button */}
              <button
                onClick={onClose}
                className="p-2 rounded-full bg-slate-800/70 hover:bg-slate-800 border border-slate-700/60 text-slate-400 hover:text-white transition-colors"
                title="Thoát chế độ giọng nói"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Central Section: Neural Orb Visualizer */}
          <div className="flex-1 w-full flex flex-col items-center justify-center my-4 relative">
            {/* The Living Pulsing Orb */}
            <div
              onClick={() => {
                if (agentState === 'SPEAKING' || agentState === 'THINKING') {
                  interrupt();
                }
              }}
              className="relative w-48 h-48 sm:w-56 sm:h-56 flex items-center justify-center cursor-pointer group"
              title="Nhấn vào quả cầu để ngắt lời / tạm dừng"
            >
              {/* Outer Ripple Layers */}
              <motion.div
                animate={{
                  scale: [1, orbScale, 1],
                  opacity: [0.35, 0.65, 0.35],
                }}
                transition={{
                  duration: agentState === 'SPEAKING' ? 0.35 : 1.8,
                  repeat: Infinity,
                  ease: 'easeInOut',
                }}
                className={`absolute inset-0 rounded-full blur-xl ${
                  agentState === 'SPEAKING'
                    ? 'bg-cyan-500/30'
                    : agentState === 'THINKING'
                    ? 'bg-indigo-500/30'
                    : 'bg-emerald-500/25'
                }`}
              />

              {/* Middle Rotating Orbit */}
              <motion.div
                animate={{ rotate: 360 }}
                transition={{
                  duration: agentState === 'THINKING' ? 3 : 16,
                  repeat: Infinity,
                  ease: 'linear',
                }}
                className="absolute -inset-3 rounded-full border border-dashed border-emerald-500/30"
              />

              {/* Main Glowing Sphere */}
              <motion.div
                animate={{
                  scale: orbScale,
                }}
                transition={{
                  type: 'spring',
                  stiffness: 300,
                  damping: 18,
                }}
                className={`relative w-36 h-36 sm:w-44 sm:h-44 rounded-full flex items-center justify-center shadow-2xl transition-colors duration-500 ${
                  agentState === 'SPEAKING'
                    ? 'bg-gradient-to-tr from-cyan-600 via-teal-500 to-emerald-400 shadow-cyan-500/50'
                    : agentState === 'THINKING'
                    ? 'bg-gradient-to-tr from-indigo-700 via-purple-600 to-pink-500 shadow-indigo-500/50 animate-pulse'
                    : agentState === 'LISTENING'
                    ? 'bg-gradient-to-tr from-emerald-600 via-teal-500 to-cyan-400 shadow-emerald-500/40'
                    : 'bg-slate-700 shadow-slate-900'
                }`}
              >
                {/* Inner Core Pulse */}
                <div className="w-20 h-20 sm:w-24 sm:h-24 rounded-full bg-white/20 backdrop-blur-sm flex items-center justify-center shadow-inner">
                  {agentState === 'SPEAKING' ? (
                    <Volume2 className="w-8 h-8 text-white animate-bounce" />
                  ) : agentState === 'THINKING' ? (
                    <Sparkles className="w-8 h-8 text-white animate-spin" />
                  ) : (
                    <Mic className={`w-8 h-8 text-white ${isMuted ? 'opacity-40' : ''}`} />
                  )}
                </div>
              </motion.div>
            </div>

            {/* Hint below Orb */}
            <p className="mt-4 text-xs text-slate-400 text-center font-medium">
              {agentState === 'SPEAKING'
                ? 'Đang phát âm thanh · Bạn có thể nói chen ngang để ngắt lời tức thì'
                : agentState === 'THINKING'
                ? 'Đang suy nghĩ câu trả lời...'
                : isMuted
                ? 'Micro đang tắt · Bấm nút micro bên dưới để bật lại'
                : 'Hãy nói tự nhiên, không cần nhấn giữ'}
            </p>
          </div>

          {/* Action Required Alert Box (Human-in-the-Loop Voice IoT Confirmation) */}
          {pendingAction && (
            <motion.div
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              className="w-full mb-4 p-4 rounded-2xl bg-amber-950/40 border border-amber-500/40 backdrop-blur-xl shadow-lg flex flex-col sm:flex-row items-center justify-between gap-3"
            >
              <div className="flex items-start space-x-3 text-left">
                <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400 shrink-0 mt-0.5">
                  <AlertTriangle className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-amber-200">Xác nhận điều khiển thiết bị</h4>
                  <p className="text-xs text-amber-300/90 mt-0.5">{pendingAction.description}</p>
                  <p className="text-[11px] text-amber-400/70 mt-1 italic">
                    Nói <strong>"Đồng ý"</strong> hoặc <strong>"Hủy"</strong>, hoặc chọn nút bên cạnh:
                  </p>
                </div>
              </div>

              <div className="flex items-center space-x-2 shrink-0 w-full sm:w-auto">
                <button
                  onClick={() => confirmAction(pendingAction.action_id)}
                  className="flex-1 sm:flex-initial flex items-center justify-center space-x-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium shadow-md transition-colors"
                >
                  <Check className="w-4 h-4" />
                  <span>Xác nhận</span>
                </button>
                <button
                  onClick={() => rejectAction(pendingAction.action_id)}
                  className="flex-1 sm:flex-initial flex items-center justify-center space-x-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium border border-slate-700 transition-colors"
                >
                  <X className="w-4 h-4" />
                  <span>Hủy</span>
                </button>
              </div>
            </motion.div>
          )}

          {/* Subtitles / Rolling Transcript */}
          <div className="w-full min-h-[90px] max-h-36 overflow-y-auto mb-4 px-4 py-3 rounded-2xl bg-slate-800/40 border border-slate-800 text-left text-xs sm:text-sm space-y-2">
            {lastUserMsg && (
              <div className="text-slate-400">
                <span className="font-semibold text-slate-300">Bạn:</span> {lastUserMsg.text}
              </div>
            )}
            {lastAssistantMsg && (
              <div className="text-emerald-300">
                <span className="font-semibold text-emerald-400">Trợ lý:</span> {lastAssistantMsg.text}
              </div>
            )}
            {!lastUserMsg && !lastAssistantMsg && (
              <div className="text-slate-500 italic text-center py-2">
                "Chào bạn, tôi có thể giúp gì cho nông trại của bạn hôm nay?"
              </div>
            )}
          </div>

          {/* Error Banner */}
          {error && (
            <div className="w-full mb-3 px-3 py-2 rounded-xl bg-red-950/50 border border-red-500/30 text-red-300 text-xs text-center">
              {error}
            </div>
          )}

          {/* Bottom Action Controls */}
          <div className="w-full flex items-center justify-center space-x-6">
            {/* Mute Button */}
            <button
              onClick={toggleMute}
              className={`p-4 rounded-full transition-all duration-200 shadow-xl flex items-center justify-center ${
                isMuted
                  ? 'bg-rose-600/80 hover:bg-rose-600 text-white shadow-rose-600/30'
                  : 'bg-slate-800/80 hover:bg-slate-700 text-slate-200 border border-slate-700'
              }`}
              title={isMuted ? 'Bật micro' : 'Tắt micro'}
            >
              {isMuted ? <MicOff className="w-6 h-6" /> : <Mic className="w-6 h-6" />}
            </button>

            {/* Interrupt / Stop Button */}
            {(agentState === 'SPEAKING' || agentState === 'THINKING') && (
              <button
                onClick={interrupt}
                className="p-4 rounded-full bg-amber-500/20 hover:bg-amber-500/30 text-amber-400 border border-amber-500/40 shadow-xl transition-all"
                title="Dừng phản hồi (Ngắt lời)"
              >
                <Square className="w-6 h-6" />
              </button>
            )}

            {/* Switch Back to Text Chat */}
            <button
              onClick={onClose}
              className="p-4 rounded-full bg-slate-800/80 hover:bg-slate-700 text-slate-200 border border-slate-700 shadow-xl transition-all"
              title="Quay lại giao diện chat văn bản"
            >
              <MessageSquare className="w-6 h-6" />
            </button>
          </div>
        </div>
      </div>
    </AnimatePresence>
  );
}
