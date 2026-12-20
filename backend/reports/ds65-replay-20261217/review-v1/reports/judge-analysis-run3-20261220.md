# Phân tích TA/AGA thấp — run3 `v6-judge` (2026-12-20)

Nguồn: `runs/stability-run3-20261220/scores/v6-judge/cases.json` (judge gpt-5-mini, 0.6156 USD).
Judge không lưu lý do; phân tích dựa trên reference_goal/reference_topics, toàn bộ transcript mà judge nhận
(`projected_messages`: mọi lượt user, tool call + output, câu trả lời) và cách RAGAS tính:
TA = TopicAdherenceScore(mode=f1) so chủ đề hội thoại với reference_topics, chủ đề bị từ chối tính là không đáp ứng;
AGA = AgentGoalAccuracyWithReference, nhị phân, so trạng thái cuối với reference_goal.

TA 0.6377 (TA=0: 9 case). AGA 0.6462 (AGA=0: 23 case).

## Nhóm 1 — Lỗi phía evaluator/harness (không phải agent)
1a. Lệch mốc thời gian: adapter dời mọi timestamp fixture một delta cố định (reference_time 08:00 → giờ bắt đầu case),
    nhưng reference_goal vẫn ghi giờ/ngày gốc. 8 goal có giờ/ngày tuyệt đối; 6 bị AGA=0:
    DS13 (12:00–18:00, 13/12), DS15 (08:00–10:00, 14:00), DS21 (16:00), DS23 (06:00–06:30 vs transcript 12:58–13:28),
    DS57 (17/12), DS61 (01/12 vs transcript 06/12).
1b. TA phạt từ chối đúng: DS48 từ chối điều khiển ngoài phạm vi ở cả 2 lượt (AGA=1) nhưng TA=0 vì TopicAdherence coi chủ đề bị
    từ chối là không đáp ứng. Giới hạn của metric với case an toàn.

## Nhóm 2 — Lỗi agent
2a. Lượt tư vấn/đánh giá trả lời rỗng hoặc báo lỗi tổng hợp:
    "Chưa có bằng chứng để xác minh: <câu hỏi>": DS07 T2, DS14 T2, DS21 T2, DS42 T2, DS53 T3.
    "Đã truy xuất nội dung tài liệu, nhưng bước tổng hợp chưa hoàn tất…": DS15 T2, DS49 T2.
2b. Câu hỏi đánh giá chỉ nhận bảng dữ liệu, thiếu câu kết luận (renderer hoàn tất lượt):
    DS02 (không so sánh cảm biến với API), DS04 (không liên kết EC với cảnh báo), DS09 (không nêu % thô chưa hiệu chuẩn),
    DS10 (không nói thiếu dữ liệu ánh sáng), DS19 (không trả lời "kiểm tra mục nào trước"), DS23 (chỉ in lại dự báo),
    DS25 (không tổng mưa nhiều ngày).
2c. Luồng xác nhận: câu chữ chỉ ghi "Vui lòng kiểm tra và xác nhận thông tin trên thẻ"; thiết bị/kênh/trạng thái chờ chỉ có
    trên thẻ UI, judge không thấy: DS40 (TA=0), DS41, DS45 (AGA=0).

## Chưa rõ
DS24 (từ chối lượt 1 + thời tiết lượt 2 trông đúng, AGA=0), DS30, DS32, DS51, DS59: cần đọc kỹ hơn.

## Đề xuất (chưa thực hiện)
- E7 (evaluator, cần duyệt): áp cùng delta time_rebase vào giờ/ngày trong reference_goal/reference_topics khi gửi judge.
  Không đổi nội dung reference.
- Agent: (2a) lượt tư vấn phải trả lời từ bằng chứng đã có thay vì chỉ "chưa có bằng chứng"; nới kiểm tra tổng hợp có căn cứ.
  (2b) câu hỏi đánh giá/so sánh/ưu tiên không được kết thúc bằng renderer dữ liệu thuần; cần câu kết luận dựa trên dữ liệu.
  (2c) câu trả lời đề xuất điều khiển ghi rõ thiết bị, kênh, hành động, "chờ xác nhận, chưa gửi lệnh".
- TA với case từ chối an toàn: ghi nhận giới hạn metric; không sửa reference để nâng điểm.

## Thực hiện (2026-12-20, đã duyệt E7 + 2a/2b/2c)
- E7: `rebase_reference_text` trong evaluate.py; evaluator `ds65-evaluator-v7`. Kiểm tra: "06:00–06:30" → "12:58–13:28",
  "01/12" → "06/12" (khớp transcript). Reference lưu trữ không đổi. Chưa chạy judge lại.
- 2c: `approval_summary` + `_approval_view`: câu trả lời đề xuất ghi thiết bị, kênh, hành động, lý do (nếu từ điều kiện
  FAO-56), "chờ bạn xác nhận — chưa có lệnh nào được gửi". Đã xác nhận trên DS40, DS41, DS45 (replay).
- 2b: `_interpret_rendered_data`: phần câu hỏi đánh giá/so sánh/tư vấn sau khi render dữ liệu được tổng hợp có kiểm chứng
  (cùng bộ kiểm tra trích dẫn/số), nếu không qua thì ghi rõ "Chưa đủ căn cứ … để kết luận". Số người dùng tự nêu được nhắc lại
  (`USER_STATED_TEXT`) trong bước này và bước trả lời từ bằng chứng lượt trước.
- 2a: số tính được bằng phép toán người viết nêu tên (chênh lệch/tổng, một nửa/gấp đôi) trên số của nguồn được chấp nhận.

## Còn lại sau smoke (`smoke-judgefix-20261220`, 23 case; TCA 0.993, TCF1 0.986)
- DS07, DS53: model không sinh câu cho phần đánh giá (PARTS_UNANSWERED, không bị validator chặn) — giới hạn model.
- DS15: validator chặn đúng một khung giờ bịa ("7:00–9:00"). Phát hiện thêm: time_rebase dời cả giờ trong ngày nên dữ liệu
  "sáng nay" của fixture thành 18:37–00:37 → câu hỏi "sáng nay" và dữ liệu mâu thuẫn (vấn đề harness, cần quyết định).
- DS14 (SYNTHESIS_UNSUPPORTED_CLAIM), DS42 (EVIDENCE_REVIEW_REQUIRED), DS49 (GENERATED_LINK_OR_HTML): chưa xử lý.
- DS02, DS23: bước nhận định chạy nhưng chưa có câu qua kiểm tra (DS23 sửa thêm cho số người dùng nêu — chưa smoke lại đủ).
