import sys
import os
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agents.skill_router import SkillRouter

queries = [
    "Quy trình bón phân cho dứa MD2 theo tiêu chuẩn",
    "Nhiệt độ và độ ẩm đất hiện tại ở lô A là bao nhiêu?",
    "Tính lượng nước cần tưới theo chuẩn FAO-56 hôm nay",
    "Lá dứa bị đốm vàng và héo đỏ là bệnh gì?",
    "Xuất báo cáo hoạt động tuần vừa rồi",
    "Bật máy bơm tưới cho lô dứa MD2 ngay bây giờ"
]

for q in queries:
    decision = SkillRouter.route_query(q)
    print(f'Query: "{q}"')
    print(f' -> Skill: {decision.selected_skill} (Conf: {decision.confidence}, Aux: {decision.auxiliary_skills})')
