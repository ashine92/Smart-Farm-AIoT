import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { TOOL_DOCS } from '../lib/toolDocs';
import { Info, PlayCircle, Layers } from 'lucide-react';

export default function ChatToolInfoPopover({ toolId, children }) {
  const [isOpen, setIsOpen] = useState(false);
  const timeoutRef = useRef(null);
  const toolData = TOOL_DOCS[toolId];

  const handleMouseEnter = () => {
    clearTimeout(timeoutRef.current);
    setIsOpen(true);
  };

  const handleMouseLeave = () => {
    timeoutRef.current = setTimeout(() => setIsOpen(false), 200);
  };

  useEffect(() => {
    return () => clearTimeout(timeoutRef.current);
  }, []);

  return (
    <div 
      className="relative inline-block"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      {/* Target Element */}
      <div className="cursor-help inline-flex items-center gap-1 hover:text-primary transition-colors border-b border-dashed border-muted-foreground/50 hover:border-primary">
        {children}
        <Info size={12} className="opacity-50" />
      </div>

      {/* Popover */}
      <AnimatePresence>
        {isOpen && toolData && (
          <motion.div
            initial={{ opacity: 0, y: 5, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 5, scale: 0.95 }}
            transition={{ duration: 0.15 }}
            className="absolute bottom-full left-0 mb-2 w-72 z-50 glass-card bg-white dark:bg-slate-900 border border-border rounded-xl shadow-xl p-4 text-left origin-bottom-left"
          >
            <div className="flex items-center gap-2 mb-3 border-b border-border/50 pb-2">
              <span className="text-xl">{toolData.icon}</span>
              <div>
                <div className="font-bold text-sm text-foreground">{toolData.name}</div>
                <div className="text-[10px] text-muted-foreground font-mono bg-slate-100 dark:bg-slate-800 px-1 rounded">{toolId}</div>
              </div>
            </div>
            
            <div className="space-y-3 text-[11px] text-foreground">
              <div>
                <div className="flex items-center gap-1 font-semibold text-blue-500 mb-0.5">
                  <Info size={12} /> Chức năng
                </div>
                <p className="opacity-90 leading-relaxed">{toolData.description}</p>
              </div>
              
              <div>
                <div className="flex items-center gap-1 font-semibold text-green-500 mb-0.5">
                  <PlayCircle size={12} /> Khi nào AI gọi?
                </div>
                <p className="opacity-90 leading-relaxed">{toolData.usage}</p>
              </div>
            </div>
            
            {/* Arrow */}
            <div className="absolute -bottom-2 left-4 w-4 h-4 bg-white dark:bg-slate-900 border-b border-r border-border transform rotate-45"></div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
