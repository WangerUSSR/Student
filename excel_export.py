from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


STUDENT_YEAR_LABELS = {
    1: "First Year",
    2: "Second Year",
    3: "Third Year",
    4: "Fourth Year",
    5: "Fifth Year",
}


def build_records_workbook(record_type, records):
    if record_type == "student":
        title = "Student Records"
        columns = (
            ("Student ID", "student_id"),
            ("Name", "student_name"),
            ("Date of Birth", "date_of_birth"),
            ("Email", "email"),
            ("Phone", "phone"),
            ("Major", "major"),
            ("Year", "year"),
            ("Status", "status"),
        )
    elif record_type == "teacher":
        title = "Teacher Records"
        columns = (
            ("Teacher ID", "teacher_id"),
            ("Name", "teacher_name"),
            ("Date of Birth", "date_of_birth"),
            ("Email", "email"),
            ("Phone", "phone"),
            ("Major", "major"),
            ("Work Year", "work_year"),
            ("Teach Year", "teach_year"),
            ("Status", "status"),
        )
    else:
        raise ValueError("Record type must be student or teacher.")

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = title
    worksheet.append([label for label, _ in columns])
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(fill_type="solid", fgColor="0077B6")
        cell.alignment = Alignment(vertical="center")

    for record in records:
        values = []
        for _, key in columns:
            value = record.get(key)
            if record_type == "student" and key == "year" and value is not None:
                try:
                    value = STUDENT_YEAR_LABELS.get(int(value), value)
                except (TypeError, ValueError):
                    pass
            values.append(value)
        worksheet.append(values)
        for cell in worksheet[worksheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    worksheet.row_dimensions[1].height = 23
    for column_cells in worksheet.columns:
        column_letter = column_cells[0].column_letter
        max_length = max(
            (len(str(cell.value)) for cell in column_cells if cell.value is not None),
            default=10,
        )
        worksheet.column_dimensions[column_letter].width = min(max(max_length + 2, 12), 36)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output
