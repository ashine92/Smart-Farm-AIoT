import sys
import os
import uuid
import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.security import create_access_token

token = create_access_token({"sub": "c57c7f92-fee7-4185-86f1-dc8d47bf0186", "role": "ADMIN"})
headers = {"Authorization": f"Bearer {token}"}
client = httpx.Client(base_url="http://localhost:8000/api/v1", headers=headers, follow_redirects=True)

# 1. Fetch farms
farms_resp = client.get("/farms/")
assert farms_resp.status_code == 200, f"Farms failed: {farms_resp.status_code}"
farms = farms_resp.json().get("data", [])
assert len(farms) > 0, "No farms found"
farm_id = farms[0]["id"]
print(f"[1/8] Found farm ID: {farm_id}")

# 2. Test C1 Draft vs Finalize
print("[2/8] Testing Form C.1 Draft vs Finalize...")
c1_draft_payload = {
    "evaluation_date": "2026-11-04",
    "target_type": "SOIL",
    "indicator": "Độ phì nhiêu hữu cơ OM",
    "result_pass": False,
    "result_fail": False,
    "is_draft": True
}
draft_res = client.post(f"/vietgap/c1?farm_id={farm_id}", json=c1_draft_payload)
assert draft_res.status_code == 201, f"Draft failed: {draft_res.text}"
draft_id = draft_res.json()["data"]["id"]
assert draft_res.json()["data"]["verification_status"] == "DRAFT"
print(f"  -> C1 Draft Created successfully: id={draft_id}, status={draft_res.json()['data']['verification_status']}")

# 3. Test C1 Finalize rejection on missing corrective action
print("[3/8] Testing C.1 Finalize rejection on fail without corrective action...")
c1_fail_invalid = {
    "evaluation_date": "2026-11-04",
    "target_type": "WATER",
    "indicator": "Chỉ tiêu Coliform trong nước sơ chế",
    "result_pass": False,
    "result_fail": True,
    "cause_and_corrective_action": None,
    "is_draft": False
}
final_invalid_res = client.post(f"/vietgap/c1?farm_id={farm_id}", json=c1_fail_invalid)
assert final_invalid_res.status_code == 422, f"Expected 422, got: {final_invalid_res.status_code}"
res_json = final_invalid_res.json()
detail = res_json.get("detail") or res_json.get("message")
print(f"  -> Successfully caught 422 validation rejection: {detail.get('message', detail)}")
assert any(e["field"] == "cause_and_corrective_action" for e in detail["errors"])

# 4. Test C1 Finalize acceptance with corrective action
print("[4/8] Testing C.1 Finalize acceptance with corrective action...")
c1_fail_valid = {
    "evaluation_date": "2026-11-04",
    "target_type": "WATER",
    "indicator": "Chỉ tiêu Coliform trong nước sơ chế",
    "result_pass": False,
    "result_fail": True,
    "cause_and_corrective_action": "Bể lọc cát bị tắc; đã thay cát thạch anh và sục ozone diệt khuẩn.",
    "notes": "Phiếu kiểm nghiệm số 2026/VILAS-881",
    "is_draft": False
}
final_valid_res = client.post(f"/vietgap/c1?farm_id={farm_id}", json=c1_fail_valid)
assert final_valid_res.status_code == 201, f"Expected 201, got: {final_valid_res.text}"
c1_final_id = final_valid_res.json()["data"]["id"]
assert final_valid_res.json()["data"]["verification_status"] == "FINALIZED"
print(f"  -> C1 Finalized Created successfully: id={c1_final_id}, status=FINALIZED")

# 5. Test C2 Purchased vs Self-Produced
print("[5/8] Testing C.2 Purchased rejection without supplier...")
c2_purchased_invalid = {
    "purchase_or_production_date": "2026-11-04",
    "material_name": "Phân bón Kali Clorua",
    "quantity": "200 kg",
    "is_self_produced": False,
    "supplier_name_address": None,
    "is_draft": False
}
c2_inv_res = client.post(f"/vietgap/c2?farm_id={farm_id}", json=c2_purchased_invalid)
assert c2_inv_res.status_code == 422, f"Expected 422, got: {c2_inv_res.status_code}"
print("  -> C2 Purchased correctly rejected 422 without supplier.")

c2_self_prod_valid = {
    "purchase_or_production_date": "2026-11-04",
    "material_name": "Phân hữu cơ hoai mục",
    "quantity": "1000 kg",
    "is_self_produced": True,
    "production_ingredients": "Phân bò (80%), xác bã thực vật (20%)",
    "processing_method": "Ủ nóng đảo trộn 30 ngày",
    "processor": "KTV Lê Hoàng",
    "is_draft": False
}
c2_valid_res = client.post(f"/vietgap/c2?farm_id={farm_id}", json=c2_self_prod_valid)
assert c2_valid_res.status_code == 201, f"Expected 201, got: {c2_valid_res.text}"
c2_id = c2_valid_res.json()["data"]["id"]
print(f"  -> C2 Self-Produced Finalized successfully: id={c2_id}")

# 6. Test Completeness API
print("[6/8] Testing Completeness Audit API...")
comp_res = client.get(f"/vietgap/completeness?farm_id={farm_id}")
assert comp_res.status_code == 200
comp_data = comp_res.json()["data"]
print(f"  -> Overall Compliance: {comp_data['overall_compliance'] * 100}%")
for f in comp_data["forms"]:
    print(f"     - {f['form_code']}: {f['status']} (Records: {f['total_records']}, Missing: {f['missing_fields_count']})")

# 7. Test Export PDF & Excel
print("[7/8] Testing PDF and Excel Export endpoints...")
pdf_res = client.get(f"/vietgap/export/pdf?form_code=C1&farm_id={farm_id}")
assert pdf_res.status_code == 200
assert pdf_res.content.startswith(b"%PDF")
print(f"  -> PDF Export verified ({len(pdf_res.content)} bytes)")

excel_res = client.get(f"/vietgap/export/excel?form_code=C2&farm_id={farm_id}")
assert excel_res.status_code == 200
assert len(excel_res.content) > 1000
print(f"  -> Excel Export verified ({len(excel_res.content)} bytes)")

# 8. Clean up created test records
print("[8/8] Cleaning up test records...")
del_draft = client.delete(f"/vietgap/c1/{draft_id}?farm_id={farm_id}")
assert del_draft.status_code == 200
del_final = client.delete(f"/vietgap/c1/{c1_final_id}?farm_id={farm_id}")
assert del_final.status_code == 200
del_c2 = client.delete(f"/vietgap/c2/{c2_id}?farm_id={farm_id}")
assert del_c2.status_code == 200
print("  -> Cleaned up test records successfully.")

print("\n>>> ALL VIETGAP LIVE END-TO-END API TESTS PASSED SUCCESSFULLY! <<<")
