import React from 'react';
import { TOOL_DOCS } from '../lib/toolDocs';
import { motion } from 'framer-motion';
import { Info, PlayCircle, Layers } from 'lucide-react';

export default function ToolGuide() {
  const tools = Object.entries(TOOL_DOCS);

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 mt-6">
      {tools.map(([id, tool], index) => (
        <motion.div
          key={id}
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: index * 0.1 }}
          className="glass-card rounded-2xl p-6 border border-border/50 hover:border-primary/30 transition-all hover:shadow-lg bg-white dark:bg-slate-800/50"
        >
          <div className="flex items-center gap-3 mb-4">
            <div className="w-12 h-12 rounded-xl bg-primary/10 text-primary flex items-center justify-center text-2xl shadow-inner">
              {tool.icon}
            </div>
            <div>
              <h3 className="font-bold text-lg">{tool.name}</h3>
              <p className="text-xs text-muted-foreground font-mono bg-slate-100 dark:bg-slate-900 px-2 py-1 rounded inline-block mt-1">
                {id}
              </p>
            </div>
          </div>

          <div className="space-y-4 text-sm text-foreground">
            <div>
              <div className="flex items-center gap-1.5 text-muted-foreground font-semibold mb-1">
                <Info size={16} className="text-blue-500" /> Mô tả
              </div>
              <p className="leading-relaxed opacity-90">{tool.description}</p>
            </div>
            
            <div>
              <div className="flex items-center gap-1.5 text-muted-foreground font-semibold mb-1">
                <PlayCircle size={16} className="text-green-500" /> Khi nào sử dụng?
              </div>
              <p className="leading-relaxed opacity-90">{tool.usage}</p>
            </div>

            <div>
              <div className="flex items-center gap-1.5 text-muted-foreground font-semibold mb-1">
                <Layers size={16} className="text-purple-500" /> Chi tiết hoạt động
              </div>
              <p className="leading-relaxed opacity-90">{tool.details}</p>
            </div>
          </div>
        </motion.div>
      ))}
    </div>
  );
}
