import os

chat_path = "frontend/src/pages/Chat.jsx"
with open(chat_path, "r", encoding="utf-8") as f:
    text = f.read().replace("\r\n", "\n")

# 1. Add Volume2, VolumeX to imports
import_target = "  PanelLeftClose, PanelLeftOpen\n} from 'lucide-react';"
import_replace = "  PanelLeftClose, PanelLeftOpen, Volume2, VolumeX\n} from 'lucide-react';"

if import_target in text:
    text = text.replace(import_target, import_replace)
    print("Added Volume icons to import")

# 2. Add TTS state & handler
state_target = "  const [actionRequired, setActionRequired] = useState(null);"
state_replace = """  const [actionRequired, setActionRequired] = useState(null);
  const [speakingMsgId, setSpeakingMsgId] = useState(null);
  const [showAssistantSettings, setShowAssistantSettings] = useState(false);
  const [memorySettings, setMemorySettings] = useState({
    chat_summary_enabled: true,
    user_profile_memory_enabled: true,
    procedural_memory_enabled: true,
  });

  const handleReadAloud = (rawText, id) => {
    if (!('speechSynthesis' in window)) {
      toast.error('Trình duyệt không hỗ trợ Web Speech API tổng hợp giọng nói (TTS)');
      return;
    }
    if (window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
      if (speakingMsgId === id) {
        setSpeakingMsgId(null);
        return;
      }
    }
    const cleanText = rawText.replace(/[#*`_\[\]()]/g, ' ').replace(/\\s+/g, ' ').trim();
    const utterance = new SpeechSynthesisUtterance(cleanText);
    utterance.lang = 'vi-VN';
    utterance.rate = 1.0;
    utterance.onend = () => setSpeakingMsgId(null);
    utterance.onerror = () => setSpeakingMsgId(null);
    setSpeakingMsgId(id);
    window.speechSynthesis.speak(utterance);
  };"""

if state_target in text:
    text = text.replace(state_target, state_replace)
    print("Added TTS states & handler")

# 3. Add Read Aloud button in message rendering
msg_target = """                          {msg.content && msg.content.trim().length > 0 && (
                            <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                              <MarkdownRenderer>{msg.content}</MarkdownRenderer>
                            </div>
                          )}"""

msg_replace = """                          {msg.content && msg.content.trim().length > 0 && (
                            <div className="space-y-2">
                              <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                                <MarkdownRenderer>{msg.content}</MarkdownRenderer>
                              </div>
                              {!isUser && (
                                <div className="flex items-center gap-2 pt-1">
                                  <button
                                    onClick={() => handleReadAloud(msg.content, msg.id || i)}
                                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-medium border border-border/50 text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
                                    title={speakingMsgId === (msg.id || i) ? "Dừng phát âm thanh" : "Đọc to phản hồi (TTS vi-VN)"}
                                  >
                                    {speakingMsgId === (msg.id || i) ? (
                                      <>
                                        <VolumeX size={12} className="text-danger animate-pulse" />
                                        <span className="text-danger font-semibold">Đang đọc (Bấm để dừng)</span>
                                      </>
                                    ) : (
                                      <>
                                        <Volume2 size={12} className="text-primary" />
                                        <span>Đọc to</span>
                                      </>
                                    )}
                                  </button>
                                </div>
                              )}
                            </div>
                          )}"""

if msg_target in text:
    text = text.replace(msg_target, msg_replace)
    print("Added Read Aloud button to message")

# 4. Add Assistant Settings button in toolbar
toolbar_target = """                    <span className="text-muted-foreground font-medium flex items-center gap-1 ml-4">
                      <Wrench size={13} className="text-blue-500" /> Công cụ AI:
                    </span>"""

toolbar_replace = """                    <button
                      onClick={() => setShowAssistantSettings(!showAssistantSettings)}
                      className="px-2.5 py-1 rounded-full border border-border/60 hover:bg-muted text-muted-foreground hover:text-foreground text-xs flex items-center gap-1.5 transition ml-2 cursor-pointer"
                      title="Cài đặt Bộ nhớ (Memory) & Chốt an toàn (Guardrails)"
                    >
                      <Sliders size={12} className="text-emerald-500" />
                      <span>Cài đặt Trợ lý</span>
                    </button>

                    <span className="text-muted-foreground font-medium flex items-center gap-1 ml-2">
                      <Wrench size={13} className="text-blue-500" /> Công cụ AI:
                    </span>"""

if toolbar_target in text:
    text = text.replace(toolbar_target, toolbar_replace)
    print("Added Assistant Settings button to toolbar")

with open(chat_path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("Updated frontend/src/pages/Chat.jsx successfully!")

