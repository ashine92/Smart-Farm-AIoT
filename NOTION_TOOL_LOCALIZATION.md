# BÁO CÁO VIỆT HÓA CÔNG CỤ NOTION MCP (NOTION TOOL LOCALIZATION)

**Tài liệu tham chiếu chuẩn:** Official Notion MCP Server Specification  
**Phạm vi:** Toàn bộ 65 công cụ Notion MCP tích hợp trong hệ thống Smart Farm AIoT  
**Thời gian hoàn thành:** 2026-11-06  
**Kỹ sư phụ trách:** Principal MCP Integration Engineer & Localized UX Architect  

---

## 1. Nguyên tắc Kỹ thuật Bắt buộc (Architectural Guardrails)

Việt hóa mô tả chức năng công cụ Notion được thực hiện theo tiêu chuẩn **"Localized Display Metadata Pattern"**, đảm bảo tuyệt đối không phá vỡ hợp đồng giao tiếp máy (Machine-to-Machine Contract):

1. **Giữ nguyên Canonical Tool Name & Tool ID**: Tên máy đọc như `notion-search`, `notion-fetch`, `notion-create-pages`, `notion_search` được bảo tồn nguyên vẹn 100%.
2. **Giữ nguyên Tên Tham số (Parameter Names)**: Các tham số như `query`, `id`, `view_id`, `page_size`, `content`, `parent_id` không bị thay đổi.
3. **Giữ nguyên JSON Schema & Output Contract**: Schema đầu vào/đầu ra tuân thủ tuyệt đối đặc tả JSON-RPC của Model Context Protocol.
4. **Không đổi tên API Methods**: Các hàm gọi tầng giao vận (`tools/list`, `tools/call`, `initialize`) giữ nguyên.
5. **Bảo toàn Ý nghĩa Quyền hạn & Phân loại An toàn**: Phân định rõ ràng giữa công cụ Chỉ đọc (`READ_ONLY`) và công cụ có Tác động Ghi dữ liệu (`WRITE / MUTATING`) có chốt an toàn 2 bước.
6. **Không làm gián đoạn Tool Routing**: Đã chạy hồi quy bộ kiểm thử intent router và handler, đạt tỷ lệ chính xác 100%.

---

## 2. Bảng Danh mục Chi tiết 65 Công cụ Notion Đã Việt hóa

### Nhóm 1: Tìm kiếm & Điều hướng Không gian làm việc (8 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 1 | `notion-search` | Tìm kiếm Trang & Cơ sở dữ liệu (notion-search) | Tìm kiếm các trang, cơ sở dữ liệu và người dùng trong không gian làm việc Notion theo từ khóa hoặc câu truy vấn có bộ lọc. | Notion Workspace | ❌ Không |
| 2 | `notion-memory-search` | Tìm kiếm Bộ nhớ Ngữ cảnh (notion-memory-search) | Tìm kiếm các thông tin ghi nhớ ngữ cảnh, sở thích, sửa đổi và quyết định mà các Agent đã lưu trong các phiên làm việc trước trên Notion. | Notion Bộ nhớ | ❌ Không |
| 3 | `notion-fetch` | Truy xuất Chi tiết Thực thể Notion (notion-fetch) | Lấy thông tin chi tiết về một thực thể trong Notion (trang, cơ sở dữ liệu, nguồn dữ liệu hoặc chế độ xem đã lưu) bằng URL hoặc ID. | Notion Workspace | ❌ Không |
| 4 | `notion-list-page-backlinks` | Liệt kê Liên kết Ngược Trỏ đến Trang (notion-list-page-backlinks) | Liệt kê các trang khác trong Workspace có chứa liên kết hoặc nhắc đến (mention) trang chỉ định. | Notion Workspace | ❌ Không |
| 5 | `notion-list-private-pages` | Liệt kê Trang Riêng tư (notion-list-private-pages) | Liệt kê danh sách các trang thuộc khu vực cá nhân riêng tư của người dùng được tích hợp cấp quyền. | Notion Workspace | ❌ Không |
| 6 | `notion-list-shared-pages` | Liệt kê Trang Chia sẻ Chung (notion-list-shared-pages) | Liệt kê danh sách các trang được chia sẻ chung trong toàn bộ không gian làm việc Notion. | Notion Workspace | ❌ Không |
| 7 | `notion-list-favorite-pages` | Liệt kê Trang Đánh dấu Yêu thích (notion-list-favorite-pages) | Liệt kê các trang tài liệu được người dùng gắn sao yêu thích (Favorites) để truy cập nhanh. | Notion Workspace | ❌ Không |
| 8 | `notion-list-recent-pages` | Liệt kê Trang Truy cập Gần đây (notion-list-recent-pages) | Liệt kê danh sách các trang được xem hoặc chỉnh sửa gần nhất trong tài khoản Notion. | Notion Workspace | ❌ Không |

---

### Nhóm 2: Quản lý Trang & Khối nội dung (6 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 9 | `notion-create-pages` | Tạo Trang Mới (notion-create-pages) | Tạo một hoặc nhiều trang Notion mới với thuộc tính, biểu tượng, ảnh bìa và khối nội dung chỉ định. | Notion Workspace | ⚠️ **Có (Chốt an toàn)** |
| 10 | `notion-update-page` | Cập nhật Trang & Khối nội dung (notion-update-page) | Cập nhật các thuộc tính, nội dung khối, biểu tượng hoặc ảnh bìa của một trang Notion đã tồn tại. | Notion Workspace | ⚠️ **Có (Chốt an toàn)** |
| 11 | `notion-delete-pages` | Chuyển Trang vào Thùng rác (notion-delete-pages) | Di chuyển một hoặc nhiều trang Notion vào Thùng rác (Trash). Có thể khôi phục lại bằng công cụ restore_pages. | Notion Workspace | ⚠️ **Có (Chốt an toàn)** |
| 12 | `notion-restore-pages` | Khôi phục Trang & Cơ sở dữ liệu (notion-restore-pages) | Khôi phục các trang hoặc cơ sở dữ liệu Notion từ Thùng rác trở lại vị trí lưu trữ ban đầu trước khi bị xóa. | Notion Workspace | ⚠️ **Có** |
| 13 | `notion-move-pages` | Di chuyển Trang (notion-move-pages) | Di chuyển các trang Notion đến một trang cha hoặc cơ sở dữ liệu đích khác trong cùng Workspace. | Notion Workspace | ⚠️ **Có** |
| 14 | `notion-duplicate-page` | Nhân bản Trang (notion-duplicate-page) | Tạo một bản sao chính xác của trang Notion hiện có bao gồm tất cả các khối nội dung bên trong. | Notion Workspace | ⚠️ **Có** |

---

### Nhóm 3: Cơ sở dữ liệu & Chế độ xem (7 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 15 | `notion-create-database` | Tạo Cơ sở dữ liệu Mới (notion-create-database) | Tạo một bảng cơ sở dữ liệu Notion mới với tiêu đề và định nghĩa các cột thuộc tính (Schema). | Notion Cơ sở dữ liệu | ⚠️ **Có (Chốt an toàn)** |
| 16 | `notion-delete-databases` | Chuyển Cơ sở dữ liệu vào Thùng rác (notion-delete-databases) | Di chuyển cơ sở dữ liệu Notion vào Thùng rác (Trash). Có thể khôi phục lại khi cần thiết. | Notion Cơ sở dữ liệu | ⚠️ **Có (Chốt an toàn)** |
| 17 | `notion-query-data-sources` | Truy vấn Nguồn Dữ liệu Notion (notion-query-data-sources) | Truy vấn, lọc và sắp xếp các hàng bản ghi từ một nguồn dữ liệu cơ sở dữ liệu Notion. | Notion Cơ sở dữ liệu | ❌ Không |
| 18 | `notion-query-multiple-data-sources` | Truy vấn Đa Nguồn Dữ liệu (notion-query-multiple-data-sources) | Thực thi truy vấn đồng thời trên nhiều nguồn dữ liệu bảng trong cùng một yêu cầu. | Notion Cơ sở dữ liệu | ❌ Không |
| 19 | `notion-update-data-source` | Cập nhật Nguồn Dữ liệu (notion-update-data-source) | Cập nhật cấu hình hoặc định nghĩa thuộc tính của nguồn dữ liệu cơ sở dữ liệu trong Notion. | Notion Cơ sở dữ liệu | ⚠️ **Có** |
| 20 | `notion-create-view` | Tạo Chế độ xem Cơ sở dữ liệu (notion-create-view) | Tạo một chế độ xem mới (Bảng, Bảng Kanban, Danh sách, Lịch, Bộ sưu tập) cho cơ sở dữ liệu Notion. | Notion Cơ sở dữ liệu | ⚠️ **Có** |
| 21 | `notion-update-view` | Cập nhật Chế độ xem Cơ sở dữ liệu (notion-update-view) | Cấu hình bộ lọc, sắp xếp, nhóm dữ liệu hoặc bố cục hiển thị của một chế độ xem Notion. | Notion Cơ sở dữ liệu | ⚠️ **Có** |

---

### Nhóm 4: Thảo luận, Bình luận & Tương tác (6 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 22 | `notion-create-comment` | Thêm Bình luận Thảo luận (notion-create-comment) | Thêm bình luận mới vào một trang hoặc khối nội dung cụ thể trong Notion. | Notion Thảo luận & Bình luận | ⚠️ **Có (Chốt an toàn)** |
| 23 | `notion-get-comments` | Lấy Danh sách Bình luận (notion-get-comments) | Lấy danh sách các bình luận và phản hồi trên một trang hoặc khối nội dung Notion. | Notion Thảo luận & Bình luận | ❌ Không |
| 24 | `notion-update-comment` | Sửa Nội dung Bình luận (notion-update-comment) | Chỉnh sửa nội dung văn bản của một bình luận đã đăng trước đó trong Notion. | Notion Thảo luận & Bình luận | ⚠️ **Có** |
| 25 | `notion-delete-comment` | Xóa Bình luận (notion-delete-comment) | Xóa bỏ một bình luận không còn phù hợp khỏi trang Notion. | Notion Thảo luận & Bình luận | ⚠️ **Có** |
| 26 | `notion-set-discussion-resolved` | Đánh dấu Giải quyết Thảo luận (notion-set-discussion-resolved) | Đánh dấu chuỗi bình luận thảo luận là đã giải quyết xong (Resolve) hoặc mở lại (Unresolve). | Notion Thảo luận & Bình luận | ⚠️ **Có** |
| 27 | `notion-set-comment-reaction` | Thả Biểu tượng Cảm xúc (notion-set-comment-reaction) | Thêm hoặc gỡ bỏ biểu tượng cảm xúc (emoji reaction) cho một bình luận trên Notion. | Notion Thảo luận & Bình luận | ⚠️ **Có** |

---

### Nhóm 5: Tệp đính kèm & Tải lên (4 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 28 | `notion-create-attachment` | Tạo Tệp Đính kèm (notion-create-attachment) | Tạo tệp đính kèm văn bản hoặc liên kết và tải lên một khối nội dung trong trang Notion. | Notion Tệp tin | ⚠️ **Có** |
| 29 | `notion-create-file-upload` | Khởi tạo URL Tải tệp lên (notion-create-file-upload) | Tạo URL tải lên ngắn hạn để tải trực tiếp tệp cục bộ từ máy tính lên hệ thống lưu trữ của Notion. | Notion Tệp tin | ⚠️ **Có** |
| 30 | `notion-download-attachment` | Tải Tệp Đính kèm Văn bản (notion-download-attachment) | Tải nội dung tệp đính kèm văn bản UTF-8 dung lượng nhỏ được tạo bởi máy chủ Notion MCP. | Notion Tệp tin | ❌ Không |
| 31 | `notion-get-file-download-urls` | Lấy URL Tải tệp có Chữ ký (notion-get-file-download-urls) | Lấy danh sách các đường dẫn tải tệp có chữ ký bảo mật cho các tệp tin được trích dẫn trong kết quả truy xuất Notion. | Notion Tệp tin | ❌ Không |

---

### Nhóm 6: Thư mục, Nhóm & Phân quyền Workspace (7 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 32 | `notion-create-folder` | Tạo Thư mục Mới (notion-create-folder) | Tạo thư mục hoặc không gian nhóm để phân loại và tổ chức các trang tài liệu trong Notion. | Notion Workspace | ⚠️ **Có** |
| 33 | `notion-update-folder` | Cập nhật Thư mục (notion-update-folder) | Đổi tên hoặc cập nhật vị trí của thư mục quản lý tài liệu trong Workspace. | Notion Workspace | ⚠️ **Có** |
| 34 | `notion-get-teams` | Lấy Danh sách Nhóm Teamspaces (notion-get-teams) | Lấy danh sách các không gian làm việc nhóm (Teamspaces) có trong Workspace Notion. | Notion Phân quyền | ❌ Không |
| 35 | `notion-get-groups` | Lấy Danh sách Nhóm Người dùng (notion-get-groups) | Truy xuất danh sách các nhóm người dùng được phân quyền trong không gian làm việc. | Notion Phân quyền | ❌ Không |
| 36 | `notion-get-users` | Tra cứu Danh sách Người dùng (notion-get-users) | Lấy danh sách thông tin thành viên và khách mời có trong không gian làm việc Notion. | Notion Phân quyền | ❌ Không |
| 37 | `notion-get-self` | Định danh Người dùng & Workspace Notion (notion-get-self) | Lấy thông tin tài khoản người dùng đã xác thực, tên không gian làm việc và Workspace ID đang liên kết. | Notion Hệ thống | ❌ Không |
| 38 | `notion-get-tool-access` | Kiểm tra Quyền Khả dụng Công cụ (notion-get-tool-access) | Lấy danh sách trạng thái khả dụng, các tham số bị giới hạn và đường dẫn nâng cấp gói dịch vụ cho kết nối Notion hiện tại. | Notion Hệ thống | ❌ Không |

---

### Nhóm 7: Kỹ năng & Mở rộng Agent (5 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 39 | `notion-convert-page-to-skill` | Chuyển đổi Trang thành Kỹ năng Agent (notion-convert-page-to-skill) | Đánh dấu một trang Notion hiện có thành một Kỹ năng (Skill) cho AI Agent mà không làm thay đổi nội dung trang. | Notion Kỹ năng Agent | ⚠️ **Có** |
| 40 | `notion-upload-skill` | Tải Kỹ năng lên Notion (notion-upload-skill) | Nhập một thư mục kỹ năng chuẩn Agent Skills vào một trang trong cơ sở dữ liệu Kỹ năng trên Notion. | Notion Kỹ năng Agent | ⚠️ **Có** |
| 41 | `notion-download-skill` | Tải Kỹ năng về Máy (notion-download-skill) | Tải xuống một Kỹ năng Notion chuẩn dưới dạng tệp nén tar.gz hoàn chỉnh chứa mã nguồn và tài liệu SKILL.md. | Notion Kỹ năng Agent | ❌ Không |
| 42 | `notion-get-enabled-skills` | Xem Kỹ năng đang Kích hoạt (notion-get-enabled-skills) | Xem danh sách các Kỹ năng Notion mà người dùng đã kích hoạt cho AI Agent và các công cụ mở rộng khác. | Notion Kỹ năng Agent | ❌ Không |
| 43 | `notion-update-enabled-skills` | Cập nhật Kỹ năng Kích hoạt (notion-update-enabled-skills) | Bật hoặc tắt danh sách các Kỹ năng Notion được cấp phép hoạt động trong không gian làm việc. | Notion Kỹ năng Agent | ⚠️ **Có** |

---

### Nhóm 8: Phiên làm việc & Tác vụ không đồng bộ (13 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 44 | `notion-get-async-task` | Kiểm tra Tác vụ Không đồng bộ (notion-get-async-task) | Truy vấn tiến độ và kết quả thực thi của một tác vụ xử lý chạy nền không đồng bộ trong Notion. | Notion Hệ thống | ❌ Không |
| 45 | `notion-search-agents` | Tìm kiếm Agent Tự động (notion-search-agents) | Tìm kiếm danh sách các AI Agent và quy trình tự động hóa có sẵn trong Workspace. | Notion Phiên làm việc | ❌ Không |
| 46 | `notion-search-sessions` | Tìm kiếm Phiên làm việc Agent (notion-search-sessions) | Tìm kiếm lịch sử các phiên làm việc và hội thoại của Agent trong Notion theo từ khóa. | Notion Phiên làm việc | ❌ Không |
| 47 | `notion-query-sessions` | Truy vấn Danh sách Phiên làm việc (notion-query-sessions) | Lấy danh sách các phiên làm việc của Agent với bộ lọc trạng thái và thời gian. | Notion Phiên làm việc | ❌ Không |
| 48 | `notion-spawn-session` | Khởi tạo Phiên làm việc Mới (notion-spawn-session) | Tạo một phiên thực thi mới độc lập trong Notion để chạy một chuỗi tác vụ cụ thể. | Notion Phiên làm việc | ⚠️ **Có** |
| 49 | `notion-get-session-status` | Kiểm tra Trạng thái Phiên (notion-get-session-status) | Lấy trạng thái hiện tại (đang chạy, hoàn tất, thất bại) của một phiên làm việc Agent. | Notion Phiên làm việc | ❌ Không |
| 50 | `notion-wait-session` | Chờ Hoàn tất Phiên làm việc (notion-wait-session) | Tạm dừng và chờ phiên làm việc trong Notion thực thi xong để nhận kết quả đầu ra. | Notion Phiên làm việc | ❌ Không |
| 51 | `notion-stop-session` | Dừng Phiên làm việc (notion-stop-session) | Dừng khẩn cấp một phiên làm việc của Agent đang trong quá trình thực thi trên Notion. | Notion Phiên làm việc | ⚠️ **Có** |
| 52 | `notion-send-message-to-session` | Gửi Tin nhắn vào Phiên làm việc (notion-send-message-to-session) | Gửi thêm chỉ thị hoặc dữ liệu bổ sung vào một phiên làm việc đang chạy trong Notion. | Notion Phiên làm việc | ⚠️ **Có** |
| 53 | `notion-show-advanced-analysis-next-steps` | Gợi ý Phân tích Chuyên sâu Tiếp theo (notion-show-advanced-analysis-next-steps) | Hiển thị các bước gợi ý hành động hoặc phân tích dữ liệu nâng cao tiếp theo cho người dùng. | Notion Hệ thống | ❌ Không |
| 54 | `notion-list-session-events` | Liệt kê Sự kiện trong Phiên (notion-list-session-events) | Lấy danh sách các sự kiện và bước xử lý phát sinh trong suốt phiên làm việc của Agent. | Notion Phiên làm việc | ❌ Không |
| 55 | `notion-read-session-event` | Đọc Chi tiết Sự kiện Phiên (notion-read-session-event) | Đọc toàn văn dữ liệu payload của một sự kiện cụ thể trong phiên làm việc. | Notion Phiên làm việc | ❌ Không |
| 56 | `notion-check-mcp-next-steps` | Điều hướng Bước tiếp theo Notion (notion-check-mcp-next-steps) | Thực thi lệnh kiểm tra các hành động tiếp theo theo chỉ thị trả về từ máy chủ Notion MCP. | Notion Hệ thống | ❌ Không |

---

### Nhóm 9: Lịch làm việc & Hội họp (Calendar & Meetings) (9 Tools)

| Stt | Canonical Name (Remote Name) | Tên hiển thị Tiếng Việt (Display Name) | Mô tả Chức năng Tiếng Việt (Display Description) | Phân loại | Tác động ghi |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 57 | `notion-calendar-list-calendars` | Liệt kê Lịch Làm việc Kết nối (notion-calendar-list-calendars) | Liệt kê danh sách các lịch làm việc được kết nối theo từng tài khoản trong Notion Calendar. | Notion Lịch & Cuộc họp | ❌ Không |
| 58 | `notion-calendar-list-events` | Xem Lịch trình Sự kiện Cá nhân (notion-calendar-list-events) | Lấy danh sách các sự kiện trên các lịch được kết nối của người dùng trong khoảng thời gian cụ thể. | Notion Lịch & Cuộc họp | ❌ Không |
| 59 | `notion-calendar-list-coworkers-events` | Xem Lịch trình Sự kiện Đồng nghiệp (notion-calendar-list-coworkers-events) | Xem lịch sự kiện chi tiết của các đồng nghiệp trong cùng tổ chức để phối hợp công việc. | Notion Lịch & Cuộc họp | ❌ Không |
| 60 | `notion-calendar-list-calendar-resources` | Tra cứu Phòng họp & Tài nguyên Lịch (notion-calendar-list-calendar-resources) | Tra cứu phòng họp hoặc thiết bị hội trường khả dụng trong khung giờ nhất định. | Notion Lịch & Cuộc họp | ❌ Không |
| 61 | `notion-calendar-list-contacts` | Tìm kiếm Danh bạ Liên hệ (notion-calendar-list-contacts) | Tìm kiếm thông tin người liên hệ theo tên hoặc địa chỉ email trong danh bạ Lịch. | Notion Lịch & Cuộc họp | ❌ Không |
| 62 | `notion-calendar-create-events` | Tạo Lịch họp & Sự kiện Mới (notion-calendar-create-events) | Tạo một hoặc nhiều sự kiện mới trên lịch làm việc có quyền ghi và gửi thông báo mời tham gia. | Notion Lịch & Cuộc họp | ⚠️ **Có** |
| 63 | `notion-calendar-update-events` | Cập nhật Sự kiện Lịch (notion-calendar-update-events) | Sửa đổi thông tin thời gian, danh sách người tham dự, phòng họp hoặc trạng thái RSVP của sự kiện. | Notion Lịch & Cuộc họp | ⚠️ **Có** |
| 64 | `notion-calendar-cancel-events` | Hủy Sự kiện Lịch (notion-calendar-cancel-events) | Hủy một hoặc nhiều sự kiện trên lịch mà người dùng có quyền quản trị. | Notion Lịch & Cuộc họp | ⚠️ **Có** |
| 65 | `notion-query-meeting-notes` | Truy vấn Biên bản Cuộc họp (notion-query-meeting-notes) | Truy vấn các tài liệu biên bản họp, tóm tắt giao ban và kết luận kỹ thuật trong Notion. | Notion Lịch & Cuộc họp | ❌ Không |

---

## 3. Triển khai & Xác minh Đồng bộ (Deployment & Verification)

1. **Tầng Cơ sở Dữ liệu**: Script `scripts/localize_notion_tools.py` đã cập nhật thành công toàn bộ **65/65** bản ghi trong bảng `mcp_tools` trên PostgreSQL.
2. **Tầng Giao diện Web (Frontend)**: Tệp `frontend/src/lib/mcpToolLocalization.js` đã mở rộng `MCP_TOOL_DICTIONARY` hỗ trợ cả hai khóa tra cứu (`notion-xxx` và `notion_xxx`), tích hợp với hàm `getLocalizedTool(tool)`.
3. **Build Frontend**: Lệnh `npm run build` trên container `smartfarm-frontend` hoàn thành thành công trong **13.62s** không có lỗi cú pháp.
4. **Hồi quy Kiểm thử AI Agent**: Chạy 15/15 unit test của Notion MCP và 15/15 unit test của Google Workspace $\rightarrow$ **100% PASS**.

