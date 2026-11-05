"""
Idempotent script to localize Notion MCP tool display names and descriptions in PostgreSQL mcp_tools table.
Preserves canonical tool names, remote names, schemas, parameters, and contracts.
"""

import asyncio
import logging
from app.core.database import get_session_context
from app.models.mcp_tool import McpTool
from sqlalchemy import select

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NOTION_VIETNAMESE_METADATA = {
    "notion-search": {
        "display_name": "Tìm kiếm Trang & Cơ sở dữ liệu (notion-search)",
        "description": "Tìm kiếm các trang, cơ sở dữ liệu và người dùng trong không gian làm việc Notion theo từ khóa hoặc câu truy vấn có bộ lọc.",
        "category": "Notion Workspace",
    },
    "notion-memory-search": {
        "display_name": "Tìm kiếm Bộ nhớ Ngữ cảnh (notion-memory-search)",
        "description": "Tìm kiếm các thông tin ghi nhớ ngữ cảnh, sở thích, sửa đổi và quyết định mà các Agent đã lưu trong các phiên làm việc trước trên Notion.",
        "category": "Notion Bộ nhớ",
    },
    "notion-get-tool-access": {
        "display_name": "Kiểm tra Quyền Khả dụng Công cụ (notion-get-tool-access)",
        "description": "Lấy danh sách trạng thái khả dụng, các tham số bị giới hạn và đường dẫn nâng cấp gói dịch vụ cho kết nối Notion hiện tại.",
        "category": "Notion Hệ thống",
    },
    "notion-fetch": {
        "display_name": "Truy xuất Chi tiết Thực thể Notion (notion-fetch)",
        "description": "Lấy thông tin chi tiết về một thực thể trong Notion (trang, cơ sở dữ liệu, nguồn dữ liệu hoặc chế độ xem đã lưu) bằng URL hoặc ID.",
        "category": "Notion Workspace",
    },
    "notion-list-page-backlinks": {
        "display_name": "Liệt kê Liên kết Ngược Trỏ đến Trang (notion-list-page-backlinks)",
        "description": "Liệt kê các trang khác trong Workspace có chứa liên kết hoặc nhắc đến (mention) trang chỉ định.",
        "category": "Notion Workspace",
    },
    "notion-list-private-pages": {
        "display_name": "Liệt kê Trang Riêng tư (notion-list-private-pages)",
        "description": "Liệt kê danh sách các trang thuộc khu vực cá nhân riêng tư của người dùng được tích hợp cấp quyền.",
        "category": "Notion Workspace",
    },
    "notion-list-shared-pages": {
        "display_name": "Liệt kê Trang Chia sẻ Chung (notion-list-shared-pages)",
        "description": "Liệt kê danh sách các trang được chia sẻ chung trong toàn bộ không gian làm việc Notion.",
        "category": "Notion Workspace",
    },
    "notion-list-favorite-pages": {
        "display_name": "Liệt kê Trang Đánh dấu Yêu thích (notion-list-favorite-pages)",
        "description": "Liệt kê các trang tài liệu được người dùng gắn sao yêu thích (Favorites) để truy cập nhanh.",
        "category": "Notion Workspace",
    },
    "notion-list-recent-pages": {
        "display_name": "Liệt kê Trang Truy cập Gần đây (notion-list-recent-pages)",
        "description": "Liệt kê danh sách các trang được xem hoặc chỉnh sửa gần nhất trong tài khoản Notion.",
        "category": "Notion Workspace",
    },
    "notion-create-pages": {
        "display_name": "Tạo Trang Mới (notion-create-pages)",
        "description": "Tạo một hoặc nhiều trang Notion mới với thuộc tính, biểu tượng, ảnh bìa và khối nội dung chỉ định.",
        "category": "Notion Workspace",
    },
    "notion-update-page": {
        "display_name": "Cập nhật Trang & Khối nội dung (notion-update-page)",
        "description": "Cập nhật các thuộc tính, nội dung khối, biểu tượng hoặc ảnh bìa của một trang Notion đã tồn tại.",
        "category": "Notion Workspace",
    },
    "notion-delete-pages": {
        "display_name": "Chuyển Trang vào Thùng rác (notion-delete-pages)",
        "description": "Di chuyển một hoặc nhiều trang Notion vào Thùng rác (Trash). Có thể khôi phục lại bằng công cụ restore_pages.",
        "category": "Notion Workspace",
    },
    "notion-restore-pages": {
        "display_name": "Khôi phục Trang & Cơ sở dữ liệu (notion-restore-pages)",
        "description": "Khôi phục các trang hoặc cơ sở dữ liệu Notion từ Thùng rác trở lại vị trí lưu trữ ban đầu trước khi bị xóa.",
        "category": "Notion Workspace",
    },
    "notion-move-pages": {
        "display_name": "Di chuyển Trang (notion-move-pages)",
        "description": "Di chuyển các trang Notion đến một trang cha hoặc cơ sở dữ liệu đích khác trong cùng Workspace.",
        "category": "Notion Workspace",
    },
    "notion-duplicate-page": {
        "display_name": "Nhân bản Trang (notion-duplicate-page)",
        "description": "Tạo một bản sao chính xác của trang Notion hiện có bao gồm tất cả các khối nội dung bên trong.",
        "category": "Notion Workspace",
    },
    "notion-create-database": {
        "display_name": "Tạo Cơ sở dữ liệu Mới (notion-create-database)",
        "description": "Tạo một bảng cơ sở dữ liệu Notion mới với tiêu đề và định nghĩa các cột thuộc tính (Schema).",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-delete-databases": {
        "display_name": "Chuyển Cơ sở dữ liệu vào Thùng rác (notion-delete-databases)",
        "description": "Di chuyển cơ sở dữ liệu Notion vào Thùng rác (Trash). Có thể khôi phục lại khi cần thiết.",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-query-data-sources": {
        "display_name": "Truy vấn Nguồn Dữ liệu Notion (notion-query-data-sources)",
        "description": "Truy vấn, lọc và sắp xếp các hàng bản ghi từ một nguồn dữ liệu cơ sở dữ liệu Notion.",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-query-multiple-data-sources": {
        "display_name": "Truy vấn Đa Nguồn Dữ liệu (notion-query-multiple-data-sources)",
        "description": "Thực thi truy vấn đồng thời trên nhiều nguồn dữ liệu bảng trong cùng một yêu cầu.",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-update-data-source": {
        "display_name": "Cập nhật Nguồn Dữ liệu (notion-update-data-source)",
        "description": "Cập nhật cấu hình hoặc định nghĩa thuộc tính của nguồn dữ liệu cơ sở dữ liệu trong Notion.",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-create-view": {
        "display_name": "Tạo Chế độ xem Cơ sở dữ liệu (notion-create-view)",
        "description": "Tạo một chế độ xem mới (Bảng, Bảng Kanban, Danh sách, Lịch, Bộ sưu tập) cho cơ sở dữ liệu Notion.",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-update-view": {
        "display_name": "Cập nhật Chế độ xem Cơ sở dữ liệu (notion-update-view)",
        "description": "Cấu hình bộ lọc, sắp xếp, nhóm dữ liệu hoặc bố cục hiển thị của một chế độ xem Notion.",
        "category": "Notion Cơ sở dữ liệu",
    },
    "notion-create-comment": {
        "display_name": "Thêm Bình luận Thảo luận (notion-create-comment)",
        "description": "Thêm bình luận mới vào một trang hoặc khối nội dung cụ thể trong Notion.",
        "category": "Notion Thảo luận & Bình luận",
    },
    "notion-get-comments": {
        "display_name": "Lấy Danh sách Bình luận (notion-get-comments)",
        "description": "Lấy danh sách các bình luận và phản hồi trên một trang hoặc khối nội dung Notion.",
        "category": "Notion Thảo luận & Bình luận",
    },
    "notion-update-comment": {
        "display_name": "Sửa Nội dung Bình luận (notion-update-comment)",
        "description": "Chỉnh sửa nội dung văn bản của một bình luận đã đăng trước đó trong Notion.",
        "category": "Notion Thảo luận & Bình luận",
    },
    "notion-delete-comment": {
        "display_name": "Xóa Bình luận (notion-delete-comment)",
        "description": "Xóa bỏ một bình luận không còn phù hợp khỏi trang Notion.",
        "category": "Notion Thảo luận & Bình luận",
    },
    "notion-set-discussion-resolved": {
        "display_name": "Đánh dấu Giải quyết Thảo luận (notion-set-discussion-resolved)",
        "description": "Đánh dấu chuỗi bình luận thảo luận là đã giải quyết xong (Resolve) hoặc mở lại (Unresolve).",
        "category": "Notion Thảo luận & Bình luận",
    },
    "notion-set-comment-reaction": {
        "display_name": "Thả Biểu tượng Cảm xúc (notion-set-comment-reaction)",
        "description": "Thêm hoặc gỡ bỏ biểu tượng cảm xúc (emoji reaction) cho một bình luận trên Notion.",
        "category": "Notion Thảo luận & Bình luận",
    },
    "notion-create-attachment": {
        "display_name": "Tạo Tệp Đính kèm (notion-create-attachment)",
        "description": "Tạo tệp đính kèm văn bản hoặc liên kết và tải lên một khối nội dung trong trang Notion.",
        "category": "Notion Tệp tin",
    },
    "notion-create-file-upload": {
        "display_name": "Khởi tạo URL Tải tệp lên (notion-create-file-upload)",
        "description": "Tạo URL tải lên ngắn hạn để tải trực tiếp tệp cục bộ từ máy tính lên hệ thống lưu trữ của Notion.",
        "category": "Notion Tệp tin",
    },
    "notion-download-attachment": {
        "display_name": "Tải Tệp Đính kèm Văn bản (notion-download-attachment)",
        "description": "Tải nội dung tệp đính kèm văn bản UTF-8 dung lượng nhỏ được tạo bởi máy chủ Notion MCP.",
        "category": "Notion Tệp tin",
    },
    "notion-get-file-download-urls": {
        "display_name": "Lấy URL Tải tệp có Chữ ký (notion-get-file-download-urls)",
        "description": "Lấy danh sách các đường dẫn tải tệp có chữ ký bảo mật cho các tệp tin được trích dẫn trong kết quả truy xuất Notion.",
        "category": "Notion Tệp tin",
    },
    "notion-create-folder": {
        "display_name": "Tạo Thư mục Mới (notion-create-folder)",
        "description": "Tạo thư mục hoặc không gian nhóm để phân loại và tổ chức các trang tài liệu trong Notion.",
        "category": "Notion Workspace",
    },
    "notion-update-folder": {
        "display_name": "Cập nhật Thư mục (notion-update-folder)",
        "description": "Đổi tên hoặc cập nhật vị trí của thư mục quản lý tài liệu trong Workspace.",
        "category": "Notion Workspace",
    },
    "notion-get-teams": {
        "display_name": "Lấy Danh sách Nhóm Teamspaces (notion-get-teams)",
        "description": "Lấy danh sách các không gian làm việc nhóm (Teamspaces) có trong Workspace Notion.",
        "category": "Notion Phân quyền",
    },
    "notion-get-groups": {
        "display_name": "Lấy Danh sách Nhóm Người dùng (notion-get-groups)",
        "description": "Truy xuất danh sách các nhóm người dùng được phân quyền trong không gian làm việc.",
        "category": "Notion Phân quyền",
    },
    "notion-get-users": {
        "display_name": "Tra cứu Danh sách Người dùng (notion-get-users)",
        "description": "Lấy danh sách thông tin thành viên và khách mời có trong không gian làm việc Notion.",
        "category": "Notion Phân quyền",
    },
    "notion-get-self": {
        "display_name": "Định danh Người dùng & Workspace Notion (notion-get-self)",
        "description": "Lấy thông tin tài khoản người dùng đã xác thực, tên không gian làm việc và Workspace ID đang liên kết.",
        "category": "Notion Hệ thống",
    },
    "notion-convert-page-to-skill": {
        "display_name": "Chuyển đổi Trang thành Kỹ năng Agent (notion-convert-page-to-skill)",
        "description": "Đánh dấu một trang Notion hiện có thành một Kỹ năng (Skill) cho AI Agent mà không làm thay đổi nội dung trang.",
        "category": "Notion Kỹ năng Agent",
    },
    "notion-upload-skill": {
        "display_name": "Tải Kỹ năng lên Notion (notion-upload-skill)",
        "description": "Nhập một thư mục kỹ năng chuẩn Agent Skills vào một trang trong cơ sở dữ liệu Kỹ năng trên Notion.",
        "category": "Notion Kỹ năng Agent",
    },
    "notion-download-skill": {
        "display_name": "Tải Kỹ năng về Máy (notion-download-skill)",
        "description": "Tải xuống một Kỹ năng Notion chuẩn dưới dạng tệp nén tar.gz hoàn chỉnh chứa mã nguồn và tài liệu SKILL.md.",
        "category": "Notion Kỹ năng Agent",
    },
    "notion-get-enabled-skills": {
        "display_name": "Xem Kỹ năng đang Kích hoạt (notion-get-enabled-skills)",
        "description": "Xem danh sách các Kỹ năng Notion mà người dùng đã kích hoạt cho AI Agent và các công cụ mở rộng khác.",
        "category": "Notion Kỹ năng Agent",
    },
    "notion-update-enabled-skills": {
        "display_name": "Cập nhật Kỹ năng Kích hoạt (notion-update-enabled-skills)",
        "description": "Bật hoặc tắt danh sách các Kỹ năng Notion được cấp phép hoạt động trong không gian làm việc.",
        "category": "Notion Kỹ năng Agent",
    },
    "notion-get-async-task": {
        "display_name": "Kiểm tra Tác vụ Không đồng bộ (notion-get-async-task)",
        "description": "Truy vấn tiến độ và kết quả thực thi của một tác vụ xử lý chạy nền không đồng bộ trong Notion.",
        "category": "Notion Hệ thống",
    },
    "notion-search-agents": {
        "display_name": "Tìm kiếm Agent Tự động (notion-search-agents)",
        "description": "Tìm kiếm danh sách các AI Agent và quy trình tự động hóa có sẵn trong Workspace.",
        "category": "Notion Phiên làm việc",
    },
    "notion-search-sessions": {
        "display_name": "Tìm kiếm Phiên làm việc Agent (notion-search-sessions)",
        "description": "Tìm kiếm lịch sử các phiên làm việc và hội thoại của Agent trong Notion theo từ khóa.",
        "category": "Notion Phiên làm việc",
    },
    "notion-query-sessions": {
        "display_name": "Truy vấn Danh sách Phiên làm việc (notion-query-sessions)",
        "description": "Lấy danh sách các phiên làm việc của Agent với bộ lọc trạng thái và thời gian.",
        "category": "Notion Phiên làm việc",
    },
    "notion-spawn-session": {
        "display_name": "Khởi tạo Phiên làm việc Mới (notion-spawn-session)",
        "description": "Tạo một phiên thực thi mới độc lập trong Notion để chạy một chuỗi tác vụ cụ thể.",
        "category": "Notion Phiên làm việc",
    },
    "notion-get-session-status": {
        "display_name": "Kiểm tra Trạng thái Phiên (notion-get-session-status)",
        "description": "Lấy trạng thái hiện tại (đang chạy, hoàn tất, thất bại) của một phiên làm việc Agent.",
        "category": "Notion Phiên làm việc",
    },
    "notion-wait-session": {
        "display_name": "Chờ Hoàn tất Phiên làm việc (notion-wait-session)",
        "description": "Tạm dừng và chờ phiên làm việc trong Notion thực thi xong để nhận kết quả đầu ra.",
        "category": "Notion Phiên làm việc",
    },
    "notion-stop-session": {
        "display_name": "Dừng Phiên làm việc (notion-stop-session)",
        "description": "Dừng khẩn cấp một phiên làm việc của Agent đang trong quá trình thực thi trên Notion.",
        "category": "Notion Phiên làm việc",
    },
    "notion-send-message-to-session": {
        "display_name": "Gửi Tin nhắn vào Phiên làm việc (notion-send-message-to-session)",
        "description": "Gửi thêm chỉ thị hoặc dữ liệu bổ sung vào một phiên làm việc đang chạy trong Notion.",
        "category": "Notion Phiên làm việc",
    },
    "notion-show-advanced-analysis-next-steps": {
        "display_name": "Gợi ý Phân tích Chuyên sâu Tiếp theo (notion-show-advanced-analysis-next-steps)",
        "description": "Hiển thị các bước gợi ý hành động hoặc phân tích dữ liệu nâng cao tiếp theo cho người dùng.",
        "category": "Notion Hệ thống",
    },
    "notion-list-session-events": {
        "display_name": "Liệt kê Sự kiện trong Phiên (notion-list-session-events)",
        "description": "Lấy danh sách các sự kiện và bước xử lý phát sinh trong suốt phiên làm việc của Agent.",
        "category": "Notion Phiên làm việc",
    },
    "notion-read-session-event": {
        "display_name": "Đọc Chi tiết Sự kiện Phiên (notion-read-session-event)",
        "description": "Đọc toàn văn dữ liệu payload của một sự kiện cụ thể trong phiên làm việc.",
        "category": "Notion Phiên làm việc",
    },
    "notion-check-mcp-next-steps": {
        "display_name": "Điều hướng Bước tiếp theo Notion (notion-check-mcp-next-steps)",
        "description": "Thực thi lệnh kiểm tra các hành động tiếp theo theo chỉ thị trả về từ máy chủ Notion MCP.",
        "category": "Notion Hệ thống",
    },
    "notion-calendar-list-calendars": {
        "display_name": "Liệt kê Lịch Làm việc Kết nối (notion-calendar-list-calendars)",
        "description": "Liệt kê danh sách các lịch làm việc được kết nối theo từng tài khoản trong Notion Calendar.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-list-events": {
        "display_name": "Xem Lịch trình Sự kiện Cá nhân (notion-calendar-list-events)",
        "description": "Lấy danh sách các sự kiện trên các lịch được kết nối của người dùng trong khoảng thời gian cụ thể.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-list-coworkers-events": {
        "display_name": "Xem Lịch trình Sự kiện Đồng nghiệp (notion-calendar-list-coworkers-events)",
        "description": "Xem lịch sự kiện chi tiết của các đồng nghiệp trong cùng tổ chức để phối hợp công việc.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-list-calendar-resources": {
        "display_name": "Tra cứu Phòng họp & Tài nguyên Lịch (notion-calendar-list-calendar-resources)",
        "description": "Tra cứu phòng họp hoặc thiết bị hội trường khả dụng trong khung giờ nhất định.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-list-contacts": {
        "display_name": "Tìm kiếm Danh bạ Liên hệ (notion-calendar-list-contacts)",
        "description": "Tìm kiếm thông tin người liên hệ theo tên hoặc địa chỉ email trong danh bạ Lịch.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-create-events": {
        "display_name": "Tạo Lịch họp & Sự kiện Mới (notion-calendar-create-events)",
        "description": "Tạo một hoặc nhiều sự kiện mới trên lịch làm việc có quyền ghi và gửi thông báo mời tham gia.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-update-events": {
        "display_name": "Cập nhật Sự kiện Lịch (notion-calendar-update-events)",
        "description": "Sửa đổi thông tin thời gian, danh sách người tham dự, phòng họp hoặc trạng thái RSVP của sự kiện.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-calendar-cancel-events": {
        "display_name": "Hủy Sự kiện Lịch (notion-calendar-cancel-events)",
        "description": "Hủy một hoặc nhiều sự kiện trên lịch mà người dùng có quyền quản trị.",
        "category": "Notion Lịch & Cuộc họp",
    },
    "notion-query-meeting-notes": {
        "display_name": "Truy vấn Biên bản Cuộc họp (notion-query-meeting-notes)",
        "description": "Truy vấn các tài liệu biên bản họp, tóm tắt giao ban và kết luận kỹ thuật trong Notion.",
        "category": "Notion Lịch & Cuộc họp",
    },
}

async def localize_notion_tools():
    async with get_session_context() as db:
        stmt = select(McpTool).where(McpTool.server_id == "notion")
        res = await db.execute(stmt)
        tools = res.scalars().all()
        updated_count = 0

        for t in tools:
            meta = NOTION_VIETNAMESE_METADATA.get(t.remote_tool_name) or NOTION_VIETNAMESE_METADATA.get(t.name.replace("_", "-"))
            if meta:
                t.display_name = meta["display_name"]
                t.description = meta["description"]
                t.category = meta["category"]
                db.add(t)
                updated_count += 1

        await db.commit()
        logger.info(f"Successfully localized {updated_count}/{len(tools)} Notion MCP tools in database.")

if __name__ == "__main__":
    asyncio.run(localize_notion_tools())

