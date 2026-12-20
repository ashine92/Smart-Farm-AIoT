"""Convert the selected catalog preview into the shared PDF/Excel/CSV model."""
from datetime import datetime
from app.services.report_service import ReportData


def catalog_report_data(preview: dict) -> ReportData:
    headers = preview.get('table_headers') or ['Thông tin']
    rows = [[row.get(header) for header in headers] for row in preview.get('table_rows', [])]
    return ReportData(
        report_title=preview['report_name'], template_id=preview['report_code'],
        farm_name=preview['farm_name'], farm_location='',
        from_date=datetime.strptime(preview['from_date'], '%d/%m/%Y'),
        to_date=datetime.strptime(preview['to_date'], '%d/%m/%Y'),
        metadata_sections=[('Nông trại', preview['farm_name']), ('Mã báo cáo', preview['report_code']),
                           ('Từ ngày', preview['from_date']), ('Đến ngày', preview['to_date'])],
        headers=headers, rows=rows,
        summary_kpis=[(str(key), str(value)) for key, value in preview.get('summary_kpis', {}).items()],
    )
