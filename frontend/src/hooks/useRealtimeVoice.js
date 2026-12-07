import { useState, useEffect, useRef, useCallback } from 'react';

/**
 * Custom Hook for Real-Time Full-Duplex Voice Conversation (ChatGPT Voice & Gemini Live Style).
 * Implements:
 * 1. WebSocket communication with Backend Pipeline (/api/v1/voice/ws).
 * 2. Continuous Speech Recognition with Adaptive Silence VAD (<750ms end-of-utterance commit).
 * 3. Instant Barge-in Interruption (<50ms audio cut-off).
 * 4. Jitter-buffered Web Audio playback with Analyser for Pulsing Orb.
 * 5. Action Confirmation for Farm IoT controls.
 */
export function useRealtimeVoice({ farmId, voiceId = 'Minh Quân', onActionExecuted } = {}) {
  // Connection & Agent State
  const [connectionStatus, setConnectionStatus] = useState('disconnected'); // disconnected | connecting | connected | error
  const [agentState, setAgentState] = useState('IDLE'); // IDLE | LISTENING | THINKING | SPEAKING
  const [isMuted, setIsMuted] = useState(false);
  const [error, setError] = useState(null);

  // Audio Visualizer Volume Levels (0 - 100)
  const [userVolume, setUserVolume] = useState(0);
  const [assistantVolume, setAssistantVolume] = useState(0);

  // Transcripts & Actions
  const [transcripts, setTranscripts] = useState([]); // [{ id, role, text, isFinal, timestamp }]
  const [pendingAction, setPendingAction] = useState(null); // { action_id, description, voice_prompt, payload }

  // State Refs for closure stability
  const agentStateRef = useRef(agentState);
  agentStateRef.current = agentState;
  const isMutedRef = useRef(isMuted);
  isMutedRef.current = isMuted;

  // Refs for Web Audio & Hardware
  const wsRef = useRef(null);
  const micStreamRef = useRef(null);
  const micAudioCtxRef = useRef(null);
  const micAnalyserRef = useRef(null);

  const playbackAudioCtxRef = useRef(null);
  const playbackAnalyserRef = useRef(null);
  const playbackAnimFrameRef = useRef(null);
  const activeSourcesRef = useRef([]); // Track active AudioBufferSourceNodes for instant barge-in cut-off
  const nextStartTimeRef = useRef(0);
  const pcmAccumulatorRef = useRef([]);
  const pcmAccumulatedLengthRef = useRef(0);
  const headerParsedRef = useRef(false);
  const audioFormatRef = useRef({ sampleRate: 24000, numChannels: 1 });
  const leftoverByteRef = useRef(null);
  const currentSentenceIdxRef = useRef(-1);

  // Speech Recognition & Utterance Tracking Refs
  const recognitionRef = useRef(null);
  const isRecognizingRef = useRef(false);
  const accumulatedFinalTextRef = useRef('');
  const currentUtteranceRef = useRef('');
  const silenceTimerRef = useRef(null);
  const speechEndTimerRef = useRef(null);
  const isCommittedRef = useRef(false);
  const turnCompletedRef = useRef(false);

  // Keep references to dynamic callbacks to stabilize hook identity
  const onActionExecutedRef = useRef(onActionExecuted);
  onActionExecutedRef.current = onActionExecuted;
  const farmIdRef = useRef(farmId);
  farmIdRef.current = farmId;
  const voiceIdRef = useRef(voiceId);
  voiceIdRef.current = voiceId;

  const hasReceivedAudioRef = useRef(false);

  // Helper: Speak text via browser Web Speech API fallback if server neural TTS is offline
  const speakWithBrowserTTS = useCallback((text) => {
    if (!('speechSynthesis' in window) || !text) return;
    try {
      window.speechSynthesis.cancel();
      const clean = text.replace(/[*#`_~\[\]()]/g, ' ').replace(/\s+/g, ' ').trim();
      if (!clean) return;
      const utterance = new SpeechSynthesisUtterance(clean);
      utterance.lang = 'vi-VN';
      utterance.rate = 1.05;

      const voices = window.speechSynthesis.getVoices();
      const isFemale = ['Ái Hân', 'Mỹ Duyên', 'Xuân Tiên', 'Mai Anh', 'Trúc Ly'].includes(voiceIdRef.current);
      const viVoices = voices.filter(v => v.lang.startsWith('vi') || v.lang.includes('VN') || v.lang.includes('vi_VN'));
      if (viVoices.length > 0) {
        const matched = viVoices.find(v => {
          const name = v.name.toLowerCase();
          return isFemale
            ? (name.includes('female') || name.includes('nữ') || name.includes('hoaimy') || name.includes('linh') || name.includes('an'))
            : (name.includes('male') || name.includes('nam') || name.includes('namminh'));
        });
        utterance.voice = matched || viVoices[0];
      }

      utterance.onstart = () => {
        setAgentState('SPEAKING');
      };
      utterance.onend = () => {
        setAgentState('LISTENING');
      };
      utterance.onerror = () => {
        setAgentState('LISTENING');
      };
      window.speechSynthesis.speak(utterance);
    } catch (e) {
      console.warn('[RealtimeVoice] Browser TTS fallback failed:', e);
      setAgentState('LISTENING');
    }
  }, []);

  // Helper: Get Auth Token
  const getAuthToken = () => {
    return localStorage.getItem('accessToken') || '';
  };

  // Instant Playback Stop (Barge-in / Interrupt)
  const stopPlayback = useCallback(() => {
    // 0. Cancel any browser speech synthesis
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    hasReceivedAudioRef.current = false;

    // 1. Stop and disconnect all queued Web Audio nodes
    activeSourcesRef.current.forEach((src) => {
      try {
        src.stop(0);
        src.disconnect();
      } catch (e) {
        // Node might have already ended
      }
    });
    activeSourcesRef.current = [];

    // 2. Reset scheduling clock and buffers
    if (playbackAudioCtxRef.current) {
      nextStartTimeRef.current = playbackAudioCtxRef.current.currentTime;
    }
    pcmAccumulatorRef.current = [];
    pcmAccumulatedLengthRef.current = 0;
    headerParsedRef.current = false;
    leftoverByteRef.current = null;
    setAssistantVolume(0);
  }, []);

  // Send JSON over WebSocket
  const sendWsMessage = useCallback((data) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data));
    }
  }, []);

  // Flush PCM Chunk to Web Audio Context
  const flushPcmChunk = useCallback((forceAll = false) => {
    const audioCtx = playbackAudioCtxRef.current;
    if (!audioCtx) return;

    const { sampleRate, numChannels } = audioFormatRef.current;
    const minBytesForChunk = Math.floor(sampleRate * numChannels * 2 * 0.12); // ~120ms chunk
    const initialJitterMinBytes = Math.floor(sampleRate * numChannels * 2 * 0.06); // ~60ms fast-start

    const hasStarted = activeSourcesRef.current.length > 0;
    if (!hasStarted && !forceAll && pcmAccumulatedLengthRef.current < initialJitterMinBytes) {
      return;
    }
    if (!forceAll && pcmAccumulatedLengthRef.current < minBytesForChunk) {
      return;
    }
    if (pcmAccumulatedLengthRef.current === 0) return;

    // Merge accumulated bytes
    const mergedBytes = new Uint8Array(pcmAccumulatedLengthRef.current);
    let offset = 0;
    for (const chunk of pcmAccumulatorRef.current) {
      mergedBytes.set(chunk, offset);
      offset += chunk.length;
    }
    pcmAccumulatorRef.current = [];
    pcmAccumulatedLengthRef.current = 0;

    let working = mergedBytes;
    if (leftoverByteRef.current !== null) {
      const withLeftover = new Uint8Array(working.length + 1);
      withLeftover[0] = leftoverByteRef.current;
      withLeftover.set(working, 1);
      working = withLeftover;
      leftoverByteRef.current = null;
    }

    if (working.length % 2 !== 0) {
      leftoverByteRef.current = working[working.length - 1];
      working = working.subarray(0, working.length - 1);
    }

    if (working.length === 0) return;

    // Convert PCM16 to Float32
    const int16 = new Int16Array(working.buffer, working.byteOffset, working.length / 2);
    const audioBuffer = audioCtx.createBuffer(numChannels, int16.length, sampleRate);
    const channelData = audioBuffer.getChannelData(0);
    for (let i = 0; i < int16.length; i++) {
      channelData[i] = int16[i] / 32768.0;
    }

    // Schedule node seamlessly
    const sourceNode = audioCtx.createBufferSource();
    sourceNode.buffer = audioBuffer;

    if (playbackAnalyserRef.current) {
      sourceNode.connect(playbackAnalyserRef.current);
      playbackAnalyserRef.current.connect(audioCtx.destination);
    } else {
      sourceNode.connect(audioCtx.destination);
    }

    const scheduledTime = Math.max(audioCtx.currentTime, nextStartTimeRef.current);
    sourceNode.start(scheduledTime);
    nextStartTimeRef.current = scheduledTime + audioBuffer.duration;

    activeSourcesRef.current.push(sourceNode);

    sourceNode.onended = () => {
      activeSourcesRef.current = activeSourcesRef.current.filter((s) => s !== sourceNode);
      if (activeSourcesRef.current.length === 0) {
        setAssistantVolume(0);
        // If turn has finished streaming and all scheduled audio is done playing, return to LISTENING
        if (turnCompletedRef.current) {
          setAgentState('LISTENING');
        }
      }
    };
  }, []);

  // Handle incoming Base64 Audio Chunk from WebSocket
  const handleIncomingAudioChunk = useCallback(
    (b64Data, sentenceIdx) => {
      const audioCtx = playbackAudioCtxRef.current;
      if (!audioCtx) return;

      if (audioCtx.state === 'suspended') {
        audioCtx.resume();
      }

      // If new sentence started, reset header parser
      if (currentSentenceIdxRef.current !== sentenceIdx) {
        currentSentenceIdxRef.current = sentenceIdx;
        headerParsedRef.current = false;
        leftoverByteRef.current = null;
      }

      const binaryStr = atob(b64Data);
      const len = binaryStr.length;
      const bytes = new Uint8Array(len);
      for (let i = 0; i < len; i++) {
        bytes[i] = binaryStr.charCodeAt(i);
      }

      let pcmBytes = bytes;

      // Parse 44-byte WAV header on sentence start
      if (!headerParsedRef.current) {
        if (bytes.length >= 44 && bytes[0] === 0x52 && bytes[1] === 0x49 && bytes[2] === 0x46 && bytes[3] === 0x46) {
          const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length);
          const numChannels = view.getUint16(22, true) || 1;
          const sampleRate = view.getUint32(24, true) || 24000;
          audioFormatRef.current = { sampleRate, numChannels };
          headerParsedRef.current = true;
          pcmBytes = bytes.subarray(44);
        } else {
          // Raw PCM without RIFF header
          headerParsedRef.current = true;
        }
      }

      if (pcmBytes.length > 0) {
        hasReceivedAudioRef.current = true;
        pcmAccumulatorRef.current.push(pcmBytes);
        pcmAccumulatedLengthRef.current += pcmBytes.length;
        flushPcmChunk(false);
      }
    },
    [flushPcmChunk]
  );

  // Trigger Immediate Interruption / Barge-in
  const interrupt = useCallback(() => {
    stopPlayback();
    turnCompletedRef.current = false;
    sendWsMessage({ type: 'interrupt', timestamp: Date.now() });
    setAgentState('LISTENING');
  }, [stopPlayback, sendWsMessage]);

  // Action Confirmation / Rejection
  const confirmAction = useCallback(
    (actionId) => {
      sendWsMessage({
        type: 'confirm_action',
        action_id: actionId,
        confirmed: true,
      });
      setPendingAction(null);
    },
    [sendWsMessage]
  );

  const rejectAction = useCallback(
    (actionId) => {
      sendWsMessage({
        type: 'confirm_action',
        action_id: actionId,
        confirmed: false,
        reason: 'Người dùng nhấn từ chối trên giao diện',
      });
      setPendingAction(null);
    },
    [sendWsMessage]
  );

  // Commit User Utterance to Backend (VAD End-of-Speech trigger)
  const commitTurn = useCallback(
    (source = 'vad') => {
      if (silenceTimerRef.current) {
        clearTimeout(silenceTimerRef.current);
        silenceTimerRef.current = null;
      }
      if (speechEndTimerRef.current) {
        clearTimeout(speechEndTimerRef.current);
        speechEndTimerRef.current = null;
      }

      const text = currentUtteranceRef.current.trim();
      if (!text || text.length < 2 || isCommittedRef.current) {
        currentUtteranceRef.current = '';
        accumulatedFinalTextRef.current = '';
        return;
      }

      console.log(
        `%c[LiveVoice] 📤 [1/5] Đã ghi nhận & nạp câu nói vào mô hình LLM (%c${source}%c): "${text}"`,
        'color: #0284c7; font-weight: bold; font-size: 13px',
        'color: #f59e0b; font-weight: bold',
        'color: #0284c7; font-weight: bold; font-size: 13px'
      );
      isCommittedRef.current = true;
      turnCompletedRef.current = false;

      // Immediately show user prompt in UI and indicate thinking
      setAgentState('THINKING');

      // Send final transcript over WebSocket
      sendWsMessage({
        type: 'user_transcript',
        text: text,
        is_final: true,
      });

      // Clear buffer so we don't commit it again
      currentUtteranceRef.current = '';
      accumulatedFinalTextRef.current = '';
    },
    [sendWsMessage]
  );

  // Initialize Speech Recognition (VAD)
  const initSpeechRecognition = useCallback(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      console.warn('[RealtimeVoice] SpeechRecognition API not supported on this browser.');
      return;
    }

    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch (e) { }
      recognitionRef.current = null;
    }

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = 'vi-VN';
    recognition.maxAlternatives = 1;

    recognition.onstart = () => {
      isRecognizingRef.current = true;
      console.log('[RealtimeVoice] 🎙️ SpeechRecognition started');
    };

    recognition.onspeechstart = () => {
      // Ignore microphone audio while AI is speaking or thinking to prevent speaker echo from cutting off TTS
      if (
        activeSourcesRef.current.length > 0 ||
        agentStateRef.current === 'SPEAKING' ||
        agentStateRef.current === 'THINKING' ||
        ('speechSynthesis' in window && window.speechSynthesis.speaking)
      ) {
        return;
      }
      console.log('[RealtimeVoice] 🗣️ Speech audio detected');
      isCommittedRef.current = false;
      sendWsMessage({ type: 'user_speech_start' });
    };

    recognition.onresult = (event) => {
      if (isMutedRef.current) return;
      // Ignore speaker echo while AI is actively speaking or thinking
      if (
        activeSourcesRef.current.length > 0 ||
        agentStateRef.current === 'SPEAKING' ||
        agentStateRef.current === 'THINKING' ||
        ('speechSynthesis' in window && window.speechSynthesis.speaking)
      ) {
        return;
      }

      let interim = '';
      let newlyFinal = '';

      for (let i = event.resultIndex; i < event.results.length; ++i) {
        const result = event.results[i];
        if (result.isFinal) {
          newlyFinal += (newlyFinal ? ' ' : '') + result[0].transcript;
        } else {
          interim += result[0].transcript;
        }
      }

      if (newlyFinal) {
        accumulatedFinalTextRef.current = (
          accumulatedFinalTextRef.current ? `${accumulatedFinalTextRef.current} ${newlyFinal}` : newlyFinal
        ).trim();
      }

      const fullSpokenText = (
        accumulatedFinalTextRef.current ? `${accumulatedFinalTextRef.current} ${interim}` : interim
      ).trim();

      if (!fullSpokenText) return;

      console.log(`%c[LiveVoice] 🎙️ Đang nhận diện tiếng nói: "${fullSpokenText}"`, 'color: #64748b; font-style: italic');
      currentUtteranceRef.current = fullSpokenText;
      isCommittedRef.current = false;

      // Live transcript echo to UI
      sendWsMessage({
        type: 'user_transcript',
        text: fullSpokenText,
        is_final: false,
      });

      // Clear previous timers
      if (silenceTimerRef.current) {
        clearTimeout(silenceTimerRef.current);
      }
      if (speechEndTimerRef.current) {
        clearTimeout(speechEndTimerRef.current);
      }

      // Adaptive silence debounce: 750ms of quiet commits the turn
      silenceTimerRef.current = setTimeout(() => {
        commitTurn('silence_debounce_750ms');
      }, 750);
    };

    recognition.onspeechend = () => {
      console.log('[RealtimeVoice] 🔇 Browser mic detected silence (onspeechend)');
      // If we have spoken words, wait 350ms to allow engine's last onresult, then commit
      if (speechEndTimerRef.current) {
        clearTimeout(speechEndTimerRef.current);
      }
      speechEndTimerRef.current = setTimeout(() => {
        commitTurn('onspeechend_350ms');
      }, 350);
    };

    recognition.onerror = (event) => {
      if (event.error !== 'no-speech' && event.error !== 'aborted') {
        console.warn('[RealtimeVoice] SpeechRecognition error:', event.error);
      }
    };

    recognition.onend = () => {
      isRecognizingRef.current = false;
      // If there was any pending uncommitted speech, commit it
      if (currentUtteranceRef.current && currentUtteranceRef.current.trim().length >= 2 && !isCommittedRef.current) {
        commitTurn('onend_pending');
      }

      // Auto-restart continuous recognition if connected and unmuted
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN && !isMutedRef.current) {
        setTimeout(() => {
          if (
            wsRef.current &&
            wsRef.current.readyState === WebSocket.OPEN &&
            !isMutedRef.current &&
            !isRecognizingRef.current
          ) {
            try {
              recognition.start();
            } catch (e) { }
          }
        }, 50);
      }
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
    } catch (e) {
      console.warn('[RealtimeVoice] Failed to start recognition:', e);
    }
  }, [commitTurn, interrupt, sendWsMessage]);

  // Connect WebSocket & Web Audio
  const connect = useCallback(async () => {
    if (
      wsRef.current &&
      (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    setConnectionStatus('connecting');
    setError(null);

    // 1. Initialize Web Audio Contexts
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!playbackAudioCtxRef.current) {
      const pCtx = new AudioContextClass();
      const pAnalyser = pCtx.createAnalyser();
      pAnalyser.fftSize = 64;
      pAnalyser.smoothingTimeConstant = 0.8;
      playbackAudioCtxRef.current = pCtx;
      playbackAnalyserRef.current = pAnalyser;
    }

    if (playbackAudioCtxRef.current.state === 'suspended') {
      await playbackAudioCtxRef.current.resume();
    }

    // 2. Request Microphone Stream for Visualizer & Volume tracking
    try {
      if (!micStreamRef.current) {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        micStreamRef.current = stream;

        const micCtx = new AudioContextClass();
        const micSource = micCtx.createMediaStreamSource(stream);
        const micAnalyser = micCtx.createAnalyser();
        micAnalyser.fftSize = 64;
        micSource.connect(micAnalyser);
        micAudioCtxRef.current = micCtx;
        micAnalyserRef.current = micAnalyser;
      }
    } catch (micErr) {
      console.warn('[RealtimeVoice] Microphone permission denied or unavailable:', micErr);
    }

    // 3. Start Visualizer Animation Loops
    const updateVolumes = () => {
      // Mic Volume (RMS)
      if (micAnalyserRef.current && !isMutedRef.current) {
        const dataArray = new Uint8Array(micAnalyserRef.current.frequencyBinCount);
        micAnalyserRef.current.getByteFrequencyData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i++) {
          sum += dataArray[i];
        }
        const avg = sum / dataArray.length;
        setUserVolume(Math.min(100, Math.round((avg / 128) * 100)));
      } else {
        setUserVolume(0);
      }

      // Assistant Volume
      if (playbackAnalyserRef.current && activeSourcesRef.current.length > 0) {
        const dataArray = new Uint8Array(playbackAnalyserRef.current.frequencyBinCount);
        playbackAnalyserRef.current.getByteFrequencyData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i++) {
          sum += dataArray[i];
        }
        const avg = sum / dataArray.length;
        setAssistantVolume(Math.min(100, Math.round((avg / 128) * 100)));
      } else {
        setAssistantVolume(0);
      }

      playbackAnimFrameRef.current = requestAnimationFrame(updateVolumes);
    };
    updateVolumes();

    // 4. Connect WebSocket
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    const token = getAuthToken();
    const wsUrl = `${protocol}//${host}/api/v1/voice/ws${token ? `?token=${encodeURIComponent(token)}` : ''}`;
    console.log('[RealtimeVoice] 🔌 Đang kết nối WebSocket:', wsUrl.replace(/token=[^&]+/, 'token=***'));

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnectionStatus('connected');
      // Send initial config
      ws.send(
        JSON.stringify({
          type: 'config',
          voice_id: voiceIdRef.current || 'Minh Quân',
          farm_id: farmIdRef.current || null,
        })
      );
      // Start STT VAD
      initSpeechRecognition();
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        switch (data.type) {
          case 'llm_start':
            console.log(
              `%c[LiveVoice] 🧠 [2/5] Mô hình LLM đã nhận luồng suy nghĩ và đang phân tích: "${data.text}"`,
              'color: #a855f7; font-weight: bold; font-size: 13px'
            );
            break;

          case 'state_change':
            // Do not switch UI state back to LISTENING while Web Audio or Browser TTS is still actively playing
            if (
              data.state === 'LISTENING' &&
              (activeSourcesRef.current.length > 0 || ('speechSynthesis' in window && window.speechSynthesis.speaking))
            ) {
              break;
            }
            setAgentState(data.state);
            if (data.state === 'THINKING') {
              console.log(
                '%c[LiveVoice] ⏳ Trạng thái: THINKING (Mô hình đang suy luận câu trả lời...)',
                'color: #9333ea; font-weight: bold'
              );
            } else if (data.state === 'SPEAKING') {
              console.log(
                '%c[LiveVoice] 🗣️ Trạng thái: SPEAKING (Đang phát phản hồi âm thanh...)',
                'color: #059669; font-weight: bold'
              );
            } else if (data.state === 'LISTENING') {
              console.log(
                '%c[LiveVoice] 👂 [5/5] Trạng thái: LISTENING (Đã hoàn tất, sẵn sàng lắng nghe tiếp...)',
                'color: #2563eb; font-weight: bold'
              );
            }
            break;

          case 'llm_first_token':
            console.log(
              `%c[LiveVoice] ⚡ [3/5] Mô hình LLM hoàn tất suy nghĩ ban đầu & trả về token đầu tiên (TTFT: ${data.ttft}s)! Bắt đầu chuẩn bị phát TTS...`,
              'color: #eab308; font-weight: bold; font-size: 13px'
            );
            break;

          case 'transcript': {
            const role = data.role; // 'user' | 'assistant'
            const text = data.text;
            const isFinal = data.is_final;

            if (role === 'assistant') {
              console.log(
                `%c[LiveVoice] 💬 Trả lời (câu #${data.sentence_index ?? 0}): "${text}"`,
                'color: #0d9488; font-weight: 500'
              );
            }

            setTranscripts((prev) => {
              const last = prev[prev.length - 1];
              if (last && last.role === role && !last.isFinal) {
                // Update in-place
                const updated = [...prev];
                updated[updated.length - 1] = {
                  ...last,
                  text: role === 'assistant' ? `${last.text} ${text}`.trim() : text,
                  isFinal: isFinal,
                };
                return updated;
              } else {
                // Append new message
                return [
                  ...prev,
                  {
                    id: `${Date.now()}-${Math.random()}`,
                    role,
                    text,
                    isFinal,
                    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                  },
                ];
              }
            });
            break;
          }

          case 'audio_start':
            headerParsedRef.current = false;
            leftoverByteRef.current = null;
            currentSentenceIdxRef.current = data.sentence_index ?? 0;
            if (playbackAudioCtxRef.current && playbackAudioCtxRef.current.state === 'suspended') {
              playbackAudioCtxRef.current.resume();
            }
            console.log(
              `%c[LiveVoice] 🔊 [4/5] Bắt đầu tổng hợp và phát âm thanh TTS câu #${data.sentence_index}: "${data.text}"`,
              'color: #16a34a; font-weight: bold; font-size: 13px'
            );
            break;

          case 'audio_chunk':
            if (data.chunk) {
              setAgentState('SPEAKING');
              handleIncomingAudioChunk(data.chunk, data.sentence_index ?? 0);
            }
            break;

          case 'audio_end':
            flushPcmChunk(true);
            break;

          case 'turn_complete':
            turnCompletedRef.current = true;
            console.log(
              `%c[LiveVoice] ✅ Mô hình LLM đã hoàn tất suy nghĩ & câu trả lời trọn vẹn: "${data.full_text}"`,
              'color: #059669; font-weight: bold; font-size: 13px'
            );
            if (data.full_text) {
              setTranscripts((prev) => {
                const updated = [...prev];
                const last = updated[updated.length - 1];
                if (last && last.role === 'assistant') {
                  last.text = data.full_text;
                  last.isFinal = true;
                  return updated;
                }
                return prev;
              });
            }

            // If server neural TTS did not stream any audio chunks, speak via browser Web Speech API
            if (!hasReceivedAudioRef.current && data.full_text) {
              speakWithBrowserTTS(data.full_text);
            } else if (activeSourcesRef.current.length === 0) {
              setAgentState('LISTENING');
            }
            hasReceivedAudioRef.current = false;
            break;

          case 'interrupted':
            stopPlayback();
            setAgentState('LISTENING');
            break;

          case 'chat_interaction':
            window.dispatchEvent(new CustomEvent('chat_interaction', { detail: data.interaction }));
            break;
          case 'chat_debug':
            console.debug('[Voice operation]', { error_code:data.debug?.error_code, request_id:data.debug?.request_id });
            break;
          case 'action_required':
            setPendingAction({
              action_id: data.action_id,
              description: data.description,
              voice_prompt: data.voice_prompt,
              payload: data.payload,
            });
            break;

          case 'action_executed':
            if (onActionExecutedRef.current) {
              onActionExecutedRef.current(data);
            }
            break;

          case 'error':
            setError(data.message || 'Lỗi hội thoại giọng nói');
            break;

          default:
            break;
        }
      } catch (err) {
        console.warn('[RealtimeVoice] Failed to parse ws message:', err);
      }
    };

    ws.onerror = (err) => {
      console.error('[RealtimeVoice] WebSocket error:', err);
      setConnectionStatus('error');
      setError('Không thể kết nối đến máy chủ đàm thoại giọng nói.');
    };

    ws.onclose = () => {
      setConnectionStatus('disconnected');
      setAgentState('IDLE');
    };
  }, [initSpeechRecognition, handleIncomingAudioChunk, flushPcmChunk, stopPlayback, speakWithBrowserTTS]);

  // Disconnect & Cleanup
  const disconnect = useCallback(() => {
    // 1. Cancel timers
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
    if (speechEndTimerRef.current) {
      clearTimeout(speechEndTimerRef.current);
      speechEndTimerRef.current = null;
    }

    // 2. Cancel animations
    if (playbackAnimFrameRef.current) {
      cancelAnimationFrame(playbackAnimFrameRef.current);
    }

    // 3. Stop audio playback
    stopPlayback();

    // 4. Stop recognition
    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch (e) { }
      recognitionRef.current = null;
    }

    // 5. Stop mic stream
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((track) => track.stop());
      micStreamRef.current = null;
    }

    // 6. Close WebSocket
    if (wsRef.current) {
      if (wsRef.current.readyState === WebSocket.CONNECTING) {
        wsRef.current.onerror = null;
        wsRef.current.onclose = null;
      }
      wsRef.current.close();
      wsRef.current = null;
    }

    setConnectionStatus('disconnected');
    setAgentState('IDLE');
    setUserVolume(0);
    setAssistantVolume(0);
  }, [stopPlayback]);

  // Toggle Mute
  const toggleMute = useCallback(() => {
    setIsMuted((prev) => {
      const next = !prev;
      isMutedRef.current = next;
      if (next && recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (e) { }
      } else if (!next && recognitionRef.current) {
        try {
          recognitionRef.current.start();
        } catch (e) { }
      }
      return next;
    });
  }, []);

  // Update voice on the fly
  const changeVoice = useCallback(
    (newVoiceId) => {
      voiceIdRef.current = newVoiceId;
      sendWsMessage({
        type: 'config',
        voice_id: newVoiceId,
      });
    },
    [sendWsMessage]
  );

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return {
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
  };
}
