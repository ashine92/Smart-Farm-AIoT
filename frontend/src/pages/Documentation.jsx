import React from 'react';
import { motion } from 'framer-motion';
import { BookOpen, Wrench, ShieldAlert } from 'lucide-react';
import ToolGuide from '../components/ToolGuide';

export default function Documentation() {
  return (
    <div className="max-w-6xl mx-auto pb-12">
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="mb-8"
      >
        <h1 className="text-3xl font-bold bg-gradient-to-r from-primary to-secondary bg-clip-text text-transparent flex items-center gap-3">
          <BookOpen size={32} className="text-primary" />
          Tài liệu & Hướng dẫn sử dụng
        </h1>
        <p className="text-muted-foreground mt-2 text-lg">
          Khám phá cách sử dụng hệ thống SATY Smart Farm và sức mạnh của trợ lý AI.
        </p>
      </motion.div>

      <div className="space-y-12">
        {/* Section: Giới thiệu chung */}
        <section>
          <div className="flex items-center gap-2 text-xl font-bold mb-4 border-b border-border/50 pb-2">
            <ShieldAlert className="text-amber-500" />
            <h3>Lưu ý quan trọng</h3>
          </div>
          <div className="bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 rounded-xl p-5 text-amber-800 dark:text-amber-200 text-sm leading-relaxed">
            <p className="font-semibold mb-2">Hệ thống trợ lý AI có quyền truy cập trực tiếp vào phần cứng (máy bơm, quạt gió) thông qua ThingsBoard.</p>
            <ul className="list-disc pl-5 space-y-1">
              <li>Mọi quyết định của AI điều khiển phần cứng đều cần được giám sát, đặc biệt khi yêu cầu các lệnh mang tính phá huỷ/ảnh hưởng lớn.</li>
              <li>Bạn có thể kiểm tra quy trình suy luận (Agent Trace) bằng cách bấm vào dòng "View AI Thought Process" trong cửa sổ Chat.</li>
              <li>Nếu AI có dấu hiệu gọi sai lệnh, hãy nhấn nút DỪNG ⏹ ngay lập tức.</li>
            </ul>
          </div>
        </section>

        {/* Section: Tool Guide */}
        <section>
          <div className="flex items-center gap-2 text-xl font-bold mb-2 border-b border-border/50 pb-2">
            <Wrench className="text-blue-500" />
            <h3>Hệ thống AI Tools (Công cụ)</h3>
          </div>
          <p className="text-muted-foreground text-sm">
            AI Assistant của chúng tôi sử dụng mô hình Function Calling (ReAct Agent) để tương tác với thế giới thực. Dưới đây là danh sách các công cụ mà AI có thể sử dụng:
          </p>
          <ToolGuide />
        </section>
      </div>
    </div>
  );
}
